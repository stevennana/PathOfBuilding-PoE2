"""Local stdio MCP adapter for the Path of Building desktop bridge."""

import json
import os
from pathlib import Path
import sys
import time
from uuid import uuid4
from xml.etree import ElementTree

from build_maker import run_request


BUILD_SECTIONS = ("summary", "Items", "Skills", "Tree", "Config")
CHARACTER_SECTIONS = ("summary", "equipment", "skills", "passives")

BUILD_MAKER_ACTIONS = {
    "search_build_data": "search",
    "evaluate_build": "evaluate",
    "compare_builds": "compare",
    "optimize_build": "optimize",
    "recommend_build": "recommend",
    "review_build_skill": "review_skill",
    "review_build_anchor": "review_anchor",
    "compare_build_scenarios": "compare_scenarios",
    "sample_build_ab": "sample_ab",
    "run_build_ab": "run_ab",
}
SKILL_SELECTION = {
    "type": "object", "additionalProperties": False, "required": ["skill_id"],
    "properties": {"skill_id": {"type": "string"}, "component": {"type": "string"}},
}
BUILD_SPEC = {
    "type": "object",
    "description": "Build Maker specification. See docs/build-maker.md for the format.",
    "properties": {
        "level": {"type": "integer", "minimum": 1, "maximum": 100},
        "class": {"type": "string"},
        "ascendancy": {"type": "string"},
        "tree_version": {"type": "string"},
        "passives": {"type": "array", "items": {"type": "integer"}},
        "skills": {"type": "array", "items": {"type": "array", "items": {
            "type": "object", "required": ["id"], "additionalProperties": False,
            "properties": {
                "id": {"type": "string"},
                "level": {"type": "integer"},
                "quality": {"type": "integer"},
            },
        }}},
        "main_group": {"type": "integer", "minimum": 1},
        "selection": SKILL_SELECTION,
        "equipment": {"type": "object", "additionalProperties": {"type": ["string", "null"]}},
        "jewels": {"type": "object", "additionalProperties": {"type": ["string", "null"]}},
        "config": {"type": "object", "additionalProperties": {"type": ["string", "number", "boolean"]}},
    },
    "additionalProperties": False,
}
BUILD_INPUT = {
    "base_code": {"type": "string", "description": "Optional PoB2 share code from which to start."},
    "spec": BUILD_SPEC,
}
FEASIBILITY_CRITERIA = {
    "type": "object", "additionalProperties": False,
    "properties": {
        "mana_mode": {"type": "string", "enum": ["single_cast", "repeated_cast"]},
        "minimum_resistances": {"type": "object", "additionalProperties": False,
                                "properties": {key: {"type": "number"} for key in ("Fire", "Cold", "Lightning", "Chaos")}},
    },
}
CANDIDATE_CHANGES = dict(BUILD_SPEC, properties={
    key: BUILD_SPEC["properties"][key]
    for key in ("tree_version", "passives", "skills", "main_group", "equipment", "jewels", "selection")
})
CONFIG_INPUT = BUILD_SPEC["properties"]["config"]
OPTIMIZATION = {
    "type": "object", "required": ["anchors", "metric"], "additionalProperties": False,
    "properties": {
        "anchors": {"type": "array", "minItems": 1, "maxItems": 6, "items": {
            "type": "object", "required": ["kind", "id"], "additionalProperties": False,
            "properties": {
                "kind": {"type": "string", "enum": ["item", "skill", "passive"]},
                "id": {"type": ["string", "integer"]}, "slot": {"type": "string"},
                "modifier": {"type": "string"},
            },
        }},
        "metric": {"type": "string", "enum": ["AverageDamage", "CombinedDPS", "TotalDPS", "PhysicalMaximumHitTaken",
                                           "EnergyShield", "NetManaRegen"]},
    },
}
NAMED_BUILD = {
    "type": "object", "required": ["name"], "additionalProperties": False,
    "properties": {"name": {"type": "string"}, **BUILD_INPUT},
}
SCENARIO = {
    "type": "object", "required": ["name", "config"], "additionalProperties": False,
    "properties": {
        "name": {"type": "string"},
        "destroyed_crystal_skill_id": {"type": "string", "description": "Measure crystal life from this active skill and assume one crystal was destroyed."},
        "runtime_checks": {"type": "array", "items": {"type": "string"}},
        "config": dict(CONFIG_INPUT, required=["enemyIsBoss", "enemyLevel"]),
        "overrides": {"type": "object", "additionalProperties": {
            "type": "object", "additionalProperties": False,
            "properties": {"config": CONFIG_INPUT, "note": {"type": "string"}},
        }},
    },
}


def tool(name, description, properties, required=(), *, read_only=True):
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": list(required),
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": read_only, "openWorldHint": name == "read_character"},
    }


TOOLS = {
    entry["name"]: entry
    for entry in (
        tool("read_build", "Read the active PoB build, calculated stats, or a saved build section.", {
            "section": {"type": "string", "enum": BUILD_SECTIONS},
        }),
        tool("read_character", "Fetch the latest character snapshot available from the PoE2 account API via PoB OAuth.", {
            "name": {"type": "string"},
            "section": {"type": "string", "enum": CHARACTER_SECTIONS},
        }, ("name",)),
        tool("set_checkbox", "Change one checkbox in the named active PoB build's configuration. Use its internal option key. The edit is undoable and leaves saving to PoB.", {
            "build_name": {"type": "string"},
            "option": {"type": "string"},
            "enabled": {"type": "boolean"},
        }, ("build_name", "option", "enabled"), read_only=False),
        tool("search_build_data", "Find PoB2 game data by name or ID without opening the desktop app.", {
            "kind": {"type": "string", "enum": ["gems", "classes", "passives", "bases", "uniques", "config"]},
            "query": {"type": "string"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50},
        }, ("kind", "query")),
        tool("evaluate_build", "Create or edit an isolated PoB2 build and return a share code, XML and calculated stats.", {
            **BUILD_INPUT, "criteria": FEASIBILITY_CRITERIA,
        }),
        tool("compare_builds", "Evaluate candidate changes independently against the same baseline and combat settings.", {
            **BUILD_INPUT,
            "criteria": FEASIBILITY_CRITERIA,
            "candidates": {"type": "array", "minItems": 1, "maxItems": 12, "items": {
                "type": "object", "required": ["name", "changes"], "additionalProperties": False,
                "properties": {"name": {"type": "string"}, "changes": CANDIDATE_CHANGES},
            }},
        }, ("candidates",)),
        tool("optimize_build", "Generate and refine PoB candidates from a complete baseline. Use a skill profile or explicit equipment, gem or passive variants. Uses shared scenarios and returns a verified share code and candidate history.", {
            "baseline": BUILD_SPEC,
            "selection": SKILL_SELECTION,
            "scenarios": {"type": "array", "minItems": 1, "maxItems": 6, "items": SCENARIO},
            "criteria": FEASIBILITY_CRITERIA,
            "rounds": {"type": "integer", "minimum": 1, "maximum": 3},
            "metric": {"type": "string", "enum": ["AverageDamage", "CombinedDPS", "TotalDPS"]},
            "variants": {"type": "array", "minItems": 1, "maxItems": 12, "items": {
                "type": "object", "required": ["id", "changes"], "additionalProperties": False, "properties": {
                    "id": {"type": "string"},
                    "changes": {"type": "object", "maxProperties": 1, "additionalProperties": False, "properties": {
                        "passives": BUILD_SPEC["properties"]["passives"],
                        "skills": BUILD_SPEC["properties"]["skills"],
                        "equipment": {"type": "object", "maxProperties": 1, "additionalProperties": {"type": "string"}},
                    }},
                },
            }},
        }, ("baseline", "selection", "scenarios")),
        tool("recommend_build", "Generate an isolated attack or spell draft from a skill or required unique item. Builds gear and passive paths, checks PoB feasibility and returns conditional recommendations and evidence gaps.", {
            "skill": {"type": "string"},
            "item": {"type": "string"},
            "class": {"type": "string"},
            "ascendancy": {"type": "string"},
            "component": {"type": "string"},
            "level": {"type": "integer", "minimum": 70, "maximum": 100},
            "passive_budget": {"type": "integer", "minimum": 0, "maximum": 99},
            "max_evaluations": {"type": "integer", "minimum": 8, "maximum": 96},
            "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647},
            "previous_identity": {"type": "object", "additionalProperties": False,
                                  "required": ["L1", "L2", "L3", "L4"],
                                  "properties": {layer: {"type": "string"} for layer in ("L1", "L2", "L3", "L4")}},
            "criteria": FEASIBILITY_CRITERIA,
            "scenarios": {"type": "array", "minItems": 1, "maxItems": 3, "items": SCENARIO},
        }),
        tool("review_build_skill", "Inspect an active skill before choosing a build. Includes relevant interactions, candidate ascendancies and validation checks where a reviewed profile exists.", {
            "gem_id": {"type": "string", "description": "Active gem ID returned by search_build_data."},
        }, ("gem_id",)),
        tool("review_build_anchor", "Review a required item or passive and discover versioned skill interactions.", {
            "kind": {"type": "string", "enum": ["item", "passive"]},
            "id": {"type": ["string", "integer"]},
            "item_text": {"type": "string", "description": "PoB item text, used instead of an item ID."},
        }, ("kind",)),
        tool("compare_build_scenarios", "Evaluate complete builds, including different ascendancies, in shared named encounters. Returns configured PoB snapshots and records build-specific assumptions.", {
            "builds": {"type": "array", "minItems": 2, "maxItems": 6, "items": NAMED_BUILD},
            "scenarios": {"type": "array", "minItems": 1, "maxItems": 6, "items": SCENARIO},
            "selection": SKILL_SELECTION,
            "criteria": FEASIBILITY_CRITERIA,
            "optimization": OPTIMIZATION,
        }, ("builds", "scenarios")),
        tool("sample_build_ab", "Draw one reference per supplied public candidate group from its top ranks. Produces a reproducible sample plan.", {
            "seed": {"type": ["integer", "string"]},
            "top_n": {"type": "integer", "minimum": 1},
            "groups": {"type": "array", "minItems": 1, "items": {
                "type": "object", "required": ["id", "league", "filters", "order", "candidates"],
                "additionalProperties": False,
                "properties": {
                    "id": {"type": "string"}, "league": {"type": "string"}, "order": {"type": "string"},
                    "filters": {"type": "object", "additionalProperties": False,
                                "properties": {key: {"type": "string"} for key in ("ascendancy", "item", "skill")}},
                    "candidates": {"type": "array", "items": {
                        "type": "object", "required": ["rank", "url"], "additionalProperties": False,
                        "properties": {"rank": {"type": "integer", "minimum": 1}, "url": {"type": "string"},
                                       "name": {"type": "string"}},
                    }},
                },
            }},
        }, ("seed", "groups")),
        tool("run_build_ab", "Compare a saved sample plan with supplied PoB exports and Build Maker candidates. Returns compact results and a review queue.", {
            "sample": {"type": "object", "description": "Unchanged output of sample_build_ab."},
            "pairs": {"type": "object", "additionalProperties": {
                "type": "object", "required": ["reference", "build", "selection"], "additionalProperties": False,
                "properties": {
                    "reference": {"type": "object", "required": ["url", "base_code"], "additionalProperties": False,
                                  "properties": {"url": {"type": "string"}, "base_code": {"type": "string"}}},
                    "build": {"type": "object", "additionalProperties": False, "properties": BUILD_INPUT},
                    "selection": SKILL_SELECTION,
                    "criteria": FEASIBILITY_CRITERIA,
                    "optimization": dict(OPTIMIZATION, required=[]),
                    "scenarios": {"type": "array", "items": SCENARIO},
                },
            }},
            "review_threshold_percent": {"type": "number", "exclusiveMinimum": 0},
            "include_details": {"type": "boolean"},
        }, ("sample", "pairs")),
    )
}


def bridge_call(action, arguments):
    configured_path = os.environ.get("POB_CODEX_BRIDGE_DIR")
    directory = Path(configured_path) if configured_path else Path(os.environ["LOCALAPPDATA"]) / "PoB2CodexBridge"
    if not directory.is_dir():
        raise RuntimeError("Start PoB using tools/start_pob_codex.ps1 first.")
    request_id = uuid4().hex
    timeout = 25 if action == "read_character" else 4
    response = directory / f"{request_id}.json"
    staged = directory / f"{request_id}.request"
    pending = directory / "request.json"
    request = json.dumps({
        "id": request_id, "action": action, "args": arguments,
        "deadline": int(time.time()) + timeout,
    }).encode("utf-8")
    if len(request) > 8192:
        raise ValueError("PoB request is too large.")
    try:
        staged.write_bytes(request)
        try:
            os.link(staged, pending)
        except FileExistsError as exc:
            raise RuntimeError("A request is waiting for PoB. Check that the bridge-enabled window is running.") from exc
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            try:
                reply = json.loads(response.read_bytes())
            except FileNotFoundError:
                time.sleep(0.05)
                continue
            if "error" in reply:
                message = reply["error"]
                if "retryAt" in reply:
                    seconds = max(1, reply["retryAt"] - int(time.time()))
                    message += f" Retry in {seconds} seconds."
                raise RuntimeError(message)
            return reply["result"]
        if action == "set_checkbox":
            raise RuntimeError("PoB did not acknowledge the edit. Read the build before retrying.")
        raise RuntimeError("PoB did not respond. Check that the bridge-enabled window is running.")
    finally:
        staged.unlink(missing_ok=True)
        response.unlink(missing_ok=True)


def call_tool(name, arguments):
    schema = TOOLS[name]["inputSchema"]
    if not isinstance(arguments, dict) or arguments.keys() - schema["properties"].keys():
        raise ValueError("Invalid tool arguments.")
    if set(schema["required"]) - arguments.keys():
        raise ValueError("Required tool arguments are missing.")
    if name in BUILD_MAKER_ACTIONS:
        result = run_request(BUILD_MAKER_ACTIONS[name], arguments)
        result.pop("xml", None)
        return result
    for key, value in arguments.items():
        field = schema["properties"][key]
        expected = bool if field["type"] == "boolean" else str
        if not isinstance(value, expected) or ("enum" in field and value not in field["enum"]):
            raise ValueError(f"Invalid argument {key}.")
    result = bridge_call(name, arguments)
    if name != "read_build":
        return result

    root = ElementTree.fromstring(result.pop("xml"))
    section = arguments.get("section", "summary")
    node = root.find("Build" if section == "summary" else section)
    if node is None:
        raise ValueError(f"PoB did not export the {section} section.")
    if section == "summary":
        result.update(node.attrib)
        for tag in ("PlayerStat", "MinionStat", "FullDPSSkill"):
            result[tag] = [child.attrib for child in node.findall(tag)]
    else:
        result["section"] = section
        result["xml"] = ElementTree.tostring(node, encoding="unicode")
    return result


def respond(request):
    method = request.get("method")
    if "id" not in request:
        return None
    response = {"jsonrpc": "2.0", "id": request["id"]}
    params = request.get("params") or {}
    if method == "initialize":
        supported = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
        version = params.get("protocolVersion")
        result = {
            "protocolVersion": version if version in supported else supported[-1],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "pob2", "version": "0.1.0"},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": list(TOOLS.values())}
    elif method == "tools/call":
        try:
            value = call_tool(params["name"], params.get("arguments", {}))
            result = {"content": [{"type": "text", "text": json.dumps(value, ensure_ascii=False)}]}
        except (KeyError, OSError, RuntimeError, ValueError, ElementTree.ParseError) as exc:
            result = {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
    else:
        return {**response, "error": {"code": -32601, "message": "Method not found"}}
    return {**response, "result": result}


def main():
    for line in sys.stdin.buffer:
        try:
            request = json.loads(line)
            response = respond(request)
        except (ValueError, TypeError, AttributeError):
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
        if response is not None:
            print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
