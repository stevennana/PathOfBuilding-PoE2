# Build Maker

Build Maker turns a skill or item request into a Path of Building 2 draft through the desktop UI, local command or Codex tools. The shared generator assembles candidates, and PoB resolves game data and calculates results using the checkout's game data. The desktop workflow requires no AI connection.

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

### Desktop workflow without an AI connection

The ordinary PoB launcher exposes Build Maker from the build list and the build sidebar. The user chooses a searchable main skill, a required unique item, or both, then generates a draft. The default screen includes optional ascendancy selection. Additional options expose level, repeated-cast versus single-use criteria, the evaluation limit and an optional assumed Frenzy scenario.

| Layer | Desktop responsibility and acceptance condition |
| --- | --- |
| L1 | Map controls to the same normalized request used by the CLI. Show actionable validation for missing targets and invalid levels. Defaults remain visible through options and the named result scenario. |
| L2 | Execute the existing generator through a packaged local worker with its Python runtime included. Standard launching needs the bundled PoB runtime and Build Maker component. It can generate without a Codex bridge, AI account, API key or system Python. |
| L3 | Keep the UI responsive while the worker reports stages and completed calculations. Cancellation stops the active evaluation and returns to an editable form. Compare the generated build with the captured current XML under shared skill/component and boss conditions. Flag missing skills, failed feasibility and different execution modes for review. Keep a valid generated result available when the current build cannot qualify for comparison. |
| L4 | Show modeled-equipment and combat evidence gaps beside the results. Provide explicit access to the existing Compare tab for detailed equipment/tree inspection, noting its saved-setting scope. Save the generated XML as a separately named build through a folder/name dialog. An existing filename requires a different name. |

The result screen shows selected-component damage, life, physical maximum hit and repeated-cast mana margin. It identifies the current build as a captured snapshot. Choosing another input clears the old result. Cancelled jobs cannot replace the result of a later job. Switching to another tab keeps polling the active job. Leaving the build requests cancellation.

Windows distribution includes `runtime/BuildMakerWorker.exe`, built with `python -B tools/package_build_maker.py` using PyInstaller in the developer's build environment. The bundled helper was packaged with PyInstaller 6.22.3. The helper launches isolated PoB evaluations with hidden windows, writes progress/results atomically and stops the evaluation process tree on cancellation or timeout. Package the helper together with its matching `src/`, `tools/` and bundled Lua runtime. An embedded source manifest detects an outdated helper. Rebuild it when its Python sources change. Runtime requests and results are kept in the local user-data BuildMaker directory for diagnosis.

To use the desktop workflow, start PoB normally and choose Build Maker from the build list or sidebar. Open a skill or item dropdown and type to search. Choose an optional ascendancy, then Generate build. More options exposes level, mana checks, search limits and an assumed-charge comparison. Review the named boss scenario and the current/generated measurements. Checks and assumptions explains unresolved comparisons and conditions. Inspect changes opens the existing comparison views. Save as new build opens a name/folder dialog, and the saved XML can be opened from the build list. The saved draft's notes retain its equipment and combat evidence limits.

The desktop release checks must cover ordinary launching, skill-first and item-first generation, current-build comparison, a current build with no matching skill, save and reopen, duplicate-name rejection, cancellation, retry, input errors, narrow-window scrolling, and operation with AI/bridge environment and Python search paths absent. Reuse the existing engine regression suite and add focused worker and UI-state tests. Gameplay quality and equipment realization retain the generation design's conditional status.

### Adding references and deciding where to make changes

1. Start each new reference at L1. Reuse an existing L2 candidate when the reference uses the same scaling, mechanics and prerequisites. Add a candidate when it introduces a distinct way to meet the build goal. Carry uncertain interactions forward as hypotheses when they could change a decision.
2. Assign each finding to the layer that owns the rule or assumption and use the narrowest applicable scope. A different affix or support within the same design changes L3 candidate data. A reusable synergy changes the relevant L2 profile. A comparison rule such as patch compatibility belongs in L1. An unmeasured trigger rate belongs in L4. Extend shared code when a finding demonstrates a general rule or capability gap, and express reference-specific values in data and specs.
3. Recheck the downstream decisions that consumed a changed output. An L1 scope change can change which L2 candidates qualify and invalidate their L3 and L4 results. An L2 mechanics or prerequisite change requires rerunning the affected L3 comparisons and revisiting the associated L4 checks. An L3 change requires revisiting L4 conclusions that use that result. When detailed evidence disproves an earlier assumption, correct the layer that owns it and run the affected checks forward again.
4. Record the source, owning layer, changed assumption and affected checks. Run the cheapest checks across the relevant references and reserve detailed verification for cases that could change a recommendation. A shared behavior change also gets regression coverage from another skill or build design.

### Design for generation and recommendation from a request

This section defines development following commit `a699f8037`. The optimizer accepts a complete baseline and either a reviewed generation profile or supplied variants. The request-generation entry point now constructs initial inputs for the bounded scope described below. Broader equipment, mechanism and recommendation-quality work remains in the staged design. Completion of a calculation establishes its configured result.

#### Layer contracts and dependencies

| Layer | Proposed responsibility | Persisted handoff | Change propagation |
| --- | --- | --- | --- |
| L1 | Resolve requested anchors, class flexibility, data version, level, available equipment, target encounter, objectives and constraints. Freeze a supported scope before generation. | A versioned request with stable IDs, explicit assumptions, equipment policy, evaluation scenarios and calculation limits. | An anchor, objective, budget or version change invalidates affected L2 designs and their L3 and L4 results. A change to presentation alone keeps measurements reusable. |
| L2 | Discover mechanisms, assemble initial complete builds, propose alternatives and repair unmet prerequisites. Follow equipment-first and skill/passive-first requests through the same dependency representation. | Complete candidate specs, parent IDs, generator/rule versions, source provenance, design rationale and unresolved dependencies. | A changed interaction or generation rule invalidates candidates using that rule and their dependent measurements. A failed activation prerequisite from L4 reopens the corresponding design. |
| L3 | Validate item construction, compute PoB results, check user guardrails, repair or reject candidates, and rank eligible alternatives under the frozen scope. | Measurements, units, exact conditions, eligibility by check, candidate tradeoffs, replay results and reasons for stopping. | Changed gear, criteria or engine data requires new measurements. A changed ranking preference can reuse compatible measurements. |
| L4 | Assess condition availability and sensitivity of the recommendation to unverified charge, hit, trigger and rotation assumptions. | Evidence tied to build/version/condition, bounds where justified, outstanding tests and recommendation status. | Verified timing updates the corresponding L3 scenario. New activation rules update L2 before downstream recalculation. |

The handoff identity includes request, candidate, tree/game data, engine revision, generator revision, scenario, criteria and evidence revisions. Persist their content digests. A cached PoB result requires matching calculation inputs. Recommendation records also depend on objective and evidence revisions. Preserve historical results with their original inputs so upstream changes can be compared and stale recommendations identified.

#### Request and recommendation contracts

The `recommend` command and `recommend_build` tool share the implemented request-generation interface described below. The full contract in this table includes planned policy extensions. Existing `evaluate`, `optimize`, `screen_ab` and `run_ab` supply the calculation and comparison operations.

| Input | Required meaning |
| --- | --- |
| Anchors | One or more skill, passive or item requirements resolved through current search and anchor review. Record the required effect and item variant when they matter. An item can grant the selected skill or enable a mechanism. |
| Character policy | Level cap, fixed or flexible class/ascendancy, passive-point budget, permitted weapon sets and owned or locked equipment. Class flexibility produces separate legal candidates. |
| Goal and guardrails | Main damage component and units, boss or clear objective, required resistance/Spirit/resource checks, and user-specified survival floors. Describe clear coverage with supported measurements and evidence. |
| Equipment policy | Owned items, a supplied catalog, or modeled items generated from current game-data affixes. Record item-level/tier/rarity restrictions, availability evidence and any price source, currency and timestamp. Missing prices make monetary-budget compliance unknown. |
| Conditions | Explicit opening scenario and relevant active-state scenarios, each with justified assumptions. A sustainable-boss request includes the repeated-cast gate and L4 rotation requirements. |
| Search limits | Seed, maximum PoB evaluations and candidate breadth, plus time or generation bounds. Record defaults when omitted. Spend the limits across distinct designs, repairs and finalist replay. |

If an unspecified input materially changes eligibility or the objective, return the unresolved decision and any useful provisional candidates. Apply reversible defaults where sufficient, including opening conditions and game-data version, and disclose them. A request with an unsupported effect can still receive an isolated PoB draft and a named evidence gap.

Return candidate IDs, specs and PoB share codes together with scope, provenance, damage/defence/resource measurements, unmet checks and important assumptions. Return a small set of alternatives when objectives trade off. Recommendation status describes the actual evidence:

- `draft` means a complete spec exists and still has unmet or unknown required checks.
- `pob_validated` means the required snapshot checks pass and the export reproduces its measurements.
- `conditional_recommendation` means a ranked candidate depends on an unresolved condition that could change the choice or violate a guardrail.
- `recommendation` means the declared goals and guardrails pass and outcome-sensitive conditions have sufficient evidence for that scope.
- `no_feasible_candidate` means the bounded search found none. Include exclusions, unsearched scope and the exhausted limit. It does not establish impossibility.

#### L2 discovery and complete initial builds

Reuse current gem, passive, base and unique searches and the bidirectional interaction records. Extend them with resolved tags, weapon restrictions, grant sources, resource effects and prerequisite relationships. Data adapters expose these facts from the active PoB data. Maintain reviewed records for mechanics whose activation or meaning requires interpretation. A new reference first supplies a hypothesis with provenance, then a reproducible test before it becomes an established reusable rule.

Generate distinct mechanisms using common operations such as direct hit, ailment scaling, conversion, added damage, critical scaling, charge use, triggering and item-granted skills. Resolve each operation's prerequisites through the same representation. Support/tag matches propose experiments. PoB and prerequisite checks determine whether the candidate can proceed. A mechanism outside the supported representation stays visible as a coverage gap.

Build each initial spec in dependency order:

1. Resolve the requested damage source, its component, execution mode and grant. Choose compatible weapon bases and class/ascendancy alternatives.
2. Construct connected passive routes under the allocated point budget. Seed several objectives such as offence, defence and resource efficiency. Include the path cost and mandatory grant nodes. Test alternate routes through PoB rather than relying on keyword weights as the final score.
3. Select an initial legal equipment set from owned items, supplied catalogs or constrained modeled affixes. Reserve capacity for attributes, resistances and the mechanism's enabling items. Recompute conflicts when a required slot or weapon set changes.
4. Add the main skill, compatible supports, resource solutions and necessary enabling skills. Account for gem groups, support-family limits, Spirit and actual source grants.
5. Evaluate the complete spec. Return measured unmet checks to the repair queue. Preserve unsuccessful designs with reasons and proceed to another mechanism within the budget.

The initial-build repair loop must operate before the existing optimizer's eligible-baseline gate. It can pair an invalid damage candidate with a measured repair and must evaluate the complete combination. Keep `optimize`'s existing contract for callers that already supply an eligible baseline. The request orchestrator calls it once initial candidates satisfy the applicable checks.

#### Equipment realization, survival and resources in L3

For generated rare items, track affix IDs, groups, tiers, rolls, item level, base tags, prefix/suffix usage, sockets, runes, corruption and any crafting constraints. Construct item text from those records. Validate mutually exclusive groups and slot restrictions before PoB evaluation. PoB accepting arbitrary item text alone leaves its crafting legality unresolved. Imported or owned items retain their exact text and provenance. Flag any unsupported construction rule.

Treat item legality, availability and price as separate checks. A modeled item can be legal with unknown availability and cost. A budget-constrained recommendation requires evidence for the entire candidate's equipment policy, including required supports, unique variants and upgrades. Imported high-cost gear can supply diagnostic controls while candidate generation follows its declared equipment policy.

Extend the existing feasibility and scenario results with optional survival guardrails supplied by L1. Use PoB's physical and elemental maximum hit, life/energy shield, recovery, mitigation and relevant avoidance outputs where available. Check maximum hit under explicit enemy/hit conditions. Avoidance alone cannot satisfy a required maximum-hit floor. Unknown defence mechanics remain unknown. Pick task-specific floors in L1 and preserve them across candidates and references.

Generalize the current damage/mana tradeoff output to measured damage, survival, resource margin and evidenced cost. Remove a dominated candidate only when another is at least as good on every required comparable dimension and better on at least one. Unknown price, incompatible damage units or different conditions prevent the associated dominance comparison. Filter hard constraints first, then use the user's primary objective to order eligible candidates. Display alternatives when a damage gain consumes defence or resource margin.

Preserve useful offence, defence, resource and prerequisite-repair candidates within explicit per-search limits. Add bounded joint trials for prerequisite-dependent effects, including a modifier that has no standalone gain before another effect is enabled. Record why each branch survived, was rejected or was pruned. Raise exploration breadth when measured diversity collapses and evaluation budget remains. Reaching a limit reports incomplete coverage.

#### L4 conditions, rotation and recommendation confidence

For each enabling condition, record its source, activation, resource supply/consumption, relevant cooldown, target requirements, and which PoB outputs depend on it. Reuse existing Frenzy and scenario controls as the first fixtures for this common condition record.

Measure opening and justified active states separately. Where enough timing and resource data exists, derive a bounded rotation estimate over a declared window. Include setup time and all required skill costs. Do not sum a main projectile, secondary output, triggered effect or clone unless the corresponding same-target hit and cadence evidence supports that sum. A PoB component can remain the primary measured output while total rotation damage is unresolved.

Rank sensitivity determines the next evidence request. If plausible uptime or overlap can reverse the winner, report the candidate conditionally and identify the measurement that resolves the choice. Use measured gameplay records or supported engine facts with their version and provenance. Unsupported mechanics must remain represented in the report's uncertainty and coverage.

#### Implementation sequence and pass gates

| Stage | Deliverable and dependencies | Pass gate |
| --- | --- | --- |
| 1. Request and handoffs | Add request normalization, provenance, stable identities and an orchestration entry point around current search/review/evaluate/optimize. Reuse a complete supplied baseline as an optional starting point. | Skill-first and item-first requests resolve into the same contract. A changed anchor, criterion or data version marks the relevant descendants stale. Existing command and tool callers preserve their behavior. |
| 2. Initial generation | Implement the supported generic mechanisms, complete gear/link/tree construction and pre-optimizer repair. Use current PoB data adapters. | A request containing an anchor and target constraints produces a complete spec without externally prepared baseline, passives or variants. Demonstrate an attack, a spell and an item-first case through the same orchestration. Each result retains unresolved assumptions and exact failure causes. |
| 3. Equipment and multi-objective checks | Add affix construction validation, optional defence guardrails, price/availability evidence and comparable tradeoff reporting. Depends on stages 1 and 2. | Reject an excessive prefix/suffix set and conflicting affix groups. Keep a lower-damage candidate that meets a required survival floor. Unknown price cannot pass a mandatory monetary budget. Generated exports reproduce both feasibility and selected measurements. |
| 4. Conditions and bounded rotation | Implement common condition dependencies, active-state controls and outcome-sensitive evidence prioritization. Depends on stage 3 measurements. | Zero/active charge cases expose supply and consumption evidence. An unsupported overlap/trigger rate produces a conditional result. A measured short rotation includes setup and all required resource costs. |
| 5. Generalization and quality release | Run frozen development regressions and a separate, previously unused benchmark. Publish a compact quality report and all exclusions. | Meet the proposed gates below with comparable budgets and the same generation inputs allowed to the production entry point. A failed gate yields a documented limitation and an upstream layer assignment. |

Stages 1 and 2 form the current implementation unit. Its first bounded generation path is described below. Broader mechanism discovery and class exploration remain within stage 2. Stage 3 establishes whether the resulting build meets the user's practical constraints. Stage 4 limits performance claims to supported conditions. Stage 5 decides which request scopes can be presented as supported recommendations.

#### Implemented first generation

`python -B tools/build_maker.py recommend request.json` and the `recommend_build` tool accept a main `skill` or required unique `item`. Optional inputs include class, ascendancy, component, level, passive budget, criteria, up to three shared scenarios, seed and maximum evaluations. An item-only request discovers a skill through existing reviewed interactions or item grants when it resolves to a unique active gem. Ambiguous and unresolved skills require an explicit skill. Required item text is retained in a compatible slot and the finalist is checked against both item and skill anchors.

The Lua engine supplies current skill facts, bases, classes and reviewed item interactions. Python constructs connected passive routes, modeled equipment, an initial main-gem group and generic attack/spell support trials. It tries balanced and resource routes, repairs measured attribute deficits by reducing the active gem level and repairs elemental resistance deficits through a replacement ring suffix. Every changed complete spec is reevaluated. A valid initial spec enters the existing optimizer when the remaining calculation allowance covers optimization and the finalist replay.

Defaults are level 90, at most 80 ordinary passive points within the unassisted level budget, gem level 14, repeated-cast feasibility, and a level 82 Pinnacle opening at distance 30 without charges. Unspecified ascendancy is None. An ascendancy name resolves its class. Otherwise the class defaults to Ranger for attacks and Sorceress for spells. Seed controls passive-route ties. The initial implementation supports positive direct attack/spell damage with ordinary gems and modeled equipment. A gem-level repair changes the declared candidate spec and retains the failed parent's measured checks.

`max_evaluations` bounds submitted build/scenario evaluations, including baseline repeats, exports and finalist replay. Data discovery has a separate engine startup and is outside that calculation count. Requests accept limits from 8 to 96, default 24. The generator tries at most two routes and three evaluations per route. Support refinement uses one generation of four generic variants. Record every attempted candidate and its parent, and report failure or incomplete refinement when no viable design is found or the remaining allowance cannot cover optimization. These bounds define a draft search with limited coverage.

Results include normalized scope, content digests for source/data/tree/generator, candidate identities, original failures, measurements and PoB share code. Supply the previous result's `identity` as `previous_identity` to report changed layers and their downstream invalidation. Every invocation evaluates its own inputs. Source/data digests conservatively invalidate generation and downstream results when engine files change.

Generated rares have declared numeric modifiers and an item level. Full crafting constraints, cost, availability, defence objectives, unrestricted class/mechanism exploration, passive-anchor requests and total rotation measurement remain pending. Outputs that pass PoB and anchor checks carry `conditional_recommendation` with explicit equipment and combat evidence gaps. A finalist failing a scenario returns `draft`. Exhausted initial designs return `no_feasible_candidate` with attempted specs and failures.

For example, `{"skill":"Ice Shot","ascendancy":"Deadeye","max_evaluations":16}`, `{"skill":"Spark","ascendancy":"Infernalist","max_evaluations":16}` and `{"item":"The Taming","ascendancy":"Deadeye","max_evaluations":16}` exercise attack, spell and item-first generation. Request-only integration tests exercise CLI and MCP entry points, item retention, requirement repair, budget accounting, scope invalidation, export replay and impossible targets. The independent quality benchmark remains outstanding.

The initial request-only checks generated 2,786 Arrow DPS for Ice Shot, 334 Base DPS for Spark and 11,168 Twister DPS for the item-first request. Their modeled repeated-cast mana margins were +38.80, +130.16 and +33.87 per second, using 10, 10 and 11 evaluations. The item-first design first measured 64% elemental resistances, then passed after a ring-suffix repair. Repeating the attack request reproduced its identities and result. Changing its mana criterion marked L1 through L4 invalidated. These checks establish generation and replay for the three requests under their recorded assumptions.

#### Quality benchmark and release criteria

Keep the previous Twister, Entangle, Spark, Titan and Deadeye results as development regressions. Freeze their original scopes. Classify results as draft generation, feasibility, improvement, reference comparability and combat evidence separately.

Before tuning the new generator, freeze at least twelve previously unused requests spanning at least four ascendancies, three damage/execution mechanisms and both entry paths. Include at least three item-first cases. Select the cases with a recorded seed, preserve their exports and data version, and validate references against the same constraints. Freeze the evaluated component and its unit. Public-reference names, complete trees and complete gear sets are hidden from generation for the independent benchmark. A separate reference-assisted mode may use component differences and must report its results independently.

Run the committed implementation as the control where its entry points support the request. For cases that require manual complete specs today, report the control's missing generation capability explicitly. Use identical request constraints and measured calculation limits for comparable generation modes. Distinguish improvements caused by added item power or a higher budget from search improvements.

The following are proposed engineering release targets. They are design choices to review after the first frozen benchmark run, with any revised target recorded before the next evaluation:

| Measure | Proposed gate and reporting |
| --- | --- |
| Generation | Complete specs for all supported cases. At least 10 of the 12 frozen requests produce a candidate passing every mandatory PoB and construction check. Report unsupported cases and all failures in the original denominator. |
| Reproducibility | Every recommended finalist reopens with identical categorical checks and selected numeric outputs within a declared tolerance. Fix seed, inputs and engine/data versions. |
| Relative quality | At least eight eligible matched public comparisons, with candidate median main-component output at least 50% of the eligible reference under equivalent constraints. List every ratio and the lower quartile. Report coverage failures separately. |
| Improvement | Eligible generation modes have median selected-output ratio of at least 1.0 against the frozen control. Retain the old eligible candidate as a fallback when its input remains allowed. Report damage/defence/mana/cost tradeoffs for individual regressions. |
| Evidence honesty | Every outcome-sensitive unresolved runtime condition appears in recommendation status and assumptions. No unsupported total rotation output qualifies as verified. |
| Practical constraints | Every recommendation satisfies declared survival and equipment constraints. Mandatory cost or availability checks with missing evidence prevent full recommendation status. |

Publish generation and eligibility counts, matched-reference coverage, per-case damage and survival/resource measurements, constraint violations, calculation counts, elapsed time and conditional-result counts. Group failure causes by owning layer. A small frozen benchmark establishes support for its tested scope. Expand it and rerun affected cases when adding new mechanisms or widening the recommendation claim.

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

### Candidate generation and regeneration

| Layer | Implementation and acceptance condition |
| --- | --- |
| L1 | Freeze the existing Twister draft, its class, ascendancy, level, allocated tree, gear, jewels, selected component, eligibility criteria, and the original Pinnacle opening and three-stage scenarios. Replay the baseline against the saved benchmark before interpreting deltas. Report generated-build eligibility separately from public-reference coverage. |
| L2 | Store proposed skill-group changes and the PoB observations that justify their refinement in a versioned profile. Generate separate Barrage/Frenzy, direct damage and Frost Wall/Verglas candidates. Record parent and recipe for each new candidate. A second generation must use a measured observation from its parent, such as Barrage repeats or a Frost Wall attribute warning. |
| L3 | Use the existing PoB scenario ranker as the eligibility gate and measure the same damage component for every candidate. Keep the baseline in contention. Rank equivalent legal candidates by their lowest relative damage across the frozen scenarios, then their mean relative damage. The pilot passes when a regenerated candidate is eligible in both scenarios, beats the original in both, and its damage reproduces after exporting and reopening its PoB code. Record rejected candidates and reasons. |
| L4 | Report configured Barrage damage together with a same-build replay with Barrage removed. Retain activation timing, Frenzy generation and retention, and overlap as runtime evidence gaps. A later generalization test must use a skill or item-centered case that was set aside while developing the Twister profile. |

The first search changes gem groups and support links. Equipment, passive allocations and combat settings come from the baseline. Support-gem costs and market availability are outside this pilot. The reported damage is specific to the selected component and scenarios.

Run `python -B tools/build_maker.py optimize request.json` or call `optimize_build` with the complete `baseline` specification, an explicit `selection`, and shared `scenarios`. Pass the same `criteria` as the baseline benchmark. The default is two generations. The result includes per-scenario eligibility, candidate ancestry and trigger evidence, and the verified winner's PoB share code.

The Twister pilot replayed the existing Amazon, Pathfinder, and Ritualist drafts. Five of six generated candidates per draft passed both frozen scenarios. The second-generation Barrage and physical-support candidate improved configured damage by 131.5% to 143.8% across the six comparisons. Removing Barrage from each winner left a measured improvement of 10.2% to 16.1%. The Frost Wall repair removed its Intelligence warning and remained below the baseline in both scenarios.

#### Abyssal Lich Entangle transfer check

| Layer | Acceptance condition |
| --- | --- |
| L1 | Replay the archived Abyssal Lich draft for Pinnacle opening. Preserve equipment, jewels, passive allocations, level and the saved main group. Select Entangle Fissures explicitly. Keep the archived single-cast criteria; use a separate repeated-cast comparison for sustain. |
| L2 | Generate spell, area and critical support candidates from the Entangle profile. Keep Thunderstorm, Accelerated Growth II and Branching Fissures II. A second-generation candidate must trace its support change to a measured negative mana balance in its parent. |
| L3 | Use the same generation, eligibility and ranking code as Twister. Require the regenerated winner to exceed the archived Fissures DPS, restore a non-negative configured mana balance and reproduce its output after reopening the export. Compare Entangle Vines in a separate average-hit measurement. |
| L4 | Revert only Concentrated Area in the selected build and compare damage, area and mana. Leave the effect of radius on actual target coverage, Thunderstorm uptime, overlap and the full rotation's mana use for gameplay checks. |

The archived draft reproduced 10,696.17 Fissures DPS. The second-generation build reached 14,185.83 DPS (+32.6%). Considered Casting alone left a configured repeated-cast deficit of 88.1 mana per second. PoB's deficit triggered a Concentrated Area alternative with a 13.89 mana-per-second surplus. The primary modeled radius fell from 8.0 m to 5.6 m. The reopened recommendation passed the separate repeated-cast check, and its Vines average hit increased from 1,702.46 to 2,035.96. The two damage components are reported independently.

#### Infernalist Spark transfer check

| Layer | Finding and acceptance condition |
| --- | --- |
| L1 | Replay Spark Base on the original 100-level Infernalist builds under the archived Pinnacle opening. Match skill, weapon context and eligibility criteria. The public build's Spirit, gem-slot and passive warnings hold the public A/B verdict. Use its unmodified original and single-change copies for mechanism diagnostics. Freeze the draft's equipment, tree, jewels, level and encounter during regeneration. |
| L2 | Test mana-based damage via Archmage, resistance inversion via Rakiata's Flow and projectile speed via Vilenta's Propulsion as distinct candidates. Keep the public build's investment in gem levels, crit and mana visible in the report. Use a measured mana balance below 20 per second to try a damage combination and an efficiency alternative. Treat 20 as this profile's search trigger and retain the benchmark's original feasibility criteria. |
| L3 | Require the reconstructed baseline to reproduce the original draft. Reuse the scenario ranker and require a second-generation candidate to improve Spark Base DPS, pass the original feasibility gate and reproduce its result after export. Run a separate repeated-cast check and report the measured mana balance of the highest-damage and efficiency candidates. |
| L4 | Disable Archmage and revert resistance inversion separately on the winner to assess dependencies. Keep projectile speed, pierce, repeat hits, enemy resistance variation and full-rotation mana use as encounter evidence. Measure them before extending the Pinnacle result to clear speed or sustained damage in play. |

The public snapshot measured 1,792,842 Spark DPS. Removing its Archmage group yielded 624,043 DPS, removing Rakiata's Flow yielded 649,658 DPS, and normalizing effective Spark level from 37 to 30 yielded 834,177 DPS. Removing both mechanics at effective level 30 still yielded 103,665 DPS. These are hypothetical diagnostic copies of the held reference. They leave the remaining item, tree and configuration differences unresolved.

The archived Build Maker draft reproduced 6,443.63 DPS. The Archmage seed reached 9,780.60 DPS and reduced repeated-cast mana margin from 118.81 to 8.80 per second. This triggered two second-generation candidates. Archmage and Rakiata's Flow reached 18,547.01 DPS (+187.8%) with 8.80 mana per second to spare. The Efficiency II variant reached 16,199.97 DPS (+151.4%) with 132.33 mana per second to spare. The exported highest-damage candidate reproduced its DPS and passed the separate repeated-cast check.

For a separate equipment-and-tree pass, declare the gear tier and passive-point budget first. Measure effective skill level, maximum mana and critical scaling one axis at a time before combining them. Require the combined variant to pass reservation and repeated-cast checks. Preserve the gem-only run as the control for attributing the additional gain.

#### Search explicit equipment and gem variants

For any supported PoB damage component, `optimize` accepts an explicit `metric` and up to twelve `variants`. Each variant has an `id` and `changes` that replace one equipment slot, the complete gem groups, or the complete passive allocation. A passive variant supplies `{"changes":{"passives":[123,456]}}` alongside its ID, using node IDs from the baseline tree version. Candidate item text, gem groups and passive routes come from the request. PoB validates node connectivity, class and ascendancy, and passive point limits in the full build.

| Layer | Shared check |
| --- | --- |
| L1 | Freeze the original report's skill component, execution mode, encounter and feasibility criteria. Record item provenance and keep the gem-only result available beside the equipment trials. |
| L2 | Measure each proposed change independently. Keep the best eligible damage improvement from up to four axes and up to two extra mana alternatives. A mana alternative must improve the balance in at least one scenario and preserve it in the others. Test compatible pairs. With `rounds: 3`, extend eligible pairs that improve damage or mana. The same passive allocation in a different order counts as one candidate. |
| L3 | Use PoB for requirements, eligibility and damage in every shared scenario. Rank by worst relative damage, then mean relative damage, with minimum mana balance as a tiebreaker. Report `damage_mana_tradeoffs` for eligible measured candidates that offer more minimum mana balance as worst-case damage decreases. Record each combination's parents and measured gains. Reopen the winning export and verify damage and mana balance. |
| L4 | Keep hit damage distinct from ailment damage, repeatability and overlap. An item swap can change several affixes, so reserve single-affix or gem-level controls for attributing its effect. |

The Shield Wall check uses a public slot swap, an effective gem-level control and the archived draft's fixed-gear gem trials. An unrelated Spark fixture verifies that the same search can combine eligible improvements in two slots.

In the Shield Wall snapshot, the public shield had 1,626 local Armour and the draft shield had 778. Swapping the draft shield onto the public build reduced average hit from 68,018 to 41,119. Matching the draft's effective gem level of 23 independently yielded 35,768. With draft gear fixed, Physical Mastery raised the draft's hit from 9,097 to 9,953. The explicit search then combined the public shield and weapon on the draft, yielding 26,034 per hit (+186.2%). The combined build met the opening checks and had a negative repeated-cast mana balance. The public-to-draft gear provenance and remaining repeatability checks stay in the report.

#### Cross-axis attack scaling and repeated use

| Layer | Finding and acceptance condition |
| --- | --- |
| L1 | Freeze the archived Deadeye reference and draft. Replay the directly used Spear component at level 82 Pinnacle, distance 30, Frenzy off and the original single-cast gate. Record character and effective gem level separately. Preserve the original sample for the opening verdict. |
| L2 | Compare base weapon, critical scaling, resistance interaction and mana as separate hypotheses. Use single-change reference controls to measure dependencies. Propose passive routes under the same point budget, equipment and gem links as independent inputs to the shared search. Record whether an item is public, a game-data unique or a modeled rare. Check modeled rare affix groups, tiers and prefix/suffix limits against the active data before reporting the build. |
| L3 | Require a regenerated draft to beat the original under the frozen opening gate and reproduce after reopening its export. Keep single-axis and pair results so the report can establish whether a third axis adds damage. Verify the same three-axis search on Infernalist Spark, including a passive input and two equipment slots. |
| L4 | Compare zero and one assumed Frenzy charge on the same builds and report direct and secondary components independently. Check repeated casting under PoB's non-negative mana-balance gate. Record charge acquisition, consumption cadence, target coverage and whole-rotation sustain as gameplay evidence when PoB cannot establish them. |

In the archived Lightning Spear comparison, the public and generated builds had effective gem level 23. Their critical hit chances were 90.27% and 6.20%. On separate copies of the public build, replacing its weapon with the draft weapon while holding effective gem level at 23 reduced average hit from 122,277 to 54,344, removing Rakiata's Flow yielded 45,965, and replacing its gloves yielded 91,272. These interventions include interactions with the remaining gear and tree. Their changes cannot be added. The draft uses its original defensive equipment as the starting budget for regeneration.

The frozen draft reproduced 3,897 damage per Spear hit. The best pair reached 10,742. Adding the third axis reached 11,149 (+186.1% from the draft and +3.8% from the pair). The winner used a modeled physical/critical rare, a critical amulet and reworked links with Rakiata's Flow. Both tested passive routes fell below the draft and had negative repeated-cast mana balance. The winning export reproduced its opening result and passed the repeated-cast gate at +16.88 mana per second. The draft passed at +22.12 and the public snapshot failed at −207.05. The gate measures recovery minus skill cost. The report exposes PoB's leech and on-hit figures separately so their hit-rate assumptions stay visible.

Switching the configured Frenzy charge count from zero to one left the selected Spear and Lightning Bolts per-hit damage unchanged. Report the observed charge count and each component's per-hit output. Establishing split coverage, charge uptime and rotation sustain requires further evidence.

The same search on Infernalist Spark measured 6,444 DPS on the original draft, 7,406 with the two equipment changes and 7,594 after adding a connected passive swap. Its exported winner also reproduced the result.

#### Resource alternatives and requirement repairs

- **L1** Replay the saved Lightning Spear damage winner with the same component, encounter and feasibility criteria. Repeat with the explicit repeated-cast gate when evaluating mana sustain.
- **L2** Keep measured mana improvements even when they have flat or lower damage. For a promising candidate blocked solely by a measured attribute or repeated-cast mana deficit, try up to two additional pairs per search. The paired donor must be eligible, on a different axis and improve the needed quantities enough relative to the baseline. Measure the assembled build in PoB because modifiers can interact.
- **L3** The Lightning Spear check must retain the mana ring and reopen a winner with the same 11,149 hit and a higher mana balance. The Spark check must combine an offensive wand with a damage-neutral regeneration ring, preserve the wand's opening DPS and increase the mana balance. Report damage and minimum mana of eligible alternatives at the chosen feasibility gate.
- **L4** Treat mana balance as the modeled recovery minus cost of the selected skill. Charge cadence, leech uptime and the full rotation require separate evidence.

In the Lightning Spear replay, the mana ring kept the damage winner at 11,149 damage per hit and raised its mana balance from +16.88 to +24.28 per second. The efficiency links and ring reached +60.43 per second at 10,613 damage per hit. A separate gear trial measured an Intelligence requirement of 90 against 77 available. An eligible belt variant supplied enough Intelligence for the assembled build to pass in PoB. The Spark wand held 7,011 DPS with and without the mana ring. Adding the ring raised the balance from +118.81 to +133.61 per second.

#### Example handoffs

- **The Taming as the required item.** L1 resolves the variant with all three elemental-ground effects. L2 proposes Twister and records Trinity as a separate conditional scaling candidate. L3 isolates the ring with manual ground flags off and Resonance held fixed, then measures Resonance while keeping the ring equipped. L4 checks whether the build can maintain enough Resonance or other conditional effects for the recommendation.
- **Hollow Form as the required skill.** L1 resolves its actual Martial Artist grant. L2 restricts the search to eligible socketed attacks and finds charge-generation alternatives. L3 holds the selected attack component and boss conditions constant when comparing charge candidates and their mana requirements. L4 measures charge availability and image cadence if those values could change the recommendation.

#### Development order and pass conditions

1. **Shared scope and discovery.** Reuse the planned granted-skill and linked-attack screening. Add an item review entry point alongside `review_build_skill`, backed by the same versioned interaction records. The Taming must surface Twister and its elemental-ground prerequisites. Starting from Twister must surface The Taming through the same interaction. An unresolved item variant or an unmodeled modifier must retain its uncertainty in the review.
2. **Controlled comparison and ranking.** Reuse `compare_builds`, `compare_build_scenarios` and `criteria` for the initial implementation. Test The Taming equipped and replaced with manual ground flags off, keeping the selected Twister component and encounter constant. A skill-granting item gets a fixture in which removing the item invalidates the skill selection and only equipped variants qualify for ranking. Entangle and Hollow Form fixtures cover skill/passive discovery, and a higher-DPS candidate that fails a required mana or resistance target stays outside the recommended results.
3. **Evidence and reruns.** Add a fixture where an unmeasured condition can change which candidate ranks first. The report must request the relevant L4 measurement and retain the L3 numbers as conditional. Change one interaction or scenario input and verify that dependent results are recalculated under the updated conditions. Keep Spark, Twister and Entangle regression coverage.

### A/B benchmarks against public builds

#### Match the skill's execution and resource requirements

| Layer | Shared check |
| --- | --- |
| L1 | Record how PoB executes the selected damage component. Direct, totem, trap, mine, minion and triggered flags come from the calculated skill. Different execution modes hold the A/B verdict while preserving the diagnostic values. |
| L2 | Test mechanics with a compatible delivery method. Measure equipment, links or level changes separately when attributing a gap. For a delivery control, reserve the same socket on both sides before inserting the delivery gem. |
| L3 | Surface the selected skill's Runic Ward pool and cost as a named feasibility check whenever PoB reports a positive Ward cost. Keep other PoB warnings visible. Report Ward separately from the mana checks and preserve the frozen encounter and resistance criteria. |
| L4 | Verify placement or trigger cadence, actual hits, and sustained resource supply before making rotation claims. |

Use an unrelated skill to verify that a direct-versus-totem match is held even when both builds meet their resource checks. Recheck the existing cohort after changing the comparison gate.

Use the public leaderboard and character export controls to collect inputs. The benchmark runs locally on supplied inputs. A group is a recorded league and a combination of ascendancy, item and main-skill filters. Use one group per ascendancy for the first pass. An item or skill benchmark can define narrower groups.

| Layer | Automated step | Review only when needed |
| --- | --- | --- |
| L1 | Freeze the supplied ordered pools, use a recorded seed to draw one from the first ten ranks by default, and match each submitted PoB export to its selected URL. | Supply public list rows and export only the selected build. Record missing exports and empty pools without redraws. |
| L2 | Check the reference's saved primary skill against the frozen skill filter. Identify the requested damage component and verify required grants and anchors. | Review cases where the site lists the target skill as a secondary skill. Choose a common component and required item variant for new groups. |
| L3 | Normalize scenarios, resolve the enabled skill source and weapon set using PoB, and check feasibility before calculating deltas and leaders. Record selection evidence and concurrent scope and feasibility issues. | Review ambiguous sources without a saved selection, missing or incompatible grants, and unmet build requirements. |
| L4 | Collect declared evidence gaps and flag scenario-dependent changes in the leader. Group repeated issues across scenarios in one review queue. | Review the queue and measure only runtime assumptions that could change a conclusion. |

An A/B result is a benchmark between two build snapshots. A single upper-ranked draw per group supports mechanism discovery. It does not estimate the performance of a whole ascendancy or attribute the full damage difference to one item. Use a controlled variant or more samples for those claims.

**Step 1 — Sample.** Pass the ordered list rows to the `sample_ab` command or `sample_build_ab` tool. This example uses a placeholder character URL.

```json
{
  "seed": 42,
  "top_n": 10,
  "groups": [{
    "id": "gemling-twister",
    "league": "forbiddenrites",
    "order": "level descending",
    "filters": {"ascendancy": "Gemling Legionnaire", "skill": "Twister"},
    "candidates": [{
      "rank": 1,
      "url": "https://poe.ninja/poe2/builds/forbiddenrites/character/Account-0000/Character"
    }]
  }]
}
```

**Step 2 — Compare.** Pass the saved result as `sample` to `run_ab` or `run_build_ab`. Supply `pairs` keyed by group ID. Each pair accepts `reference` with the drawn public `url` and original `base_code`, `build` with a `base_code` or `spec`, and a shared `selection` with `skill_id`. The engine selects the component automatically when there is only one. For a skill with several components, use the corresponding label from `review_build_skill`. The local CLI also accepts PoB XML. Use the existing `scenarios`, `optimization` and `criteria` fields for explicit conditions and required modifiers. Omit unfinished pairs to process the others. The saved draw remains reproducible when the missing inputs arrive.

With the local CLI, either side may use `base_code_file` in place of an inline export. Save the selected character's public PoB code as a text file and use a path relative to the comparison request.

```powershell
python -B tools/build_maker.py sample_ab ab-groups.json
python -B tools/build_maker.py run_ab ab-pairs.json
```

The default metric is `AverageDamage`. Set `optimization.metric` to `TotalDPS` or `CombinedDPS` for the relevant damage-per-second output. A component displayed as average hit cannot be ranked as combined DPS. Read the compact `review_queue` first, then load full PoB rows with `include_details: true` only when needed. The default materiality threshold is 10% and can be changed with `review_threshold_percent`. Scope mismatches, failed feasibility and unresolved sources remain visible with no winner for that scenario. Use different league or build-version groups separately. The tool checks the supplied URL and PoB data, and provenance of a manually copied export depends on the person collecting it.

#### Forbidden Rites benchmark follow-up

| Layer | Cause found in the ten-build run | Plan and acceptance condition |
| --- | --- | --- |
| L1 | The frozen draw and imports succeeded for all ten. Public skill filters admitted builds whose saved main skill differed. | Keep the seed, order, selected URLs, original exports, counterparts and scenario inputs for reruns. Record the public filter separately from the PoB selection. |
| L2 | Five references saved a different main skill. Ice Shot also appeared in Mirage groups, and Whirling Assault was a linked attack in the Hollow Form group. | Surface the saved-main mismatch even when feasibility also fails. Preserve the exact requested component and validate the real granting node, item or gem. |
| L3 | Spirit Walker and Deadeye had ambiguous Ice Shot groups. Martial Artist's set 2 was incompatible with Whirling Assault. Nine groups had at least one feasibility failure after these sources were resolved. | Prefer the enabled saved main skill or a unique match in its group on the current set, then the only compatible source on that set. Probe the alternate set when the current set has no compatible source. Verify the actual source, component and set in PoB and log the selection. Keep unresolved ties in review. The same ten pairs must return both measurements where the engine can evaluate the source. Preserve the original exports and rank only rows satisfying the existing scope and feasibility checks. |
| L4 | The configured snapshots left rotation, overlap and charge uptime unmeasured. | Keep these runtime assumptions in the evidence review. Use measured uptime or hit counts before making a sustained-damage claim. |

The rerun of the frozen sample (`2026-11-16:forbiddenrites:10`) increased paired measurements from 7/10 builds and 11/14 scenarios to 10/10 builds and 14/14 scenarios. Spirit Walker and Deadeye used the saved Ice Shot Arrow source. Martial Artist used Whirling Assault linked through Hollow Form on set 1, while the imported primary selection remained Rend on set 2. The measured rows from the initial run reproduced exactly. Nine references failed the existing feasibility checks and five had a saved-main mismatch, with four in both groups. All ten therefore stayed outside the ranking.

#### Feasibility audit

| Layer | Automated step and acceptance condition |
| --- | --- |
| L1 | Capture feasibility when PoB first opens each submitted snapshot and again after reloading the prepared XML. Flag a problem introduced on reload separately. Recount gem groups and lineage support assignments after PoB reconciles granted and stale groups. A reconciled-away group must contribute zero slots, and a real tenth socketed group must still exceed a nine-slot budget. |
| L2 | Use the original export and preserve the main-skill scope check. The submitted snapshot establishes which requirements fail in PoB. If the exporter omitted gameplay toggles or group weapon assignments, require source evidence before changing skill enablement, reservations, equipment or passive allocations. |
| L3 | Record checks and warning history before and after applying shared scenario settings and then after selecting the requested skill and weapon set. Elemental resistance penalty is shared, defaults to the existing endgame value, and cannot be overridden on one side. A fixture with a saved campaign penalty must expose the change under endgame normalization. Keep unused weapon-set points visible as information and retain blocking status for overallocated points and other requirements. |
| L4 | Preserve declared runtime checks even for held scenarios. Confirm conditional resistances, reservation usage and skill uptime with gameplay evidence before attributing saved-snapshot deficits to the live character. |

The compact `feasibility_diagnostics` reports when each check or warning first appeared and how it changed. Use `include_details: true` for the full checks at each stage. In the same ten-build sample, all eight resistance shortfalls and four negative Spirit results were already present when PoB opened A and their values stayed the same through all stages. No final blocking warning first appeared on reload, scenario normalization or skill selection. Recounting removed one falsely counted group in each of Pathfinder, Spirit Walker, Deadeye, Martial Artist and Stormweaver. Each still exceeded its slot limit. Martial Artist's Wind Dancer Dexterity warning cleared on weapon set 1, and its unused set-2 points are informational. All 14 paired damage measurements reproduced and all ten pairs remained ineligible for a winner.

#### Screen before drawing a new sample

Use `screen_ab` with the ranked `groups`, a `seed`, `top_n`, and a `count`. Supply original exports in `exports` keyed by normalized character URL and a `templates` entry for each group with the Build Maker `build`, shared `selection`, and any scenarios, criteria and optimization options. Use `exclude_urls` to retain the earlier references as a separate baseline. Each group requires a main-skill filter.

Run `python -B tools/build_maker.py screen_ab screening.json` to produce the screening report.

The engine screens A alone with the same encounter, skill/component, anchors and feasibility criteria used in the A/B comparison. It records the saved main skill, scenario failures, individual checks and PoB warnings. Missing exports and baseline exclusions have their own statuses. A reference must pass every configured scenario to enter the draw. The draw orders distinct eligible URLs by a seeded hash across the screened rank bands and takes up to the requested count without replacement. The report retains the complete pool and embeds a `benchmark_request` for `run_ab`. Keep input and output request files beside the exports so relative paths resolve. If the eligible pool is smaller than requested, record the shortfall and preserve the criteria when expanding the ranked pool.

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

To rank candidates, pass `optimization` alongside the scenario request. Damage metrics require a shared skill and use a common component. Specify the component if the skill has multiple stat sets. The following fields rank supplied builds by Twister damage while preserving the required The Taming effect.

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
