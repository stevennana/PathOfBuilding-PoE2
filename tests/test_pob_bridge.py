"""Snapshot consistency and request ownership at the desktop bridge boundary."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import pob_bridge
import pob_mcp


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="pob-bridge-test-")
        self.folder = Path(self.temporary.name)
        (self.folder / "build-snapshots").mkdir()
        (self.folder / "requests").mkdir()
        self.environment = patch.dict(os.environ, {"POB_CODEX_BRIDGE_DIR": str(self.folder)})
        self.environment.start()
        self.addCleanup(self.temporary.cleanup)
        self.addCleanup(self.environment.stop)
        self.state = {"protocol": 2, "session_id": "test", "pid": os.getpid(),
                      "phase": "ready", "heartbeat_at": time.time(),
                      "snapshot": {"id": "1-2-3", "build_id": "build-one", "revision": 1,
                                   "published_at": time.time(), "output_revision": 1}}
        self.write_state()

    def write_state(self):
        (self.folder / "build-state.json").write_text(json.dumps(self.state), encoding="utf-8")

    def test_cached_summary_sections_and_restart_never_claim_live_state(self):
        base = self.folder / "build-snapshots/1-2-3"
        Path(str(base) + ".json").write_text(json.dumps({"name": "Unsaved build", "PlayerStat": [{"stat": "Life", "value": "123"}]}))
        Path(str(base) + ".xml").write_text("invalid XML proves summary does not parse the full build")
        self.state["heartbeat_at"] -= 60
        self.write_state()
        result = pob_mcp.call_tool("read_build", {})
        self.assertEqual("Unsaved build", result["name"])
        self.assertEqual("unresponsive_or_suspended", result["snapshot"]["ui_status"])
        self.assertFalse(result["snapshot"]["active_build_verified"])
        self.assertEqual([], list((self.folder / "requests").iterdir()))
        Path(str(base) + ".xml").write_text('<PathOfBuilding2><Config><Input name="useFrenzyCharges" boolean="true"/></Config></PathOfBuilding2>')
        self.assertIn('boolean="true"', pob_bridge.read_build("Config")["xml"])
        self.state["phase"] = "closed"
        self.write_state()
        self.assertTrue(pob_bridge.read_build()["snapshot"]["archived"])
        self.state.update(session_id="restarted", phase="starting", snapshot=None)
        self.write_state()
        with self.assertRaisesRegex(RuntimeError, "No completed"):
            pob_bridge.read_build()
        # The other agent's archive tools bypass build state entirely.
        with patch.object(pob_mcp.pob_log, "query", return_value={"archive": True}) as query:
            self.assertEqual({"archive": True}, pob_mcp.call_tool("read_game_log", {}))
            query.assert_called_once_with({}, private=False)

    def test_timeout_cleans_only_owned_files_and_next_request_succeeds(self):
        queue = self.folder / "requests"
        survivor = queue / ("f" * 32 + ".request")
        survivor.write_text("another caller")
        with self.assertRaisesRegex(RuntimeError, "did not respond"):
            pob_bridge.bridge_call("read_character", {"name": "Test"}, timeout=.1)
        self.assertEqual([survivor], list(queue.iterdir()))
        finished = threading.Event()
        errors = []
        def responder():
            try:
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    for pending in queue.glob("*.request"):
                        if pending == survivor:
                            continue
                        request = json.loads(pending.read_bytes())
                        response = queue / (request["id"] + ".response")
                        response.write_text(json.dumps({"result": {"name": "Test"}}))
                        return
                    time.sleep(.01)
                errors.append("No request reached the queue")
            finally:
                finished.set()
        thread = threading.Thread(target=responder)
        thread.start()
        try:
            result = pob_bridge.bridge_call("read_character", {"name": "Test"}, timeout=2)
            self.assertEqual("Test", result["name"])
            self.assertEqual("test", result["session_id"])
        finally:
            finished.wait(4)
            thread.join(4)
        self.assertFalse(errors, errors)
        self.assertEqual([survivor], list(queue.iterdir()))

    @unittest.skipUnless(os.name == "nt", "Bundled Windows LuaJIT")
    def test_lua_snapshot_preserves_edits_and_expired_commands_do_not_execute(self):
        script = self.folder / "bridge.lua"
        script.write_text(r'''
package.path = "../runtime/lua/?.lua;../runtime/lua/?/init.lua;" .. package.path
package.cpath = "../runtime/?.dll;" .. package.cpath
local json = require("dkjson")
local input = json.decode(io.read("*a"))
arg = {}
dofile("HeadlessWrapper.lua")
main.disableDevAutoSave = true
newBuild()
build.skillsTab:PasteSocketGroup("Spark 8/0 1")
runCallback("OnFrame")
local tick = 5000
GetTime = function() return tick end
local bridge = LoadModule("Modules/CodexBridge", input.directory)
local function read(path)
    local file = assert(io.open(path, "rb"))
    local text = file:read("*a"); file:close(); return text
end
local function state() return json.decode(read(input.directory .. "/build-state.json")) end
local function pulse() tick = tick + 300; bridge(main) end
build.notesTab.controls.edit:SetText("^_xFF0000Unsaved note")
build.notesTab.showColorCodes = true
local previousNote, previousParty = build.notesTab.lastContent, build.partyTab.lastContent.Aura
build.partyTab.controls.editAuras:SetText("test unsaved aura")
pulse()
local first = state()
assert(first.phase == "ready", first.last_error)
assert(build.notesTab.controls.edit.buf == "^_xFF0000Unsaved note")
assert(build.notesTab.showColorCodes and build.notesTab.lastContent == previousNote)
assert(build.partyTab.lastContent.Aura == previousParty)
local xml = read(input.directory .. "/build-snapshots/" .. first.snapshot.id .. ".xml")
assert(xml:find("^xFF0000Unsaved note", 1, true))
local summary = json.decode(read(input.directory .. "/build-snapshots/" .. first.snapshot.id .. ".json"))
local foundLife
for _, stat in ipairs(summary.PlayerStat) do
    if stat.stat == "Life" then assert(tonumber(stat.value) == build.calcsTab.mainOutput.Life); foundLife = true end
end
assert(foundLife)
pulse(); assert(state().snapshot.id == first.snapshot.id, "Unchanged builds must not be serialized again")
build.notesTab.controls.edit:SetText("A second unsaved note")
pulse(); assert(state().phase == "changes_pending")
pulse(); assert(state().snapshot.id ~= first.snapshot.id, "Non-calculation edits need a new snapshot")
local notesGeneration = state().snapshot.id
build.partyTab.controls.editAuras:SetText("another unsaved aura")
pulse(); pulse()
assert(state().snapshot.id ~= notesGeneration, "Party text edits need a new snapshot too")
assert(build.partyTab.lastContent.Aura == previousParty)
local live = state()
local names = {}
NewFileSearch = function()
    if #names == 0 then return end
    local index = 1
    return { GetFileName = function() return names[index] end,
             NextFile = function() index = index + 1; return names[index] ~= nil end }
end
local function request(id, session, deadline, expected)
    names = { id .. ".request" }
    local path = input.directory .. "/requests/" .. names[1]
    local file = assert(io.open(path, "wb"))
    file:write(json.encode({ id = id, session_id = session, deadline = deadline,
        action = "set_checkbox", expected_snapshot = expected,
        args = { build_name = build.buildName, option = "useFrenzyCharges", enabled = true } }))
    file:close(); pulse()
end
request(string.rep("a", 32), live.session_id, os.time() - 1, live.snapshot)
assert(not build.configTab.input.useFrenzyCharges, "Expired edits must not run on restore")
request(string.rep("b", 32), "old-session", os.time() + 10, live.snapshot)
assert(not build.configTab.input.useFrenzyCharges, "A restarted session must reject queued edits")
request(string.rep("c", 32), live.session_id, os.time() + 10, first.snapshot)
assert(not build.configTab.input.useFrenzyCharges, "A stale generation must not authorize edits")
request(string.rep("d", 32), live.session_id, os.time() + 10, live.snapshot)
assert(build.configTab.input.useFrenzyCharges, "The current generation can authorize an edit")
local response = json.decode(read(input.directory .. "/requests/" .. string.rep("d", 32) .. ".response"))
assert(response.result.enabled and state().phase == "calculating")
-- Exporting does not mark edits as saved; successful saving commits baselines.
build:SaveDB("normal export")
assert(not build.notesTab.showColorCodes)
assert(build.notesTab.lastContent == previousNote)
assert(build.partyTab.lastContent.Aura == previousParty)
build:ResetModFlags()
assert(build.notesTab.lastContent == build.notesTab.controls.edit.buf)
assert(build.partyTab.lastContent.Aura == build.partyTab.controls.editAuras.buf)
main:SetMode("LIST"); runCallback("OnFrame"); pulse()
assert(not state().snapshot and state().phase == "no_build", "Closing a build must clear the active snapshot")
bridge:Shutdown(); assert(state().phase == "closed")
print("bridge-lua-ok")
''', encoding="utf-8")
        environment = os.environ.copy()
        environment.pop("POB_CODEX_BRIDGE_DIR", None)
        process = subprocess.run([
            sys.executable, "-B", "-c",
            "import sys; sys.path.insert(0,sys.argv[1]); import build_maker; "
            "build_maker.WORKER=sys.argv[2]; build_maker.run_bundled_lua()",
            str(ROOT / "tools"), str(script),
        ], cwd=ROOT / "src", input=json.dumps({"directory": str(self.folder)}),
            env=environment, capture_output=True, text=True, timeout=90)
        self.assertEqual(0, process.returncode, process.stdout + process.stderr)
        self.assertIn("bridge-lua-ok", process.stdout)


if __name__ == "__main__":
    unittest.main()
