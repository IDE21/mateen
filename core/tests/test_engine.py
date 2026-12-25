"""The engine is tested against a stand-in llama-server, so no model file is needed."""

import socket

import pytest

from conftest import gone
from mateen.drafts import Place
from mateen.engine import IDENTITY, LINKING, SYSTEM, EngineError, LocalModel
from mateen.propose import TRIES

PLACE = Place("CLO 1.1", "", "prompt", {"type": "object", "properties": {"next_step": {"type": "string"}}})


def test_asks_and_stops(fake):
    exe, model, log = fake()
    with LocalModel(model, str(exe)) as local:
        assert local.ask(PLACE, 0) == {"next_step": "1"}
        assert local.ask(PLACE, 1) == {"next_step": "2"}
    pid, args, key = log()
    assert gone(pid)
    assert args[args.index("--host") + 1] == "127.0.0.1" and "--offline" in args
    assert len(key) >= 32 and key not in args


def test_stops_when_the_work_fails(fake):
    exe, model, log = fake()
    with pytest.raises(RuntimeError), LocalModel(model, str(exe)):
        raise RuntimeError
    assert gone(log()[0])


def test_answer_that_is_not_json_is_none(fake):
    exe, model, _ = fake("garbage")
    with LocalModel(model, str(exe)) as local:
        assert local.ask(PLACE, 0) is None


def test_a_proxy_setting_is_ignored(fake, monkeypatch):
    monkeypatch.setenv("http_proxy", "http://192.0.2.1:9")
    exe, model, _ = fake()
    with LocalModel(model, str(exe)) as local:
        assert local.ask(PLACE, 0)


def test_engine_that_cannot_start_says_why(fake):
    exe, model, _ = fake("crash")
    with pytest.raises(EngineError, match="bad model file"), LocalModel(model, str(exe)):
        pass


def test_missing_engine_and_model(tmp_path, fake):
    exe, model, _ = fake()
    with pytest.raises(EngineError, match="llama-server"), LocalModel(model, str(tmp_path / "none")):
        pass
    with pytest.raises(EngineError, match="x.gguf"), LocalModel(tmp_path / "x.gguf", str(exe)):
        pass


def test_engine_that_is_not_a_program(fake):
    exe, model, _ = fake()
    exe.write_bytes(b"\x00\x01")
    with pytest.raises(EngineError, match="could not start"), LocalModel(model, str(exe)):
        pass


def test_only_this_computer_is_contacted(fake, monkeypatch):
    seen = []
    connect = socket.socket.connect
    monkeypatch.setattr(socket.socket, "connect", lambda s, a: (seen.append(a[0]), connect(s, a))[1])
    exe, model, _ = fake()
    with LocalModel(model, str(exe)) as local:
        local.ask(PLACE, 0)
    assert set(seen) == {"127.0.0.1"}


def test_every_request_carries_the_name_and_the_limits():
    assert SYSTEM.startswith(IDENTITY)
    assert "متين" in IDENTITY and "do not do it" in IDENTITY


def test_an_arabic_place_is_asked_for_arabic(monkeypatch):
    systems = []
    monkeypatch.setattr(LocalModel, "answer", lambda self, prompt, schema, seed, system=SYSTEM: systems.append(system))
    local = LocalModel("m.gguf")
    local.ask(PLACE, 0)
    local.ask(Place("x", prompt="p", schema={}, arabic=True), 0)
    assert "English" in systems[0] and "English" not in systems[1] and "Arabic" in systems[1]


def test_a_question_is_asked_with_the_outcomes_before_it(monkeypatch):
    sent = []
    monkeypatch.setattr(LocalModel, "_send", lambda self, path, body: sent.append(body) or b"{}")
    LocalModel("m.gguf").link("Outcomes: X", "Question: Y", {}, 3)
    system, user = sent[0]["messages"]
    assert system["content"].startswith(LINKING) and system["content"].endswith("Outcomes: X")
    assert user["content"] == "Question: Y"
    assert sent[0]["id_slot"] == 2  # each try keeps its own place, where its outcomes are already read


def test_the_engine_has_room_for_every_try(fake):
    exe, model, log = fake()
    with LocalModel(model, str(exe)):
        pass
    args = log()[1]
    assert args[args.index("--parallel") + 1] == str(TRIES)
    assert args[args.index("--ctx-size") + 1] == str(4096 * TRIES)  # shared between them
    assert args[args.index("--cache-ram") + 1] == "0"  # else it keeps up to 8 GB of old requests
