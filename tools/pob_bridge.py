"""Read completed PoB snapshots; reserve the UI queue for live operations."""

import ctypes
import json
import math
import os
from pathlib import Path
import re
import time
from uuid import uuid4
from xml.etree import ElementTree

_next_cleanup = 0


def cleanup(folder, protected=None):
    global _next_cleanup
    now = time.time()
    if now < _next_cleanup:
        return
    _next_cleanup = now + 60
    # Restrict maintenance to bridge-owned namespaces, never the log database.
    for child, pattern, age in (("requests", r"[a-f0-9]{32}\.(?:request|processing|response|staged)(?:\.[0-9.-]+\.tmp)?", 120),
                                ("build-snapshots", r"[0-9.-]+\.(?:json|xml)(?:\.[0-9.-]+\.tmp)?", 86400)):
        root = folder / child
        if not root.is_dir():
            continue
        for index, path in enumerate(root.iterdir()):
            if index >= 256:
                break
            if re.fullmatch(pattern, path.name) and not (protected and path.name.startswith(protected + ".")):
                try:
                    if path.stat().st_mtime < now - age:
                        path.unlink(missing_ok=True)
                except (FileNotFoundError, PermissionError):
                    pass


def directory():
    configured = os.environ.get("POB_CODEX_BRIDGE_DIR")
    return Path(configured) if configured else Path(os.environ["LOCALAPPDATA"]) / "PoB2CodexBridge"


def read_state(folder):
    try:
        state = json.loads((folder / "build-state.json").read_bytes())
    except FileNotFoundError as error:
        raise RuntimeError("Restart PoB with tools/start_pob_codex.ps1 to enable build snapshots.") from error
    except (ValueError, UnicodeError) as error:
        raise RuntimeError("PoB bridge status is damaged. Restart the bridge-enabled PoB window.") from error
    if not isinstance(state, dict) or state.get("protocol") != 2:
        raise RuntimeError("Restart PoB and the MCP server to use the updated bridge.")
    return state


def process_alive(pid):
    if os.name != "nt" or not isinstance(pid, int) or pid <= 0:
        return None
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = kernel.OpenProcess(0x100000, False, pid)
    if not handle:
        return False if ctypes.get_last_error() == 87 else None
    pointer = ctypes.c_void_p(handle)
    try:
        result = kernel.WaitForSingleObject(pointer, 0)
        return True if result == 258 else False if result == 0 else None
    finally:
        kernel.CloseHandle(pointer)


def metadata(state):
    now = time.time()
    snapshot = state["snapshot"]
    heartbeat_age = max(0, now - state["heartbeat_at"])
    alive = process_alive(state.get("pid"))
    closed = state["phase"] == "closed" or alive is False
    return {
        "source": "local_snapshot", "session_id": state["session_id"],
        **snapshot, "age_seconds": round(max(0, now - snapshot["published_at"]), 3),
        "heartbeat_at": state["heartbeat_at"], "heartbeat_age_seconds": round(heartbeat_age, 3),
        "ui_status": "closed" if closed else "recently_responding" if heartbeat_age <= 5 else "unresponsive_or_suspended",
        "process_alive": alive, "phase": state["phase"],
        "current_changes_pending": state["phase"] in ("calculating", "changes_pending"),
        "freshness": "last_completed_calculation", "active_build_verified": False,
        "archived": closed, "publish_duration_ms": state.get("publish_duration_ms"),
        "last_request": state.get("last_request"),
    }


def read_build(section="summary"):
    if section not in ("summary", "Items", "Skills", "Tree", "Config"):
        raise ValueError("Unknown build section.")
    folder = directory()
    started = time.monotonic()
    # Generations are immutable. Retry when a fast publisher retired our generation.
    for attempt in range(4):
        state = read_state(folder)
        reference = state.get("snapshot")
        if not reference:
            reason = state.get("last_error") or state.get("phase", "starting")
            raise RuntimeError(f"No completed build snapshot is available ({reason}). Restore PoB and open a build.")
        identity = reference.get("id", "")
        if not isinstance(identity, str) or not re.fullmatch(r"[0-9.-]+", identity):
            raise RuntimeError("PoB snapshot identity is invalid. Restart the bridge-enabled window.")
        cleanup(folder, identity)
        base = folder / "build-snapshots" / identity
        try:
            result = json.loads(Path(str(base) + ".json").read_bytes())
            if section != "summary":
                root = ElementTree.fromstring(Path(str(base) + ".xml").read_bytes())
                node = root.find(section)
                if node is None:
                    raise ValueError(f"PoB did not export the {section} section.")
                result = {"name": result["name"], "section": section,
                          "xml": ElementTree.tostring(node, encoding="unicode")}
        except FileNotFoundError:
            if attempt == 3:
                raise RuntimeError("The completed snapshot is missing. Restore PoB to publish it again.")
            time.sleep(.02)
            continue
        if not isinstance(result, dict):
            raise RuntimeError("The build summary is damaged. Restore PoB to publish it again.")
        # A build switch/restart must not return a different session's active build.
        latest = read_state(folder)
        if latest.get("session_id") != state["session_id"] or (latest.get("snapshot") or {}).get("build_id") != reference["build_id"]:
            if attempt == 3:
                raise RuntimeError("PoB is switching builds. Try reading the build again.")
            continue
        result["snapshot"] = metadata(state)
        result["snapshot"]["read_duration_ms"] = round((time.monotonic() - started) * 1000, 3)
        return result


def bridge_call(action, arguments, *, timeout=None):
    folder = directory()
    state = read_state(folder)
    if state["phase"] == "closed" or process_alive(state.get("pid")) is False:
        raise RuntimeError("The bridge-enabled PoB window is closed. Open it before requesting a live operation.")
    if time.time() - state["heartbeat_at"] > 5:
        raise RuntimeError("PoB's UI is not responding. Restore its window before requesting a live operation; build snapshots remain readable.")
    if action == "set_checkbox" and (state["phase"] != "ready" or not state.get("snapshot")):
        raise RuntimeError("Let PoB finish calculating and publishing the active build before editing it.")
    queue = folder / "requests"
    queue.mkdir(exist_ok=True)
    cleanup(folder, (state.get("snapshot") or {}).get("id"))
    request_id = uuid4().hex
    pending = queue / f"{request_id}.request"
    staged = queue / f"{request_id}.staged"
    response = queue / f"{request_id}.response"
    timeout = timeout if timeout is not None else 25 if action == "read_character" else 4
    request = json.dumps({
        "id": request_id, "session_id": state["session_id"], "action": action, "args": arguments,
        "expected_snapshot": state.get("snapshot"), "deadline": math.ceil(time.time() + timeout),
    }).encode("utf-8")
    if len(request) > 8192:
        raise ValueError("PoB request is too large.")
    started = time.monotonic()
    try:
        staged.write_bytes(request)
        os.replace(staged, pending)
        while time.monotonic() - started < timeout:
            try:
                reply = json.loads(response.read_bytes())
            except FileNotFoundError:
                time.sleep(.05)
                continue
            if "error" in reply:
                message = reply["error"]
                if "retryAt" in reply:
                    message += f" Retry in {max(1, reply['retryAt'] - int(time.time()))} seconds."
                raise RuntimeError(message)
            result = reply["result"]
            result.update(request_id=request_id, session_id=state["session_id"],
                          bridge_duration_ms=round((time.monotonic() - started) * 1000, 3))
            return result
        if action == "set_checkbox":
            raise RuntimeError("PoB did not acknowledge the edit. Restore PoB and read the build before retrying; the edit may already have applied.")
        raise RuntimeError("PoB did not respond. Restore the bridge-enabled window and try again.")
    finally:
        # Only this request's files: no shared pending slot, no other caller to unlink.
        for suffix in ("staged", "request", "processing", "response"):
            try:
                (queue / f"{request_id}.{suffix}").unlink(missing_ok=True)
            except PermissionError:
                pass  # The UI currently owns this file; it also removes claimed requests.
