"""Verify the packaged worker and native save/compare controls."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_maker import run_request


@unittest.skipUnless(os.name == "nt", "Windows desktop package")
class DesktopBuildMakerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory(prefix="pob-desktop-test-")
        cls.directory = Path(cls.temporary.name)
        cls.worker = ROOT / "runtime/BuildMakerWorker.exe"
        if not cls.worker.is_file():
            raise RuntimeError("Package the desktop worker before running the desktop tests.")
        fixture = json.loads((ROOT / "tests/fixtures/build_maker_spark.json").read_text(encoding="utf-8"))
        fixture["spec"]["tree_version"] = "1_0"
        cls.current = run_request("evaluate", fixture)["xml"]
        cls.environment = os.environ.copy()
        cls.environment["PATH"] = str(ROOT / "runtime") + os.pathsep + str(Path(os.environ["SystemRoot"]) / "System32")
        for key in ("PYTHONPATH", "PYTHONHOME", "POB_CODEX_BRIDGE_DIR"):
            cls.environment.pop(key, None)
        cls.job = cls.directory / "generate"
        cls.job.mkdir()
        (cls.job / "request.json").write_text(json.dumps({
            "arguments": {"skill": "Spark", "ascendancy": "Infernalist", "max_evaluations": 8},
            "current_xml": cls.current,
        }), encoding="utf-8")
        cls.run_worker(cls.job)
        cls.reply = json.loads((cls.job / "result.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    @classmethod
    def run_worker(cls, directory):
        subprocess.run([str(cls.worker), "--gui-job", str(directory)], cwd=ROOT,
                       env=cls.environment, capture_output=True, timeout=150, check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)

    def test_packaged_generation_and_matched_comparison_without_python_path(self):
        self.assertTrue(self.reply["ok"], self.reply)
        result = self.reply["result"]
        self.assertIn("Modeled equipment", result["xml"])
        comparison = result["current_comparison"]["scenarios"][0]
        self.assertEqual(["Current", "Generated"], [row["name"] for row in comparison["builds"]])
        for row in comparison["builds"]:
            self.assertEqual("Pinnacle", row["applied_config"]["enemyIsBoss"])
            self.assertEqual(82, row["applied_config"]["enemyLevel"])
        self.assertEqual("met", comparison["builds"][1]["result"]["feasibility"]["status"])
        self.assertTrue((self.job / "progress.json").is_file())

    def test_cancel_active_evaluation_and_retry(self):
        job = self.directory / "cancel"
        job.mkdir()
        (job / "request.json").write_text(json.dumps({
            "arguments": {"skill": "Ice Shot", "ascendancy": "Deadeye", "max_evaluations": 16},
        }), encoding="utf-8")
        process = subprocess.Popen([str(self.worker), "--gui-job", str(job)], cwd=ROOT,
                                   env=self.environment, creationflags=subprocess.CREATE_NO_WINDOW)
        try:
            deadline = time.monotonic() + 20
            while not (job / "progress.json").exists() and time.monotonic() < deadline:
                time.sleep(.1)
            self.assertTrue((job / "progress.json").is_file())
            (job / "cancel").write_text("cancel")
            process.wait(timeout=20)
            reply = json.loads((job / "result.json").read_text(encoding="utf-8"))
            self.assertFalse(reply["ok"])
            self.assertTrue(reply["cancelled"])
            (job / "cancel").unlink()
            (job / "request.json").write_text(json.dumps({"arguments": {
                "skill": "Spark", "max_evaluations": 8}}), encoding="utf-8")
            self.run_worker(job)
            reply = json.loads((job / "result.json").read_text(encoding="utf-8"))
            self.assertTrue(reply["ok"], reply)
            self.assertIn("share_code", reply["result"])
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()

    def test_invalid_request_is_a_readable_job_failure(self):
        job = self.directory / "invalid"
        job.mkdir()
        (job / "request.json").write_text(json.dumps({"arguments": {"level": 90}}), encoding="utf-8")
        self.run_worker(job)
        reply = json.loads((job / "result.json").read_text(encoding="utf-8"))
        self.assertFalse(reply["ok"])
        self.assertIn("skill", reply["error"])

    def test_native_controls_save_reopen_compare_and_reject_duplicate_names(self):
        script = self.directory / "controls.lua"
        script.write_text(r'''
package.path = "../runtime/lua/?.lua;../runtime/lua/?/init.lua;" .. package.path
package.cpath = "../runtime/?.dll;" .. package.cpath
local json = require("dkjson")
local input = json.decode(io.read("*a"))
arg = {}
dofile("HeadlessWrapper.lua")
main.disableDevAutoSave = true
loadBuildFromXML(input.current, "Original")
local tab = build.buildMakerTab
local originalName, originalSkill = build.buildName, build.mainSocketGroup
tab.result = input.result
tab.showDetails = true
tab:Draw({ x = 312, y = 32, width = 500, height = 400 }, {})
tab:Draw({ x = 312, y = 32, width = 500, height = 400 }, {})
assert(tab.controls.scrollBar.enabled, "Narrow windows must be scrollable")
main.buildPath = input.directory .. "/"
tab:SaveResult()
local controls = main.popups[1].controls
assert(controls.edit.buf == "Spark - Build Maker", "Use a readable default name")
controls.edit:SetText("Desktop UI Test")
controls.folder.subPath = ""
controls.save.onClick()
local file = assert(io.open(main.buildPath .. "Desktop UI Test.xml", "rb"))
local saved = file:read("*a")
file:close()
assert(saved == input.result.xml)
tab:SaveResult()
controls = main.popups[1].controls
controls.edit:SetText("Desktop UI Test")
controls.folder.subPath = ""
controls.save.onClick()
assert(controls.message.label:find("already exists", 1, true))
main:ClosePopup()
tab.controls.inspect.onClick()
assert(build.viewMode == "COMPARE")
assert(#build.compareTab.compareEntries == 1)
assert(build.buildName == originalName and build.mainSocketGroup == originalSkill)
loadBuildFromXML(saved, "Desktop UI Test")
assert(build.calcsTab.mainEnv.player.mainSkill.activeEffect.grantedEffect.id == "SparkPlayer")
assert(build.calcsTab.mainOutput.CombinedDPS > 0)
print("desktop-controls-ok")
''', encoding="utf-8")
        payload = {"current": self.current, "result": self.reply["result"], "directory": str(self.directory)}
        process = subprocess.run([
            sys.executable, "-B", "-c",
            "import sys; sys.path.insert(0,sys.argv[1]); import build_maker; "
            "build_maker.WORKER=sys.argv[2]; build_maker.run_bundled_lua()",
            str(ROOT / "tools"), str(script),
        ], cwd=ROOT / "src", input=json.dumps(payload), capture_output=True, text=True, timeout=90)
        self.assertEqual(0, process.returncode, process.stdout + process.stderr)
        self.assertIn("desktop-controls-ok", process.stdout)


if __name__ == "__main__":
    unittest.main()
