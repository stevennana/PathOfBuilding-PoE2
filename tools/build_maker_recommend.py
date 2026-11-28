"""Construct bounded, reproducible PoB drafts from skill and item requests."""

from collections import defaultdict, deque
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path

from build_maker_profiles import gem


ROOT = Path(__file__).resolve().parents[1]
GENERATOR_VERSION = 1
REQUEST_FIELDS = {"skill", "item", "class", "ascendancy", "level", "passive_budget",
                  "component", "criteria", "scenarios", "max_evaluations", "seed", "previous_identity"}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def normalize_request(arguments):
    if not isinstance(arguments, dict) or arguments.keys() - REQUEST_FIELDS:
        raise ValueError("Supply skill or item, optional character policy, scenarios and search limits.")
    request = deepcopy(arguments)
    for key in ("skill", "item", "class", "ascendancy", "component"):
        if key in request and (not isinstance(request[key], str) or not request[key].strip()):
            raise ValueError(f"{key} must be non-empty text.")
    if not (request.get("skill") or request.get("item")):
        raise ValueError("Supply a main skill or required unique item.")
    prior = request.get("previous_identity")
    if prior is not None and (not isinstance(prior, dict) or set(prior) != {"L1", "L2", "L3", "L4"}
                              or any(not isinstance(value, str) or len(value) != 64 for value in prior.values())):
        raise ValueError("Previous identity must contain the four layer digests from a prior result.")
    for key, default, lower, upper in (
        ("level", 90, 70, 100), ("max_evaluations", 24, 8, 96), ("seed", 0, 0, 2**31 - 1)
    ):
        value = request.setdefault(key, default)
        if type(value) is not int or not lower <= value <= upper:
            raise ValueError(f"{key} must be an integer between {lower} and {upper}.")
    points = request.setdefault("passive_budget", min(80, request["level"] - 1))
    if type(points) is not int or not 0 <= points <= request["level"] - 1:
        raise ValueError("Passive budget must fit the level's unassisted passive points.")
    request.setdefault("criteria", {"mana_mode": "repeated_cast"})
    criteria = request["criteria"]
    if (not isinstance(criteria, dict) or criteria.keys() - {"mana_mode", "minimum_resistances"}
            or criteria.get("mana_mode", "repeated_cast") not in ("single_cast", "repeated_cast")):
        raise ValueError("Supply valid PoB feasibility criteria.")
    resistances = criteria.get("minimum_resistances", {})
    if (not isinstance(resistances, dict) or resistances.keys() - {"Fire", "Cold", "Lightning", "Chaos"}
            or any(type(value) not in (int, float) or not math.isfinite(value) for value in resistances.values())):
        raise ValueError("Minimum resistances must be finite numeric thresholds.")
    request.setdefault("scenarios", [{
        "name": "Pinnacle opening",
        "config": {"enemyIsBoss": "Pinnacle", "enemyLevel": 82, "enemyDistance": 30,
                   "useFrenzyCharges": False, "usePowerCharges": False, "useEnduranceCharges": False},
    }])
    scenes = request["scenarios"]
    if (not isinstance(scenes, list) or not 1 <= len(scenes) <= 3 or any(
        not isinstance(scene, dict) or set(scene) - {"name", "config", "runtime_checks"}
        or not isinstance(scene.get("name"), str) or not isinstance(scene.get("config"), dict)
        or not {"enemyLevel", "enemyIsBoss"} <= scene["config"].keys() for scene in scenes
    )):
        raise ValueError("Supply one to three named shared scenarios with enemyIsBoss and enemyLevel.")
    return request


def allocate(nodes, start, budget, weights, ascendancy=None, seed=0):
    edges = defaultdict(set)
    for node_id, node in nodes.items():
        for connection in node.get("connections", []):
            target = connection["id"]
            edges[node_id].add(target)
            edges[target].add(node_id)
    def permitted(node_id):
        node = nodes.get(node_id, {})
        if ascendancy:
            return node.get("ascendancyName") == ascendancy and not node.get("isAscendancyStart")
        return bool(node) and not any(node.get(key) for key in (
            "ascendancyName", "classesStart", "isProxy", "isOnlyImage", "isJewelSocket",
            "isMastery", "isMultipleChoice", "isMultipleChoiceOption", "isKeystone"))

    chosen = {start}
    while len(chosen) - 1 < budget:
        previous = dict.fromkeys(chosen)
        queue = deque(sorted(chosen))
        while queue:
            current = queue.popleft()
            for neighbor in sorted(edges[current]):
                if neighbor not in previous and permitted(neighbor):
                    previous[neighbor] = current
                    queue.append(neighbor)
        proposals = []
        for node_id in previous.keys() - chosen:
            node = nodes[node_id]
            text = " ".join(node.get("stats", [])).lower()
            weight = sum(value for term, value in weights.items() if term in text)
            if weight <= 0:
                continue
            path = set()
            target = node_id
            while target not in chosen:
                path.add(target)
                target = previous[target]
            if len(chosen | path) - 1 <= budget:
                tie = int(digest([seed, node_id]), 16) if seed else -node_id
                proposals.append((weight / len(path), weight, tie, path))
        if not proposals:
            break
        chosen.update(max(proposals, key=lambda entry: entry[:3])[3])
    return sorted(chosen - {start})


def choose_base(bases, item_type, attack=False):
    options = [base for base in bases if base["type"] == item_type
               and base.get("req", {}).get("level", 0) <= 65
               and max((base.get("req") or {}).get(stat, 0) for stat in ("str", "dex", "int")) <= 75]
    if not options:
        raise ValueError(f"No supported low-requirement base for {item_type}.")
    def rank(base):
        weapon = base.get("weapon") or {}
        damage = (weapon.get("PhysicalMin", 0) + weapon.get("PhysicalMax", 0)) * weapon.get("AttackRateBase", 1)
        requirements = sum((base.get("req") or {}).get(stat, 0) for stat in ("str", "dex", "int"))
        return (damage if attack else -requirements, base["name"])
    return max(options, key=rank)["name"]


def rare(name, base, modifiers):
    return "\n".join(["Rarity: RARE", name, base, "Item Level: 82", "Quality: +20%", "--------", *modifiers])


def equipment(catalog, skill, item):
    bases = catalog["bases"]
    suffixes = {
        "Helmet": ["+30 to Strength", "+30 to Intelligence", "+45% to Lightning Resistance"],
        "Body Armour": ["+45% to Fire Resistance", "+45% to Cold Resistance", "+35% to Chaos Resistance"],
        "Gloves": ["+30 to Strength", "+30 to Dexterity", "+45% to Lightning Resistance"],
        "Boots": ["+30 to Dexterity", "+30 to Intelligence", "+35% to Chaos Resistance"],
        "Amulet": ["+30 to Strength", "+30 to Dexterity", "+30 to Intelligence"],
        "Belt": ["+45% to Fire Resistance", "+45% to Cold Resistance", "+35% to Chaos Resistance"],
        "Ring 1": ["+45% to Fire Resistance", "+45% to Cold Resistance", "+45% to Lightning Resistance"],
        "Ring 2": ["+30 to Dexterity", "+30 to Intelligence", "+35% to Chaos Resistance"],
    }
    gear = {}
    for slot, mods in suffixes.items():
        item_type = "Ring" if slot.startswith("Ring") else slot
        prefixes = ["+90 to maximum Life", "+40 to maximum Mana"]
        if slot == "Boots":
            prefixes.append("25% increased Movement Speed")
        gear[slot] = rare("Generated " + slot, choose_base(bases, item_type), prefixes + mods)
    attack = "Attack" in skill["skill_types"]
    weapon_type = sorted(skill["weapon_types"])[0] if attack and skill["weapon_types"] else "Wand"
    weapon_base = choose_base(bases, weapon_type, attack=attack)
    mods = (["150% increased Physical Damage", "Adds 20 to 35 Physical Damage",
             "+3% to Critical Hit Chance", "15% increased Attack Speed", "+30 to Strength"] if attack else
            ["80% increased Spell Damage", "15% increased Cast Speed", "40% increased Mana Regeneration Rate",
             "+30 to Intelligence"])
    gear["Weapon 1"] = rare("Generated Weapon", weapon_base, mods)
    base = next(base for base in bases if base["name"] == weapon_base)
    if weapon_type == "Bow":
        gear["Weapon 2"] = "Rarity: NORMAL\n" + choose_base(bases, "Quiver")
    elif not base.get("tags", {}).get("two_hand_weapon"):
        gear["Weapon 2"] = "Rarity: NORMAL\n" + choose_base(bases, "Shield" if attack else "Focus")
    if item:
        slot = {"Ring": "Ring 1", "Quiver": "Weapon 2", "Shield": "Weapon 2", "Focus": "Weapon 2"}.get(
            item["type"], item["type"])
        if slot not in gear:
            if item["type"] != weapon_type:
                raise ValueError("The required item has no compatible slot in this generated design.")
            slot = "Weapon 1"
        gear[slot] = item["text"]
    return gear


def make_spec(request, catalog, skill, character, nodes, style):
    attack = "Attack" in skill["skill_types"]
    weights = {"maximum life": 7, "mana regeneration": 8, "mana cost efficiency": 10,
               "critical hit chance": 5, "critical damage bonus": 4}
    for kind in skill["skill_types"]:
        weights[kind.lower() + " damage"] = 9
    weights["attack damage" if attack else "spell damage"] = 12
    weights["attack speed" if attack else "cast speed"] = 7
    if style == "resource":
        weights.update({"mana regeneration": 18, "mana cost efficiency": 22, "maximum mana": 8})
    passives = allocate(nodes, character["start_node"], request["passive_budget"], weights, seed=request["seed"])
    ascendancy = request.get("ascendancy", "None")
    if ascendancy != "None":
        match = next((entry for entry in character["ascendancies"] if entry["name"] == ascendancy), None)
        if not match:
            raise ValueError("The requested ascendancy does not belong to the class.")
        passives += allocate(nodes, match["start_node"], 8, weights, ascendancy, request["seed"])
    return {
        "tree_version": catalog["tree_version"], "class": character["name"], "ascendancy": ascendancy,
        "level": request["level"], "passives": sorted(passives), "main_group": 1,
        "skills": [[{"id": skill["gem_id"], "level": 14, "quality": 0}]],
        "equipment": equipment(catalog, skill, catalog.get("item")),
        "config": request["scenarios"][0]["config"],
        "selection": {"skill_id": skill["skill_id"],
                      "component": request.get("component", skill["components"][0])},
    }


def repair_spec(spec, evaluation):
    repaired = deepcopy(spec)
    stats = evaluation["stats"]
    if any(stats.get("Req" + key, 0) > stats.get(key, 0) for key in ("Str", "Dex", "Int")):
        if repaired["skills"][0][0]["level"] <= 10:
            return None
        repaired["skills"][0][0]["level"] = 10
        return repaired
    checks = evaluation["feasibility"]["checks"]
    if any(checks.get(kind + "_resistance", {}).get("status") == "unmet"
           for kind in ("Fire", "Cold", "Lightning")):
        ring = repaired["equipment"]["Ring 2"]
        if "+30 to Intelligence" in ring:
            repaired["equipment"]["Ring 2"] = ring.replace("+30 to Intelligence", "+16% to all Elemental Resistances")
            return repaired
    return None


def recommend(arguments, run_request):
    request = normalize_request(arguments)
    previous_identity = request.pop("previous_identity", None)
    catalog = run_request("generation_data", {key: request[key] for key in ("skill", "item") if key in request})
    if len(catalog["skills"]) != 1:
        raise ValueError("The item resolves to several main skills. Specify one skill explicitly.")
    skill = catalog["skills"][0]
    if (not any(kind in skill["skill_types"] for kind in ("Attack", "Spell"))
            or any(kind in skill["skill_types"] for kind in ("Minion", "Meta"))):
        raise ValueError("Initial generation supports damaging attacks and spells.")
    component = request.get("component", skill["components"][0])
    if component not in skill["components"]:
        raise ValueError("Unknown component for the requested skill.")
    selection = {"skill_id": skill["skill_id"], "component": component}
    character = request.get("class")
    if not character and request.get("ascendancy"):
        character = next((entry["name"] for entry in catalog["classes"] if any(
            asc["name"] == request["ascendancy"] for asc in entry["ascendancies"])), None)
        if not character:
            raise ValueError("Unknown ascendancy.")
    character = character or ("Ranger" if "Attack" in skill["skill_types"] else "Sorceress")
    character = next((entry for entry in catalog["classes"] if entry["name"] == character), None)
    if not character:
        raise ValueError("Unknown character class.")
    tree_path = ROOT / "src" / "TreeData" / catalog["tree_version"] / "tree.json"
    tree = json.loads(tree_path.read_text(encoding="utf-8"))
    nodes = {int(key): value for key, value in tree["nodes"].items()}
    evaluations, candidates, limit_hit = 0, [], False
    def calculate(action, inputs):
        nonlocal evaluations, limit_hit
        count = len(inputs.get("builds", [None])) * len(inputs.get("scenarios", [None]))
        reserve = len(request["scenarios"]) if action == "evaluate" and best is None else 0
        if evaluations + count + reserve > request["max_evaluations"]:
            limit_hit = True
            raise RuntimeError("Generation calculation budget exhausted.")
        evaluations += count
        return run_request(action, inputs)

    assumptions = ["Generated rares are modeled items with unverified crafting, availability and price.",
                   "Gem level 14 and up to eight ascendancy points are assumed.",
                   "Class defaults to Ranger for attacks and Sorceress for spells when unspecified.",
                   "Rotation, uptime and same-target overlap require separate evidence."]
    anchors = [{"kind": "skill", "id": skill["skill_id"]}]
    if catalog.get("item"):
        anchors.append({"kind": "item", "id": catalog["item"]["id"]})
    scope = {**request, "class": character["name"], "ascendancy": request.get("ascendancy", "None"),
             "selection": selection, "equipment_policy": "modeled", "tree_version": catalog["tree_version"]}
    best, best_spec = None, None
    for style in ("balanced", "resource"):
        try:
            spec = make_spec(request, catalog, skill, character, nodes, style)
        except ValueError as error:
            candidates.append({"id": style + "-0", "error": str(error)})
            continue
        for attempt in range(3):
            record = {"id": f"{style}-{attempt}", "spec": deepcopy(spec),
                      "parent": f"{style}-{attempt - 1}" if attempt else None}
            try:
                result = calculate("evaluate", {"spec": spec, "criteria": request["criteria"]})
                record.update(feasibility=result["feasibility"], warnings=result["warnings"])
                selected = result.get("skill_selection") or {}
                if selected.get("execution_modes") != ["direct"] or not any(
                    result["stats"].get(stat, 0) > 0 for stat in ("AverageDamage", "CombinedDPS")
                ):
                    record["error"] = "Initial generation requires positive direct attack or spell damage."
                    candidates.append(record)
                    break
                if result["feasibility"]["status"] == "met":
                    candidates.append(record)
                    best, best_spec = result, spec
                    break
                candidates.append(record)
                repaired = repair_spec(spec, result)
                if repaired is None:
                    break
                spec = repaired
            except (ValueError, RuntimeError) as error:
                record["error"] = str(error)
                if not candidates or candidates[-1] is not record:
                    candidates.append(record)
                break
        if best:
            break
    result = {"scope": scope, "assumptions": assumptions, "candidates": candidates,
              "status": "no_feasible_candidate", "coverage": ["direct attack/spell drafts", "modeled equipment"],
              "generator_version": GENERATOR_VERSION, "request_id": digest(scope)}
    if catalog.get("item_review"):
        result["anchor_review"] = catalog["item_review"]
    if best:
        metric = "AverageDamage" if best["skill_selection"]["damage_display"] == "average_hit" else "CombinedDPS"
        supports = (["HeftSupport", "ElementalArmamentSupportThree", "IncreasedCriticalDamageSupport", "EfficiencySupportTwo"]
                    if "Attack" in skill["skill_types"] else
                    ["ConsideredCastingSupport", "RapidCastingSupportTwo", "ControlledDestructionSupport", "EfficiencySupportTwo"])
        variants = []
        for support in supports:
            groups = deepcopy(best_spec["skills"])
            groups[0].append(gem(support))
            variants.append({"id": support, "changes": {"skills": groups}})
        # One measured candidate batch, export and replay fit within this reserved budget.
        required = (len(variants) + 1) * len(request["scenarios"]) + 1 + 3 * len(request["scenarios"])
        if evaluations + required <= request["max_evaluations"]:
            from build_maker_search import optimize
            try:
                optimized = optimize({"baseline": best_spec, "selection": selection, "scenarios": request["scenarios"],
                                      "criteria": request["criteria"], "metric": metric, "variants": variants,
                                      "rounds": 1}, calculate)
                best_spec = optimized["winner_spec"]
                code = optimized["share_code"]
                result["optimization"] = optimized
                result["refinement_status"] = "completed"
            except (ValueError, RuntimeError) as error:
                result["optimization_error"] = str(error)
                result["refinement_status"] = "failed_evaluation"
                code = best["share_code"]
        else:
            code = best["share_code"]
            result["refinement_status"] = "skipped_budget"
        report = calculate("screen_scenarios", {
            "builds": [{"name": "finalist", "base_code": code}], "resolve_selection": True,
            "selection": selection, "scenarios": request["scenarios"], "criteria": request["criteria"],
            "optimization": {"metric": metric, "anchors": anchors},
        })
        valid = all(scene["ranking"]["ranked"] and scene["ranking"]["ranked"][0]["value"] > 0
                    for scene in report["scenarios"])
        result.update(status="conditional_recommendation" if valid else "draft", spec=best_spec,
                      share_code=code, evaluation=report, metric=metric,
                      evidence_gaps=["equipment_realization", "price_and_availability", "rotation"])
        if catalog.get("item_review", {}).get("variant_status") == "unspecified":
            result["evidence_gaps"].append("required_item_variant")
    result["evaluations"] = evaluations
    result["stopped_because"] = "bounded_search_complete" if best else "initial_designs_exhausted"
    if limit_hit or result.get("refinement_status") == "skipped_budget":
        result["stopped_because"] = "calculation_limit"
    engine_files = sorted((ROOT / "src").rglob("*.lua"))
    engine_files += sorted((ROOT / "tools").glob("build_maker*.py"))
    engine = hashlib.sha256()
    for path in engine_files:
        engine.update(path.relative_to(ROOT).as_posix().encode())
        engine.update(path.read_bytes())
    result["provenance"] = {"data_and_engine_digest": engine.hexdigest(), "tree_digest": digest(tree),
                            "generator_digest": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
    result["result_id"] = digest({"request": scope, "provenance": result["provenance"]})
    identity = {"L1": result["request_id"]}
    identity["L2"] = digest({"scope": identity["L1"], "provenance": result["provenance"],
                             "candidates": [row.get("spec") for row in candidates]})
    identity["L3"] = digest({"generation": identity["L2"], "evaluation": result.get("evaluation"),
                             "spec": result.get("spec")})
    identity["L4"] = digest({"measurement": identity["L3"], "gaps": result.get("evidence_gaps"),
                             "status": result["status"]})
    result["identity"] = identity
    result["invalidated_layers"] = []
    if previous_identity:
        changed = False
        for layer, signature in identity.items():
            changed = changed or previous_identity[layer] != signature
            if changed:
                result["invalidated_layers"].append(layer)
    for record in candidates:
        if "spec" in record:
            record["candidate_id"] = digest({"scope": identity["L1"], "spec": record["spec"]})
    return result
