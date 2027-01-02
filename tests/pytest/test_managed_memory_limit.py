"""`needs.postgres.memory` and `needs.redis.memory` set a container limit in Dokploy (D-097)."""
from __future__ import annotations

import json

import pytest
from jsonschema import Draft202012Validator

from test_engine_server import REPO

NEEDS = json.loads((REPO / "schemas" / "sealedstack.schema.json").read_text(encoding="utf-8"))["properties"]["needs"]["properties"]


@pytest.mark.parametrize("kind", ["postgres", "redis"])
@pytest.mark.parametrize("value,ok", [("10g", True), ("512m", True), ("10GB", False), ("0g", False), ("10", False), (10, False)])
def test_schema_takes_compose_style_sizes(kind, value, ok):
    errors = [e for e in Draft202012Validator(NEEDS[kind]).iter_errors({"memory": value}) if "memory" in e.path]
    assert (not errors) is ok


def test_both_services_get_their_limit():
    module = (REPO / "tofu" / "modules" / "platform_dokploy" / "main.tf").read_text(encoding="utf-8")
    stack = (REPO / "tofu" / "stacks" / "platform" / "main.tf").read_text(encoding="utf-8")
    assert "memory_limit      = var.database.memory_bytes" in module
    assert "memory_limit      = var.redis.memory_bytes" in module
    assert stack.count("memory_bytes") == 2
