"""portmaster-mcp            the MCP server on stdin/stdout
portmaster-mcp key        makes a read-only key and puts the line for Portmaster on the clipboard
portmaster-mcp check      tells whether Portmaster accepts the key
portmaster-mcp record     writes the history until it is stopped
portmaster-mcp autostart on|off   starts the recorder with Windows
"""

import secrets
import subprocess
import sys
import winreg
from pathlib import Path

from . import api, history

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"


def make_key() -> None:
    key = secrets.token_urlsafe(32)
    api.FOLDER.mkdir(parents=True, exist_ok=True)
    api.KEY_FILE.write_text(key, "utf-8")
    subprocess.run(["clip.exe"], input=f"{key}?read=user".encode("ascii"), check=True)
    print(
        "The key is saved, and its line is on the clipboard.\n"
        f"In Portmaster open {api.API_KEYS}\n(or type API Keys into the search of Global Settings), add an entry, paste, save.\n"
        "Leave Development Mode off: it lets every program control Portmaster.\n"
        f"Then run: {api.command('check')}"
    )


def recorder_command() -> list[str]:
    """The base pythonw.exe: the one uv puts into a virtual environment is a console program and opens a window."""
    return [str(Path(sys.base_prefix) / "pythonw.exe"), "-I", str(Path(__file__).with_name("recorder.pyw"))]


def autostart(on: bool) -> None:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as run:
        if on:
            command = recorder_command()
            winreg.SetValueEx(run, "portmaster-mcp", 0, winreg.REG_SZ, subprocess.list2cmdline(command))
            subprocess.Popen(command, creationflags=subprocess.DETACHED_PROCESS, close_fds=True)
            print("The recorder is running and will start with Windows.")
        else:
            try:
                winreg.DeleteValue(run, "portmaster-mcp")
            except FileNotFoundError:
                pass
            print("The recorder will not start with Windows any more. One that is running stays until you log off.")


def main() -> None:
    try:
        match sys.argv[1:]:
            case []:
                from .server import mcp

                mcp.run("stdio")
            case ["key"]:
                make_key()
            case ["check"]:
                api.check_key()
                print("Portmaster accepts the key, and the key can only read.")
            case ["record"]:
                history.record()
            case ["autostart", "on" | "off" as state]:
                if state == "on":
                    api.check_key()
                autostart(state == "on")
            case _:
                raise SystemExit(__doc__)
    except api.PortmasterError as error:
        raise SystemExit(error.text()) from None


if __name__ == "__main__":
    main()
