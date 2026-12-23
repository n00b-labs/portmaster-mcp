"""portmaster-mcp                  the MCP server on stdin/stdout
portmaster-mcp key              makes a read-only key, saves it and puts the line for Portmaster on the clipboard
portmaster-mcp key --no-file    the same, but the key is not saved in a file: you put it into a variable of Windows
portmaster-mcp check            tells whether Portmaster accepts the key
portmaster-mcp history on       writes the history, now and whenever Windows starts
portmaster-mcp history off      stops writing it; what was written stays
portmaster-mcp history delete   deletes what was written
portmaster-mcp record           writes the history in this window until it is stopped
"""

import secrets
import subprocess
import sys
import time
import winreg
from pathlib import Path

from . import api, history
from .api import PortmasterError


SET_VARIABLE = f"[Environment]::SetEnvironmentVariable('{api.KEY_VARIABLE}', (Get-Clipboard), 'User')"


def make_key(save: bool) -> None:
    key = secrets.token_urlsafe(32)
    if save:
        api.FOLDER.mkdir(parents=True, exist_ok=True)
        api.KEY_FILE.write_text(key, "utf-8")
    subprocess.run([str(api.SYSTEM / "clip.exe")], input=f"{key}?read=user".encode("ascii"), check=True)
    print("The key is saved, and its line is on the clipboard." if save else "The line of the key is on the clipboard and nowhere else.")
    print(
        f"In Portmaster open {api.API_KEYS}\n(or type API Keys into the search of Global Settings), add an entry, paste, save.\n"
        "Leave Development Mode off: it lets every program control Portmaster."
    )
    if save:
        if api.user_variable():
            print(f"The variable {api.KEY_VARIABLE} is set and goes before the saved key: remove it.")
    else:
        print(f"Then, while the line is on the clipboard, run in PowerShell:\n{SET_VARIABLE}")
        if api.KEY_FILE.exists():
            print(f"An older key is still saved in {api.KEY_FILE}: delete that file.")
    print(f"Then run: {api.command('check')}")


def recorder_command() -> list[str]:
    """The base pythonw.exe: the one uv puts into a virtual environment is a console program and opens a window."""
    return [str(Path(sys.base_prefix) / "pythonw.exe"), "-I", str(Path(__file__).with_name("recorder.pyw"))]


def history_on() -> None:
    if not api.KEY_FILE.exists() and not api.user_variable():
        raise PortmasterError(
            "The recorder has no key: Windows starts it, so it does not see a variable of this window only.",
            f"save a key with {api.command('key')}, or set {api.KEY_VARIABLE} for your Windows user.",
        )
    api.check_key()
    command = recorder_command()
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, history.RUN) as run:
        winreg.SetValueEx(run, history.ENTRY, 0, winreg.REG_SZ, subprocess.list2cmdline(command))
    subprocess.Popen(command, creationflags=subprocess.DETACHED_PROCESS, close_fds=True)
    print(f"The history is on: the recorder is running and will start with Windows. It keeps {history.KEEP_DAYS} days in {history.FILE}")


def history_off() -> None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, history.RUN, 0, winreg.KEY_SET_VALUE) as run:
            winreg.DeleteValue(run, history.ENTRY)
    except FileNotFoundError:
        pass
    until = time.monotonic() + 25  # it may be in the middle of a look
    while history.running() and time.monotonic() < until:
        time.sleep(0.5)
    if history.running():
        raise PortmasterError("The history will not start with Windows any more, but a recorder is still running.", "stop it where you started it, or log off.")
    print("The history is off: nothing is written any more.")
    if history.FILE.exists():
        print(f"What was written is still there. To delete it: {api.command('history delete')}")


def history_delete() -> None:
    if history.wanted() or history.running():
        raise PortmasterError("The history is on.", f"turn it off first: {api.command('history off')}")
    try:
        history.delete()
    except PermissionError:
        raise PortmasterError("Another program is reading the history right now.", "try once more.") from None
    print("The history is deleted.")


def main() -> None:
    try:
        match sys.argv[1:]:
            case []:
                from .server import mcp

                mcp.run("stdio")
            case ["key"]:
                make_key(save=True)
            case ["key", "--no-file"]:
                make_key(save=False)
            case ["check"]:
                api.check_key()
                print("Portmaster accepts the key, and the key can only read.")
            case ["record"]:
                history.record()
            case ["history", "on"]:
                history_on()
            case ["history", "off"]:
                history_off()
            case ["history", "delete"]:
                history_delete()
            case _:
                raise SystemExit(__doc__)
    except PortmasterError as error:
        raise SystemExit(error.text()) from None


if __name__ == "__main__":
    main()
