import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
from build_maker import decode_build, run_request
from build_maker_search import repair_evidence

EXAMPLE = ROOT / "tests" / "fixtures" / "build_maker_spark.json"
TWISTER_SCENARIOS = ROOT / "tests" / "fixtures" / "build_maker_twister_scenarios.json"
TWISTER = "Metadata/Items/Gems/SkillGemTwister"
ENTANGLE_FIXTURE = ROOT / "tests" / "fixtures" / "build_maker_entangle.json"


class BuildMakerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        cls.built = run_request("evaluate", cls.request)

    def test_creation_and_export(self):
        built = self.built
        self.assertEqual((85, "Sorceress", "Stormweaver", "Spark", 2),
                         (built["level"], built["class"], built["ascendancy"],
                          built["main_skill"], built["passive_points"]))
        self.assertEqual("Pinnacle", built["config"]["enemyIsBoss"])
        self.assertGreater(built["stats"]["CombinedDPS"], 0)
        self.assertGreater(built["stats"]["PhysicalMaximumHitTaken"], 0)
        self.assertGreater(built["stats"]["ManaPerSecondCost"], 0)
        self.assertEqual([], built["warnings"])
        self.assertEqual(built["xml"], decode_build(built["share_code"]))
        xml = ElementTree.fromstring(built["xml"])
        self.assertEqual("PathOfBuilding2", xml.tag)
        self.assertIn("18845", xml.find("./Tree/Spec").attrib["nodes"].split(","))
        self.assertNotEqual("0", xml.find(".//Slot[@name='Weapon 1']").attrib["itemId"])
        self.assertIsNotNone(xml.find(".//Gem[@nameSpec='Controlled Destruction']"))

        reopened = run_request("evaluate", {"base_code": built["share_code"]})
        for field in ("level", "class", "ascendancy", "main_skill", "passive_points", "config", "stats"):
            self.assertEqual(built[field], reopened[field], field)

    def test_compare_candidates_keeps_baseline(self):
        query = copy.deepcopy(self.request)
        query["candidates"] = [
            {"name": "Without wand", "changes": {"equipment": {"Weapon 1": None}}},
            {"name": "Different enemy", "changes": {"config": {"enemyIsBoss": "None"}}},
            {"name": "Unchanged", "changes": {}},
        ]
        original = copy.deepcopy(query)
        report = run_request("compare", query)
        without_wand, invalid, unchanged = report["candidates"]
        self.assertIn("unknown field: config", invalid["error"])
        self.assertEqual(original, query)
        self.assertEqual(self.built["stats"], report["baseline"]["stats"])
        self.assertEqual(report["baseline"]["config"], without_wand["config"])
        self.assertLess(without_wand["delta"]["CombinedDPS"], 0)
        self.assertEqual(self.built["stats"], unchanged["stats"])
        self.assertTrue(all(value == 0 for value in unchanged["delta"].values()))
        self.assertEqual(self.built["xml"], decode_build(report["share_code"]))

    def test_invalid_specifications(self):
        cases = [
            ({"passives": [999999]}, "Unknown passive node"),
            ({"passives": [18845]}, "disconnected"),
            ({"level": 1}, "exceeds the maximum points"),
            ({"skills": [[{"id": "invalid"}]]}, "Unknown or unavailable gem ID"),
            ({"skills": [[self.request["spec"]["skills"][0][0], {
                "id": "Metadata/Items/Gems/SkillGemMeleePhysicalDamageSupport",
            }]]}, "Support does not apply"),
            ({"equipment": {"Helmet": self.request["spec"]["equipment"]["Weapon 1"]}}, "cannot be equipped in Helmet"),
            ({"config": {"enemyIsBoss": "invalid"}}, "invalid configuration value"),
        ]
        for change, message in cases:
            with self.subTest(change=change):
                query = {"spec": {**self.request["spec"], **change}}
                with self.assertRaisesRegex(ValueError, message):
                    run_request("evaluate", query)
        with self.assertRaisesRegex(ValueError, "Invalid PoB2 share code"):
            run_request("evaluate", {"base_code": "invalid"})

    def test_reports_requirements(self):
        request = {"base_code": self.built["share_code"], "spec": {"equipment": {"Ring 1": None}}}
        output = run_request("evaluate", request)
        self.assertTrue(any("Intelligence requirement of Spark" in warning for warning in output["warnings"]))

    def test_cli(self):
        process = subprocess.run(
            [sys.executable, "-B", str(TOOLS / "build_maker.py"), "evaluate", str(EXAMPLE)],
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        self.assertEqual(self.built["stats"], json.loads(process.stdout)["stats"])

    def test_mcp_round_trip(self):
        evaluation = {"base_code": self.built["share_code"]}
        requests = [
            ("tools/list", {}),
            ("tools/call", {"name": "search_build_data", "arguments": {"kind": "gems", "query": "Spark"}}),
            ("tools/call", {"name": "evaluate_build", "arguments": evaluation}),
            ("tools/call", {"name": "compare_builds", "arguments": {
                **evaluation, "candidates": [{"name": "Unchanged", "changes": {}}],
            }}),
            ("tools/call", {"name": "review_build_skill", "arguments": {"gem_id": TWISTER}}),
            ("tools/call", {"name": "review_build_anchor", "arguments": {"kind": "item", "id": "The Taming"}}),
            ("tools/call", {"name": "compare_build_scenarios", "arguments": {
                "builds": [{"name": name, **evaluation} for name in ("First", "Second")],
                "scenarios": [{"name": "Boss", "config": {"enemyIsBoss": "Pinnacle", "enemyLevel": 82}}],
            }}),
        ]
        payload = "\n".join(json.dumps({"jsonrpc": "2.0", "id": index, "method": method, "params": params})
                            for index, (method, params) in enumerate(requests))
        process = subprocess.run(
            [sys.executable, "-B", str(TOOLS / "pob_mcp.py")], input=payload + "\n",
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        listed, *replies = [json.loads(line)["result"] for line in process.stdout.splitlines()]
        self.assertEqual({"read_game_log", "read_game_log_private", "read_build", "read_character", "set_checkbox", "search_build_data",
                          "evaluate_build", "compare_builds", "optimize_build", "recommend_build", "review_build_skill", "review_build_anchor",
                          "compare_build_scenarios", "sample_build_ab", "run_build_ab"},
                         {tool["name"] for tool in listed["tools"]})
        for reply in replies:
            self.assertFalse(reply.get("isError"), reply)
        search, evaluation, comparison, review, item_review, scenarios = [
            json.loads(reply["content"][0]["text"]) for reply in replies
        ]
        self.assertEqual("Spark", search["results"][0]["name"])
        self.assertEqual(self.built["stats"], evaluation["stats"])
        self.assertEqual("PathOfBuilding2", ElementTree.fromstring(decode_build(evaluation["share_code"])).tag)
        self.assertEqual(0, comparison["candidates"][0]["delta"]["CombinedDPS"])
        self.assertEqual("Twister", review["skill"])
        self.assertEqual(item_review["interactions"][0], review["anchor_interactions"][0])
        rows = scenarios["scenarios"][0]["builds"]
        self.assertEqual(rows[0]["result"], rows[1]["result"])


class VariantRepairTest(unittest.TestCase):
    def test_repair_requires_measured_coverage_of_all_blockers(self):
        original = {"stats": {"Int": 77}, "mana_balance": 10}
        blocked = {"name": "Opening", "eligible": False, "reason": "feasibility_unmet",
                   "stats": {"Int": 77, "ReqInt": 90}, "mana_balance": -4,
                   "failed_checks": {"pob_warnings": {"blocking_count": 1}, "mana_sustain": {"status": "unmet"}}}
        donor = {"stats": {"Int": 97}, "mana_balance": 15}
        def evidence(supply, candidate=blocked):
            return repair_evidence({"scenarios": [candidate]}, {"scenarios": [supply]}, {"scenarios": [original]})
        self.assertEqual([("Int", 13), ("mana_balance", 4)],
                         [(entry["stat"], entry["deficit"]) for entry in evidence(donor)])
        self.assertEqual([], evidence({**donor, "mana_balance": 13}))
        self.assertEqual([], evidence(donor, {**blocked, "failed_checks": {**blocked["failed_checks"],
                                                                          "spirit": {"status": "unmet"}}}))


class SparkRegenerationTest(unittest.TestCase):
    def test_explicit_variants_combine_measured_slot_upgrades(self):
        request = json.loads((ROOT / "tests/fixtures/build_maker_spark_infernalist.json").read_text(encoding="utf-8"))
        baseline = copy.deepcopy(request["baseline"])
        items = baseline["equipment"]
        variants = [
            {"id": "wand", "changes": {"equipment": {"Weapon 1": items["Weapon 1"].replace(
                "104% increased Spell Damage", "140% increased Spell Damage")}}},
            {"id": "ring", "changes": {"equipment": {"Ring 1": items["Ring 1"] + "\n25% increased Spell Damage"}}},
        ]
        report = run_request("optimize", {**request, "metric": "CombinedDPS", "variants": variants})
        rows = {row["id"]: row for row in report["candidates"]}
        winner = rows[report["winner"]]
        self.assertEqual(2, winner["round"])
        self.assertEqual({"baseline/wand", "baseline/ring"}, set(winner["parents"]))
        self.assertEqual(set(winner["parents"]), {entry["candidate"] for entry in winner["trigger_evidence"]})
        self.assertTrue(all(winner["scenarios"][0]["value"] > rows[parent]["scenarios"][0]["value"]
                            for parent in winner["parents"]))
        self.assertEqual(baseline, request["baseline"])
        self.assertEqual(baseline["skills"], report["winner_spec"]["skills"])
        self.assertEqual(winner["scenarios"][0]["value"], report["reopened"][0]["value"])

    def test_explicit_search_combines_passives_with_two_equipment_slots(self):
        request = json.loads((ROOT / "tests/fixtures/build_maker_spark_infernalist.json").read_text(encoding="utf-8"))
        baseline = request["baseline"]
        items = baseline["equipment"]
        # Swap Thicket Warding for Spell Damage on an already connected branch.
        passives = sorted((set(baseline["passives"]) - {56893}) | {56090})
        variants = [
            {"id": "wand", "changes": {"equipment": {"Weapon 1": items["Weapon 1"].replace(
                "104% increased Spell Damage", "140% increased Spell Damage")}}},
            {"id": "ring", "changes": {"equipment": {"Ring 1": items["Ring 1"] + "\n25% increased Spell Damage"}}},
            {"id": "tree", "changes": {"passives": passives}},
            {"id": "reordered_baseline", "changes": {"passives": list(reversed(baseline["passives"]))}},
        ]
        report = run_request("optimize", {**request, "metric": "CombinedDPS", "rounds": 3, "variants": variants})
        rows = {row["id"]: row for row in report["candidates"]}
        self.assertNotIn("baseline/reordered_baseline", rows)
        winner = rows[report["winner"]]
        self.assertEqual([winner], [row for row in rows.values() if row["round"] == 3])
        self.assertEqual(passives, report["winner_spec"]["passives"])
        self.assertEqual(2, max(rows[key]["round"] for key in winner["parents"]))
        self.assertGreater(winner["scenarios"][0]["value"],
                           max(row["scenarios"][0]["value"] for row in rows.values() if row["round"] < 3))
        self.assertEqual(winner["scenarios"][0]["value"], report["reopened"][0]["value"])

    def test_explicit_search_retains_mana_improvement_without_damage_gain(self):
        request = json.loads((ROOT / "tests/fixtures/build_maker_spark_infernalist.json").read_text(encoding="utf-8"))
        items = request["baseline"]["equipment"]
        variants = [
            {"id": "wand", "changes": {"equipment": {"Weapon 1": items["Weapon 1"].replace(
                "104% increased Spell Damage", "140% increased Spell Damage")}}},
            {"id": "mana", "changes": {"equipment": {"Ring 1": items["Ring 1"] +
                                                       "\n25% increased Mana Regeneration Rate"}}},
        ]
        report = run_request("optimize", {**request, "metric": "CombinedDPS", "variants": variants})
        rows = {row["id"]: row for row in report["candidates"]}
        self.assertEqual("baseline/wand/mana", report["winner"])
        self.assertEqual(rows["baseline"]["scenarios"][0]["value"], rows["baseline/mana"]["scenarios"][0]["value"])
        self.assertEqual(rows["baseline/wand"]["scenarios"][0]["value"], report["reopened"][0]["value"])
        self.assertGreater(report["reopened"][0]["mana_balance"], rows["baseline/wand"]["scenarios"][0]["mana_balance"])
        self.assertEqual([report["winner"]], [row["candidate"] for row in report["damage_mana_tradeoffs"]])

    def test_spark_regenerates_from_measured_mana_headroom(self):
        request = json.loads((ROOT / "tests/fixtures/build_maker_spark_infernalist.json").read_text(encoding="utf-8"))
        baseline = copy.deepcopy(request["baseline"])
        report = run_request("optimize", request)
        candidates = {row["id"]: row for row in report["candidates"]}
        seed = candidates["baseline/archmage"]
        selected = candidates[report["winner"]]
        self.assertEqual(baseline, request["baseline"])
        self.assertEqual({key: value for key, value in baseline.items() if key != "skills"},
                         {key: value for key, value in report["winner_spec"].items() if key != "skills"})
        self.assertTrue(selected["eligible"])
        self.assertEqual((2, seed["id"]), (selected["round"], selected["parent"]))
        self.assertGreater(selected["score"]["worst_ratio"], 1)
        self.assertLess(seed["scenarios"][0]["mana_balance"], 20)
        self.assertEqual(seed["scenarios"][0]["mana_balance"], selected["trigger_evidence"][0]["value"])
        self.assertEqual(selected["scenarios"][0]["value"], report["reopened"][0]["value"])
        self.assertEqual({"without_archmage", "without_resistance_inversion"},
                         {row["id"] for row in report["controls"]})
        efficient = next(row for row in report["candidates"] if row.get("recipe") == "damage_with_mana_headroom")
        self.assertGreater(efficient["scenarios"][0]["mana_balance"], selected["scenarios"][0]["mana_balance"])
        self.assertGreater(efficient["score"]["worst_ratio"], 1)


class TwisterScenarioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = json.loads(TWISTER_SCENARIOS.read_text(encoding="utf-8"))
        cls.report = run_request("compare_scenarios", cls.request)

    def test_reviews_interactions_before_choosing_an_ascendancy(self):
        result = run_request("review_skill", {"gem_id": TWISTER})
        self.assertEqual("reviewed_profile_available", result["review_status"])
        self.assertEqual(["Spear"], result["weapon_types"])
        self.assertIn("Barrageable", result["skill_types"])
        profile = result["profile"]
        self.assertEqual({"Amazon", "Gemling Legionnaire"}, {
            candidate["ascendancy"] for candidate in profile["candidate_ascendancies"]
        })
        self.assertEqual({"whirlwind", "barrage_frenzy", "ice_crystal", "elemental_ground_and_trinity"},
                         {row["id"] for row in profile["interactions"]})
        for row in profile["interactions"]:
            self.assertTrue(row["check"])
            for source in row["sources"]:
                self.assertTrue((ROOT / "src" / source).is_file())

        fallback = run_request("review_skill", {"gem_id": "Metadata/Items/Gems/SkillGemSpark"})
        self.assertEqual("manual_review_required", fallback["review_status"])
        self.assertTrue(fallback["description"])
        self.assertNotIn("profile", fallback)

    def test_item_anchor_filters_controls_and_exposes_uncertain_ranking(self):
        spec = self.request["builds"][1]["spec"]
        no_trinity = {**spec, "skills": [group for group in spec["skills"]
                                      if group[0]["id"] != "Metadata/Items/Gems/SkillGemTrinity"]}
        no_ring = {**spec, "equipment": {**spec["equipment"], "Ring 2": None}}
        glass_cannon = {**spec, "equipment": {**spec["equipment"], "Body Armour": None, "Helmet": None,
                                              "Weapon 1": spec["equipment"]["Weapon 1"] + "\n400% increased Physical Damage"}}
        common = {"enemyIsBoss": "Pinnacle", "enemyLevel": 82, "whirlwindStages": 3}
        report = run_request("compare_scenarios", {
            "builds": [{"name": name, "spec": build} for name, build in (
                ("Trinity", spec), ("No Trinity", no_trinity), ("Control", no_ring), ("Glass cannon", glass_cannon),
            )],
            "selection": {"skill_id": "TwisterPlayer", "component": "Twister"},
            "optimization": {"metric": "CombinedDPS", "anchors": [
                {"kind": "item", "id": "The Taming", "modifier": "WindSkillsHaveAllElementalGrounds"},
            ]},
            "scenarios": [
                {"name": "Opening", "config": {**common, "configResonanceCount": 0}},
                {"name": "Resonance", "config": {**common, "configResonanceCount": 300},
                 "runtime_checks": ["Measure Resonance uptime on the Pinnacle boss."]},
            ],
        })
        opening, prepared = (scene["ranking"] for scene in report["scenarios"])
        self.assertEqual("No Trinity", opening["ranked"][0]["name"])
        self.assertEqual("Trinity", prepared["ranked"][0]["name"])
        self.assertTrue(report["optimization"]["leader_changes_by_scenario"])
        self.assertEqual("conditional", prepared["status"])
        self.assertEqual({"Control": "anchor_unavailable", "Glass cannon": "feasibility_unmet"},
                         {row["name"]: row["reason"] for row in prepared["excluded"]})
        rows = report["scenarios"][1]["builds"]
        self.assertGreater(rows[2]["result"]["stats"]["CombinedDPS"], 0)
        self.assertGreater(rows[3]["result"]["stats"]["CombinedDPS"], rows[0]["result"]["stats"]["CombinedDPS"])
        unavailable = run_request("review_anchor", {"kind": "item", "item_text":
            "Rarity: UNIQUE\nThe Taming\nPrismatic Ring\n--------\n+10% to all Elemental Resistances"})
        self.assertEqual("manual_review_required", unavailable["review_status"])

    def test_cross_ascendancy_comparison_and_evidence(self):
        self.assertEqual("configured_snapshot", self.report["calculation"])
        prepared, opening = self.report["scenarios"]
        for scenario in (prepared, opening):
            rows = scenario["builds"]
            self.assertEqual(["Amazon", "Gemling Legionnaire"],
                             [row["result"]["ascendancy"] for row in rows])
            for row in rows:
                self.assertEqual([], row["result"]["warnings"])
                self.assertEqual(82, row["result"]["enemy_level"])
                self.assertEqual("Pinnacle", row["applied_config"]["enemyIsBoss"])
                self.assertNotIn("enemyFireResist", row["result"]["config"])

        gemling = prepared["builds"][1]
        evidence = gemling["result"]["mechanic_evidence"]
        self.assertIn("unverified", gemling["note"])
        self.assertEqual(3, gemling["result"]["stats"]["FrenzyCharges"])
        self.assertEqual(24, evidence["barrage"]["quality_preservation_pct"])
        self.assertEqual({"Perpetual Charge": 25}, evidence["barrage"]["observed_support_preservation_pct"])
        self.assertTrue(evidence["frost_wall_glacier_linked"])
        self.assertTrue(evidence["verglas_linked"])
        self.assertTrue(evidence["trinity_enabled"])
        self.assertEqual(300, evidence["trinity_resonance_setting"])
        self.assertTrue(all(evidence["elemental_ground_settings"].values()))
        self.assertIn("crystal_destruction_and_verglas", evidence["requires_verification"])
        self.assertIn("total_charge_preservation_and_rotation", evidence["requires_verification"])
        opening_gemling = opening["builds"][1]["result"]
        self.assertEqual(0, opening_gemling["stats"]["FrenzyCharges"])
        self.assertEqual(0, opening_gemling["mechanic_evidence"]["whirlwind_stage_setting"])
        self.assertEqual(0, opening_gemling["mechanic_evidence"]["trinity_resonance_setting"])
        self.assertGreater(gemling["result"]["stats"]["CombinedDPS"], opening_gemling["stats"]["CombinedDPS"])

    def test_rejects_conflicting_scenario_settings(self):
        for key, value in (("enemyFireResist", 5), ("whirlwindStages", 1), ("resistancePenalty", 0)):
            with self.subTest(key=key):
                request = copy.deepcopy(self.request)
                request["scenarios"][0]["overrides"]["Gemling"]["config"][key] = value
                with self.assertRaisesRegex(ValueError, "cannot change shared configuration"):
                    run_request("compare_scenarios", request)

    def test_glacier_changes_crystal_life(self):
        spec = copy.deepcopy(self.request["builds"][1]["spec"])
        spec["main_group"] = 5  # Frost Wall
        without_glacier = copy.deepcopy(spec["skills"])
        without_glacier[4].pop()
        report = run_request("compare", {"spec": spec, "candidates": [
            {"name": "Without Glacier", "changes": {"skills": without_glacier, "main_group": spec["main_group"]}},
        ]})
        with_life = report["baseline"]["stats"]["IceCrystalLife"]
        without_life = report["candidates"][0]["stats"]["IceCrystalLife"]
        self.assertGreater(without_life, 0)
        self.assertAlmostEqual(with_life, 2 * without_life)

    def test_twister_barrage_damage_scales_with_frenzy_repeats(self):
        spec = self.request["builds"][1]["spec"]
        without_barrage = {**spec, "skills": [
            group for group in spec["skills"] if group[0]["id"] != "Metadata/Items/Gems/SkillGemBarrage"
        ]}
        opening = {"enemyIsBoss": "Pinnacle", "enemyLevel": 82, "whirlwindStages": 3}
        report = run_request("compare_scenarios", {
            "builds": [{"name": "Barrage", "spec": spec}, {"name": "Base", "spec": without_barrage}],
            "selection": {"skill_id": "TwisterPlayer", "component": "Twister"},
            "scenarios": [
                {"name": "No charges", "config": {**opening, "useFrenzyCharges": False}},
                {"name": "Three charges", "config": {**opening, "useFrenzyCharges": True, "overrideFrenzyCharges": 3}},
            ],
        })
        results = [scene["builds"] for scene in report["scenarios"]]
        for repeats, rows in zip((2, 5), results):
            empowered, base = (row["result"]["stats"] for row in rows)
            self.assertEqual(repeats, empowered["BarrageRepeats"])
            self.assertNotIn("BarrageRepeats", base)
            self.assertAlmostEqual(empowered["TotalDPS"], base["TotalDPS"] * empowered["BarrageDamageMultiplier"])
            self.assertAlmostEqual(1 + repeats * 0.56, empowered["BarrageDamageMultiplier"])

    def test_twister_regenerates_from_pob_evidence_and_reopens(self):
        baseline = copy.deepcopy(self.request["builds"][0]["spec"])
        original = copy.deepcopy(baseline)
        common = {"enemyIsBoss": "Pinnacle", "enemyLevel": 82, "enemyDistance": 30,
                  "useFrenzyCharges": False, "configResonanceCount": 0}
        report = run_request("optimize", {
            "baseline": baseline,
            "selection": {"skill_id": "TwisterPlayer", "component": "Twister"},
            "criteria": {"mana_mode": "single_cast"},
            "scenarios": [{"name": "Opening", "config": {**common, "whirlwindStages": 0}},
                          {"name": "Three stages", "config": {**common, "whirlwindStages": 3}}],
        })
        self.assertEqual(original, baseline)
        self.assertEqual({key: value for key, value in baseline.items() if key != "skills"},
                         {key: value for key, value in report["winner_spec"].items() if key != "skills"})
        candidates = {row["id"]: row for row in report["candidates"]}
        winner = candidates[report["winner"]]
        self.assertEqual(2, winner["round"])
        self.assertTrue(winner["eligible"])
        self.assertTrue(all(item["stat"] == "BarrageRepeats" for item in winner["trigger_evidence"]))
        self.assertGreater(winner["score"]["worst_ratio"], 1)
        self.assertEqual([row["value"] for row in winner["scenarios"]],
                         [row["value"] for row in report["reopened"]])
        control, = report["controls"]
        self.assertEqual("without_barrage", control["id"])
        self.assertTrue(control["runtime_checks"])
        for selected, unempowered, base in zip(winner["scenarios"], control["scenarios"],
                                               candidates["baseline"]["scenarios"], strict=True):
            self.assertGreater(selected["value"], unempowered["value"])
            self.assertGreater(unempowered["value"], base["value"])
        crystal = candidates["baseline/frost_wall_verglas"]
        self.assertFalse(crystal["eligible"])
        repaired = candidates[crystal["id"] + "/lower_frost_wall_requirement"]
        self.assertTrue(repaired["eligible"])
        self.assertIn("Frost Wall", repaired["trigger_evidence"][0]["warning"])

    def test_twister_ground_and_derived_crystal_damage(self):
        spec = self.request["builds"][1]["spec"]
        no_glacier = copy.deepcopy(spec)
        no_glacier["skills"][4].pop()
        no_verglas = copy.deepcopy(spec)
        no_verglas["skills"][0].pop()
        no_taming = {**spec, "equipment": {**spec["equipment"], "Ring 2": None}}
        common = {"enemyIsBoss": "Pinnacle", "enemyLevel": 82, "whirlwindStages": 3}
        report = run_request("compare_scenarios", {
            "builds": [{"name": name, "spec": build} for name, build in (
                ("Full", spec), ("No Glacier", no_glacier), ("No Verglas", no_verglas), ("No Taming", no_taming),
            )],
            "selection": {"skill_id": "TwisterPlayer", "component": "Twister"},
            "scenarios": [
                {"name": "Before destruction", "config": common},
                {"name": "One crystal destroyed", "config": common, "destroyed_crystal_skill_id": "FrostWallPlayer"},
                {"name": "Reset", "config": common},
            ],
        })
        before, after, reset = (scene["builds"] for scene in report["scenarios"])
        self.assertEqual(before, reset)
        self.assertTrue(before[0]["result"]["mechanic_evidence"]["taming_grants_ground"])
        self.assertFalse(before[3]["result"]["mechanic_evidence"]["taming_grants_ground"])
        self.assertGreater(before[0]["result"]["stats"]["TotalDPS"], before[3]["result"]["stats"]["TotalDPS"])
        self.assertEqual("Twister", after[0]["result"]["main_skill"])
        self.assertEqual("assumed_destroyed", after[0]["destroyed_ice_crystal"]["status"])
        life = after[0]["destroyed_ice_crystal"]["maximum_life"]
        self.assertAlmostEqual(life, 2 * after[1]["destroyed_ice_crystal"]["maximum_life"])
        self.assertEqual(life // 2000, after[0]["result"]["stats"]["VerglasExtraColdPercent"])
        self.assertGreater(after[0]["result"]["stats"]["TotalDPS"], after[1]["result"]["stats"]["TotalDPS"])
        self.assertNotIn("VerglasExtraColdPercent", after[2]["result"]["stats"])
        self.assertEqual(before[2]["result"]["stats"]["TotalDPS"], after[2]["result"]["stats"]["TotalDPS"])
        self.assertEqual("Full", report["reference_build"])
        changes = {row["name"]: row["changes"] for row in report["reference_changes"]}
        self.assertEqual("Glacier", changes["No Glacier"]["links"][0]["before"])
        self.assertEqual("Ring 2", changes["No Taming"]["equipment"][0]["id"])


class EntangleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.request = json.loads(ENTANGLE_FIXTURE.read_text(encoding="utf-8"))
        cls.built = run_request("evaluate", cls.request)
        cls.code = cls.built["share_code"]

    def test_profile_and_native_ascendancy_round_trip(self):
        profile = run_request("review_skill", {"gem_id": "Metadata/Items/Gems/SkillGemEntangle"})["profile"]
        self.assertEqual({"physical", "critical_added_damage"}, {entry["id"] for entry in profile["candidates"]})
        self.assertIn("blindside", {entry["id"] for entry in profile["interactions"]})
        self.assertEqual(("Abyssal Lich", 8, []), (self.built["ascendancy"], self.built["ascendancy_points"],
                                                 self.built["warnings"]))
        reopened = run_request("evaluate", {"base_code": self.code})
        self.assertEqual(self.built["stats"], reopened["stats"])
        tree = ElementTree.fromstring(reopened["xml"]).find("./Tree/Spec")
        self.assertEqual("Witch3b", tree.get("ascendancyInternalId"))
        self.assertIn("23352", tree.get("nodes").split(","))
        self.assertNotEqual("0", tree.find("./Sockets/Socket[@nodeId='17788']").get("itemId"))
        self.assertEqual("Thunderstorm", reopened["main_skill"])
        interactions = reopened["mechanic_profiles"]["entangle"]["interactions"]
        self.assertEqual("runtime_required", interactions["blindside"]["status"])
        self.assertTrue(interactions["blindside"]["pob_observations"]["thrashing_vines_blindside_linked"])
        self.assertEqual("not_applicable", interactions["tricksters_shard"]["status"])
        with self.assertRaisesRegex(ValueError, "belongs to a different ascendancy"):
            run_request("evaluate", {"spec": {**self.request["spec"], "ascendancy": "Infernalist"}})

    def test_select_main_component_and_compare_conditions(self):
        opening = {"enemyIsBoss": "Pinnacle", "enemyLevel": 82, "conditionEnemyBlinded": False,
                   "conditionCritRecently": False, "conditionEnemyLowLife": False}
        nightscale = "Rarity: UNIQUE\nNightscale\nPauascale Gloves\n--------\n150% increased Mana Regeneration Rate if you've dealt a Critical Hit Recently\nCannot Regenerate Mana if you haven't dealt a Critical Hit Recently"
        builds = [
            {"name": "Default", "base_code": self.code},
            {"name": "Nightscale", "base_code": self.code, "spec": {"equipment": {"Gloves": nightscale}}},
        ]
        report = run_request("compare_scenarios", {
            "builds": builds,
            "selection": {"skill_id": "ThrashingVinesPlayer", "component": "Thrashing Vines"},
            "scenarios": [{"name": name, "config": {**opening, **extra}} for name, extra in (
                ("Opening", {}), ("Blind", {"conditionEnemyBlinded": True}),
                ("Crit", {"conditionCritRecently": True}), ("Low life", {"conditionEnemyLowLife": True}),
                ("Opening again", {}),
            )],
        })
        opening_scene, blind, crit, low, repeat = (scene["builds"] for scene in report["scenarios"])
        self.assertEqual(opening_scene, repeat)
        baseline = opening_scene[0]["result"]
        self.assertEqual("Thunderstorm", opening_scene[0]["original_main_skill"])
        self.assertEqual("Thrashing Vines", baseline["main_skill"])
        self.assertTrue(baseline["mechanic_evidence"]["entangle_accelerated_growth_ii_linked"])
        self.assertTrue(baseline["mechanic_evidence"]["thrashing_vines_blindside_linked"])
        self.assertGreater(blind[0]["result"]["stats"]["CritChance"], baseline["stats"]["CritChance"])
        self.assertGreater(low[0]["result"]["stats"]["AverageDamage"], baseline["stats"]["AverageDamage"])
        self.assertEqual(0, opening_scene[1]["result"]["stats"]["ManaRegenRecovery"])
        self.assertGreater(crit[1]["result"]["stats"]["ManaRegenRecovery"], 0)
        self.assertLess(opening_scene[1]["result"]["feasibility"]["repeated_cast_mana_balance"], 0)
        self.assertFalse(opening_scene[1]["result"]["feasibility"]["passes_snapshot_checks"])
        self.assertFalse(blind[0]["result"]["feasibility"]["rotation_verified"])

    def test_select_entangle_stat_set_and_reject_ambiguous_selection(self):
        selection = {"skill_id": "EntanglePlayer", "component": "Vines"}
        vine = run_request("evaluate", {"base_code": self.code, "spec": {"selection": selection}})
        self.assertEqual("Vines", vine["skill_selection"]["component"])
        self.assertGreater(vine["stats"]["AverageDamage"], 0)
        self.assertIn("overlapping_fissure_and_vine_hits", vine["mechanic_evidence"]["requires_verification"])
        with self.assertRaisesRegex(ValueError, "Unknown skill component"):
            run_request("evaluate", {"base_code": self.code, "spec": {
                "selection": {**selection, "component": "Invalid"},
            }})
        gem = self.request["spec"]["skills"][0][0]
        with self.assertRaisesRegex(ValueError, "Ambiguous active skill"):
            run_request("evaluate", {"base_code": self.code, "spec": {"skills": [[gem], [gem]], "selection": selection}})

    def test_entangle_regenerates_from_measured_mana_deficit(self):
        baseline = copy.deepcopy(self.request["spec"])
        request = {
            "baseline": baseline,
            "selection": {"skill_id": "EntanglePlayer", "component": "Fissures"},
            "criteria": {"mana_mode": "repeated_cast"},
            "scenarios": [{"name": "Opening", "config": {"enemyIsBoss": "Pinnacle", "enemyLevel": 82}}],
        }
        report = run_request("optimize", request)
        candidates = {row["id"]: row for row in report["candidates"]}
        winner = candidates[report["winner"]]
        parent = candidates[winner["parent"]]
        self.assertEqual("CombinedDPS", report["metric"])
        self.assertEqual(2, winner["round"])
        self.assertGreater(winner["score"]["worst_ratio"], 1)
        self.assertFalse(parent["eligible"])
        self.assertIn("mana_sustain", parent["scenarios"][0]["failed_checks"])
        self.assertTrue(winner["eligible"])
        self.assertLess(parent["scenarios"][0]["mana_balance"], 0)
        self.assertGreaterEqual(winner["scenarios"][0]["mana_balance"], 0)
        self.assertEqual([{"scenario": "Opening", "stat": "mana_balance",
                           "value": parent["scenarios"][0]["mana_balance"]}], winner["trigger_evidence"])
        self.assertEqual(winner["scenarios"][0]["value"], report["reopened"][0]["value"])
        self.assertEqual(baseline["main_group"], report["winner_spec"]["main_group"])
        self.assertEqual("conditional", report["status"])
        control, = report["controls"]
        self.assertEqual("without_concentrated_area", control["id"])
        self.assertEqual(parent["scenarios"][0]["value"], control["scenarios"][0]["value"])
        self.assertLess(winner["scenarios"][0]["stats"]["AreaOfEffectRadiusMetres"],
                        control["scenarios"][0]["stats"]["AreaOfEffectRadiusMetres"])
        self.assertEqual("Thunderstorm", run_request("evaluate", {"base_code": report["share_code"]})["main_skill"])

    def test_entangle_vines_are_ranked_by_average_hit(self):
        report = run_request("optimize", {
            "baseline": self.request["spec"],
            "selection": {"skill_id": "EntanglePlayer", "component": "Vines"},
            "criteria": {"mana_mode": "single_cast"},
            "scenarios": [{"name": "Opening", "config": {"enemyIsBoss": "Pinnacle", "enemyLevel": 82}}],
            "rounds": 1,
        })
        self.assertEqual("AverageDamage", report["metric"])
        for candidate in report["candidates"]:
            for row in candidate["scenarios"]:
                self.assertEqual(row["stats"]["AverageDamage"], row["value"])

    def test_scenarios_reset_saved_combat_conditions(self):
        shock = {"conditionEnemyShocked": True, "conditionShockEffect": 20}
        quest = "questAct 4Halls Of The DeadNgamahu's Test"
        changed = run_request("evaluate", {"base_code": self.code, "spec": {
            "config": {**shock, "conditionCritRecently": True, quest: "+5% to Fire Resistance"},
        }})
        self.assertTrue(changed["config"]["conditionEnemyShocked"])
        common = {"enemyIsBoss": "Pinnacle", "enemyLevel": 82}
        request = {
            "builds": [{"name": "Default", "base_code": self.code},
                       {"name": "Saved shock", "base_code": changed["share_code"]}],
            "selection": {"skill_id": "EntanglePlayer", "component": "Fissures"},
            "criteria": {"minimum_resistances": {"Cold": 76}, "mana_mode": "single_cast"},
            "scenarios": [{"name": "Opening", "config": common}, {"name": "Shock", "config": {**common, **shock}}],
        }
        report = run_request("compare_scenarios", request)
        opening, shocked = (scene["builds"] for scene in report["scenarios"])
        baseline, saved = (row["result"] for row in opening)
        self.assertEqual(baseline["stats"]["CombinedDPS"], saved["stats"]["CombinedDPS"])
        self.assertAlmostEqual(baseline["stats"]["CombinedDPS"], shocked[0]["result"]["stats"]["CombinedDPS"] / 1.2)
        self.assertEqual(shocked[0]["result"]["stats"]["CombinedDPS"], shocked[1]["result"]["stats"]["CombinedDPS"])
        self.assertFalse(saved["mechanic_evidence"]["enemy_shocked_configured"])
        self.assertFalse(saved["mechanic_evidence"]["recent_critical_hit_configured"])
        self.assertEqual("+5% to Fire Resistance", saved["config"][quest])
        self.assertEqual(20, shocked[1]["effective_combat_config"]["conditionShockEffect"])
        self.assertTrue(shocked[1]["effective_combat_config"]["conditionEnemyShocked"])
        checks = saved["feasibility"]["checks"]
        self.assertEqual("unmet", checks["Cold_resistance"]["status"])
        self.assertEqual("not_applicable", checks["mana_sustain"]["status"])
        self.assertEqual("met", checks["mana_pool"]["status"])


class GrantedAnchorTest(unittest.TestCase):
    def test_gem_group_warning_uses_reconciled_import(self):
        spark = [{"id": "Metadata/Items/Gems/SkillGemSpark", "level": 1}]
        saved = run_request("evaluate", {"spec": {"level": 90, "skills": [spark] * 9}})
        doc = ElementTree.fromstring(saved["xml"])
        skills = doc.find("./Skills/SkillSet")
        extra = copy.deepcopy(skills.find("./Skill"))
        skills.append(extra)
        extra.set("source", "Item:99:Removed Wand")
        stale = run_request("evaluate", {"base_xml": ElementTree.tostring(doc, encoding="unicode")})
        self.assertFalse(any("too many gem groups" in warning for warning in stale["warnings"]))
        extra.attrib.pop("source")
        excess = run_request("evaluate", {"base_xml": ElementTree.tostring(doc, encoding="unicode")})
        self.assertTrue(any("too many gem groups" in warning for warning in excess["warnings"]))

    def test_hollow_sources_and_eligible_linked_attack(self):
        spec = {
            "class": "Monk", "ascendancy": "Martial Artist", "level": 90,
            "passives": [34081, 19370, 36643, 1739],
            "equipment": {"Weapon 1": "Rarity: NORMAL\nLunar Quarterstaff"},
            "skills": [[{"id": "Metadata/Items/Gems/SkillGemWhirlingAssault", "level": 1}]],
        }
        bare = run_request("evaluate", {"spec": spec})
        self.assertEqual("missing_linked_attack", bare["skill_sources"]["MetaHollowFormPlayer"]["status"])
        self.assertEqual(19370, bare["skill_sources"]["HollowFocusPlayer"]["passive_id"])
        doc = ElementTree.fromstring(bare["xml"])
        skills = doc.find("./Skills/SkillSet")
        attack = skills.find("./Skill/Gem[@skillId='WhirlingAssaultPlayer']")
        form = skills.find("./Skill[@source='Tree:1739']")
        focus = skills.find("./Skill[@source='Tree:19370']")
        form.append(copy.deepcopy(attack))
        active = run_request("evaluate", {"base_xml": ElementTree.tostring(doc, encoding="unicode")})
        self.assertEqual("WhirlingAssaultPlayer", active["skill_sources"]["MetaHollowFormPlayer"]["linked_attack"])
        saved = run_request("evaluate", {"base_code": active["share_code"]})
        self.assertEqual(active["skill_sources"], saved["skill_sources"])
        payload = form.findall("Gem")[1]
        payload.attrib.update(nameSpec="Fireball", skillId="FireballPlayer", gemId="Metadata/Items/Gems/SkillGemFireball")
        ineligible = run_request("evaluate", {"base_xml": ElementTree.tostring(doc, encoding="unicode")})
        self.assertEqual("ineligible_linked_attack", ineligible["skill_sources"]["MetaHollowFormPlayer"]["status"])
        for group in (form, focus):
            group.attrib.pop("source")
        tree = doc.find("./Tree/Spec")
        tree.set("nodes", ",".join(x for x in tree.get("nodes").split(",") if x not in ("1739", "19370")))
        ghost = run_request("evaluate", {"base_xml": ElementTree.tostring(doc, encoding="unicode")})
        self.assertEqual("unresolved_grant", ghost["skill_sources"]["HollowFocusPlayer"]["status"])
        self.assertEqual("unresolved_grant", ghost["skill_sources"]["MetaHollowFormPlayer"]["status"])
        passive = run_request("review_anchor", {"kind": "passive", "id": 1739})
        self.assertIn("MetaHollowFormPlayer", passive["interactions"][0]["skills"])

    def test_item_grant_disappears_with_its_source(self):
        equipment = {"Weapon 1": "Rarity: RARE\nReap Anchor\nReaping Staff\n--------\nGrants Skill: Level 19 Reap"}
        report = run_request("compare_scenarios", {
            "builds": [{"name": "Equipped", "spec": {"level": 90, "equipment": equipment}},
                       {"name": "Removed", "spec": {"level": 90}}],
            "selection": {"skill_id": "ReapPlayer"},
            "optimization": {"anchors": [{"kind": "skill", "id": "ReapPlayer"}], "metric": "EnergyShield"},
            "scenarios": [{"name": "Boss", "config": {"enemyIsBoss": "Pinnacle", "enemyLevel": 82}}],
        })
        equipped, removed = report["scenarios"][0]["builds"]
        self.assertEqual("available", equipped["result"]["skill_sources"]["ReapPlayer"]["status"])
        self.assertEqual("Weapon 1", equipped["result"]["skill_sources"]["ReapPlayer"]["slot"])
        self.assertIn("Missing enabled active skill", removed["error"])
        self.assertIn({"name": "Removed", "reason": "evaluation_error"}, report["scenarios"][0]["ranking"]["excluded"])


class ABBenchmarkTest(unittest.TestCase):
    league = "forbiddenrites"

    def group(self, name, ranks):
        return {
            "id": name, "league": self.league, "order": "level descending",
            "filters": {"ascendancy": "Gemling Legionnaire", "item": "The Taming", "skill": "Twister"},
            "candidates": [{"rank": rank, "url": self.url(f"Fixture-{rank}")} for rank in ranks],
        }

    def url(self, name):
        return f"https://poe.ninja/poe2/builds/{self.league}/character/BuildMakerFixture-0000/{name}"

    def test_ab_keeps_totem_and_direct_deliveries_separate(self):
        request = json.loads((ROOT / "tests/fixtures/build_maker_spark_infernalist.json").read_text(encoding="utf-8"))
        spec = request["baseline"]
        spec["skills"][0].pop()
        built = run_request("evaluate", {"spec": spec})
        document = ElementTree.fromstring(built["xml"])
        group = document.find("./Skills/SkillSet/Skill")
        group.set("mainActiveSkill", "2")
        group.set("mainActiveSkillCalcs", "2")
        group.insert(0, ElementTree.Element("Gem", {
            "gemId": "Metadata/Items/Gems/SkillGemMetaSpellTotem", "skillId": "SummonMetaTotemSpellTotemPlayer",
            "nameSpec": "Spell Totem", "enabled": "true", "enableGlobal1": "true", "enableGlobal2": "true",
            "level": "1", "quality": "0", "count": "1",
        }))
        candidate = self.group("spark", [1])
        candidate["filters"] = {"skill": "Spark"}
        sample = run_request("sample_ab", {"seed": 42, "groups": [candidate]})
        report = run_request("run_ab", {"sample": sample, "pairs": {"spark": {
            "reference": {"url": self.url("Fixture-1"), "base_xml": ElementTree.tostring(document, encoding="unicode")},
            "build": {"base_code": built["share_code"]}, "selection": request["selection"],
            "criteria": request["criteria"], "scenarios": request["scenarios"],
        }}})
        row = report["pairs"][0]["scenarios"][0]
        self.assertEqual(["totem"], row["A"]["selection"]["execution_modes"])
        self.assertEqual(["direct"], row["B"]["selection"]["execution_modes"])
        self.assertEqual("met", row["A"]["feasibility"])
        self.assertEqual("met", row["B"]["feasibility"])
        self.assertEqual("not_comparable", row["status"])
        self.assertNotIn("leader", row)
        self.assertIn("skill_execution_mismatch", {item["issue"] for item in report["review_queue"]})

    def test_selected_ward_skill_reports_its_pool_and_cost(self):
        spec = {"level": 90, "skills": [[{"id": "Metadata/Items/Gems/SkillGemGrimPillars", "level": 1}]]}
        without_ward = run_request("evaluate", {"spec": spec})
        equipped = {**spec, "equipment": {"Body Armour": "Rarity: NORMAL\nRuneforged Glorious Plate"}}
        with_ward = run_request("evaluate", {"spec": equipped})
        for output, status in ((without_ward, "unmet"), (with_ward, "met")):
            check = output["feasibility"]["checks"]["ward_pool"]
            self.assertEqual(status, check["status"])
            self.assertEqual(output["stats"]["Ward"], check["available"])
            self.assertEqual(output["stats"]["WardCost"], check["cost"])

    def test_sampling_is_reproducible_and_respects_rank_cutoff(self):
        groups = [self.group("twister", [24, 1, 3, 2]), self.group("empty", [24])]
        first = run_request("sample_ab", {"seed": 42, "top_n": 3, "groups": groups})
        second = run_request("sample_ab", {"seed": 42, "top_n": 3, "groups": [
            {**group, "candidates": list(reversed(group["candidates"]))} for group in groups
        ]})
        self.assertEqual(first, second)
        self.assertEqual([1, 2, 3], [row["rank"] for row in first["groups"][0]["pool"]])
        self.assertIn(first["groups"][0]["selected"], first["groups"][0]["pool"])
        self.assertIsNone(first["groups"][1]["selected"])
        tampered = copy.deepcopy(first)
        tampered["groups"][0]["selected"]["url"] = self.url("Different")
        with self.assertRaisesRegex(ValueError, "changed after the draw"):
            run_request("run_ab", {"sample": tampered, "pairs": {}})

    def test_feasibility_audit_identifies_shared_scenario_penalty(self):
        spec = {"level": 90, "skills": [[{"id": "Metadata/Items/Gems/SkillGemSpark", "level": 1}]]}
        saved = run_request("evaluate", {"spec": {**spec, "config": {"resistancePenalty": 0}}})
        group = self.group("spark", [1])
        group["filters"] = {"skill": "Spark"}
        plan = run_request("sample_ab", {"seed": 42, "groups": [group]})
        pair = {
            "reference": {"url": self.url("Fixture-1"), "base_code": saved["share_code"]},
            "build": {"spec": spec}, "selection": {"skill_id": "SparkPlayer", "component": "Base"},
            "criteria": {"minimum_resistances": {"Fire": 0}},
        }
        report = run_request("run_ab", {"sample": plan, "pairs": {"spark": pair}})
        scenario = report["pairs"][0]["scenarios"][0]
        for side, origin in (("A", "scenario"), ("B", "saved")):
            fire = scenario[side]["feasibility_diagnostics"]["checks"]["Fire_resistance"]
            self.assertEqual(origin, fire["first_observed"])
            self.assertEqual(saved["stats"]["FireResist"] - 60, fire["history"]["evaluated"]["actual"])
        self.assertEqual(0, scenario["A"]["feasibility_diagnostics"]["context"]["reloaded"]["resistance_penalty"])
        self.assertEqual(-60, scenario["A"]["feasibility_diagnostics"]["context"]["scenario"]["resistance_penalty"])

    def test_unused_weapon_passives_are_informational(self):
        fixture = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        built = run_request("evaluate", fixture)
        xml = ElementTree.fromstring(built["xml"])
        tree = xml.find("./Tree/Spec")
        ElementTree.SubElement(tree, "WeaponSet2", {"nodes": str(fixture["spec"]["passives"][0])})
        saved = run_request("evaluate", {"base_xml": ElementTree.tostring(xml, encoding="unicode")})
        warning = "You have 1 Weapon set 1 passives available"
        self.assertIn(warning, saved["warnings"])
        self.assertIn(warning, saved["feasibility"]["informational_warnings"])
        self.assertEqual({"status": "met", "count": 1, "blocking_count": 0},
                         saved["feasibility"]["checks"]["pob_warnings"])

    def test_screening_draws_only_verified_references(self):
        fixture = json.loads(TWISTER_SCENARIOS.read_text(encoding="utf-8"))["builds"][1]["spec"]
        export = run_request("evaluate", {"spec": fixture})["share_code"]
        group = self.group("twister", [1, 2, 3, 4, 5, 11])
        wrong_skill = {**self.group("wrong", [6]), "filters": {"skill": "Lightning Spear"}}
        template = {"build": {"spec": fixture}, "selection": {"skill_id": "TwisterPlayer"}}
        request = {
            "seed": "screen", "count": 1, "groups": [group, wrong_skill],
            "templates": {"twister": template, "wrong": template},
            "exports": {self.url(f"Fixture-{index}"): {"base_code": export} for index in (1, 2, 6)},
            "exclude_urls": [self.url("Fixture-5")],
        }
        report = run_request("screen_ab", request)
        rows = {row["rank"]: row for row in report["candidates"]}
        self.assertEqual({1, 2, 3, 4, 5, 6}, set(rows))
        self.assertEqual(2, report["eligible_count"])
        self.assertEqual(["missing_export"], rows[3]["reasons"])
        self.assertEqual(["baseline_sample"], rows[5]["reasons"])
        self.assertEqual(["reference_main_skill_mismatch"], rows[6]["reasons"])
        selected = report["selected"][0]
        self.assertIn(selected["rank"], (1, 2))
        benchmark = run_request("run_ab", report["benchmark_request"])
        self.assertEqual(selected["url"], benchmark["pairs"][0]["selected"]["url"])
        self.assertEqual("tie", benchmark["pairs"][0]["scenarios"][0]["leader"])

    def test_each_group_keeps_its_draw_when_a_pair_is_unavailable(self):
        plan = run_request("sample_ab", {"seed": 42, "groups": [
            self.group("missing", [1]), self.group("bad-export", [2]), self.group("wrong-url", [3]),
        ]})
        comparison = {"build": {"spec": {"level": 90}},
                      "selection": {"skill_id": "TwisterPlayer", "component": "Twister"}}
        report = run_request("run_ab", {"sample": plan, "pairs": {
            "bad-export": {**comparison, "reference": {"url": self.url("Fixture-2"), "base_code": "invalid"}},
            "wrong-url": {**comparison, "reference": {"url": self.url("Fixture-4"), "base_code": "invalid"}},
        }})
        self.assertEqual(["awaiting_pair", "error", "error"], [row["status"] for row in report["pairs"]])
        self.assertIn("Invalid PoB2 share code", report["pairs"][1]["error"])
        self.assertIn("seeded draw", report["pairs"][2]["error"])

    def test_local_cli_reads_export_file_and_keeps_missing_files_local_to_pair(self):
        plan = run_request("sample_ab", {"seed": 42, "groups": [
            self.group("existing", [1]), self.group("missing", [2]),
        ]})
        pairs = {}
        for name, rank in (("existing", 1), ("missing", 2)):
            pairs[name] = {
                "reference": {"url": self.url(f"Fixture-{rank}"), "base_code_file": f"{name}.txt"},
                "build": {"spec": {"level": 90}},
                "selection": {"skill_id": "TwisterPlayer", "component": "Twister"},
            }
        with tempfile.TemporaryDirectory() as directory:
            request = Path(directory) / "request.json"
            request.write_text(json.dumps({"sample": plan, "pairs": pairs}), encoding="utf-8")
            request.with_name("existing.txt").write_text("invalid\n", encoding="utf-8-sig")
            process = subprocess.run(
                [sys.executable, "-B", str(TOOLS / "build_maker.py"), "run_ab", str(request)],
                cwd=ROOT, capture_output=True, text=True, check=True,
            )
        existing, missing = json.loads(process.stdout)["pairs"]
        self.assertIn("Invalid PoB2 share code", existing["error"])
        self.assertIn("missing.txt", missing["error"])

    def test_live_engine_comparison_reports_only_material_review(self):
        fixture = json.loads(TWISTER_SCENARIOS.read_text(encoding="utf-8"))["builds"][1]["spec"]
        own = {**fixture, "skills": [group for group in fixture["skills"]
                                    if group[0]["id"] != "Metadata/Items/Gems/SkillGemTrinity"]}
        reference = run_request("evaluate", {"spec": fixture})["share_code"]
        plan = run_request("sample_ab", {"seed": "repeatable", "groups": [self.group("twister", [1])]})
        common = {"enemyIsBoss": "Pinnacle", "enemyLevel": 82, "whirlwindStages": 3}
        report = run_request("run_ab", {"sample": plan, "pairs": {
            "twister": {
                "reference": {"url": self.url("Fixture-1"), "base_code": reference},
                "build": {"spec": own},
                "selection": {"skill_id": "TwisterPlayer"},
                "optimization": {"metric": "CombinedDPS"},
                "scenarios": [{"name": "Opening", "config": {**common, "configResonanceCount": 0}},
                              {"name": "Charged", "config": {**common, "configResonanceCount": 300},
                               "runtime_checks": ["Measure Resonance uptime."]}],
            },
        }})
        row = report["pairs"][0]
        self.assertEqual("completed", row["status"])
        self.assertEqual(["B", "A"], [scene["leader"] for scene in row["scenarios"]])
        self.assertEqual("conditional", row["scenarios"][1]["status"])
        self.assertNotIn("details", row)
        queue = report["review_queue"]
        self.assertEqual({"material_damage_delta", "runtime_evidence_needed", "leader_changes_by_scenario"},
                         {entry["issue"] for entry in queue})
        self.assertTrue(all(entry.get("scenarios", ["Charged"]) == ["Charged"] for entry in queue))
        self.assertIn("skills", row["changes"])

    def test_skill_selection_preserves_saved_copy_and_reports_unresolved_duplicates(self):
        fixture = json.loads(TWISTER_SCENARIOS.read_text(encoding="utf-8"))["builds"][1]["spec"]
        full_links = fixture["skills"][0]
        skills = [[full_links[0]], full_links, [{"id": "Metadata/Items/Gems/SkillGemSpark"}]]
        report = run_request("compare_scenarios", {
            "builds": [
                {"name": "Saved Twister", "spec": {**fixture, "skills": skills, "main_group": 2}},
                {"name": "Saved Spark", "spec": {**fixture, "skills": skills, "main_group": 3}},
            ],
            "resolve_selection": True,
            "selection": {"skill_id": "TwisterPlayer", "component": "Twister"},
            "scenarios": [{"name": "Opening", "config": {"enemyIsBoss": "Pinnacle", "enemyLevel": 82}}],
        })
        saved, ambiguous = report["scenarios"][0]["builds"]
        self.assertEqual("saved_main_skill", saved["selection_resolution"]["rule"])
        self.assertEqual(2, saved["selection_resolution"]["socket_group"])
        self.assertGreater(saved["result"]["stats"]["CombinedDPS"], 0)
        self.assertIn("Ambiguous active skill", ambiguous["error"])

    def test_alternate_weapon_set_is_probed_and_reverified(self):
        fixture = json.loads(TWISTER_SCENARIOS.read_text(encoding="utf-8"))["builds"][1]["spec"]
        skills = [fixture["skills"][0], [{"id": "Metadata/Items/Gems/SkillGemSpark"}]]
        native = run_request("evaluate", {"spec": {**fixture, "skills": skills, "main_group": 2}})
        xml = ElementTree.fromstring(native["xml"])
        xml.find("./Items").set("useSecondWeaponSet", "true")
        xml.find("./Items/ItemSet").set("useSecondWeaponSet", "true")
        alternate = ElementTree.tostring(xml, encoding="unicode")
        for slot in xml.findall(".//Slot[@name='Weapon 1']"):
            slot.set("itemId", "0")
        report = run_request("compare_scenarios", {
            "builds": [
                {"name": "Both sets", "base_xml": alternate},
                {"name": "No compatible weapon", "base_xml": ElementTree.tostring(xml, encoding="unicode")},
            ],
            "resolve_selection": True,
            "selection": {"skill_id": "TwisterPlayer", "component": "Twister"},
            "scenarios": [{"name": "Opening", "config": {"enemyIsBoss": "Pinnacle", "enemyLevel": 82}}],
        })
        recovered, unavailable = report["scenarios"][0]["builds"]
        self.assertEqual("Spark", recovered["original_main_skill"])
        resolution = recovered["selection_resolution"]
        self.assertEqual(("alternate_weapon_set", 2, 1), (
            resolution["rule"], resolution["original_weapon_set"], resolution["evaluated_weapon_set"],
        ))
        self.assertGreater(recovered["result"]["stats"]["CombinedDPS"], 0)
        self.assertIn("Missing enabled active skill", unavailable["error"])


if __name__ == "__main__":
    unittest.main()
