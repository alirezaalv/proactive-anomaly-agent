"""Step 1 - data: the generator is deterministic and the validator quarantines bad rows."""
import hashlib
import json
from pathlib import Path

import yaml

from anomaly_agent.data.generate import SCENARIOS, generate
from anomaly_agent.data.validate import validate

GOLD = yaml.safe_load((Path(__file__).parent / "golden" / "expected.yaml").read_text())
SNAPSHOT = "8d84f546cd7900f61881f4d79cba0643fbb8c88099bd3a01312fb7c249c51527"  # sha256 of the seed-42 dataset


def test_generator_is_deterministic():
    """Any change to the generator changes every golden number, so it must be deliberate."""
    raw = generate()
    assert len(raw) == 1277
    assert hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest() == SNAPSHOT


def test_quarantine():
    v = validate(generate(), end=GOLD["end_date"])
    assert v.valid
    assert [q["record_id"] for q in v.quarantine] == GOLD["quarantined"]


def test_invalid_data_blocks_run():
    v = validate(generate(scenario=SCENARIOS["invalid_data"]), end=GOLD["end_date"])
    assert not v.valid
    assert any("Invalid record ratio" in b for b in v.blocking_issues)
