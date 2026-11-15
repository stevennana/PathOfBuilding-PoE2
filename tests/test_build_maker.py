import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest
from xml.etree import ElementTree


ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))
from build_maker import decode_build, run_request

EXAMPLE = ROOT / "tests" / "fixtures" / "build_maker_spark.json"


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
        ]
        payload = "\n".join(json.dumps({"jsonrpc": "2.0", "id": index, "method": method, "params": params})
                            for index, (method, params) in enumerate(requests))
        process = subprocess.run(
            [sys.executable, "-B", str(TOOLS / "pob_mcp.py")], input=payload + "\n",
            cwd=ROOT, capture_output=True, text=True, check=True,
        )
        listed, *replies = [json.loads(line)["result"] for line in process.stdout.splitlines()]
        self.assertEqual({"read_build", "read_character", "set_checkbox", "search_build_data",
                          "evaluate_build", "compare_builds"}, {tool["name"] for tool in listed["tools"]})
        for reply in replies:
            self.assertFalse(reply.get("isError"), reply)
        search, evaluation, comparison = [json.loads(reply["content"][0]["text"]) for reply in replies]
        self.assertEqual("Spark", search["results"][0]["name"])
        self.assertEqual(self.built["stats"], evaluation["stats"])
        self.assertEqual("PathOfBuilding2", ElementTree.fromstring(decode_build(evaluation["share_code"])).tag)
        self.assertEqual(0, comparison["candidates"][0]["delta"]["CombinedDPS"])


if __name__ == "__main__":
    unittest.main()
