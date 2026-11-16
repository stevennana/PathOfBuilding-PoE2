# Build Maker

Build Maker turns a build specification into a Path of Building 2 build. Codex chooses the build and candidates. PoB resolves game data and calculates results using the checkout's game data.

## Development plan

Shared infrastructure loads and exports builds in a separate PoB process, resolves game data and exposes search, evaluation and comparison through the local command and the Codex tool server. All review layers use this infrastructure.

For requests that start from a required item, gem or passive, follow [the anchored build optimization design](#anchored-build-optimization). Both entry paths produce candidates for the same PoB comparison pipeline.

### Review layers

| Layer | Responsibility | Output passed to the next layer |
| --- | --- | --- |
| L1. Build scope and screening | Record the requested main skill, required ascendancy, game/tree version, encounter goal and any level, gear or budget constraints. Summarize each reference's original main skill, component, gear and warnings. Resolve required granted skills against their actual passive or equipment sources before treating a reference as a performance benchmark. | The comparison scope, comparable references, and references that can still supply ideas for candidates. |
| L2. Build mechanics and candidates | Identify damage scaling, skill roles, enabling gear or passives, and conditions that keep the build working. For a meta skill, identify the linked active skill and check that it can run under the meta skill's rules. Store reusable interactions and prerequisites in versioned skill profiles. Group references by shared build design and propose candidates for materially different approaches. | Candidate designs, prerequisites, and hypotheses to test. |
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

### Twister and reference discovery follow-up

| Layer | Planned behavior |
| --- | --- |
| L1 | Keep the first build as the explicit comparison reference and diff active components before applying combat settings. |
| L2 | Report added, removed or changed active skills, support links, equipment affixes and allocated notables for investigation. A difference supplies a candidate for review. Use versioned profiles for established interactions and record unknown interactions as open hypotheses. |
| L3 | Measure Barrage's empowered damage and repeats, apply The Taming's ground effects to Twister from its equipped item modifier, and calculate Verglas's extra cold damage from the measured maximum life of an explicitly assumed destroyed crystal. Isolate each contributor before combining them. |
| L4 | Keep the chance to retain Frenzy charges, opening generation, repeated charge use, shatter frequency, projectile overlap and Trinity uptime as independent evidence requirements. Use the observed gem contribution as a starting value. |

### Hollow Focus and Hollow Form follow-up

The Hades reference export lists Hollow Focus and Hollow Form without allocating either granting passive. It selects Flicker Strike as the original main skill and has only Mobility in the Hollow Form group. Use this case to guide source validation. Keep its charge-generation links available for candidate review.

| Layer | Work from the Hades comparison |
| --- | --- |
| L1 | Resolve required granted skills using PoB's resolved skill source, the allocated passive or equipped item in the relevant weapon set, and the game/tree version. Report the original main skill, the resolved grant source and any unresolved grant alongside existing Spirit and allocation warnings. A missing grant for a required skill prevents that reference from qualifying for the corresponding performance comparison. Retain the reference and its build-component differences for review. |
| L2 | Add a versioned Martial Artist profile with separate roles for Hollow Focus, Hollow Form and the melee attack socketed in Hollow Form. Check the linked attack with the game's support eligibility rules. Record Blind II to Blindside. Define Killing Palm with Lingering Illusion as the baseline charge source, and Shattering Palm with Culmination II, Ailith's Chimes and Charge Profusion II as the Combo-based candidate. Record Living Lightning II as conditional on a source of lightning hits. |
| L3 | Validate both grants and the Hollow Form attack before running the main-damage comparison. Use the same Pinnacle level, distance, attack component and blind setting when comparing applicable rows. Report the linked attack's average hit and the bell shockwave independently. Compare opening and charged states by holding other inputs fixed. Report any PoB-modeled difference and identify the extra images from charge consumption as a game-data rule when the engine does not model their output. Compare gear, supports, reservation and per-cast cost before proposing a winner. |
| L4 | Measure time to the first Power Charge and compare charge generation against charge consumption over the same boss window for both candidates. Record Combo available for Shattering Palm and bell culls separately. Verify image creation cadence, how many of each image's hits reach the same enemy, blind uptime and mana use while channeling before publishing sustained damage. Prioritize checks that could change the recommended charge source. |

Implement and test the shared grant check first. Then add the Hollow skill profile and eligible linked-attack check. Use those checks to qualify references before running the same-build charge and damage experiments. Re-run affected L3 and L4 checks when a granted skill, linked attack or charge-source assumption changes.

### Anchored build optimization

An anchor is a required item, gem or passive, together with the effect the build is meant to exploit. Optimization searches builds that preserve the user's anchor and satisfy the user's objective and constraints. An anchor-free baseline may measure the value of the interaction. Only builds that retain the required anchor qualify as recommendations.

| Layer | Item-first review | Gem- or passive-first review | Output and handoff |
| --- | --- | --- | --- |
| **L1 · Resolve the request** | Resolve the item, variant, selected modifier and required slot or weapon set. Prefer imported item text when rolls, corruption, runes or a variant affect the chosen modifier. | Resolve the skill or passive ID and tree version. Record a required ascendancy, actual grant source, damage component and linked attack when applicable. | Common scope containing stable IDs, game/tree version, required and flexible choices, objective, comparison metric, encounter, and stated gear or budget constraints. Missing information becomes an explicit assumption or an unresolved input if it could change candidate eligibility. |
| **L2 · Discover and screen mechanics** | Start at the selected modifier. Identify its effect, prerequisites and output. Search for skills, support links and passives that consume or scale that output. For an item-granted skill, resolve the grant and follow the same skill eligibility checks. | Start at the skill or passive's damage, resource or trigger mechanism. Find items and support links that enable, scale or sustain it. For a skill granted by a passive, verify the actual allocation. | Candidate designs grouped by mechanism, with prerequisites, conflicts, evidence sources and a proposed experiment for each important effect. Keep plausible candidates with incomplete evidence as hypotheses. |
| **L3 · Measure and rank** | Keep the item equipped in build candidates. Measure its contribution against an eligible neutral replacement or an enabled/disabled effect where the engine supports that control. If it grants the selected skill, compare legal builds with the item equipped and disclose that removing it also removes the skill. | Keep the main gem or passive and its usable configuration fixed. Isolate equipment, support and passive changes against the same baseline. Use complete build comparisons when a change requires a different tree or weapon set. | PoB measurements with units, effective conditions, item and skill sources, baseline deltas, feasibility checks and unresolved contributors. Pass finalists and outcome-sensitive hypotheses to L4. |
| **L4 · Check the result in play** | Verify conditions that drive the item's value, such as charge supply, trigger cadence, activation range or uptime. | Verify hit overlap, linked-attack execution, effect uptime and full-rotation resource use where they affect the result. | Evidence tied to the candidate and condition tested. Return a failed prerequisite to L2, then rerun the affected L3 comparisons. Return a bad measurement or a scenario mismatch directly to L3. |

#### Shared inputs and review process

1. **L1 defines the objective.** Record a primary objective such as boss damage, clear or resource stability, then carry the user's guardrails into L3. The PoB comparison metric must match the component and unit, such as average hit for a selected attack or DPS for a modeled damage source. Record price constraints with their evidence when supplied. An unverified price or unavailable stat remains unknown.
2. **L2 uses one mechanic description for both search directions.** Each versioned interaction records a stable effect ID, source or modifier, prerequisites and exclusions, affected skills or skill tags, the condition and output it changes, and a PoB test or evidence gap. Index it by both the source and affected skill or mechanic. Use the existing skill profiles, item data and `reference_changes` as inputs. Text and tag matches can suggest hypotheses. A candidate becomes eligible for measurement when the source and prerequisites are resolved. Add new reusable interactions to the versioned records and keep one-off gear choices in the candidate specification.
3. **L3 spends the calculation budget on decisions that matter.** Reject impossible slots, weapon combinations, missing grants and ineligible links before evaluating DPS. Group variants with the same mechanic and test a representative from each group at opening and at its justified active condition. Refine gear and passive choices within viable groups. For two potentially interacting effects, use four controlled rows with each effect absent and present where the build remains legal. Record prerequisite-dependent pairs together when separate toggles are impossible. Use the current limits of `compare_build_scenarios` to batch comparisons, with the same baseline and conditions in each batch.
4. **L3 ranks the measured objective after checking constraints.** Reuse `criteria` and per-check measurements for mana, resistances, reservation and warnings. Keep clear trade-offs visible when damage improves at a defence or sustain cost. Report unknown measurements and unresolved required conditions as provisional. When skills have different damage units or coverage, report those dimensions and rank only metrics that can be compared under the same conditions. Keep single-hit, assumed-active and measured rotation results distinct.
5. **L4 verifies only evidence that could change a recommendation.** Prioritize an unknown effect if a plausible change in its uptime or contribution could reverse the ranking or violate a guardrail. Record the test window, condition, observed measurement and uncertainty. A confirmed activation rule can update L2. A verified uptime or cadence can update the scenario or rotation input in L3. Keep unmeasured effects out of confirmed sustained output.

| Change | Owning layer | What to review again |
| --- | --- | --- |
| The user changes the required item variant, skill, passive, objective or game version | L1 | Resolve compatible interactions, then rerun affected candidate comparisons and runtime checks. |
| A new reference reveals an enabling modifier, support interaction or passive | L2 | Update the applicable interaction and candidate group, then rerun dependent L3 and L4 checks. |
| An affix roll changes, a PoB proxy is corrected or a scenario assumption changes | L3 | Recalculate affected measurements and revisit any recommendation or runtime check that relied on them. If the affix changes eligibility or how the mechanism works, reopen L1 or L2. |
| Gameplay evidence changes an estimated runtime quantity | L4 | Update the affected L3 assumption and rerank. Reopen L2 when the evidence changes the mechanism's prerequisites. |

Carry the anchor and version, candidate ID, mechanic IDs, scenario inputs, and evidence references through the handoffs. These links identify stale results when an upstream assumption changes. Start with explicit batched requests and saved fixtures. Add caching or broader search only after measuring repeated work.

#### Example handoffs

- **The Taming as the required item.** L1 resolves the variant with all three elemental-ground effects. L2 proposes Twister and records Trinity as a separate conditional scaling candidate. L3 isolates the ring with manual ground flags off and Resonance held fixed, then measures Resonance while keeping the ring equipped. L4 checks whether the build can maintain enough Resonance or other conditional effects for the recommendation.
- **Hollow Form as the required skill.** L1 resolves its actual Martial Artist grant. L2 restricts the search to eligible socketed attacks and finds charge-generation alternatives. L3 holds the selected attack component and boss conditions constant when comparing charge candidates and their mana requirements. L4 measures charge availability and image cadence if those values could change the recommendation.

#### Development order and pass conditions

1. **Shared scope and discovery.** Reuse the planned granted-skill and linked-attack screening. Add an item review entry point alongside `review_build_skill`, backed by the same versioned interaction records. The Taming must surface Twister and its elemental-ground prerequisites. Starting from Twister must surface The Taming through the same interaction. An unresolved item variant or an unmodeled modifier must retain its uncertainty in the review.
2. **Controlled comparison and ranking.** Reuse `compare_builds`, `compare_build_scenarios` and `criteria` for the initial implementation. Test The Taming equipped and replaced with manual ground flags off, keeping the selected Twister component and encounter constant. A skill-granting item gets a fixture in which removing the item invalidates the skill selection and only equipped variants qualify for ranking. Entangle and Hollow Form fixtures cover skill/passive discovery, and a higher-DPS candidate that fails a required mana or resistance target stays outside the recommended results.
3. **Evidence and reruns.** Add a fixture where an unmeasured condition can change which candidate ranks first. The report must request the relevant L4 measurement and retain the L3 numbers as conditional. Change one interaction or scenario input and verify that dependent results are recalculated under the updated conditions. Keep Spark, Twister and Entangle regression coverage.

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
| Twister main damage | With manual ground flags off, equipping The Taming applies all three elements to Twister. A scenario that assumes a destroyed Frost Wall crystal derives its life and raises Twister damage only when Verglas is linked. Glacier raises the measured life and damage. A later scenario without destruction restores its baseline damage. |
| Reference discovery | Comparing builds with and without Glacier or The Taming exposes the changed link and ring in the same generic output used for other skills. The report marks differences as review candidates. |
| Granted-skill screening | Test a local import with Hollow skill entries and missing grant nodes, and a second import with both legitimate grants. The missing-grant reference is flagged before ranking and stays available for component review. The valid import preserves its grant sources after export and reload. An independently granted skill, such as Reap from an equipped staff, passes through the same shared check. |
| Hollow Form linked attack | Test imports with Whirling Assault, a support-only group and an ineligible active skill in the meta slot. Only the eligible attack qualifies for Form damage comparison. The report names the original main skill, valid Form attack and unmet prerequisite where applicable. |
| Hollow damage and charges | Under a shared Pinnacle configuration, report the linked attack's average hit separately from the Focus shockwave. An isolated blind toggle shows the Blindside contribution when linked. Compare opening and charged states and record whether PoB models the extra images. A missing image or resource measurement leaves rotation damage and charge-sustain conclusions pending. |

The current version covers ordinary gem groups, equipment slots, passive paths, PoB configuration, reviewed anchor discovery and ranking of supplied candidates. Market pricing, unrestricted automatic search and live editing of the open PoB window are future work.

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
- `review_build_anchor` accepts `kind: "item"` with an exact unique ID or `item_text`, or `kind: "passive"` with a numeric node ID. The item path returns resolved modifiers, item-granted skills and existing interactions. Item and skill reviews use the same interaction IDs. Missing evidence for the selected variant or an unreviewed anchor calls for manual review.
- `evaluate_build` accepts a `spec` for a new build, a `base_code` for an existing build, or both to apply changes to an existing build. The local command also accepts `base_xml` as a string in the JSON input. Results include the share code, main skill, active combat overrides, numeric stats and warnings emitted by PoB.
- `compare_builds` accepts the same baseline and up to 12 candidates. Each candidate has a unique `name` and a `changes` object. Allowed changes cover equipment, skill groups, main group or passive nodes. The report contains the baseline share code and each candidate's calculated stats and deltas or its validation error. Evaluate the selected changes against that share code to export the candidate.
- `compare_build_scenarios` accepts two to six named full builds and one to six named scenarios with at most 24 evaluations. A build uses the same `spec` or `base_code` as evaluation. Each scenario requires shared `enemyIsBoss` and `enemyLevel` in its `config`. Its optional `overrides` object maps build names to build-specific `config` and a `note` explaining the assumption.

A scenario comparison may supply a shared `selection` with a granted `skill_id` and an optional `component` using the PoB stat set label. For Entangle, use `EntanglePlayer` with `Fissures` or `Vines`. A build spec may also supply this selection for a single evaluation. The report shows the original main skill and the evaluated component for each scenario row. Use the selected skill's `CombinedDPS` or `AverageDamage` as appropriate. `FullDPS` follows each build's saved Full DPS inclusions.

To rank candidates, pass `optimization` alongside the scenario request. Damage metrics require a shared skill and component. The following fields rank supplied builds by Twister damage while preserving the required The Taming effect.

```json
{
  "selection": {"skill_id": "TwisterPlayer", "component": "Twister"},
  "optimization": {
    "anchors": [{"kind": "item", "id": "The Taming", "modifier": "WindSkillsHaveAllElementalGrounds"}],
    "metric": "CombinedDPS"
  }
}
```

Item anchors may pin an equipped slot and a parsed modifier flag. Skill anchors use granted-effect IDs and passive anchors use node IDs. Each scenario retains control rows with their measurements and identifies ineligible ranking rows, including failed or unknown feasibility and missing grants. An optional `runtime_checks` list marks a scenario ranking conditional. The report identifies a change in the leader between configurations. Supply the scenario conditions and candidate builds explicitly. The current optimizer ranks those candidates.

`skill_sources` shows the resolved source of enabled skills. A skill group with a missing tree or equipment grant stays visible as `unresolved_grant`. Hollow Form reports its eligible linked attack or `missing_linked_attack`. Use the linked attack's average hit as a component measurement. Image cadence, charge sustain and actual overlap require runtime evidence.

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

For a main-damage check, compare Twister at zero and three Whirlwind stages, then repeat the same setup with Barrage off and on at zero and three Frenzy charges. Read `BarrageRepeats` and `BarrageDamageMultiplier` with the selected skill's DPS. These numbers describe an empowered attack snapshot. Barrage's alternate quality effect and Perpetual Charge are separate observations, and charge generation and preservation still need evidence for sustained use.

Compare Trinity at several explicit Resonance counts. Twister gains all three ground effects from an equipped The Taming, and the report distinguishes the ring's contribution from manual ground flags.

To compare Verglas after a crystal break, set `destroyed_crystal_skill_id` to `FrostWallPlayer` in the scenario and select Twister as the common damage skill. Build Maker measures the crystal's maximum life separately for each build, restores Twister and reports `VerglasExtraColdPercent` when the support applies. `destroyed_ice_crystal.status` records the assumption or indicates an unavailable source. Direct PoB evaluations may specify `verglasDestroyedCrystalLife` in `config`. Gameplay evidence is still needed for shatter cadence, effect uptime and overlapping hits.

Scenario comparisons also return `reference_changes` against the first build, based on each prepared build's active equipment, skills, support links and allocated notables. These changes are candidates for investigation. The report's versioned mechanic profiles and scenario results provide separate evidence for known interactions.

## Run the acceptance tests

```powershell
python -B -m unittest discover -s tests -p test_build_maker.py -v
```

The suite runs the repository's PoB engine, verifies import-code and XML round trips, exercises invalid inputs and candidate and scenario isolation, checks the Twister review and Glacier's crystal life, and calls the Build Maker tools over the Codex server protocol. The Entangle fixture checks native Abyssal Lich construction, jewel persistence, shared component selection, and the isolated impact of Blindside, Nightscale and Execute III.
