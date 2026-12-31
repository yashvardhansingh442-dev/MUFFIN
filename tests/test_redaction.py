import pytest

from muffin import (
    REDACTED,
    Action,
    Agent,
    EpisodicMemory,
    Policy,
    Runtime,
    TraceLog,
    redact_secrets,
)


class _SecretAgent(Agent):
    def decide(self):
        return Action("login", {"user": "ada", "password": "pw", "nested": {"api_key": "k"}})

    def act(self, action):
        return {"ok": True, "token": "tok-123"}


def test_redact_secrets_masks_nested_structures_case_insensitively():
    data = {
        "user": "ada",
        "API_KEY": "secret-1",
        "items": [{"token": "t1"}, ("ok", {"Password": "pw"})],
    }
    out = redact_secrets(data)
    assert out == {
        "user": "ada",
        "API_KEY": REDACTED,
        "items": [{"token": REDACTED}, ("ok", {"Password": REDACTED})],
    }
    assert data["API_KEY"] == "secret-1"  # original untouched


def test_redact_secrets_custom_keys_and_replacement():
    assert redact_secrets({"pin": "1234", "name": "ada"}, keys=["pin"], replacement="***") == {
        "pin": "***",
        "name": "ada",
    }


def test_redact_secrets_handles_cycles():
    cyclic = {"name": "loop"}
    cyclic["self"] = cyclic
    out = redact_secrets(cyclic)
    assert out == {"name": "loop", "self": REDACTED}


def test_trace_and_memory_redaction_and_validation():
    log = TraceLog(redact=True)
    entry = log.record("a1", "login", params={"user": "ada", "api_key": "k"})
    assert entry["params"] == {"user": "ada", "api_key": REDACTED}
    assert entry["decision_id"] != REDACTED

    mem = EpisodicMemory(redact=True)
    mem.write("a1", "login", {"user": "ada", "secret": "s"})
    assert mem.recent("a1")[0]["data"] == {"user": "ada", "secret": REDACTED}

    with pytest.raises(TypeError):
        TraceLog(redact="yes")
    with pytest.raises(TypeError):
        EpisodicMemory(redact=123)
    with pytest.raises(ValueError):
        TraceLog(redact=lambda _fields: "not-a-dict").record("a1", "ev", x=1)
    with pytest.raises(ValueError):
        EpisodicMemory(redact=lambda _data: ["not-a-dict"]).write("a1", "ev", {"x": 1})


def test_runtime_redact_masks_trace_and_memory():
    rt = Runtime(redact=True)
    aid = rt.spawn(_SecretAgent(), Policy(allowed_actions={"login"}, costs={"login": 1}))
    rt.start(aid)
    result = rt.step(aid, {"authorization": "Bearer xyz", "note": "hi"})
    assert result["params"]["password"] == REDACTED
    assert result["params"]["nested"]["api_key"] == REDACTED
    assert result["outcome"]["token"] == REDACTED

    mem_data = rt.memory.recent(aid)[0]["data"]
    assert mem_data["params"]["password"] == REDACTED
    assert mem_data["outcome"]["token"] == REDACTED


def test_runtime_custom_redactor_callback():
    rt = Runtime(redact=lambda d: {k: ("MASKED" if k == "outcome" else v) for k, v in d.items()})
    aid = rt.spawn(_SecretAgent(), Policy(allowed_actions={"login"}, costs={"login": 1}))
    rt.start(aid)
    result = rt.step(aid)
    assert result["outcome"] == "MASKED"
