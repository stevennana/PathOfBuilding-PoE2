"""Standalone local worker for the PoB Build Maker tab."""

import json
import hashlib
import os
from pathlib import Path
import sys
from xml.etree import ElementTree

from build_maker import ROOT, decode_build, encode_build, run_bundled_lua, run_request
from build_maker_recommend import recommend


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    os.replace(temporary, path)


def run_job(directory):
    directory = Path(directory).resolve()
    cancel = directory / "cancel"
    previous = os.environ.get("POB_BUILD_MAKER_CANCEL_FILE")
    os.environ["POB_BUILD_MAKER_CANCEL_FILE"] = str(cancel)
    completed = 0
    def calculate(action, arguments):
        nonlocal completed
        if cancel.exists():
            raise RuntimeError("Build Maker cancelled.")
        stage = "Finding skills and equipment" if action == "generation_data" else "Evaluating build candidates"
        write_json(directory / "progress.json", {"stage": stage, "completed": completed})
        result = run_request(action, arguments)
        if action != "generation_data":
            completed += len(arguments.get("builds", [None])) * len(arguments.get("scenarios", [None]))
        return result
    try:
        if getattr(sys, "frozen", False):
            sources = json.loads((Path(sys._MEIPASS) / "worker_sources.json").read_text(encoding="utf-8"))
            for name, signature in sources.items():
                source = (ROOT / "tools" / name).read_bytes().replace(b"\r\n", b"\n")
                if hashlib.sha256(source).hexdigest() != signature:
                    raise RuntimeError("The Build Maker component is out of date. Rebuild or reinstall the desktop package.")
        request = json.loads((directory / "request.json").read_text(encoding="utf-8"))
        result = recommend(request["arguments"], calculate)
        if cancel.exists():
            raise RuntimeError("Build Maker cancelled.")
        if result.get("share_code"):
            document = ElementTree.fromstring(decode_build(result["share_code"]))
            notes = document.find("Notes")
            if notes is None:
                notes = ElementTree.SubElement(document, "Notes")
            notes.text = (notes.text or "") + (
                "\nBuild Maker draft\nModeled equipment. Verify crafting, availability and prices.\n"
                "Boss conditions and main-component results are calculated snapshots. "
                "Charge uptime, overlap and full combat rotation require verification.\n")
            result["xml"] = ElementTree.tostring(document, encoding="unicode")
            result["share_code"] = encode_build(result["xml"])
            if request.get("current_xml"):
                write_json(directory / "progress.json", {"stage": "Comparing with your current build",
                                                         "completed": completed})
                try:
                    result["current_comparison"] = run_request("compare_scenarios", {
                        "builds": [{"name": "Current", "base_xml": request["current_xml"]},
                                   {"name": "Generated", "base_code": result["share_code"]}],
                        "selection": result["scope"]["selection"], "resolve_selection": True,
                        "scenarios": result["scope"]["scenarios"], "criteria": result["scope"]["criteria"],
                        "optimization": {"metric": result["metric"], "anchors": [
                            {"kind": "skill", "id": result["scope"]["selection"]["skill_id"]}]},
                    })
                except (ValueError, RuntimeError) as error:
                    result["comparison_error"] = str(error)
        if cancel.exists():
            raise RuntimeError("Build Maker cancelled.")
        write_json(directory / "result.json", {"ok": True, "result": result})
    except (RuntimeError, ValueError, OSError, KeyError) as error:
        write_json(directory / "result.json", {"ok": False, "cancelled": cancel.exists(), "error": str(error)})
    finally:
        if previous is None:
            os.environ.pop("POB_BUILD_MAKER_CANCEL_FILE", None)
        else:
            os.environ["POB_BUILD_MAKER_CANCEL_FILE"] = previous


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        run_bundled_lua()
    elif len(sys.argv) == 3 and sys.argv[1] == "--gui-job":
        run_job(sys.argv[2])
    else:
        raise SystemExit("Use --gui-job DIRECTORY.")
