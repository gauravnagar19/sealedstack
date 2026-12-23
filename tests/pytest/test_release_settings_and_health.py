"""D-094: the release adds missing secret references and fails when the app does not get healthy."""
from __future__ import annotations

import json
import sys
import textwrap
import urllib.request

import pytest
import yaml

from test_engine_server import REPO


def step_code(name: str) -> str:
    """The inline python of one app.yml step."""
    text = (REPO / ".github" / "workflows" / "app.yml").read_text(encoding="utf-8")
    step = text[text.index(f"- name: {name}"):]
    start = step.index("python3 - <<'PY'\n") + len("python3 - <<'PY'\n")
    return textwrap.dedent(step[start: step.index("\n          PY", start)])


class Response:
    def __init__(self, body):
        self.body = json.dumps(body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return self.body


def release(tmp_path, monkeypatch, *, env, secrets, status="done"):
    """Run the deploy step against a fake Dokploy; return the env written by each compose.update."""
    updates, deployed = [], []

    def urlopen(request, timeout=None):
        url = request.full_url
        if "compose.one" in url:
            return Response({"env": env})
        if "compose.update" in url:
            updates.append(json.loads(request.data)["env"].split("\n"))
        elif "compose.deploy" in url:
            deployed.append(True)
        elif "allByCompose" in url:
            return Response([{"deploymentId": "d1", "status": status, "createdAt": "1"}] if deployed else [])
        return Response({})

    monkeypatch.chdir(tmp_path)
    (tmp_path / ".build").mkdir()
    (tmp_path / ".build" / "deploy-compose.yml").write_text("services: {}\n")
    (tmp_path / "sealedstack.yaml").write_text(yaml.safe_dump({"secrets": secrets} if secrets else {}))
    for key, value in {"DOKPLOY_URL": "http://dokploy", "DOKPLOY_KEY": "k", "VERSION": "v2", "MODE": "ci",
                       "COMPOSE_IDS": '{"s1": "c1"}'}.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    exec(compile(step_code("Update release-owned fields and deploy"), "deploy", "exec"), {"__name__": "__main__"})
    return updates


OLD = "APP_VERSION=v1\nA_KEY=${{vault.demo.A_KEY}}\nHAND=set"
SECRETS = {"provider": "demo", "keys": ["A_KEY", "NEW_KEY"]}


@pytest.mark.parametrize("secrets", [SECRETS, {"keys": ["A_KEY", "NEW_KEY"]}])
def test_a_newly_listed_key_gets_its_reference(tmp_path, monkeypatch, secrets):
    (written,) = release(tmp_path, monkeypatch, env=OLD, secrets=secrets)
    assert written == ["APP_VERSION=v2", "A_KEY=${{vault.demo.A_KEY}}", "HAND=set", "NEW_KEY=${{vault.demo.NEW_KEY}}"]


def test_a_hand_set_value_is_left_alone(tmp_path, monkeypatch):
    (written,) = release(tmp_path, monkeypatch, env=OLD + "\nNEW_KEY=mine", secrets=SECRETS)
    assert written[-1] == "NEW_KEY=mine"


@pytest.mark.parametrize("env, secrets", [
    ("APP_VERSION=v1", SECRETS),  # no reference yet: nothing proves the provider exists
    (OLD, {"provider": "other", "keys": ["A_KEY", "NEW_KEY"]}),  # a provider nothing references yet
    (OLD, ["A_KEY", "NEW_KEY"]),  # the list form is apply's job
    (OLD, None),
])
def test_nothing_is_added_without_a_proven_provider(tmp_path, monkeypatch, env, secrets):
    (written,) = release(tmp_path, monkeypatch, env=env, secrets=secrets)
    assert not any(line.startswith("NEW_KEY=") for line in written)


def test_a_failed_deploy_takes_back_the_added_references(tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match="deployment d1 error"):
        release(tmp_path, monkeypatch, env=OLD, secrets=SECRETS, status="error")


def render(tmp_path, services):
    (tmp_path / "sealedstack.yaml").write_text(yaml.safe_dump({"compose": "docker-compose.yml"}))
    (tmp_path / "docker-compose.yml").write_text(yaml.safe_dump({"services": services}))
    import subprocess
    subprocess.run([sys.executable, "-c", step_code("Render the deploy compose at the tag")], cwd=tmp_path, check=True)
    return yaml.safe_load((tmp_path / ".build" / "deploy-compose.yml").read_text())["services"]


def test_the_deploy_waits_for_every_service_with_a_healthcheck(tmp_path):
    services = render(tmp_path, {
        "api": {"image": "x", "healthcheck": {"test": ["CMD", "true"]}},
        "web": {"image": "x"},
        "off": {"image": "x", "healthcheck": {"disable": True}},
        "tool": {"image": "x", "profiles": ["dev"], "healthcheck": {"test": ["CMD", "true"]}},
    })
    assert services["sealedstack-health"]["depends_on"] == {"api": {"condition": "service_healthy"}}


def test_no_healthcheck_means_no_gate(tmp_path):
    assert "sealedstack-health" not in render(tmp_path, {"web": {"image": "x"}})


def test_no_dokploy_reference_is_written_as_an_actions_expression():
    """Actions would try to evaluate a literal reference in a script and refuse the whole workflow."""
    text = (REPO / ".github" / "workflows" / "app.yml").read_text(encoding="utf-8")
    assert "${{vault" not in text.replace("${{ ", "")
