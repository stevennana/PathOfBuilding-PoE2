"""Exercise request-only generation through PoB and the public command/tool interfaces."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_maker import run_request
from build_maker_recommend import recommend


class RequestGenerationTest(unittest.TestCase):
    def assert_generated(self, result):
        self.assertEqual("conditional_recommendation", result["status"], result["candidates"])
        self.assertTrue(result["spec"]["passives"])
        self.assertTrue(result["spec"]["equipment"])
        self.assertIn("equipment_realization", result["evidence_gaps"])
        for scene in result["evaluation"]["scenarios"]:
            self.assertEqual(["finalist"], [row["name"] for row in scene["ranking"]["ranked"]])
            value = scene["builds"][0]["result"]
            self.assertGreater(value["stats"][result["metric"]], 0)
            self.assertEqual("met", value["feasibility"]["status"])
            self.assertEqual(["direct"], value["skill_selection"]["execution_modes"])

    def test_attack_request_builds_and_reopens_without_supplied_candidates(self):
        request = {"skill": "Ice Shot", "ascendancy": "Deadeye", "max_evaluations": 8,
                   "previous_identity": {layer: "0" * 64 for layer in ("L1", "L2", "L3", "L4")}}
        observed = []
        def engine(action, arguments):
            observed.append((action, arguments))
            return run_request(action, arguments)
        result = recommend(request, engine)
        self.assert_generated(result)
        self.assertLessEqual(result["evaluations"], request["max_evaluations"])
        self.assertEqual(result["evaluations"], sum(
            len(args.get("builds", [None])) * len(args.get("scenarios", [None]))
            for action, args in observed if action != "generation_data"))
        self.assertEqual("Ranger", result["spec"]["class"])
        self.assertEqual(["L1", "L2", "L3", "L4"], result["invalidated_layers"])
        self.assertNotIn("previous_identity", result["scope"])
        self.assertLessEqual(len(result["candidates"][0]["spec"]["passives"]), 88)
        reopened = run_request("evaluate", {"base_code": result["share_code"], "criteria": result["scope"]["criteria"]})
        measured = result["evaluation"]["scenarios"][0]["builds"][0]["result"]
        self.assertAlmostEqual(measured["stats"][result["metric"]], reopened["stats"][result["metric"]])
        self.assertEqual(result["spec"]["selection"], result["scope"]["selection"])

    def test_spell_request_through_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "request.json"
            path.write_text(json.dumps({"skill": "Spark", "ascendancy": "Infernalist", "max_evaluations": 8}))
            process = subprocess.run([sys.executable, "-B", str(ROOT / "tools/build_maker.py"),
                                      "recommend", str(path)], cwd=ROOT, capture_output=True, text=True, check=True)
        result = json.loads(process.stdout)
        self.assert_generated(result)
        self.assertEqual(("Witch", "Infernalist"), (result["spec"]["class"], result["spec"]["ascendancy"]))

    def test_item_first_request_through_mcp_resolves_skill_and_repairs_resistances(self):
        payload = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": "recommend_build", "arguments": {
                       "item": "The Taming", "ascendancy": "Deadeye", "max_evaluations": 16}}}
        process = subprocess.run([sys.executable, "-B", str(ROOT / "tools/pob_mcp.py")],
                                 input=json.dumps(payload) + "\n", cwd=ROOT,
                                 capture_output=True, text=True, check=True)
        reply = json.loads(process.stdout)["result"]
        self.assertFalse(reply.get("isError"), reply)
        result = json.loads(reply["content"][0]["text"])
        self.assert_generated(result)
        self.assertEqual("TwisterPlayer", result["scope"]["selection"]["skill_id"])
        self.assertIn("The Taming", result["spec"]["equipment"]["Ring 1"])
        self.assertEqual("unmet", result["candidates"][0]["feasibility"]["status"])
        self.assertEqual("balanced-0", result["candidates"][1]["parent"])
        anchors = result["evaluation"]["scenarios"][0]["builds"][0]["result"]["anchor_checks"]
        self.assertTrue(all(row["source"]["status"] == "available" for row in anchors))

    def test_impossible_resistance_target_returns_bounded_failures(self):
        result = run_request("recommend", {"skill": "Ice Shot", "max_evaluations": 8,
                                          "criteria": {"minimum_resistances": {"Fire": 1000}}})
        self.assertEqual("no_feasible_candidate", result["status"])
        self.assertLessEqual(result["evaluations"], 8)
        self.assertTrue(result["candidates"])
        self.assertNotIn("share_code", result)
        self.assertIn("data_and_engine_digest", result["provenance"])

    def test_invalid_requests_stop_before_engine_work(self):
        def engine(*args):
            self.fail("Invalid requests must be rejected before starting PoB.")
        for request in ({}, {"skill": "Spark", "baseline": {}}, {"skill": "Spark", "max_evaluations": True},
                        {"skill": "Spark", "level": 70, "passive_budget": 80},
                        {"skill": "Spark", "criteria": {"mana_mode": "ignore"}}):
            with self.subTest(request=request), self.assertRaises(ValueError):
                recommend(request, engine)


if __name__ == "__main__":
    unittest.main()
