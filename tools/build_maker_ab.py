"""Sample public build lists and compare selected PoB exports offline."""

import hashlib
import json
import math
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse


def require(condition, message):
    if not condition:
        raise ValueError(message)


def fields(value, allowed, label):
    require(isinstance(value, dict), f"{label} must be an object.")
    for key in value:
        require(key in allowed, f"Unknown {label} field: {key}.")
    return value


def label(value, name):
    require(isinstance(value, str) and value.strip(), f"{name} must be non-empty text.")
    return value


def character_url(value, league):
    value = label(value, "Character URL")
    url = urlparse(value)
    path = url.path.rstrip("/").split("/")
    require(url.scheme == "https" and url.netloc == "poe.ninja"
            and len(path) == 7 and path[1:5] == ["poe2", "builds", league, "character"]
            and all(path[5:]), f"Expected a public poe.ninja character URL for {league}.")
    return url._replace(path=url.path.rstrip("/"), params="", query="", fragment="").geturl()


def group_scope(group):
    league = label(group.get("league"), "League")
    filters = fields(group.get("filters"), {"ascendancy", "item", "skill"}, "filter")
    require(filters, "Each group needs an ascendancy, item or skill filter.")
    for key, value in filters.items():
        label(value, key)
    return label(group.get("id"), "Group ID"), league, filters


def sample(arguments):
    fields(arguments, {"seed", "top_n", "groups"}, "sample")
    seed = arguments.get("seed")
    require(type(seed) is int or isinstance(seed, str) and seed.strip(), "Supply an integer or an explicit text seed.")
    top_n = arguments.get("top_n", 10)
    require(type(top_n) is int and top_n > 0, "top_n must be a positive integer.")
    groups = arguments.get("groups")
    require(isinstance(groups, list) and groups, "Supply at least one candidate group.")
    ids, sampled = set(), []
    for group in groups:
        fields(group, {"id", "league", "filters", "order", "candidates"}, "group")
        group_id, league, filters = group_scope(group)
        require(group_id not in ids, f"Duplicate group ID: {group_id}.")
        ids.add(group_id)
        order = label(group.get("order"), "List ordering")
        candidates = group.get("candidates")
        require(isinstance(candidates, list), f"{group_id} candidates must be a list.")
        pool, urls = [], set()
        for candidate in candidates:
            fields(candidate, {"rank", "url", "name"}, "candidate")
            url = character_url(candidate.get("url"), league)
            rank = candidate.get("rank")
            require(type(rank) is int and rank > 0, "Candidate rank must be a positive integer.")
            require(url not in urls, f"Duplicate character in {group_id}: {url}")
            urls.add(url)
            if "name" in candidate:
                label(candidate["name"], "Character name")
            if rank <= top_n:
                pool.append({**candidate, "url": url})
        pool.sort(key=lambda candidate: (candidate["rank"], candidate["url"]))

        def draw(candidate):
            payload = json.dumps([seed, group_id, league, candidate["url"]], ensure_ascii=False)
            return hashlib.sha256(payload.encode("utf-8")).digest()

        sampled.append({"id": group_id, "league": league, "filters": filters, "order": order, "pool": pool,
                        "selected": min(pool, key=draw) if pool else None})
    return {"method": "seeded_sha256", "seed": seed, "top_n": top_n, "groups": sampled}


def engine_input(build, side, read_export):
    allowed = {"base_code", "base_xml", "spec", "url"}
    if read_export:
        allowed.add("base_code_file")
    fields(build, allowed, side)
    result = {key: value for key, value in build.items() if key not in {"url", "base_code_file"}}
    if "base_code_file" in build:
        require("base_code" not in result and "base_xml" not in result,
                "A local export file cannot be combined with another PoB export.")
        result["base_code"] = read_export(label(build["base_code_file"], "Local export file"))
    if side == "reference":
        require(("base_code" in result) != ("base_xml" in result) and "spec" not in result,
                "Reference requires the selected character's original PoB export.")
    require(result, f"Supply a PoB export or specification for {side}.")
    return result


def feasibility_diagnostics(evidence):
    phases = ("saved", "reloaded", "scenario", "evaluated")
    if any(phase not in evidence for phase in phases):
        return None
    checks, warnings = {}, {}
    for name in ("Fire_resistance", "Cold_resistance", "Lightning_resistance", "Chaos_resistance",
                 "spirit", "mana_pool", "mana_sustain", "ward_pool"):
        history = {phase: evidence[phase]["checks"][name] for phase in phases}
        problems = [phase for phase, check in history.items() if check["status"] in {"unmet", "unknown"}]
        if problems:
            checks[name] = {"first_observed": problems[0], "history": history}
    for phase in phases:
        info = evidence[phase]["informational_warnings"]
        for warning in evidence[phase]["warnings"]:
            entry = warnings.setdefault(warning, {
                "first_observed": phase, "phases": [],
                "severity": "informational" if warning in info else "blocking",
            })
            entry["phases"].append(phase)
    return {
        "checks": checks,
        "warnings": warnings,
        "context": {phase: {key: evidence[phase][key] for key in ("weapon_set", "resistance_penalty")}
                    for phase in phases},
    }


def summarize_side(row, metric):
    if "error" in row:
        return {"error": row["error"]}
    result = row["result"]
    feasibility = result["feasibility"]
    return {
        "value": result["stats"].get(metric),
        "level": result["level"],
        "ascendancy": result["ascendancy"],
        "original_skill": row.get("original_main_skill"),
        "selection": result.get("skill_selection"),
        "selection_resolution": row.get("selection_resolution"),
        "warnings": result["warnings"],
        "feasibility": feasibility["status"],
        "feasibility_diagnostics": feasibility_diagnostics(row.get("feasibility_evidence", {})),
        "failed_checks": {key: check for key, check in feasibility["checks"].items()
                          if check["status"] in {"unmet", "unknown"}},
        "resource_pools": {key: feasibility["checks"][key] for key in ("ward_pool",)
                           if feasibility["checks"][key]["status"] != "not_applicable"},
        "mana_balance": feasibility.get("repeated_cast_mana_balance"),
        "physical_max_hit": result["stats"].get("PhysicalMaximumHitTaken"),
        "anchor_checks": result.get("anchor_checks", []),
    }


def change_outline(report):
    changes = next((row["changes"] for row in report.get("reference_changes", []) if row["name"] == "B"), {})

    def first_line(value):
        return value.splitlines()[0] if value else None

    outline = {}
    for kind, rows in changes.items():
        if rows:
            outline[kind] = {"count": len(rows), "examples": [
                {"id": row["id"], "A": first_line(row.get("before")), "B": first_line(row.get("after"))}
                for row in rows[:3]
            ]}
    return outline


def scenario_arguments(group, pair):
    selection = fields(pair.get("selection"), {"skill_id", "component"}, "selection")
    label(selection.get("skill_id"), "skill_id")
    if "component" in selection:
        label(selection["component"], "component")
    objective = fields(pair.get("optimization", {}), {"anchors", "metric"}, "optimization")
    metric = objective.get("metric", "AverageDamage")
    require(metric in ("CombinedDPS", "TotalDPS", "AverageDamage"), "A/B metric must measure the selected damage component.")
    anchors = objective.get("anchors", [])
    require(isinstance(anchors, list), "Optimization anchors must be a list.")
    anchors = [{"kind": "skill", "id": selection["skill_id"]}, *anchors]
    item = group["filters"].get("item")
    if item and not any(isinstance(anchor, dict) and anchor.get("kind") == "item" and anchor.get("id") == item
                        for anchor in anchors):
        anchors.append({"kind": "item", "id": item})
    scenarios = pair.get("scenarios", [{"name": "Pinnacle defaults", "config": {"enemyIsBoss": "Pinnacle", "enemyLevel": 82}}])
    return {
        "selection": selection, "scenarios": scenarios, "optimization": {"anchors": anchors, "metric": metric},
        "resolve_selection": True,
        "audit_feasibility": True,
        **({"criteria": pair["criteria"]} if "criteria" in pair else {}),
    }


def eligibility_reasons(group, side, result, metric, ranking):
    if "error" in result:
        return ["evaluation_error"]
    reasons = [row["reason"] for row in ranking["excluded"] if row["name"] == side]
    expected = group["filters"].get("ascendancy")
    if expected and result["ascendancy"] != expected:
        reasons.append("ascendancy_mismatch")
    if side == "A" and group["filters"].get("skill") and result["original_skill"] != group["filters"]["skill"]:
        reasons.append("reference_main_skill_mismatch")
    if metric == "CombinedDPS" and (result["selection"] or {}).get("damage_display") == "average_hit":
        reasons.append("combined_damage_is_average_hit")
    if result["value"] is not None and result["value"] <= 0:
        reasons.append("no_positive_damage_measurement")
    return reasons


def compare_pair(group, pair, run_request, threshold, read_export):
    fields(pair, {"reference", "build", "selection", "optimization", "criteria", "scenarios"}, "pair")
    ref, build = pair.get("reference"), pair.get("build")
    require(isinstance(ref, dict) and character_url(ref.get("url"), group["league"]) == group["selected"]["url"],
            "Reference URL does not match the seeded draw.")
    reference = engine_input(ref, "reference", read_export)
    build = engine_input(build, "build", read_export)
    arguments = scenario_arguments(group, pair)
    metric = arguments["optimization"]["metric"]
    report = run_request("compare_scenarios", {
        **arguments, "builds": [{"name": "A", **reference}, {"name": "B", **build}],
    })
    review, summaries, leaders = [], [], set()
    for scene in report["scenarios"]:
        a, b = (summarize_side(row, metric) for row in scene["builds"])
        excluded = False
        for side, result in (("A", a), ("B", b)):
            if result.get("error"):
                excluded = True
                review.append({"issue": "evaluation_error", "side": side, "scenario": scene["name"], "detail": result["error"]})
                continue
            for reason in eligibility_reasons(group, side, result, metric, scene["ranking"]):
                excluded = True
                review.append({"issue": reason, "side": side, "scenario": scene["name"],
                               "warnings": result["warnings"],
                               "failed_checks": result["failed_checks"],
                               "anchors": [c for c in result["anchor_checks"] if c["source"]["status"] != "available"]})
        a_modes = (a.get("selection") or {}).get("execution_modes")
        b_modes = (b.get("selection") or {}).get("execution_modes")
        if a_modes and b_modes and a_modes != b_modes:
            excluded = True
            review.append({"issue": "skill_execution_mismatch", "scenario": scene["name"],
                           "execution_modes": {"A": a_modes, "B": b_modes}})
        summary = {"name": scene["name"], "unit": scene["ranking"]["unit"], "A": a, "B": b,
                   "status": "not_comparable" if excluded else scene["ranking"]["status"]}
        if scene["ranking"].get("runtime_checks"):
            summary["runtime_checks"] = scene["ranking"]["runtime_checks"]
        if not excluded:
            delta = b["value"] - a["value"]
            percent = 100 * delta / abs(a["value"]) if a["value"] else None
            leader = "B" if delta > 0 else "A" if delta < 0 else "tie"
            leaders.add(leader)
            summary.update(delta=delta, delta_percent=percent, leader=leader, level_delta=b["level"] - a["level"])
            if (percent is None and delta != 0) or (percent is not None and abs(percent) >= threshold):
                review.append({"issue": "material_damage_delta", "scenario": scene["name"], "delta_percent": percent})
            if scene["ranking"].get("runtime_checks"):
                review.append({"issue": "runtime_evidence_needed", "scenario": scene["name"],
                               "checks": scene["ranking"]["runtime_checks"]})
        summaries.append(summary)
    if "A" in leaders and "B" in leaders:
        review.append({"issue": "leader_changes_by_scenario"})
    result = {"status": "completed", "tree_version": report["tree_version"], "metric": metric,
              "scenarios": summaries}
    if any(issue["issue"] in {"material_damage_delta", "leader_changes_by_scenario"} for issue in review):
        result["changes"] = change_outline(report)
    return result, review, report


def combine_review_issues(issues):
    grouped = {}
    for issue in issues:
        scenario = issue.get("scenario")
        summary = {key: value for key, value in issue.items() if key != "scenario"}
        key = json.dumps(summary, ensure_ascii=False, sort_keys=True)
        saved = grouped.setdefault(key, summary)
        if scenario is not None:
            saved.setdefault("scenarios", []).append(scenario)
    return list(grouped.values())


def screen_candidate(group, candidate, export, arguments, run_request, read_export):
    row = {"group": group["id"], "expected_main_skill": group["filters"]["skill"], **candidate}
    if export is None:
        return {**row, "status": "unavailable", "reasons": ["missing_export"]}
    try:
        reference = engine_input(export, "reference", read_export)
    except (ValueError, OSError) as exc:
        return {**row, "status": "unavailable", "reasons": ["export_unavailable"], "detail": str(exc)}
    try:
        report = run_request("screen_scenarios", {**arguments, "builds": [{"name": "A", **reference}]})
    except (ValueError, RuntimeError, OSError) as exc:
        return {**row, "status": "rejected", "reasons": ["evaluation_error"], "detail": str(exc)}
    scenarios = []
    for scene in report["scenarios"]:
        metric = arguments["optimization"]["metric"]
        engine_row = scene["builds"][0]
        result = summarize_side(engine_row, metric)
        reasons = eligibility_reasons(group, "A", result, metric, scene["ranking"])
        if "error" in result and group["filters"].get("skill") and engine_row.get("original_main_skill"):
            if engine_row["original_main_skill"] != group["filters"]["skill"]:
                reasons.append("reference_main_skill_mismatch")
        scenarios.append({
            "name": scene["name"], "reasons": reasons,
            "saved_main_skill": engine_row.get("original_main_skill"),
            "execution_modes": (result.get("selection") or {}).get("execution_modes"),
            "failed_checks": result.get("failed_checks", {}),
            "warnings": result.get("warnings", []),
            **({"detail": result["error"]} if "error" in result else {}),
        })
    reasons = sorted({reason for scene in scenarios for reason in scene["reasons"]})
    return {**row, "status": "rejected" if reasons else "eligible", "reasons": reasons,
            "tree_version": report.get("tree_version"), "scenarios": scenarios}


def screen(arguments, run_request, read_export=None):
    fields(arguments, {"seed", "top_n", "groups", "exports", "templates", "count", "exclude_urls"}, "A/B screen")
    seed = arguments.get("seed")
    count = arguments.get("count", 10)
    require(type(count) is int and count > 0, "Count must be a positive integer.")
    pool = sample({"seed": seed, "top_n": arguments.get("top_n", 10), "groups": arguments.get("groups")})
    exports, templates = arguments.get("exports"), arguments.get("templates")
    require(isinstance(exports, dict) and isinstance(templates, dict), "Supply exports by URL and templates by group ID.")
    excluded_urls = arguments.get("exclude_urls", [])
    require(isinstance(excluded_urls, list) and all(isinstance(url, str) for url in excluded_urls),
            "Excluded URLs must be a list of normalized character URLs.")
    excluded_urls = set(excluded_urls)
    tasks = []
    rows = []
    groups = {group["id"]: group for group in pool["groups"]}
    for group_id, group in groups.items():
        require("skill" in group["filters"], f"Supply a main-skill filter for {group_id}.")
        template = fields(templates.get(group_id), {"build", "selection", "optimization", "criteria", "scenarios"}, "template")
        require("build" in template, f"Supply a Build Maker counterpart for {group_id}.")
        candidate_args = scenario_arguments(group, template)
        scenarios = []
        for scenario in candidate_args["scenarios"]:
            overrides = scenario.get("overrides", {})
            fields(overrides, {"A", "B"}, "A/B overrides")
            scenarios.append({**scenario, "overrides": {key: overrides[key] for key in ("A",) if key in overrides}})
        candidate_args["scenarios"] = scenarios
        for candidate in group["pool"]:
            if candidate["url"] in excluded_urls:
                rows.append({"group": group_id, **candidate, "status": "excluded", "reasons": ["baseline_sample"]})
            else:
                tasks.append((group, candidate, exports.get(candidate["url"]), candidate_args, run_request, read_export))
    tasks.sort(key=lambda task: (task[1]["rank"], task[0]["id"], task[1]["url"]))
    with ThreadPoolExecutor(max_workers=4) as workers:
        rows.extend(workers.map(lambda task: screen_candidate(*task), tasks))
    rows.sort(key=lambda row: (row["group"], row["rank"], row["url"]))
    eligible = {}
    for row in sorted(rows, key=lambda row: (row["rank"], row["group"], row["url"])):
        if row["status"] == "eligible":
            eligible.setdefault(row["url"], row)

    def draw_key(row):
        payload = json.dumps([seed, row["url"]], ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(payload).digest()

    chosen = sorted(eligible.values(), key=lambda row: (draw_key(row), row["url"]))[:count]
    sample_groups, pairs = [], {}
    for index, row in enumerate(chosen, start=1):
        group = groups[row["group"]]
        pair_id = f"{group['id']}-{index:02d}"
        candidate = {key: row[key] for key in ("rank", "url", "name") if key in row}
        sample_groups.append({
            "id": pair_id, **{key: group[key] for key in ("league", "filters", "order")}, "candidates": [candidate],
        })
        pairs[pair_id] = {**templates[group["id"]], "reference": {**exports[row["url"]], "url": row["url"]}}
    request = None
    if chosen:
        draw = sample({"seed": seed, "top_n": pool["top_n"], "groups": sample_groups})
        request = {"sample": draw, "pairs": pairs}
    return {
        "seed": seed, "top_n": pool["top_n"], "requested_count": count, "eligible_count": len(eligible),
        "unavailable_count": sum(row["status"] == "unavailable" for row in rows),
        "selected": [{"pair_id": pair_id, **row} for pair_id, row in zip(pairs, chosen)],
        "candidates": rows, "benchmark_request": request,
    }


def run(arguments, run_request, read_export=None):
    fields(arguments, {"sample", "pairs", "review_threshold_percent", "include_details"}, "A/B request")
    plan = fields(arguments.get("sample"), {"method", "seed", "top_n", "groups"}, "sample plan")
    require(plan.get("method") == "seeded_sha256" and isinstance(plan.get("groups"), list) and plan["groups"],
            "Supply the output of sample_ab.")
    pairs = arguments.get("pairs")
    require(isinstance(pairs, dict), "pairs must map group IDs to comparisons.")
    threshold = arguments.get("review_threshold_percent", 10)
    require((type(threshold) is int or type(threshold) is float and math.isfinite(threshold)) and threshold > 0,
            "review_threshold_percent must be a positive number.")
    details = arguments.get("include_details", False)
    require(type(details) is bool, "include_details must be a boolean.")
    draw = sample({"seed": plan.get("seed"), "top_n": plan.get("top_n"), "groups": [
        {**{key: group[key] for key in ("id", "league", "filters", "order")}, "candidates": group["pool"]}
        for group in plan["groups"] if isinstance(group, dict)
        and all(key in group for key in ("id", "league", "filters", "order", "pool"))
    ]})
    require(draw == plan, "Sample plan changed after the draw. Run sample_ab on the candidate list again.")
    require(set(pairs) <= {group["id"] for group in draw["groups"]}, "A pair refers to an unknown group ID.")
    results, queue = [], []
    for group in draw["groups"]:
        group_id = group["id"]
        row = {"id": group_id, "selected": group["selected"], "filters": group["filters"]}
        if group["selected"] is None or group_id not in pairs:
            row["status"] = "empty_pool" if group["selected"] is None else "awaiting_pair"
            queue.append({"group": group_id, "issue": row["status"]})
        else:
            try:
                summary, review, report = compare_pair(group, pairs[group_id], run_request, threshold, read_export)
                row.update(summary)
                queue.extend({"group": group_id, **issue} for issue in review)
                if details:
                    row["details"] = report
            except (ValueError, RuntimeError, OSError) as exc:
                row.update(status="error", error=str(exc))
                queue.append({"group": group_id, "issue": "pair_error", "detail": str(exc)})
        results.append(row)
    return {"seed": draw["seed"], "top_n": draw["top_n"], "pairs": results,
            "review_queue": combine_review_issues(queue)}
