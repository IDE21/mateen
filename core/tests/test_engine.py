"""The engine is tested against a stand-in llama-server, so no model file is needed."""

import json
import math
import re
import socket

import pytest

from conftest import gone
from mateen.drafts import Place
from mateen.engine import IDENTITY, LINKING, SYSTEM, EngineError, LocalModel
from mateen.propose import LOOKS, SLOTS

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
    system, user = sent[0]["messages"][:2]
    assert system["content"].startswith(LINKING) and system["content"].endswith("Outcomes: X")
    assert user["content"] == "Question: Y"
    assert sent[0]["id_slot"] == 4  # each try keeps its own place, where its outcomes are already read


def reply(content, *tokens):
    return json.dumps({"choices": [{"message": {"content": content}, "logprobs": {
        "content": [{"token": t, "logprob": math.log(p)} for t, p in tokens]}}]}).encode()  # fmt: skip


def test_an_outcome_comes_with_how_likely_it_was(monkeypatch):
    """The model writes one letter and never sees a code, so no sentence in a paper can point at one."""
    sent, letters = [], {}

    def send(self, path, body):
        sent.append(body)
        letters.update({text: letter for letter, text in re.findall(r"^([A-Z]): (.+)$", body["messages"][0]["content"], re.MULTILINE)})
        return reply(f'{letters["Two"]}"', (letters["Two"], 0.4), ('"', 0.9))

    monkeypatch.setattr(LocalModel, "_send", send)
    schema = {"properties": {"outcome": {"enum": ["1.1", "2.1"]}}}
    first = LocalModel("m.gguf").link("Outcomes:\n1.1: One\n2.1: Two", "Question: Y", schema, 1)
    kept = dict(letters)
    second = LocalModel("m.gguf").link("Outcomes:\n2.1: Two\n1.1: One", "Question: Y", schema, 2)
    assert first == second and first["outcome"] == "2.1" and round(first["sure"], 3) == 0.4
    assert letters == kept and len(set(letters.values())) == 2  # the same letters in both orders
    assert not any(code in json.dumps(b["messages"]) + b["grammar"] for b in sent for code in ("1.1", "2.1"))
    assert sent[0]["messages"][-1]["role"] == "assistant" and sent[0]["temperature"] == 0


def test_options_are_picked_by_letters_and_come_back_by_name(monkeypatch):
    sent = []

    def send(self, path, body):
        sent.append(body)
        found = json.loads(reply('B"', ("B", 0.6)))
        found["choices"][0]["logprobs"]["content"][0]["top_logprobs"] = [{"token": "B", "logprob": math.log(0.6)}, {"token": "A", "logprob": math.log(0.2)}]
        return json.dumps(found).encode()

    monkeypatch.setattr(LocalModel, "_send", send)
    local = LocalModel("m.gguf")
    got = local.pick("Choose:", [("where", "the place"), ("when", "the time")], "End.", "hello", 1)
    assert {k: round(v, 2) for k, v in got.items()} == {"where": 0.25, "when": 0.75}
    assert "B: the time" in sent[0]["messages"][0]["content"] and "when" not in json.dumps(sent[0])
    assert local.pick("Choose:", [(str(n), "x") for n in range(27)], "", "hello", 0) is None and len(sent) == 1  # more than the letters


def test_the_model_writes_no_more_than_its_choice(monkeypatch):
    """Every word costs as much time as the choice itself, and nothing after the letter is read."""
    sent = []

    def send(self, path, body):
        sent.append(body)
        letter = re.search(r"^([A-Z]): Two$", body["messages"][0]["content"], re.MULTILINE)
        return reply(letter[1], (letter[1], 0.4))

    monkeypatch.setattr(LocalModel, "_send", send)
    found = LocalModel("m.gguf").link("Outcomes:\n1.1: One\n2.1: Two", "Question: Y", {"properties": {"outcome": {"enum": ["1.1", "2.1"]}}}, 1)
    assert found["outcome"] == "2.1" and round(found["sure"], 3) == 0.4 and sent[0]["max_tokens"] == 1


def test_a_choice_comes_with_the_chance_of_every_outcome(monkeypatch):
    def send(self, path, body):
        assert body["top_logprobs"] >= 26
        letter = {text: x for x, text in re.findall(r"^([A-Z]): (.+)$", body["messages"][0]["content"], re.MULTILINE)}
        top = [{"token": letter["Two"], "logprob": math.log(0.6)}, {"token": letter["One"], "logprob": math.log(0.2)}, {"token": "x", "logprob": math.log(0.2)}]
        return json.dumps({"choices": [{"message": {"content": letter["Two"]}, "logprobs": {"content": [{**top[0], "top_logprobs": top}]}}]}).encode()

    monkeypatch.setattr(LocalModel, "_send", send)
    found = LocalModel("m.gguf").link("Outcomes:\n1.1: One\n2.1: Two", "Question: Y", {"properties": {"outcome": {"enum": ["1.1", "2.1"]}}}, 7)
    assert found["outcome"] == "2.1" and {c: round(x, 2) for c, x in found["chances"].items()} == {"1.1": 0.25, "2.1": 0.75}


def test_whether_a_question_belongs_comes_with_its_chance(monkeypatch):
    top = [{"token": "no", "logprob": math.log(0.6)}, {"token": "yes", "logprob": math.log(0.2)}]
    monkeypatch.setattr(LocalModel, "_send", lambda self, path, body: json.dumps({"choices": [{"logprobs": {"content": [{"top_logprobs": top}]}}]}).encode())
    found = LocalModel("m.gguf").link("Outcomes: X", "Y", {"properties": {"answer": {"enum": ["yes", "no"]}}}, 1)
    assert found["answer"] == "no" and round(found["chance"], 2) == 0.25


def test_another_list_of_outcomes_has_its_own_slot(monkeypatch):
    """A slot whose text changes is read again from the start, and that is most of the work without a graphics card."""
    sent = []
    monkeypatch.setattr(LocalModel, "_send", lambda self, path, body: sent.append(body) or b"{}")
    outcomes, read = "Course learning outcomes:\n1.1: One\n2.1: Two", {}
    for seed in range(1, LOOKS + 1):
        LocalModel("m.gguf").link(outcomes, "Which outcome?", {"properties": {"outcome": {"enum": ["1.1", "2.1"]}}}, seed)
        LocalModel("m.gguf").link(outcomes, "Does it belong?", {"properties": {"answer": {"enum": ["yes", "no"]}}}, seed)
    for body in sent:
        read.setdefault(body["id_slot"], set()).add(body["messages"][0]["content"])
    assert len(read) == LOOKS + 1 and all(len(texts) == 1 for texts in read.values()) and max(read) < SLOTS


@pytest.mark.parametrize("answer", [b"{}", b"no", reply("2.1"), reply('9.9"', ("9.9", 1.0), ('"', 1.0))])
def test_an_outcome_that_cannot_be_read_is_none(monkeypatch, answer):
    monkeypatch.setattr(LocalModel, "_send", lambda self, path, body: answer)
    assert LocalModel("m.gguf").link("X", "Y", {"properties": {"outcome": {"enum": ["1.1", "2.1"]}}}, 1) is None


def test_the_engine_has_room_for_every_try(fake):
    exe, model, log = fake()
    with LocalModel(model, str(exe)):
        pass
    args = log()[1]
    assert args[args.index("--parallel") + 1] == str(SLOTS)
    assert args[args.index("--ctx-size") + 1] == str(4096 * SLOTS)  # shared between them
    assert args[args.index("--cache-ram") + 1] == "0"  # else it keeps up to 8 GB of old requests
