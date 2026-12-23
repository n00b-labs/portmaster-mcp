"""Reads connections from Portmaster's local API. Only GET requests, only to this computer."""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import winreg
from datetime import datetime, timezone
from pathlib import Path, PureWindowsPath

URL = "http://127.0.0.1:817/api/v1/"
FOLDER = Path(os.environ.get("APPDATA", Path.home())) / "portmaster-mcp"
KEY_FILE = FOLDER / "api-key"
KEY_VARIABLE = "PORTMASTER_API_KEY"  # goes before the file
API_KEYS = "Global Settings -> Core -> Development -> API Keys"  # where Portmaster keeps them
PAGE = 100  # Portmaster never returns more in one answer
BLOCKED = (3, 4)  # verdicts Block and Drop
# Windows programs are started by their full path: a bare name is looked up in the current folder first, and that is the project the agent works in.
SYSTEM = Path(os.environ.get("SystemRoot", "/Windows")) / "System32"
THIS_COMPUTER = 1  # scope of an address such as 127.0.0.1
SHARED_LOOKUPS = ("", "svchost.exe")  # who asks for names on behalf of all programs

BROWSERS = {
    "arc.exe", "brave.exe", "browser.exe", "chrome.exe", "chromium.exe", "firefox.exe", "iexplore.exe", "librewolf.exe",
    "msedge.exe", "msedgewebview2.exe", "opera.exe", "thorium.exe", "tor.exe", "vivaldi.exe", "waterfox.exe", "zen.exe",
}

# No proxy: the key must not leave this computer.
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class PortmasterError(Exception):
    """What went wrong, and what to do instead."""

    def __init__(self, message: str, fix: str) -> None:
        super().__init__(message)
        self.message, self.fix = message, fix

    def text(self) -> str:
        return f"{self.message}\nWhat to do: {self.fix}"


def command(arguments: str) -> str:
    """The command as the person can paste it into PowerShell: the virtual environment is usually not on the PATH."""
    exe = Path(sys.executable).with_name("portmaster-mcp.exe")
    if not exe.is_file():
        return f"portmaster-mcp {arguments}"
    return f'& "{exe}" {arguments}' if " " in str(exe) else f"{exe.with_suffix('')} {arguments}"


def key_steps() -> str:
    return (
        f"ask the person to do this: 1) run in PowerShell: {command('key')} (it makes a new key and copies its line, <key>?read=user, to the clipboard); "
        f"2) in Portmaster open {API_KEYS} (or type API Keys into the search of Global Settings), add an entry, paste the line, save; "
        f"3) run: {command('check')}"
    )


def program(path: str) -> str:
    return PureWindowsPath(path).name.lower()


def is_browser(path: str) -> bool:
    return program(path) in BROWSERS


def clean(text: object) -> str:
    """Domains and names come from outside: one line, no control characters, not endless."""
    return "".join(c for c in str(text or "") if c.isprintable())[:250]


def to_epoch(text: str | None) -> int | None:
    if not text:
        return None
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return int((moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)).timestamp())


def user_variable() -> str:
    """The variable as Windows keeps it for the user: a program started before it was set, or by Codex, does not get it."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as variables:
            return str(winreg.QueryValueEx(variables, KEY_VARIABLE)[0])
    except FileNotFoundError:
        return ""


def read_key() -> str:
    """The variable may hold the whole line for Portmaster, <key>?read=user: it is what the clipboard has."""
    key = (os.environ.get(KEY_VARIABLE) or user_variable()).strip().partition("?")[0]
    if key:
        return key
    try:
        return KEY_FILE.read_text("utf-8").strip()
    except FileNotFoundError:
        raise PortmasterError("There is no API key yet.", key_steps()) from None


def get(path: str, **params: str) -> object:
    key = read_key()
    query = "?" + urllib.parse.urlencode(params) if params else ""
    request = urllib.request.Request(URL + path + query, headers={"Authorization": f"Bearer {key}"})
    try:
        with _opener.open(request, timeout=15) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            raise PortmasterError("Portmaster does not accept the key: it was not added there, or it was removed.", key_steps()) from None
        raise PortmasterError(f"Portmaster answered {error.code}: {clean(error.read().decode(errors='replace'))}", "a new version of Portmaster may have changed its API.") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        raise PortmasterError(f"Portmaster does not answer at {URL} ({error}).", "ask the person to start Portmaster. traffic works without it.") from None


def check_key() -> None:
    """The key must be able to read, and must not be able to change anything."""
    granted = get("auth/permissions")
    if granted["Read"] < 2:
        raise PortmasterError("Portmaster does not know this key, or the key cannot read.", key_steps())
    if granted["Write"] > 1:
        raise PortmasterError("This key can also change Portmaster.", f"ask the person to remove the write= part of its entry in {API_KEYS}: reading is enough.")


def query(where: dict, **extra: object) -> list[dict]:
    """All rows that match, oldest first."""
    rows: list[dict] = []
    page = 0
    while True:
        body = {"query": where, "orderBy": [{"field": "started"}, {"field": "id"}], "pageSize": PAGE, "page": page, **extra}
        found = get("netquery/query", q=json.dumps(body))["results"] or []
        rows += found
        if len(found) < PAGE:
            return rows
        page += 1


def _row(raw: dict, now: int) -> dict:
    extra = raw.get("extra_data") or {}
    if isinstance(extra, str):
        extra = json.loads(extra)
    reason = (extra.get("reason") or {}).get("Msg", "")
    return {
        "id": raw["id"],
        "started": to_epoch(raw["started"]),
        "seen": to_epoch(raw.get("ended")) or now,  # when it closed; for an open one, now
        "path": clean(raw.get("path")),
        "name": clean(raw.get("profile_name")),
        "domain": clean(raw.get("domain")).rstrip("."),
        "ip": clean(raw.get("remote_ip")),
        "port": raw.get("remote_port") or 0,
        "owner": clean(raw.get("as_owner")),
        "country": clean(raw.get("country")),
        "direction": clean(raw.get("direction")),
        "blocked": int(raw.get("verdict") in BLOCKED),
        "reason": clean(reason) if raw.get("verdict") in BLOCKED else "",
    }


def connections(browsers: bool = False) -> list[dict]:
    """What Portmaster still remembers: open connections and those closed in the last 10 minutes.

    Lookups of names are left out unless they were blocked. Windows makes them for all programs in one
    svchost.exe, so they would also give away the sites opened in the browser. Programs talking to each other
    inside this computer are left out too: they are most of all connections, and nothing leaves.
    """
    base = {"internal": False, "scope": {"$ne": THIS_COMPUTER}}
    now = int(time.time())
    rows = query({**base, "type": "ip"}) + query({**base, "type": "dns", "verdict": {"$in": list(BLOCKED)}})
    kept = [
        _row(r, now)
        for r in rows
        if browsers or not (is_browser(r.get("path") or "") or (r.get("type") == "dns" and program(r.get("path") or "") in SHARED_LOOKUPS))
    ]
    return list({r["id"]: r for r in kept}.values())
