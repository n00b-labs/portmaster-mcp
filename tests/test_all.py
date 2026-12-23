"""A stand-in for Portmaster answers on a free port, so the tests need neither Portmaster nor a key."""

import asyncio
import json
import threading
import time
import urllib.parse
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from mcp.shared.memory import create_connected_server_and_client_session as connect

from portmaster_mcp import __main__, api, history, server

NOW = int(time.time())


def conn(id, path, ago=60, domain="example.com.", type="ip", verdict=2, **more):
    started = datetime.fromtimestamp(NOW - ago, timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    path = path and "C:" + path  # the hooks refuse a written-out path
    extra = {"reason": {"Msg": "in filter list"}}
    return {"id": id, "path": path, "profile_name": "", "started": started, "domain": domain, "type": type, "verdict": verdict, "remote_ip": "192.0.2.1",
            "remote_port": 443, "as_owner": "Example", "country": "AT", "direction": "outbound", "internal": False, "scope": 4, "ended": started, "extra_data": extra, **more}


@pytest.fixture
def portmaster(tmp_path, monkeypatch):
    state = {"rows": [], "permissions": {"Read": 2, "Write": 1}, "methods": set(), "keys": set()}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            state["methods"].add(self.command)
            state["keys"].add(self.headers["Authorization"])
            url = urllib.parse.urlparse(self.path)
            if self.headers["Authorization"] != "Bearer good":
                self.send_response(403), self.end_headers()
                return
            if url.path.endswith("auth/permissions"):
                answer = state["permissions"]
            else:
                body = json.loads(urllib.parse.parse_qs(url.query)["q"][0])

                def fits(row):
                    for field, want in body["query"].items():
                        have = api.to_epoch(row[field]) if field == "started" else row[field]
                        if not isinstance(want, dict):
                            want = {"$in": [want]}
                        if "$ne" in want and have == want["$ne"]:
                            return False
                        if "$in" in want and have not in want["$in"] or "$ge" in want and have < want["$ge"]:
                            return False
                    return True

                found = sorted(filter(fits, state["rows"]), key=lambda r: (r["started"], r["id"]))
                answer = {"results": found[body["page"] * 100:][:100] or None}
            self.send_response(200), self.end_headers()
            self.wfile.write(json.dumps(answer).encode())

        def log_message(self, *_):
            pass

    web = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    monkeypatch.setattr(api, "URL", f"http://127.0.0.1:{web.server_port}/api/v1/")
    monkeypatch.setattr(api, "FOLDER", tmp_path)
    monkeypatch.setattr(api, "KEY_FILE", tmp_path / "api-key")
    monkeypatch.setattr(history, "FILE", tmp_path / "history.db")
    monkeypatch.setattr(history, "wanted", lambda: True)
    monkeypatch.delenv(api.KEY_VARIABLE, raising=False)
    monkeypatch.setattr(api, "user_variable", lambda: "")
    api.KEY_FILE.write_text("good")
    yield state
    web.shutdown()


def call(tool, **arguments):
    async def go():
        async with connect(server.mcp) as client:
            result = await client.call_tool(tool, arguments)
            return result.isError, result.content[0].text
    return asyncio.run(go())


def test_browsers_and_their_name_lookups_are_hidden(portmaster):
    portmaster["rows"] = [
        conn("a", r"\py\python.exe", domain="huggingface.co."),
        conn("b", r"\x\Chrome.exe", domain="private.example."),
        conn("c", r"\Windows\System32\svchost.exe", domain="private2.example.", type="dns", verdict=3),
        conn("d", r"\x\app.exe", domain="tracker.example.", type="dns", verdict=3),
        conn("e", r"\x\app.exe", domain="lookup.example.", type="dns"),
        conn("f", "", domain="private3.example.", type="dns", verdict=3),
        conn("g", r"\x\app.exe", domain="inside.example.", scope=1),
    ]
    error, text = call("connections")
    assert not error and "huggingface.co:443" in text and "tracker.example" in text and "BLOCKED: in filter list" in text
    assert "private" not in text and "lookup" not in text and "inside" not in text and "Browsers are hidden" in text and "traffic" in json.loads(text)["next"]
    assert "private.example" in call("connections", include_browsers=True)[1]
    assert portmaster["methods"] == {"GET"}


def test_all_pages_are_read(portmaster):
    portmaster["rows"] = [conn(f"{i:04}", r"\py\python.exe") for i in range(250)]
    assert len(api.connections()) == 250
    text = call("connections", limit=5)[1]
    answer = json.loads(text)
    assert answer["found"] == 250 and len(answer["connections"]) == 5 and "newest 5 of 250" in answer["next"]
    assert json.loads(call("programs")[1])["programs"][0]["sites"] == {"example.com": 250}


def test_history_outlives_portmaster_and_holds_no_browsers(portmaster):
    portmaster["rows"] = [conn("a", r"\py\python.exe", ago=3000), conn("b", r"\x\chrome.exe", ago=3000, domain="private.example.")]
    with closing(history.connect()) as db:
        history.look(db, NOW - 2900)
        portmaster["rows"] = []
        history.look(db, NOW - 2840)
        assert db.execute("SELECT COUNT(*) FROM recorded").fetchone()[0] == 1
    text = call("connections", minutes=60)[1]
    answer = json.loads(text)
    assert answer["found"] == 1 and "python.exe" in text and answer["not_recorded"]
    assert b"private" not in b"".join(p.read_bytes() for p in history.FILE.parent.glob("history.db*"))


def test_a_connection_opened_long_ago_is_found_while_it_is_open(portmaster):
    long = conn("a", r"\x\telegram.exe", ago=5000)
    portmaster["rows"] = [{**long, "ended": None}, conn("b", r"\x\old.exe", ago=5000)]
    text = call("connections", minutes=5)[1]
    assert "telegram.exe" in text and "old.exe" not in text
    with closing(history.connect()) as db:
        history.look(db, NOW - 60)
    portmaster["rows"] = []
    assert "telegram.exe" in call("connections", minutes=5)[1]


def test_gaps(portmaster):
    assert server.missing(1000, 9000, []) == [(1000, 9000)]
    assert server.missing(1000, 9000, [(1500, 9000)]) == []
    assert server.missing(1000, 9000, [(1000, 3000), (6000, 8900)]) == [(3000, 5400)]


def test_old_rows_are_deleted(portmaster):
    old = history.KEEP_DAYS * 86400 + 100
    portmaster["rows"] = [conn("a", r"\x.exe", ago=old), conn("b", r"\x.exe")]
    with closing(history.connect()) as db:
        history.look(db, NOW)
        assert [r["id"] for r in db.execute("SELECT id FROM connections")] == ["b"]


def test_keys(portmaster):
    api.check_key()
    portmaster["permissions"] = {"Read": 2, "Write": 2}
    with pytest.raises(api.PortmasterError, match="also change"):
        api.check_key()
    api.KEY_FILE.write_text("bad")
    error, text = call("connections")
    assert error and "does not accept the key" in text and "bad" not in text.split()
    assert "portmaster-mcp key" in text and api.API_KEYS in text and "?read=user" in text
    portmaster["permissions"] = {"Read": 1, "Write": 1}  # what Portmaster grants to a key it does not know
    api.KEY_FILE.write_text("good")
    text = json.loads(call("get_status")[1])["problems"][0]
    assert "portmaster-mcp key" in text and api.API_KEYS in text
    api.KEY_FILE.unlink()
    for text in (call("connections")[1], json.loads(call("get_status")[1])["problems"][0]):
        assert "portmaster-mcp key" in text and api.API_KEYS in text


def test_the_command_works_in_powershell(tmp_path, monkeypatch):
    monkeypatch.setattr(api.sys, "executable", str(tmp_path / "python.exe"))
    assert api.command("key") == "portmaster-mcp key"
    folder = tmp_path / "with space"
    folder.mkdir()
    (folder / "portmaster-mcp.exe").touch()
    monkeypatch.setattr(api.sys, "executable", str(folder / "python.exe"))
    assert api.command("key") == f'& "{folder}\\portmaster-mcp.exe" key'


def test_outside_text_stays_on_one_line():
    assert api.clean("a\nb\x1b[31m\u202e\u200bя") == "ab[31mя"


def test_windows_programs_are_not_taken_from_the_current_folder():
    for name in ("clip.exe", "WindowsPowerShell/v1.0/powershell.exe"):
        assert (api.SYSTEM / name).is_absolute() and (api.SYSTEM / name).is_file()


def test_traffic_answers():
    error, text = call("traffic", minutes=30)
    if error and "Windows Server has no such counter" in text:
        pytest.skip("Windows Server does not count traffic per program")
    assert not error, text
    assert "received" in json.loads(text)["programs"][0], text


@pytest.mark.parametrize("tool,arguments,hint", [
    ("connections", {"programm": "python"}, "did you mean 'program'?"),
    ("connections", {"app": "python"}, "There are: program, site"),
    ("connection", {}, "did you mean 'connections'?"),
    ("programs", {"since": "yesterday"}, "2026-01-31 14:05"),
    ("programs", {"since": "2026-01-02 10:00", "until": "2026-01-01 10:00"}, "swap them"),
    ("programs", {"since": "2999-01-01 10:00"}, "in the future"),
    ("programs", {"minutes": 0}, "give 1 or more"),
    ("connections", {"limit": 5000}, "shorter period"),
])
def test_mistakes_are_answered_with_the_way_out(portmaster, tool, arguments, hint):
    error, text = call(tool, **arguments)
    assert error and "What to do:" in text and hint in text


def test_an_empty_answer_says_why(portmaster):
    portmaster["rows"] = [conn("a", r"\py\python.exe")]
    say = lambda **a: json.loads(call("connections", **a)[1])["next"]
    assert "did you mean python.exe" in say(program="pyhton")
    assert "include_browsers" in say(program="chrome")
    assert "shorter part" in say(site="github")
    assert "blocked_only" in say(blocked_only=True)
    assert "not recorded" in say(since="2026-01-01 10:00", until="2026-01-01 11:00")


def test_status_names_what_is_wrong(portmaster):
    status = json.loads(call("get_status")[1])
    assert not status["ready"] and "history on" in status["problems"][0]
    with closing(history.connect()) as db:
        history.look(db, NOW)
    assert json.loads(call("get_status")[1])["ready"]
    api.KEY_FILE.unlink()
    assert "portmaster-mcp key" in json.loads(call("get_status")[1])["problems"][0]


def test_without_a_history_nothing_is_written(portmaster, monkeypatch):
    monkeypatch.setattr(history, "wanted", lambda: False)
    portmaster["rows"] = [conn("a", r"\py\python.exe")]
    status = json.loads(call("get_status")[1])
    assert status["ready"] and "history on" in status["recorder"]
    assert "python.exe" in call("connections")[1] and "python.exe" in call("programs", minutes=60)[1]
    assert [p.name for p in history.FILE.parent.iterdir()] == ["api-key"]


def test_the_key_can_come_from_a_variable(portmaster, monkeypatch):
    api.KEY_FILE.unlink()
    for value in ("good", "good?read=user"):
        monkeypatch.setenv(api.KEY_VARIABLE, value)
        api.check_key()
    with pytest.raises(api.PortmasterError, match="this window only"):
        __main__.history_on()
    monkeypatch.delenv(api.KEY_VARIABLE)
    with pytest.raises(api.PortmasterError, match="no API key"):
        api.check_key()
    monkeypatch.setattr(api, "user_variable", lambda: "good?read=user")
    api.check_key()


def test_a_key_is_not_saved_when_asked(portmaster, monkeypatch, capsys):
    copied = []
    monkeypatch.setattr(__main__.subprocess, "run", lambda *_, input, **__: copied.append(input.decode()))
    api.KEY_FILE.unlink()
    __main__.make_key(save=False)
    assert copied[0].endswith("?read=user") and not api.KEY_FILE.exists()
    assert copied[0].partition("?")[0] not in capsys.readouterr().out


def test_the_recorder_stops_and_the_history_is_deleted(portmaster, monkeypatch):
    on = [True]
    monkeypatch.setattr(history, "wanted", lambda: on[0])
    recorder = threading.Thread(target=history.record, args=(lambda: not on[0],))
    recorder.start()
    until = time.monotonic() + 10
    while not (history.FILE.exists() and history.extent()[1]) and time.monotonic() < until:
        time.sleep(0.1)
    assert history.running()
    with pytest.raises(api.PortmasterError, match="is on"):
        __main__.history_delete()
    on[0] = False
    recorder.join(10)
    assert not recorder.is_alive() and not history.running()
    __main__.history_delete()
    assert [p.name for p in history.FILE.parent.iterdir()] == ["api-key"]
