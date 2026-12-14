"""Business documents and the structured change log.

Documents are plain markdown with front-matter; search is BM25 over ~600-character chunks.
BM25 is deterministic and needs no embedding model, which keeps the golden tests stable.
"""
from __future__ import annotations

import re
from functools import lru_cache

import yaml
from rank_bm25 import BM25Okapi

from anomaly_agent.config import ROOT

KB_DIR = ROOT / "knowledge_base"
CHUNK, OVERLAP = 600, 80


@lru_cache(maxsize=1)
def documents() -> list[dict]:
    docs = []
    for p in sorted((KB_DIR / "docs").glob("*.md")):
        _, fm, body = p.read_text().split("---", 2)
        meta = yaml.safe_load(fm)
        docs.append(dict(meta, version=str(meta["version"]), text=body.strip()))
    return docs


@lru_cache(maxsize=1)
def events() -> list[dict]:
    return yaml.safe_load((KB_DIR / "events.yaml").read_text())["events"]


def _tokens(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+(?:[.-][a-z0-9]+)*", s.lower())


@lru_cache(maxsize=1)
def _index():
    chunks = []
    for d in documents():
        lines, buf = d["text"].split("\n"), ""
        # chunk on line boundaries, about CHUNK characters with a small overlap
        for line in lines:
            if buf and len(buf) + len(line) > CHUNK:
                chunks.append((d, buf.strip()))
                buf = buf[-OVERLAP:]
            buf += line + "\n"
        if buf.strip():
            chunks.append((d, buf.strip()))
    corpus = [_tokens(f"{d['doc_name']} {d['partner']} {d['market']} {text}") for d, text in chunks]
    return chunks, BM25Okapi(corpus)


def search(query: str, k: int = 5) -> list[dict]:
    chunks, bm25 = _index()
    scores = bm25.get_scores(_tokens(query))
    order = sorted(range(len(chunks)), key=lambda i: -scores[i])[:k]
    out = []
    for i in order:
        if scores[i] <= 0:
            continue
        d, text = chunks[i]
        out.append(dict(doc_name=d["doc_name"], version=d["version"], topic=d["topic"], partner=d["partner"],
                        market=d["market"], text=text))
    return out
