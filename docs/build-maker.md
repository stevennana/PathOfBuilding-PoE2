# Build Maker

Build Maker turns a build specification into a Path of Building 2 build. Codex chooses the build and candidates. PoB resolves game data and calculates results using the checkout's game data.

## Development plan

1. Run PoB in a separate process. Create a build or load a PoB export, apply a specification, and return XML, a share code, and calculated stats.
2. Search the local game data for IDs and compare explicit candidates from a common baseline.
3. Expose search, evaluation, and comparison through the existing Codex tool server.
4. Inspect the main skill before choosing a class. Return the local skill description, weapon requirements, skill types, and quality effects. For reviewed skills, also return cross-skill interactions, candidate ascendancies, PoB settings and the evidence needed to check each interaction.
5. Compare complete builds under named combat scenarios. Run every build against the same encounter settings and record any build-specific assumptions. Show what PoB calculated and which interactions still need verification.

## Acceptance criteria

| Area | Pass condition |
| --- | --- |
| Creation | A fresh sample contains the specified level, class, passive nodes, equipment, active gem, support and enemy setting. PoB calculates positive DPS for the selected skill. |
| Export | The share code decodes to the exported XML. Reloading it through PoB preserves the sample's configuration and calculated stats. |
| Validation | Invalid IDs, disconnected nodes, impossible slots and unknown configuration values produce actionable errors. Requirements detected by PoB are reported with the results. |
| Comparison | Candidates start from the same specification and use the same enemy and buff settings. The report includes DPS, defence and mana metrics, and per-candidate differences. Candidate edits leave the baseline and other candidates intact. |
| Integration | Search, evaluation and comparison work through the local command and the Codex tool server with the desktop app closed. Existing desktop tools remain registered. |
| Skill review | Inspecting Twister surfaces Gemling and Amazon as candidates, Whirlwind, Barrage and Frenzy preservation, Frost Wall with Glacier and Verglas, and Trinity with The Taming. Skills without a reviewed profile return their data and an explicit review status. |
| Scenario comparison | Amazon and Gemling can start from separate full builds. Both receive the same explicit enemy type and level. A later scenario cannot inherit switches from an earlier run, and build-specific overrides cannot change shared encounter settings. |
| Mechanical evidence | The Twister report exposes Frenzy counts, Barrage's extra quality contribution when present, and the selected ground and Resonance settings. It identifies pending checks for total charge preservation and rotation, the Verglas interaction and buff uptime. A favorable snapshot cannot mark those checks as passed. |

The first version covers ordinary gem groups, equipment slots, passive paths and PoB configuration. Market prices, an automatic optimizer and live editing of the open PoB window are future work.

## Run the sample

Run these commands from the repository root in PowerShell. Build Maker uses 64-bit Python and the bundled LuaJIT runtime on Windows. On Linux it uses `luajit` from the test environment, including the `lua-utf8` dependency.

```powershell
$build = python -B tools/build_maker.py evaluate tests/fixtures/build_maker_spark.json | ConvertFrom-Json
$build.stats
$build.share_code | Set-Clipboard
```

Open **Import/Export Build** in PoB2, paste the share code, and select **Import to a new build**. The sample is a level 85 Stormweaver using Spark and Controlled Destruction, with two allocated passives and a Pinnacle enemy. The evaluation also includes PoB's XML in the `xml` field.

## Use Build Maker from Codex

Restart Codex after updating the registered `pob2` server so it discovers the new tools. Build Maker runs independently of the desktop window.

- `search_build_data` searches for `classes`, `passives`, `gems`, `bases`, `uniques` or `config`. Class results give passive starting IDs. Passive results include adjacent nodes and the tree version. Use returned gem IDs in the specification.
- `review_build_skill` accepts an active `gem_id`. Call it before choosing the class. The result includes skill data, any reviewed interactions and the validation each interaction requires. `manual_review_required` means the caller should investigate interactions using game data and primary sources before selecting candidates.
- `evaluate_build` accepts a `spec` for a new build, a `base_code` for an existing build, or both to apply changes to an existing build. The local command also accepts `base_xml` as a string in the JSON input. Results include the share code, main skill, active combat overrides, numeric stats and warnings emitted by PoB.
- `compare_builds` accepts the same baseline and up to 12 candidates. Each candidate has a unique `name` and a `changes` object. Allowed changes cover equipment, skill groups, main group or passive nodes. The report contains the baseline share code and each candidate's calculated stats and deltas or its validation error. Evaluate the selected changes against that share code to export the candidate.
- `compare_build_scenarios` accepts two to six named full builds and one to six named scenarios with at most 24 evaluations. A build uses the same `spec` or `base_code` as evaluation. Each scenario requires shared `enemyIsBoss` and `enemyLevel` in its `config`. Its optional `overrides` object maps build names to build-specific `config` and a `note` explaining the assumption.

The `class` and `ascendancy` fields use the English names from PoB. Provide `passives` when changing either field. The passive list replaces the active tree allocation and must include the path connecting each selected node to its start. `tree_version` checks the build's loaded tree version. Replacing an allocation uses ordinary shared nodes and clears weapon-set allocations, attribute overrides, mastery selections and secondary ascendancy on that tree.

The `skills` array replaces the active set's gem groups. Each group starts with an active gem followed by its supports. Gem level defaults to its natural maximum, and quality defaults to zero. `main_group` is a one-based index and defaults to 1 when replacing the skills. The main group is included in Full DPS by default for generated skill sets.

The `equipment` object uses PoB's slot names and item text. A slot value of `null` removes its item. Slots omitted from the input keep their existing items. The `config` object sets PoB configuration IDs and uses the same combat settings for all candidates.

## Compare complete Twister builds

```powershell
python -B tools/build_maker.py compare_scenarios tests/fixtures/build_maker_twister_scenarios.json
```

The fixture compares an Amazon and a Gemling Legionnaire at the start of a Pinnacle fight and after three Whirlwind stages. The prepared Gemling also has explicit Frenzy, ground and Resonance settings. Those values describe a configured PoB snapshot. The report exposes the effective enemy level, each build's combat overrides, reported warnings, and any Twister verification still needed.

Each scenario reloads the original build before applying its settings. Enemy overrides whose keys start with `enemy`, along with `presetBossSkills` and `conditionEnemyRareOrUnique`, revert to PoB defaults unless specified in the shared scenario. An override for a single build cannot change those settings or replace a key present in the shared config. Build-specific items, skills, other persisted config and custom modifiers can still affect the calculation.

Barrage's extra quality effect and Perpetual Charge are shown as separate observed contributions. Establishing total charge preservation also requires checking the other sources and starting charge generation. Select Frost Wall as the main skill to inspect `IceCrystalLife` and verify Glacier. Use gameplay evidence for the damage window after a crystal breaks, Trinity uptime, and the number of Twister hits that land per use.

## Run the acceptance tests

```powershell
python -B -m unittest discover -s tests -p test_build_maker.py -v
```

The suite runs the repository's PoB engine, verifies import-code and XML round trips, exercises invalid inputs and candidate and scenario isolation, checks the Twister review and Glacier's crystal life, and calls the Build Maker tools over the Codex server protocol.
