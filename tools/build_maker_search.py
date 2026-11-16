"""Generate and refine legal PoB candidates in frozen scenarios."""

import json
import math
from copy import deepcopy

from build_maker_profiles import PROFILES, gem


def edit_skills(skills, edits):
    groups = deepcopy(skills)
    for operation, target, *args in edits:
        if operation == "add_group":
            if any(group[0]["id"] == target[0]["id"] for group in groups):
                return None
            groups.append(deepcopy(list(target)))
            continue
        group = next((group for group in groups if group[0]["id"] == gem(target)["id"]), None)
        if group is None:
            return None
        if operation == "replace_active":
            group[0] = deepcopy(args[0])
        elif operation == "replace_support":
            old, new = args
            pos = next((i for i, entry in enumerate(group[1:], 1) if entry["id"] == gem(old)["id"]), None)
            if pos is None or any(entry["id"] == new["id"] for entry in group):
                return None
            group[pos] = deepcopy(new)
        elif operation == "remove_group":
            groups.remove(group)
        else:
            raise ValueError(f"Unknown profile edit: {operation}")
    return groups


def observations(rule, candidate):
    rows = candidate["scenarios"]
    if "stat_min" in rule and candidate["eligible"]:
        stat, minimum = rule["stat_min"]
        return [{"scenario": row["name"], "stat": stat, "value": row["stats"][stat]}
                for row in rows if row["stats"].get(stat, 0) >= minimum]
    if "warning" in rule:
        return [{"scenario": row["name"], "warning": warning}
                for row in rows for warning in row["warnings"] if rule["warning"] in warning]
    if "mana_balance_below" in rule:
        return [{"scenario": row["name"], "stat": "mana_balance", "value": row["mana_balance"]}
                for row in rows if row["mana_balance"] is not None and row["mana_balance"] < rule["mana_balance_below"]]
    return []


def read_measurements(report, metric):
    measured = {}
    for scene in report["scenarios"]:
        exclusions = {row["name"]: row["reason"] for row in scene["ranking"]["excluded"]}
        for row in scene["builds"]:
            name = row["name"]
            result = row.get("result", {})
            stats = result.get("stats", {})
            selection = result.get("skill_selection") or {}
            reason = exclusions.get(name)
            if not reason and metric == "CombinedDPS" and selection.get("damage_display") == "average_hit":
                reason = "combined_damage_is_average_hit"
            if not reason and stats.get(metric, 0) <= 0:
                reason = "non_positive_damage"
            measured.setdefault(name, []).append({
                "name": scene["name"], "value": stats.get(metric), "stats": stats,
                "eligible": reason is None, "reason": reason, "error": row.get("error"),
                "warnings": result.get("warnings", []),
                "failed_checks": {key: check for key, check in result.get("feasibility", {}).get("checks", {}).items()
                                  if check["status"] in {"unmet", "unknown"}},
                "mana_balance": result.get("feasibility", {}).get("repeated_cast_mana_balance"),
            })
    return measured


def optimize(arguments, run_request):
    allowed = {"baseline", "scenarios", "criteria", "selection", "rounds"}
    if not isinstance(arguments, dict) or set(arguments) - allowed:
        raise ValueError("Supply baseline, scenarios, selection and optional criteria and rounds.")
    baseline = arguments.get("baseline")
    selection = arguments.get("selection")
    scenarios = arguments.get("scenarios")
    rounds = arguments.get("rounds", 2)
    required = {"tree_version", "class", "ascendancy", "level", "passives", "skills", "equipment"}
    if not isinstance(baseline, dict) or not required <= baseline.keys():
        raise ValueError("Candidate generation needs a complete baseline specification with an explicit tree version.")
    if not isinstance(baseline["tree_version"], str):
        raise ValueError("Tree version must be text.")
    skills = baseline["skills"]
    if not isinstance(skills, list) or not skills or any(
        not isinstance(group, list) or not group or any(
            not isinstance(entry, dict) or not isinstance(entry.get("id"), str) for entry in group
        ) for group in skills
    ):
        raise ValueError("Supply non-empty gem groups with explicit gem IDs.")
    if not isinstance(selection, dict) or not all(isinstance(selection.get(key), str) and selection[key]
                                                  for key in ("skill_id", "component")):
        raise ValueError("Supply an explicit skill ID and damage component.")
    if not isinstance(scenarios, list) or not 1 <= len(scenarios) <= 6 or any(
        not isinstance(scene, dict) or "overrides" in scene for scene in scenarios
    ):
        raise ValueError("Supply one to six shared scenarios without build-specific overrides.")
    if type(rounds) is not int or not 1 <= rounds <= 3:
        raise ValueError("Round count must be an integer between 1 and 3.")
    profile = PROFILES.get((baseline["tree_version"], selection["skill_id"]))
    if not profile:
        raise ValueError("No candidate-generation profile for this tree version and skill.")
    main_group = baseline.get("main_group", 1)
    if type(main_group) is not int or not 1 <= main_group <= len(skills):
        raise ValueError("The baseline main group must point to a supplied skill group.")
    if sum(group[0]["id"] == profile["active_gem"] for group in skills) != 1:
        raise ValueError("The baseline must have one skill group for the profile's active gem.")

    metric = profile["metrics"].get(selection["component"])
    if not metric:
        raise ValueError("The selected component is not supported by this candidate-generation profile.")
    shared = {"selection": selection, "scenarios": scenarios, "optimization": {
        "metric": metric, "anchors": [{"kind": "skill", "id": selection["skill_id"]}],
    }}
    if "criteria" in arguments:
        shared["criteria"] = arguments["criteria"]
    specs = {"baseline": baseline}
    records = {"baseline": {"id": "baseline", "round": 0}}
    fingerprints = {json.dumps(baseline["skills"], sort_keys=True)}
    baseline_values = None

    def compare(builds):
        return read_measurements(run_request("compare_scenarios", {**shared, "builds": builds}), metric)

    def evaluate(ids):
        nonlocal baseline_values
        batch_size = min(5, 24 // len(scenarios) - 1)
        for offset in range(0, len(ids), batch_size):
            batch = ["baseline", *ids[offset:offset + batch_size]]
            measured = compare([{"name": key, "spec": specs[key]} for key in batch])
            base = measured["baseline"]
            if not all(row["eligible"] for row in base):
                raise ValueError(f"Baseline must be eligible in every scenario: {json.dumps(base)}")
            values = [row["value"] for row in base]
            if baseline_values is not None and values != baseline_values:
                raise RuntimeError("The baseline changed across PoB evaluation batches.")
            baseline_values = values
            for key in batch:
                rows = measured[key]
                record = records[key]
                record.update(scenarios=rows, eligible=all(row["eligible"] for row in rows))
                if record["eligible"]:
                    ratios = [row["value"] / value for row, value in zip(rows, values)]
                    record["score"] = {"worst_ratio": min(ratios), "mean_ratio": math.fsum(ratios) / len(ratios)}

    def propose(parent, rule, evidence, round_number):
        skills = edit_skills(specs[parent]["skills"], rule["edits"])
        if skills is None:
            return None
        fingerprint = json.dumps(skills, sort_keys=True)
        if fingerprint in fingerprints:
            return None
        fingerprints.add(fingerprint)
        key = f"{parent}/{rule['id']}"
        specs[key] = {**specs[parent], "skills": skills}
        records[key] = {"id": key, "parent": parent, "recipe": rule["id"], "round": round_number,
                        "trigger_evidence": evidence}
        return key

    frontier = [key for rule in profile["seeds"] if (key := propose("baseline", rule, [], 1))]
    if not frontier:
        raise ValueError("The profile does not add a new candidate to this baseline.")
    for round_number in range(1, rounds + 1):
        evaluate(frontier)
        if round_number == rounds:
            break
        next_frontier = []
        for parent in frontier:
            for rule in profile["refinements"]:
                evidence = observations(rule, records[parent])
                if evidence and (key := propose(parent, rule, evidence, round_number + 1)):
                    next_frontier.append(key)
        if not next_frontier:
            break
        frontier = next_frontier

    winner = max((row for row in records.values() if row["eligible"]),
                 key=lambda row: (row["score"]["worst_ratio"], row["score"]["mean_ratio"]))
    winner_spec = specs[winner["id"]]
    export = run_request("evaluate", {"spec": winner_spec})
    replay_builds = [{"name": "baseline", "spec": baseline}, {"name": "reopened", "base_code": export["share_code"]}]
    controls = []
    for rule in profile.get("conditional_controls", ()):
        if "stat_min" in rule and not observations(rule, winner):
            continue
        groups = edit_skills(winner_spec["skills"], rule["edits"])
        if groups is not None:
            controls.append(rule)
            main_gem = winner_spec["skills"][main_group - 1][0]["id"]
            control_group = next((index for index, group in enumerate(groups, 1) if group[0]["id"] == main_gem), None)
            if control_group is None:
                control_group = next(index for index, group in enumerate(groups, 1)
                                     if group[0]["id"] == profile["active_gem"])
            control_spec = {**winner_spec, "skills": groups, "main_group": control_group}
            replay_builds.append({"name": rule["id"], "spec": control_spec})
    replay = compare(replay_builds)
    if not all(reopened["eligible"] and math.isclose(reopened["value"], original["value"], rel_tol=1e-9)
               for reopened, original in zip(replay["reopened"], winner["scenarios"])):
        raise RuntimeError("The selected build did not reproduce after reopening its PoB code.")
    return {
        "tree_version": baseline["tree_version"], "selection": selection, "metric": metric,
        "criteria": shared.get("criteria"), "scenarios": scenarios, "candidates": list(records.values()),
        "status": "conditional" if controls or any(scene.get("runtime_checks") for scene in scenarios) else "configured",
        "winner": winner["id"], "winner_spec": winner_spec, "share_code": export["share_code"],
        "reopened": replay["reopened"],
        "controls": [{"id": rule["id"], "scenarios": replay[rule["id"]], "runtime_checks": rule["runtime_checks"]}
                     for rule in controls],
    }
