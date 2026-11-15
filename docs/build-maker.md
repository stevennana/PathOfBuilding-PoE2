# Build Maker

Build Maker turns a build specification into a Path of Building 2 build. Codex chooses the build and candidates. PoB resolves game data and calculates results using the checkout's game data.

## Development plan

Shared infrastructure loads and exports builds in a separate PoB process, resolves game data and exposes search, evaluation and comparison through the local command and the Codex tool server. All review layers use this infrastructure.

### Review layers

| Layer | Responsibility | Output passed to the next layer |
| --- | --- | --- |
| L1. Build scope and screening | Record the requested main skill, required ascendancy, game/tree version, encounter goal and any level, gear or budget constraints. Summarize each reference's level, selected skill and component, gear and warnings. Flag material mismatches and missing information. | The comparison scope, comparable references, and references that can still supply ideas for candidates. |
| L2. Build mechanics and candidates | Identify damage scaling, skill roles, enabling gear or passives, and conditions that keep the build working. Store reusable interactions and prerequisites in versioned skill profiles. Group references by shared build design and propose candidates for materially different approaches. | Candidate designs, prerequisites, and hypotheses to test. |
| L3. PoB comparison and feasibility | Select the same skill and damage component. Use shared encounter settings and record build-specific assumptions. Isolate important gear, gem and tree changes against a common baseline, then compare complete builds. Check attributes, passive allocation, resistances, reservation, energy shield, mana pool, per-cast cost and regeneration. | Reproducible snapshots, trade-offs, feasibility warnings, and priorities for detailed verification. |
| L4. Detailed verification | Verify interactions that could change a recommendation, such as overlapping hits, trigger frequency, uptime and mana sustain across a rotation. Use PoB breakdowns where the engine models an effect and gameplay evidence where needed. | Supported conclusions, unresolved mechanics and the evidence needed to resolve them. |

### Adding references and deciding where to make changes

1. Start each new reference at L1. Reuse an existing L2 candidate when the reference uses the same scaling, mechanics and prerequisites. Add a candidate when it introduces a distinct way to meet the build goal. Carry uncertain interactions forward as hypotheses when they could change a decision.
2. Assign each finding to the layer that owns the rule or assumption and use the narrowest applicable scope. A different affix or support within the same design changes L3 candidate data. A reusable synergy changes the relevant L2 profile. A comparison rule such as patch compatibility belongs in L1. An unmeasured trigger rate belongs in L4. Extend shared code when a finding demonstrates a general rule or capability gap, and express reference-specific values in data and specs.
3. Recheck the downstream decisions that consumed a changed output. An L1 scope change can change which L2 candidates qualify and invalidate their L3 and L4 results. An L2 mechanics or prerequisite change requires rerunning the affected L3 comparisons and revisiting the associated L4 checks. An L3 change requires revisiting L4 conclusions that use that result. When detailed evidence disproves an earlier assumption, correct the layer that owns it and run the affected checks forward again.
4. Record the source, owning layer, changed assumption and affected checks. Run the cheapest checks across the relevant references and reserve detailed verification for cases that could change a recommendation. A shared behavior change also gets regression coverage from another skill or build design.

### Entangle follow-up by layer

| Layer | Work from the Bawon comparison |
| --- | --- |
| L1 | Record the reference's level, game/tree version, original Detonate Dead selection and passive-point warning. Use it as a source of build ideas and use validated local builds for the acceptance fixtures. |
| L2 | Extend the versioned profile with Thunderstorm wetting and overgrowth, Branching Fissures II, Accelerated Growth II and the blind it supplies for Thrashing Vines with Blindside. Propose a physical setup and an endgame critical setup with added elemental and chaos damage. Record Trickster's Shard, low-life reservation with Pain Attunement, and Cast on Critical with Detonate Dead as optional branches with separate prerequisites. |
| L3 | Test spell levels, weapon and focus changes, and support changes on a common baseline before comparing complete builds. Show the original and selected skills, the selected damage component, effective gem level, critical chance and multiplier, and hit and ailment contributions where available. Reuse the scenario interface for opening, recent critical hit, blind, shock and enemy low-life snapshots. Report feasibility trade-offs and conditional mana recovery. |
| L4 | Verify overgrowth explosions, overlapping hits, clone output, trigger frequency and mana use over a rotation before including those effects in a sustained damage result. |

Implement native Abyssal Lich generation in the shared infrastructure first so that Entangle fixtures can be built from a specification. Use PoB's passive-tree substitution rules to resolve the selected ascendancy before validating nodes, and support socketing its ascendancy jewel through the specification. Then add the L2 profile, L3 component selection and scenario checks, and L4 evidence reporting. Keep Spark and Twister in the regression suite.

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
| Switchable ascendancy | A fresh Abyssal Lich spec allocates all eight ascendancy points, resolves Rupture the Flesh and equips a jewel in Crystalline Phylactery. PoB preserves the chosen ascendancy, resolved nodes, jewel and calculated stats after reimport. An unrelated ascendancy node still produces an actionable error. |
| Entangle candidate coverage | The profile for the supported tree version explains the plant and blind interactions and proposes both physical and critical candidates with gear, link and activation requirements. On the same baseline, evaluate a spell-level upgrade and a support change that enables added damage. Show changes in damage, defence and mana together. An unsupported tree version still requests manual review. |
| Component selection and scenarios | Use an imported fixture that initially selects a different skill. A named selection must compare the same Entangle fissure, Entangle vine hit or Thrashing Vines output in each build, and preserve the source build. Missing or ambiguous selections produce actionable errors. Under isolated conditions, verify that Blindside responds to blind, Nightscale mana regeneration responds to a recent critical hit, and Execute III responds to enemy low life. Rerunning the opening scenario must reproduce its initial results. |
| Candidate feasibility | A damage upgrade that loses capped resistance or runs a mana deficit surfaces those changes with the DPS gain. An import with a detected passive or attribute warning keeps the warning visible and is excluded from ready-to-use recommendations. Mana reports identify any recent-critical-hit dependency and distinguish repeated-cast mana balance from verified rotation sustainability. |
| Layer boundaries | A new reference with a different item roll uses an existing L2 design and changes the L3 candidate data. A newly supported synergy extends its versioned L2 profile and exercises the L3 and L4 checks that use it. A shared rule change has regression coverage across distinct builds. |
| Entangle evidence limits | Report fissure DPS and average vine hit with their own units. Report configured values for shock and blind and leave their actual uptime unverified. Leave overgrowth explosion frequency, overlapping hits, Trickster's Shard copy output and Cast on Critical trigger frequency unverified until there is evidence for each. Keep these contributions out of any claimed total rotation DPS. |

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

A scenario comparison may supply a shared `selection` with a granted `skill_id` and an optional `component` using the PoB stat set label. For Entangle, use `EntanglePlayer` with `Fissures` or `Vines`. A build spec may also supply this selection for a single evaluation. The report shows the original main skill and the evaluated component for each scenario row. Use the selected skill's `CombinedDPS` or `AverageDamage` as appropriate. `FullDPS` follows each build's saved Full DPS inclusions.

The `class` and `ascendancy` fields use the English names from PoB. Provide `passives` when changing either field. The passive list replaces the active tree allocation and must include the path connecting each selected node to its start. `tree_version` checks the build's loaded tree version. Replacing an allocation uses ordinary shared nodes and clears weapon-set allocations, attribute overrides, mastery selections and secondary ascendancy on that tree.

The `skills` array replaces the active set's gem groups. Each group starts with an active gem followed by its supports. Gem level defaults to its natural maximum, and quality defaults to zero. `main_group` is a one-based index and defaults to 1 when replacing the skills. The main group is included in Full DPS by default for generated skill sets.

The `equipment` object uses PoB's slot names and item text. A slot value of `null` removes its item. Slots omitted from the input keep their existing items. The `config` object sets PoB configuration IDs and uses the same combat settings for all candidates.

`jewels` maps allocated socket node IDs to PoB item text or `null` to clear the socket. Use the base passive-tree node IDs for switchable ascendancies. PoB resolves their variants for the selected ascendancy.

Evaluation, candidate comparison and scenario comparison accept an optional top-level `criteria` object. Set `mana_mode` to `repeated_cast` (default) or `single_cast` and override individual targets in `minimum_resistances` using `Fire`, `Cold`, `Lightning` or `Chaos`. Unspecified resistance targets default to 75%. The criteria apply to every row in a comparison and do not change PoB's calculation.

The `feasibility.checks` result reports `met`, `unmet`, `unknown` or `not_applicable` for each criterion with its measurement where available. A missing measurement remains unknown. Single-cast mode still checks the available mana pool and reports the repeated-cast balance when available. Both modes check PoB warnings and Spirit. A snapshot applies to the conditions shown, and rotation sustain requires timing and resource measurements.

`mechanic_profiles` lists profiles for enabled skills in the active build, including profiles outside the selected damage component. Each interaction reports any PoB observations, its configured inputs and whether it requires runtime verification or lacks a prerequisite. An observed support link or configured condition leaves the runtime check open.

## Compare complete Twister builds

```powershell
python -B tools/build_maker.py compare_scenarios tests/fixtures/build_maker_twister_scenarios.json
```

The fixture compares an Amazon and a Gemling Legionnaire at the start of a Pinnacle fight and after three Whirlwind stages. The prepared Gemling also has explicit Frenzy, ground and Resonance settings. Those values describe a configured PoB snapshot. The report exposes the effective enemy level, each build's combat overrides, reported warnings, and any Twister verification still needed.

Each scenario reloads the build and restores PoB defaults for the General, Skill Options, When In Combat, For Effective DPS and Enemy Stats sections before applying the shared settings. Quest rewards and custom modifiers remain attached to the build. A build-specific override requires an assumption note and cannot change enemy stats or replace a key present in the shared config. Each row reports the submitted `applied_config` and the resolved `effective_combat_config`, including active defaults and supplied settings. Unspecified false combat flags are omitted.

Barrage's extra quality effect and Perpetual Charge are shown as separate observed contributions. Establishing total charge preservation also requires checking the other sources and starting charge generation. Select Frost Wall as the main skill to inspect `IceCrystalLife` and verify Glacier. Use gameplay evidence for the damage window after a crystal breaks, Trinity uptime, and the number of Twister hits that land per use.

## Run the acceptance tests

```powershell
python -B -m unittest discover -s tests -p test_build_maker.py -v
```

The suite runs the repository's PoB engine, verifies import-code and XML round trips, exercises invalid inputs and candidate and scenario isolation, checks the Twister review and Glacier's crystal life, and calls the Build Maker tools over the Codex server protocol. The Entangle fixture checks native Abyssal Lich construction, jewel persistence, shared component selection, and the isolated impact of Blindside, Nightscale and Execute III.
