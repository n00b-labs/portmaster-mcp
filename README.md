<p align="center">
  <img src="assets/icon.png" width="128" alt="A shield: two connections pass, one is stopped">
</p>

<h1 align="center">portmaster-mcp</h1>

<p align="center">
  <a href="https://github.com/n00b-labs/portmaster-mcp/actions/workflows/tests.yml"><img src="https://github.com/n00b-labs/portmaster-mcp/actions/workflows/tests.yml/badge.svg?branch=main" alt="tests"></a>
  <img src="https://img.shields.io/badge/python-3.11%2B-blue" alt="Python 3.11 or newer">
  <img src="https://img.shields.io/badge/platform-Windows-blue" alt="Windows">
</p>

<p align="center">
  Ask your AI agent which program on your computer connects where.<br>
  A read-only MCP server for the <a href="https://github.com/safing/portmaster">Portmaster</a> firewall on Windows.
</p>

## What it does

- Shows every program that used the network, and the sites it connected to.
- Shows single connections: when, where to, and whether Portmaster blocked them and why.
- Shows the megabytes each program sent and received, as counted by Windows.
- Keeps its own history for 30 days, if you turn it on. Without a paid account, Portmaster forgets a connection 10 minutes after it closes.
- Tells the agent what to do when something is not set up: every error names the next step.

| Tool | Answers |
|---|---|
| `get_status` | does everything work, and what to do if not |
| `programs` | which programs used the network, and with which sites |
| `connections` | single connections: time, program, site, address, blocked or not |
| `traffic` | megabytes per program (exact for about two hours, without site names) |

## Installation

You need Windows, [Portmaster](https://safing.io/), [uv](https://docs.astral.sh/uv/) and [Git](https://git-scm.com/). In PowerShell:

```powershell
uv tool install git+https://github.com/n00b-labs/portmaster-mcp
portmaster-mcp key
```

This installs the `portmaster-mcp` command for your user, makes a key and copies its line to the clipboard. If the command is not found, run `uv tool update-shell` and open a new window.

In Portmaster open **Global Settings → Core → Development → API Keys** (the simple interface hides it: type `API` into the search there). Press **Add**, paste, save with ✓. Leave Development Mode off: it lets every program control Portmaster.

![Portmaster's Global Settings: API typed into the search, API Keys under Core, Development](assets/api-keys.png)

Then check the key:

```powershell
portmaster-mcp check
```

## Turn the history on or off

The history is **off** until you turn it on. Without it, the agent sees open connections and the last 10 minutes.

```powershell
portmaster-mcp history on       # write the history, now and whenever Windows starts
portmaster-mcp history off      # stop writing
portmaster-mcp history delete   # delete what was written
```

It is kept for 30 days in `%APPDATA%\portmaster-mcp\history.db`, only on this computer and without browsers.

<details>
<summary>Do not save the key in a file</summary>

`portmaster-mcp key` saves the key in `%APPDATA%\portmaster-mcp\api-key`. It can live in a variable of your Windows user instead:

```powershell
portmaster-mcp key --no-file    # copies the line to the clipboard, saves nothing
[Environment]::SetEnvironmentVariable('PORTMASTER_API_KEY', (Get-Clipboard), 'User')
```

Paste the same line into Portmaster, as above. That is all: the server and the history find the variable themselves, so the settings of your MCP client stay as they are. Set `PORTMASTER_API_KEY` there (`env`) only if one client should use a different key.

Windows does not encrypt the variable, and your other programs can read it, as they can read the file. The key can only read from Portmaster, in both cases.

</details>

## Add it to your client

<details>
<summary>Claude Code</summary>

```powershell
claude mcp add --scope user portmaster -- portmaster-mcp
```

or in the project's `.mcp.json`:

```json
{ "mcpServers": { "portmaster": { "command": "portmaster-mcp" } } }
```

</details>

<details>
<summary>Codex</summary>

```powershell
codex mcp add portmaster -- portmaster-mcp
```

or in `~/.codex/config.toml`. The time limit is worth adding either way: Codex gives up on a call after 60 s, and `traffic` may take up to 90.

```toml
[mcp_servers.portmaster]
command = "portmaster-mcp"
tool_timeout_sec = 120
```

</details>

<details>
<summary>OpenCode</summary>

```powershell
opencode mcp add --global portmaster -- portmaster-mcp
```

or in `opencode.jsonc`:

```json
{ "mcp": { "servers": { "portmaster": { "type": "local", "command": ["portmaster-mcp"] } } } }
```

</details>

<br>

Then ask: "What did python.exe connect to in the last hour?"

## Privacy

- The server only reads. It sends GET requests to `127.0.0.1:817`, and `check` refuses a key that can also change Portmaster.
- What a tool returns goes into the conversation, and so to the provider of your AI model.
- Browsers are left out, because they show which sites you visit. An agent can ask for them with `include_browsers`; the history never contains them.
- The key and the history stay on this computer, and [you can do without both files](#turn-the-history-on-or-off).

## Limits

- With the history on, connections made while the recorder or Portmaster is off are not recorded. The answers name those times.
- Connections inside the computer (127.0.0.1) are left out.
- This is a log, not a protection: a program with administrator rights can stop Portmaster or the recorder.

## Remove

Run `portmaster-mcp history off`, remove `portmaster` from your client (`claude mcp remove --scope user portmaster`), delete the key in Portmaster, then run `uv tool uninstall portmaster-mcp` and delete `%APPDATA%\portmaster-mcp\`.

## Development

```powershell
uv sync
uv run pytest
git config core.hooksPath .githooks   # refuses machine paths and keys, see .githooks/README.md
```

## Licence

MIT with a rider that grants no rights to OpenAI, Anthropic and those acting for them, see [LICENSE](LICENSE).

Not affiliated with Safing or IVPN.
