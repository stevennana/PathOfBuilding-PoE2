"""Run Build Maker with the calculation engine from this PoB checkout."""

import argparse
import base64
import binascii
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import zlib


ROOT = Path(__file__).resolve().parents[1]
WORKER = "../tools/build_maker_worker.lua"
MAX_XML_BYTES = 8 * 1024 * 1024


def encode_build(xml):
    return base64.urlsafe_b64encode(zlib.compress(xml.encode("utf-8"))).decode("ascii")


def decode_build(code):
    try:
        compressed = base64.b64decode(code + "=" * (-len(code) % 4), altchars=b"-_", validate=True)
        decoder = zlib.decompressobj()
        xml = decoder.decompress(compressed, MAX_XML_BYTES + 1)
        if len(xml) > MAX_XML_BYTES or not decoder.eof or decoder.unused_data:
            raise ValueError("Incomplete or oversized share code.")
        return xml.decode("utf-8")
    except (UnicodeError, binascii.Error, zlib.error, ValueError) as exc:
        raise ValueError("Invalid PoB2 share code.") from exc


def run_bundled_lua():
    """The Windows runtime ships the LuaJIT DLL rather than a CLI executable."""
    runtime = ROOT / "runtime"
    with os.add_dll_directory(str(runtime)):
        dll = ctypes.CDLL(str(runtime / "lua51.dll"))
        signatures = {
            "luaL_newstate": ([], ctypes.c_void_p),
            "luaL_openlibs": ([ctypes.c_void_p], None),
            "luaL_loadfile": ([ctypes.c_void_p, ctypes.c_char_p], ctypes.c_int),
            "lua_pcall": ([ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int], ctypes.c_int),
            "lua_tolstring": ([ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p], ctypes.c_char_p),
            "lua_close": ([ctypes.c_void_p], None),
        }
        for name, (parameters, result) in signatures.items():
            function = getattr(dll, name)
            function.argtypes = parameters
            function.restype = result

        state = dll.luaL_newstate()
        if not state:
            raise RuntimeError("Could not initialize bundled LuaJIT.")
        try:
            dll.luaL_openlibs(state)
            if dll.luaL_loadfile(state, WORKER.encode("ascii")) or dll.lua_pcall(state, 0, 0, 0):
                message = dll.lua_tolstring(state, -1, None)
                raise RuntimeError(message.decode("utf-8", errors="replace") if message else "LuaJIT failed.")
        finally:
            dll.lua_close(state)


def build_input(arguments):
    if not isinstance(arguments, dict):
        raise ValueError("Build Maker arguments must be an object.")
    arguments = dict(arguments)
    if "base_code" in arguments:
        if "base_xml" in arguments or not isinstance(arguments["base_code"], str):
            raise ValueError("Supply one base_code string or base_xml string.")
        arguments["base_xml"] = decode_build(arguments.pop("base_code"))
    if "base_xml" in arguments:
        xml = arguments["base_xml"]
        if not isinstance(xml, str) or len(xml.encode("utf-8")) > MAX_XML_BYTES:
            raise ValueError("base_xml must be a PoB2 XML string within 8 MiB.")
    return arguments


def run_request(action, arguments):
    if action == "recommend":
        from build_maker_recommend import recommend
        return recommend(arguments, run_request)
    if action == "optimize":
        from build_maker_search import optimize
        return optimize(arguments, run_request)
    if action == "sample_ab":
        from build_maker_ab import sample
        return sample(arguments)
    if action == "run_ab":
        from build_maker_ab import run
        return run(arguments, run_request)
    if action == "screen_ab":
        from build_maker_ab import screen
        return screen(arguments, run_request)
    arguments = build_input(arguments)
    if action in {"compare_scenarios", "screen_scenarios"} and isinstance(arguments.get("builds"), list):
        length = len(arguments["builds"])
        if action == "screen_scenarios" and length != 1:
            raise ValueError("Supply one reference build for screening.")
        if action == "compare_scenarios" and not 2 <= length <= 6:
            raise ValueError("Supply between two and six full builds.")
        arguments["builds"] = [build_input(entry) for entry in arguments["builds"]]
    request = json.dumps({"action": action, "arguments": arguments}, allow_nan=False)
    command = (
        [sys.executable, str(Path(__file__).resolve()), "--worker"]
        if os.name == "nt" else ["luajit", WORKER]
    )
    env = os.environ.copy()
    # Evaluation uses local data and never connects to a running PoB window.
    for key in ("POB_CODEX_BRIDGE_DIR", "REGENERATE_MOD_CACHE", "CI"):
        env.pop(key, None)
    try:
        process = subprocess.run(
            command, cwd=ROOT / "src", env=env, input=request,
            capture_output=True, encoding="utf-8", errors="replace", timeout=90, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("PoB evaluation timed out.") from exc
    except FileNotFoundError as exc:
        raise RuntimeError("PoB needs LuaJIT and its bundled runtime dependencies.") from exc
    if process.returncode:
        raise RuntimeError(f"PoB engine failed to run. {process.stderr.strip()[-1800:]}")
    try:
        reply = json.loads(process.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"PoB produced an invalid response. {process.stderr.strip()[-1800:]}") from exc
    if "error" in reply:
        raise ValueError(reply["error"])
    result = reply["result"]
    if "xml" in result:
        result["share_code"] = encode_build(result["xml"])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("search", "evaluate", "compare", "optimize", "recommend", "review_skill", "review_anchor",
                                           "compare_scenarios", "sample_ab", "screen_ab", "run_ab"))
    parser.add_argument("request", type=Path, help="JSON file containing the operation arguments")
    args = parser.parse_args()
    try:
        request = json.loads(args.request.read_text(encoding="utf-8-sig"))
        if args.action in {"run_ab", "screen_ab"}:
            from build_maker_ab import run, screen

            def read_export(name):
                return (args.request.parent / name).read_text(encoding="utf-8-sig").strip()

            operation = screen if args.action == "screen_ab" else run
            result = operation(request, run_request, read_export)
        else:
            result = run_request(args.action, request)
        print(json.dumps(result))
    except (RuntimeError, ValueError, OSError) as exc:
        parser.exit(1, f"Build Maker: {exc}\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["--worker"]:
        run_bundled_lua()
    else:
        main()
