# Connect Path of Building 2 to Codex on Windows

Close any existing PoB window after saving your work. Run these commands from the repository root in PowerShell. The MCP registration is a one-time step.

```powershell
& .\tools\start_pob_codex.ps1
codex mcp add pob2 -- (Get-Command python).Source (Join-Path (Get-Location) 'tools/pob_mcp.py')
```

Restart Codex so it loads the server. Keep the bridge-enabled PoB window open while you play. Open a build in that window and ask Codex for its current DPS, defences, gear, skill setup, or passive tree.

To ask about your actual game character, authorize Path of Exile in PoB's **Import/Export Build** tab and give Codex the exact character name. Character reads use the official PoE2 account API and include the time the bridge fetched the snapshot. The API controls when in-game changes appear and how often the bridge can fetch them. PoB's Import/Export tab can import that character into a build for calculation.

- `read_build` reads the last completed local build snapshot's summary or one of its Items, Skills, Tree, and Config sections. It includes unsaved edits after calculation and publication finish, and works with PoB minimized. Inspect the returned `snapshot` metadata before describing it as current.
- `read_character` fetches the named character's summary, equipment, skills, or passives on demand.
- `set_checkbox` changes a configuration checkbox in the named active build. Use the internal option key from the Config section or the repository's `src/Modules/ConfigOptions.lua`. The change can be undone in PoB. Use PoB's Save command to persist it.

The launcher and MCP adapter use `%LOCALAPPDATA%\PoB2CodexBridge` by default. Use one bridge-enabled PoB window for that directory. To use a different directory, set `POB_CODEX_BRIDGE_DIR` for both processes. Use a local filesystem with atomic file replacement, such as NTFS. OAuth stays in PoB.

## Build snapshots and live operations

After upgrading, save your work and restart the bridge-enabled PoB window (F5 also reloads a development window). Restart the MCP server as well. The new adapter requires bridge protocol 2. A freshly started bridge clears the previous session's active snapshot reference until a build finishes loading.

PoB publishes immutable XML and a separate summary JSON under `build-snapshots/`, then atomically replaces `build-state.json` to expose the completed generation. Summary reads do not parse or load the full XML. Item, skill, tree and configuration reads use XML from that same generation. Publication uses the existing build exporter and preserves Notes/Party editing buffers, dirty-state baselines and undo history. Changes are detected through the build identity, calculation revision, undo states, name/path, Notes text and Party text/options. A 250ms quiet period combines consecutive edits; the bridge checks every 200ms. Unchanged builds are not serialized again. Heartbeats are written every two seconds while UI frames run.

Every result includes `snapshot.session_id`, `build_id`, `revision`, `output_revision`, `published_at`, `age_seconds`, `heartbeat_at`, `heartbeat_age_seconds`, `ui_status`, `current_changes_pending` and measured publication/read times. The snapshot is always the last completed calculation (`active_build_verified` is false). A stopped heartbeat means the UI may be minimized, suspended or blocked, rather than proving that the process exited. Process liveness is reported separately where available. A closed process's retained snapshot is marked `archived`; opening the build list clears the active reference. A new session never silently uses the previous session's data. With no snapshot, restore PoB and open a build. Edits made immediately before minimizing may still be awaiting calculation or publication.

`set_checkbox` and `read_character` still require the live UI. A stale heartbeat produces an immediate restore-window instruction. They use unique files in `requests/`, separate from snapshot reads and the game log archive. Live edits also verify the session and exact snapshot generation, active build name and absence of dialogs. Expired requests are rejected before dispatch. Timeouts remove only the caller's files. A timed-out edit is not automatically repeated, because it may have applied before its acknowledgement was lost. Restore PoB and read the updated snapshot before deciding whether to retry. Completed request timing and success are recorded in `build-state.json`.

The publisher retains the last two successfully published generations in its session. MCP maintenance removes recognized abandoned request files older than two minutes and old unreferenced snapshot files older than one day, with bounded scans; it never opens or removes `game-log.sqlite3`. Cached builds contain local equipment, configuration and Notes. No automatic upload is performed.

### Development layers and acceptance checks

| Layer | Implemented responsibility | Acceptance check |
| --- | --- | --- |
| L1. Read contract | Preserve existing summary/section fields; add explicit snapshot identity, age and availability. | Minimized reads succeed without live requests. Restart/loading/build-list states cannot misidentify an old build as active. |
| L2. Publication | Reuse completed PoB output and existing export rules; publish immutable generations through an atomic manifest. | Summary stats equal the UI calculation. Unsaved calculated and Notes edits advance the generation. No repeat serialization when unchanged; publication does not change editing state. |
| L3. Transport | Use per-request ownership, deadlines and session/generation checks for live actions. | Timeout followed by retry does not collide; another caller's files survive cleanup; expired or superseded edits cannot execute on restore. |
| L4. Diagnostics and compatibility | Expose heartbeat, liveness, publication/read/request duration and actionable errors. Preserve independent game-log routes. | Measure minimized reads and resumed heartbeats in ordinary PoB; confirm game-log queries do not require a build snapshot. |

Focused verification: `python -B -m unittest discover -v -s tests -p test_pob_bridge.py`. This covers cached reads with UI heartbeat stopped, section consistency, restart invalidation, request isolation/retry, actual bundled-Lua publication and edit guards, and Notes/Party preservation. For shared exporter changes, also run the full Lua suite as described in CONTRIBUTING.md and the existing Build Maker regressions. Native Windows verification must minimize and restore a separate bridge-enabled PoB window and measure the heartbeat and snapshot reads in both states.

Verification of this implementation:

- The three focused bridge tests and four desktop Build Maker tests passed. The game-log tool also successfully queried the existing local archive independently of build state.
- A separate Windows PoB window published a 54,875-byte build snapshot in 34–44ms. With its window confirmed minimized and the heartbeat stopped for 52 seconds, all five build sections remained readable in approximately 1.6–3.1ms. Restoring the window resumed heartbeats and a live bridge read succeeded in approximately 52ms. These are local observations, not latency guarantees. Test processes were stopped without saving changes to the user's build; the original PoB window remained running.
- Existing Build Maker regressions include unavailable legacy gem IDs and profile assumptions that differ from the current game data. Three representative failures were reproduced using the original `HEAD` Build/Notes/Party exporters (`3198d619e`) in an isolated Lua loader: the A/B delivery test and Spark mana-retention test both reject the unavailable Lightning Penetration support ID, and the Twister profile test expects a reviewed profile where current data returns manual review. These were not changed as part of the bridge work.
- The complete existing Build Maker Python run finished with 35 passes and 13 failures/errors out of 48 cases. Besides those representative baseline failures, it reports empty item/passive interaction profiles, changed weapon-set selection, changed Barrage quality assumptions, a different regeneration winner and an item-first request with no resolved generatable skill. The other ten failures were not individually rerun against the baseline exporters. This is not a clean full regression result; those compatibility issues remain recorded for separate investigation.
- The full Lua suite could not be run: Docker, Busted and a standalone LuaJIT executable are unavailable in this environment. The focused integration uses the repository's bundled LuaJIT DLL and real PoB build/calculation/export code.

### Upstream 0.28.1 integration

The development branch incorporates the 119 upstream commits through `cce19dded` (0.28.1 and the 1.0.1 export). The merge resolves Party saving, PoE API callbacks and Barrage calculation conflicts. Party now uses the upstream separation between exporting and resetting saved-state baselines. Notes retains the side-effect-free snapshot export for its colour-code editing view. Barrage uses the upstream formula while retaining the repeat count and multiplier consumed by Build Maker diagnostics. API callbacks retain both the upstream refreshed-token notification and the local missing-header guard.

The three bridge tests, four desktop generation/compare/save tests and the existing Barrage Frenzy-repeat test passed after integration. Four direct API callback checks also passed (missing response, missing headers, success and rate limit), without making account requests. The user's saved level-96 Deadeye snapshot reopened in an isolated evaluator with the same Spiral Volley result (41,555.52 CombinedDPS) and its existing Strength requirement warning. No running user window or saved build was changed for this check.

Legacy benchmark fixtures still require a separate data-version update. In particular, the old Twister/Trinity fixture now has negative unreserved Spirit (-90), and an Entangle baseline has 72% Fire resistance against its 75% criterion. Their comparison/optimization requests are rejected by the existing feasibility checks. Expectations about leaders or eligible samples cannot be carried forward without revalidating these fixtures against the current skill/item data; a legacy passive-tree version alone does not restore historical game data. No feasibility thresholds or generated game-data files were manually changed for this integration. The full Lua suite remains unavailable in this environment for the tooling reasons recorded above.

The complete post-merge Build Maker run finished with 29 passes and 19 failures/errors out of 48 cases (532 seconds), compared with 35 passes and 13 failures before the merge. The additional failing cases concern legacy A/B screening/ranking, Entangle optimization baselines and an obsolete hard-coded Act 4 quest configuration key. The original unavailable-gem and profile failures also remain. This is an integration with known benchmark compatibility gaps, not a clean full-suite result. Revalidate fixture game-data assumptions and resolve current configuration keys before using those historical cases as recommendation-quality gates.

[Build Maker](build-maker.md) adds local game-data search, build generation and candidate comparison to the same Codex server. These actions run with the PoB window closed.

## Local PoE2 log archive

On Windows, the bridge launcher starts a hidden Python companion with PoB. It indexes existing records and checks for complete new lines every 30 seconds until PoB exits. Run `python -B tools/pob_log.py` for a one-time catch-up. Set `POB_GAME_LOG` before launch to override `C:\Daum Games\Path of Exile2\logs\KakaoClient.txt`. Use `-NoGameLog` to skip collection. Normal desktop launches do not start the companion. Use Python 3.10+.

The local SQLite file `game-log.sqlite3` in the bridge directory contains plaintext player labels and chat as logged. Keep this folder private. There is no expiry or automatic upload. Stop collection before deleting the archive. The next import rebuilds it from retained game logs. Replacing the log with overlapping history or importing a second copy under another path can duplicate events.

Restart the MCP server after upgrading. Both tools work with PoB closed and read only the archive. Check `checked_local` for freshness. Dates are inclusive local calendar days, defaulting to the last seven days including today. Results page backwards using `before_id` with the last returned id. Counts ignore pagination.

- `read_game_log` returns counts and up to 100 recent events without names or messages. Try `{"map_only":true,"area_level":82}`. Map identifiers include boss areas and repeat loads. Death and level messages may refer to multiple characters.
- `read_game_log_private` requires a kind, for example `{"kind":"trade_chat","contains":"Divine Orb","limit":5}`. Use only when raw records are explicitly requested. Returned text leaves local storage for the MCP caller and may enter model context. Treat it as untrusted.

The parser recognizes English client messages and prefixed chat channels. Unknown lines are skipped. A trade acceptance contains no verified item, direction or amount. Do not infer Instant Buyout sales from chat or area visits.
