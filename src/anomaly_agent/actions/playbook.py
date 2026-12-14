"""Turn a passing insight into recommendations and role-based tasks (deterministic).

Claude only chooses the driver_class; config/playbook.yaml decides the actions, owners, success
and guardrail metrics, and compliance flags. This keeps recommendations consistent and reviewable.
"""
from __future__ import annotations

from anomaly_agent.config import playbook
from anomaly_agent.data.generate import add_days

FIX_DUE_DAYS, IMPROVE_DUE_DAYS = 3, 7


def recommend(insight: dict, incident: dict, as_of: str) -> dict:
    pb = playbook()["driver_classes"]
    driver = insight.get("driver_class", "unexplained")
    entry = pb.get(driver, pb["unexplained"])
    mode = "improve" if incident["direction"] == "up" else "fix"
    fields = dict(partner=incident["partner"], market=incident["market"],
                  channel=incident["channel"] if incident["channel"] != "all" else "all channels",
                  metric=incident["metric"].replace("_", " "),
                  change_start_date=incident.get("change_start_date") or "the change start")
    tasks = []
    for n, step in enumerate(entry[mode], start=1):
        tasks.append(dict(
            task_id=f"{incident['incident_id']}-T{n}",
            incident_id=incident["incident_id"],
            role=step["role"],
            type=mode,
            action=step["action"].format(**fields),
            check=step["check"],
            success_metric=entry["success_metric"],
            guardrail_metric=entry["guardrail_metric"],
            due_date=add_days(as_of, FIX_DUE_DAYS if mode == "fix" else IMPROVE_DUE_DAYS),
            recheck_date=add_days(as_of, entry["recheck_days"]),
        ))
    compliance = bool(entry.get("compliance_review_required"))
    return dict(driver_class=driver, type=mode, compliance_review_required=compliance,
                compliance_note=entry.get("compliance_note", "").strip() if compliance else None, tasks=tasks)
