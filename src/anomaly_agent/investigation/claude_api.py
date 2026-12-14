"""Claude via the Messages API: a recordable client and the investigator's tool loop.

Client modes (cassettes let the whole pipeline be tested offline):

- live:   call the API.
- record: call the API and save every response, keyed by call order, with a hash of the request.
- replay: return the saved responses; fail loudly if a request no longer matches its recording
          (the prompt, tools or data changed, so the cassette must be re-recorded).
Cassettes contain model output and request hashes only, never credentials.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from anomaly_agent.investigation.prompts import FINAL_NUDGE, INVESTIGATOR_SYSTEM, investigator_user
from anomaly_agent.investigation.schema import INSIGHT_SCHEMA
from anomaly_agent.investigation.tools import TOOL_DEFS, Tools

BETAS = ["server-side-fallback-2026-07-01"]


class CassetteMismatch(Exception):
    pass


def _hash(params: dict) -> str:
    return hashlib.sha256(json.dumps(params, sort_keys=True, default=str).encode()).hexdigest()[:16]


class Claude:
    def __init__(self, mode: str = "live", cassette: str | Path | None = None):
        assert mode in ("live", "record", "replay")
        self.mode = mode
        self.path = Path(cassette) if cassette else None
        self.calls: list[dict] = []
        self.usage = dict(input_tokens=0, output_tokens=0, cache_read_input_tokens=0, cache_creation_input_tokens=0, calls=0)
        if mode == "replay":
            if not self.path or not self.path.exists():
                raise FileNotFoundError(f"No cassette at {self.path}. Record one with --record.")
            self.saved = json.loads(self.path.read_text())["calls"]
        else:
            self.saved = []
        self.client = None
        if mode in ("live", "record"):
            import anthropic
            self.client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY or an `ant auth login` profile

    def create(self, label: str, **params) -> dict:
        """One Messages API call. Returns the response as a plain dict."""
        h = _hash(params)
        if self.mode == "replay":
            i = len(self.calls)
            if i >= len(self.saved):
                raise CassetteMismatch(f"Cassette {self.path.name} has {len(self.saved)} calls; call {i + 1} ({label}) was not recorded.")
            rec = self.saved[i]
            if rec["label"] != label or rec["request_hash"] != h:
                raise CassetteMismatch(f"Call {i + 1} ({label}) does not match the recording ({rec['label']}); re-record the cassette.")
            resp = rec["response"]
        else:
            r = self.client.beta.messages.create(betas=BETAS, fallbacks="default", **params)
            resp = r.to_dict()
        self.calls.append(dict(label=label, request_hash=h, response=resp))
        u = resp.get("usage") or {}
        for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
            self.usage[k] += u.get(k) or 0
        self.usage["calls"] += 1
        return resp

    def save(self) -> None:
        if self.mode == "record" and self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"calls": self.calls}, indent=1))

    def cost_usd(self, in_per_m: float = 4.0, out_per_m: float = 20.0, cache_read_per_m: float = 0.20,
                 cache_write_per_m: float = 5.0) -> float:
        """Approximate cost at Claude Opus 5.5 list prices (5-minute cache writes at 1.25x input)."""
        u = self.usage
        return round((u["input_tokens"] * in_per_m + u["output_tokens"] * out_per_m +
                      u["cache_read_input_tokens"] * cache_read_per_m +
                      u["cache_creation_input_tokens"] * cache_write_per_m) / 1e6, 4)


# --- the investigator: one isolated tool loop per incident ----------------------------------
# At most max_turns model calls. The final answer is constrained to the insight JSON schema with
# structured outputs; on the last turn tools are switched off (tool_choice none) so Claude must answer.


def _text(resp: dict) -> str:
    return "".join(b.get("text", "") for b in resp.get("content", []) if b.get("type") == "text")


def investigate(claude: Claude, tools: Tools, incident: dict, pack: dict, cfg: dict,
                use_pack: bool = True, label: str = "") -> dict:
    """Returns dict(insight | None, error, trace, turns)."""
    m = cfg["models"]
    user = investigator_user(incident, pack if use_pack else {"note": "no evidence pack in this run; use the tools"})
    messages: list[dict] = [{"role": "user", "content": user}]
    trace: list[dict] = []
    base = dict(
        model=m["investigator"], max_tokens=16000,
        system=[{"type": "text", "text": INVESTIGATOR_SYSTEM, "cache_control": {"type": "ephemeral"}}],
        tools=TOOL_DEFS, thinking={"type": "adaptive"},
        output_config={"effort": m["investigator_effort"],
                       "format": {"type": "json_schema", "schema": INSIGHT_SCHEMA}},
    )
    for turn in range(1, m["max_turns"] + 1):
        last = turn == m["max_turns"]
        params = dict(base, messages=messages)
        if last:
            params["tool_choice"] = {"type": "none"}
        resp = claude.create(f"{label}investigate:{incident['incident_id']}:turn{turn}", **params)
        stop = resp.get("stop_reason")
        if stop == "refusal":
            return dict(insight=None, error=f"refusal: {resp.get('stop_details')}", trace=trace, turns=turn)
        if stop == "max_tokens":
            return dict(insight=None, error="max_tokens reached", trace=trace, turns=turn)
        messages.append({"role": "assistant", "content": resp["content"]})
        uses = [b for b in resp["content"] if b.get("type") == "tool_use"]
        if stop == "tool_use" and uses:
            results = []
            for b in uses:
                out, is_err = tools.call(b["name"], b.get("input") or {})
                trace.append(dict(tool=b["name"], input=b.get("input"), output=out, is_error=is_err))
                results.append({"type": "tool_result", "tool_use_id": b["id"], "content": out, "is_error": is_err})
            if turn == m["max_turns"] - 1:
                results.append({"type": "text", "text": FINAL_NUDGE})
            messages.append({"role": "user", "content": results})
            continue
        try:
            insight = json.loads(_text(resp))
            return dict(insight=insight, error=None, trace=trace, turns=turn)
        except json.JSONDecodeError:
            return dict(insight=None, error="final answer was not valid JSON", trace=trace, turns=turn)
    return dict(insight=None, error="turn limit reached without an answer", trace=trace, turns=m["max_turns"])
