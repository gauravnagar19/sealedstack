"""D-098: a redirect source needs no hostname of its own, but must be under the domain and not another app's."""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for extra in (REPO / "scripts", REPO / "engine"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import validate  # noqa: E402

SERVERS = {"servers": {"control": {"role": "control"}}}
STACK = {"domain": "example.com", "gate": {"policies": {"owner-only": {}}}}


def problems(redirects, hostnames=("app.example.com",)):
    def app(hosts, **extra):
        return {"access": "public", "servers": ["control"], "hostnames": list(hosts), **extra}

    apps = {"apps": {"web": app(hostnames, redirects=redirects), "other": app(["other.example.com"])}}
    return validate.check_cross_file(STACK, SERVERS, apps)


def test_apex_and_www_outside_hostnames_pass():
    assert problems({"example.com": "app.example.com", "www.example.com": "app.example.com"}) == []


def test_a_source_in_hostnames_still_passes():
    assert problems({"www.example.com": "example.com"}, ("example.com", "www.example.com")) == []


def test_a_source_outside_the_domain_is_rejected():
    found = problems({"www.other.com": "app.example.com", "notexample.com": "app.example.com"})
    assert len(found) == 2 and all("is not under 'example.com'" in p for p in found)


def test_another_apps_hostname_is_rejected():
    assert problems({"other.example.com": "app.example.com"}) == [
        "app 'web': redirect source 'other.example.com' belongs to another app"
    ]


def test_the_target_must_still_be_a_hostname():
    assert problems({"www.example.com": "gone.example.com"}) == [
        "app 'web': redirect target 'gone.example.com' is not in hostnames"
    ]
