# Connect Path of Building 2 to Codex on Windows

Close any existing PoB window after saving your work. Run these commands from the repository root in PowerShell. The MCP registration is a one-time step.

```powershell
& .\tools\start_pob_codex.ps1
codex mcp add pob2 -- (Get-Command python).Source (Join-Path (Get-Location) 'tools/pob_mcp.py')
```

Restart Codex so it loads the server. Keep the bridge-enabled PoB window open while you play. Open a build in that window and ask Codex for its current DPS, defences, gear, skill setup, or passive tree.

To ask about your actual game character, authorize Path of Exile in PoB's **Import/Export Build** tab and give Codex the exact character name. Character reads use the official PoE2 account API and include the time the bridge fetched the snapshot. The API controls when in-game changes appear and how often the bridge can fetch them. PoB's Import/Export tab can import that character into a build for calculation.

- `read_build` reads the open PoB build's summary or one of its Items, Skills, Tree, and Config sections. It includes edits made since the last save.
- `read_character` fetches the named character's summary, equipment, skills, or passives on demand.
- `set_checkbox` changes a configuration checkbox in the named active build. Use the internal option key from the Config section or the repository's `src/Modules/ConfigOptions.lua`. The change can be undone in PoB. Use PoB's Save command to persist it.

The launcher and MCP adapter exchange request and response files in `%LOCALAPPDATA%\PoB2CodexBridge` by default. Use one bridge-enabled PoB window for that directory. To use a different directory, set `POB_CODEX_BRIDGE_DIR` for both processes and use a local filesystem that supports hard links, such as NTFS. OAuth stays in PoB.

[Build Maker](build-maker.md) adds local game-data search, build generation and candidate comparison to the same Codex server. These actions run with the PoB window closed.
