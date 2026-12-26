"""D-095: gate.policies.<name>.identity_provider limits a hostname to one login method."""
from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MODULE = REPO / "tofu" / "modules" / "gate_cloudflare_access"


def test_schema_accepts_an_id_and_rejects_a_name():
    schema = json.loads((REPO / "schemas" / "stack.schema.json").read_text())
    policies = schema["properties"]["gate"]["properties"]["policies"]["patternProperties"]
    field = next(iter(policies.values()))["properties"]["identity_provider"]
    assert re.fullmatch(field["pattern"], "6d841dd2-356f-4dc9-b2d0-bd8b84bd55d5")
    assert not re.fullmatch(field["pattern"], "Bazaar Brief")


def test_module_sets_the_login_only_when_named():
    main = (MODULE / "main.tf").read_text()
    assert "identity_provider == null ? null : [var.policies[each.value].identity_provider]" in main
    assert "identity_provider == null ? null : true" in main
    assert "identity_provider = optional(string)" in (MODULE / "variables.tf").read_text()
