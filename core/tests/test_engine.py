"""The engine is tested against a stand-in llama-server, so no model file is needed."""

import json
import os
import socket
import stat
import sys

import pytest

from mateen.drafts import Place
from mateen.engine import IDENTITY, SYSTEM, EngineError, LocalModel

FAKE = """import json, os, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
args = dict(zip(sys.argv[1:], sys.argv[2:]))
open({log!r}, "w").write(json.dumps([os.getpid(), sys.argv[1:], os.environ.get("LLAMA_API_KEY")]))
if {mode!r} == "crash":
    print("error: bad model file", file=sys.stderr); sys.exit(1)
class H(BaseHTTPRequestHandler):
    def reply(self, code, data):
        self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(data).encode())
    def do_GET(self):
        self.reply(200, {{"status": "ok"}})
    def do_POST(self):
        if self.headers["Authorization"] != "Bearer " + os.environ["LLAMA_API_KEY"]:
            return self.reply(401, {{}})
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        text = "not json" if {mode!r} == "garbage" else json.dumps({{"next_step": str(body["seed"])}})
        self.reply(200, {{"choices": [{{"message": {{"content": text}}}}]}})
    def log_message(self, *a): pass
HTTPServer((args["--host"], int(args["--port"])), H).serve_forever()
"""
PLACE = Place("CLO 1.1", "", "prompt", {"type": "object", "properties": {"next_step": {"type": "string"}}})


@pytest.fixture
def fake(tmp_path):
    def _fake(mode="ok"):
        log, exe, model = tmp_path / "log.json", tmp_path / "llama-server", tmp_path / "m.gguf"
        script = tmp_path / "fake.py"
        script.write_text(FAKE.format(log=str(log), mode=mode))
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
        model.write_bytes(b"GGUF")
        return exe, model, lambda: json.loads(log.read_text())

    return _fake


def gone(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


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
