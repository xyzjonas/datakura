import runpy
from pathlib import Path

import pytest

CONF = Path(__file__).parents[4] / "conf" / "gunicorn.conf.py"
ENV = ("WEB_CONCURRENCY", "GUNICORN_THREADS", "GUNICORN_TIMEOUT", "GUNICORN_BIND")


def load(monkeypatch, **env: str) -> dict:
    for name in ENV:
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return runpy.run_path(str(CONF))


def test_defaults_allow_slow_uploads(monkeypatch):
    conf = load(monkeypatch)

    assert conf["worker_class"] == "gthread"
    assert conf["workers"] == 2
    assert conf["threads"] == 4
    assert conf["timeout"] == 600
    assert conf["bind"] == "0.0.0.0:8000"


@pytest.mark.parametrize(
    "env, key, expected",
    [
        ({"GUNICORN_TIMEOUT": "900"}, "timeout", 900),
        ({"WEB_CONCURRENCY": "5"}, "workers", 5),
        ({"GUNICORN_THREADS": "8"}, "threads", 8),
        ({"GUNICORN_BIND": "127.0.0.1:9000"}, "bind", "127.0.0.1:9000"),
        ({"GUNICORN_TIMEOUT": ""}, "timeout", 600),
        ({"GUNICORN_TIMEOUT": "abc"}, "timeout", 600),
        ({"GUNICORN_TIMEOUT": "0"}, "timeout", 600),
        ({"WEB_CONCURRENCY": "-3"}, "workers", 2),
    ],
)
def test_env_overrides_and_invalid_values_fall_back(monkeypatch, env, key, expected):
    assert load(monkeypatch, **env)[key] == expected
