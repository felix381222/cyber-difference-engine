#!/usr/bin/env python3
"""Offline, model-free difference-engine asset compiler (Python 3.10+, stdlib)."""
from __future__ import annotations

import argparse
import ast
from dataclasses import dataclass
from fractions import Fraction
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

TRACKS = ("camera", "transition_in", "mechanism_hud", "telemetry_overlay", "post_fx")
SCALES = {"EXTREME_CLOSE_UP", "CLOSE_UP", "MEDIUM", "WIDE"}
SOURCES = {"scripts.json", "transition_matrix.json", "trigger_lexicon.json"}
META = {"id", "name", "version", "engine_dsl_version", "default_theme"}
PAYLOAD_LIMIT = 16 * 1024 * 1024
ENTRY_LIMIT = 2 * 1024 * 1024
MAX_FILES = 128
ID_PATTERN = r"[A-Z][A-Z0-9_]{1,63}"
FILE_PATTERN = r"(?:assets|shaders)/(?:[a-z0-9_-]+/)*[a-z0-9_-]+\.(?:svg|frag)"
TIMESTAMP = (1980, 1, 1, 0, 0, 0)


class PackError(ValueError):
    pass


def require(ok: bool, context: str, message: str) -> None:
    if not ok:
        raise PackError(f"{context}: {message}")


def object_keys(value, required, where, optional=()):
    require(isinstance(value, dict), where, "expected object")
    required = set(required)
    missing, extra = required - value.keys(), value.keys() - required - set(optional)
    require(not (missing or extra), where, f"missing keys {sorted(missing)}; unexpected keys {sorted(extra)}")
    return value


def items(value, where, min_len=0, max_len=512):
    require(isinstance(value, list) and min_len <= len(value) <= max_len, where, "invalid list")
    return value


def valid_text(value, where, maxlen=4096):
    require(isinstance(value, str) and bool(value.strip()) and len(value) <= maxlen, where, "invalid text")
    return value


def identifier(value, where, prefix=""):
    valid_text(value, where, 64)
    require(bool(re.fullmatch(ID_PATTERN, value)) and value.startswith(prefix), where, "invalid identifier")
    return value


def number(value, where, low=None, high=None):
    require(type(value) in (int, float), where, "expected finite number")
    require((type(value) is int and value.bit_length() < 256) or
            (type(value) is float and math.isfinite(value)), where, "expected finite number")
    require((low is None or low <= value) and (high is None or value <= high), where, "out of range")
    return value


def integer(value, where, low, high):
    require(type(value) is int and low <= value <= high, where, "invalid integer")
    return value


def unique_texts(value, where, min_len=0, max_len=64):
    result = [valid_text(s, where, 128) for s in items(value, where, min_len, max_len)]
    require(len(set(result)) == len(result), where, "duplicates")
    return result


def unique_by_id(seq, where, prefix="", min_len=1, max_len=128):
    result = {}
    for entry in items(seq, where, min_len, max_len):
        require(isinstance(entry, dict), where, "expected object item")
        key = identifier(entry.get("id"), where, prefix)
        require(key not in result, where, f"duplicate {key}")
        result[key] = entry
    return result


def reject_duplicates(pairs):
    result = {}
    for k, value in pairs:
        require(k not in result, "JSON", f"duplicate key {k!r}")
        result[k] = value
    return result


def invalid_constant(value):
    raise PackError(f"JSON: invalid constant {value}")


def read_json(blob, where):
    try:
        return json.loads(blob.decode("utf-8"), object_pairs_hook=reject_duplicates, parse_constant=invalid_constant)
    except (UnicodeError, ValueError, RecursionError) as e:
        raise PackError(f"{where}: {e}") from e


def encode_json(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n").encode("utf-8")


def asset_path(name):
    return isinstance(name, str) and bool(re.fullmatch(FILE_PATTERN, name)) and (
        name.startswith("assets/") == name.endswith(".svg")
    )


def allowed_path(name, metadata):
    return name in SOURCES or name == metadata or asset_path(name)


def source_read(root):
    require(root.is_dir() and not root.is_symlink(), str(root), "expected regular source directory")
    files = {}
    total = 0
    for path in sorted(root.rglob("*")):
        require(not path.is_symlink(), str(path), "symlink is not allowed")
        if path.is_dir():
            continue
        name = path.relative_to(root).as_posix()
        require(allowed_path(name, "manifest.src.json"), name, "unexpected source file")
        require(path.is_file() and path.stat().st_size <= ENTRY_LIMIT, name, "not a regular file or too large")
        payload = path.read_bytes()
        total += len(payload)
        require(total <= PAYLOAD_LIMIT and len(files) < MAX_FILES, str(root), "source exceeds resource limits")
        files[name] = payload
    return files


@dataclass(frozen=True)
class Domain:
    kind: str
    low: Fraction = Fraction(0)
    high: Fraction = Fraction(0)
    length: int = 0


def frac(n):
    return Fraction(str(n))


VARIABLES = {
    "beat.tension": Domain("number", Fraction(0), Fraction(1)),
    "beat.tempo": Domain("number", Fraction(0), Fraction(1)),
    "audio.rms_peak": Domain("number", Fraction(0), Fraction(1)),
    "beat.index_hex": Domain("string", length=8),
    "token.top_verb": Domain("string", length=32),
}


def binding_domain(expr, where):
    valid_text(expr, where, 256)
    try:
        tree = ast.parse(expr, mode="eval")
    except (SyntaxError, ValueError, RecursionError) as e:
        raise PackError(f"{where}: invalid binding expression") from e
    require(sum(1 for _ in ast.walk(tree)) <= 48, where, "binding is too complex")

    def walk(node):
        if isinstance(node, ast.Constant):
            v = node.value
            if isinstance(v, str):
                require(len(v) <= 128 and all(ord(c) >= 32 for c in v), where, "invalid binding string")
                return Domain("string", length=len(v))
            if type(v) is bool:
                return Domain("boolean")
            n = frac(number(v, where, -1000, 1000))
            return Domain("number", n, n)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            name = f"{node.value.id}.{node.attr}"
            require(name in VARIABLES, where, f"variable is not allowed: {name}")
            return VARIABLES[name]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            child = walk(node.operand)
            require(child.kind == "number", where, "unary sign requires a number")
            return child if isinstance(node.op, ast.UAdd) else Domain("number", -child.high, -child.low)
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult)):
            a, b = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Add) and a.kind == b.kind == "string":
                return Domain("string", length=a.length + b.length)
            require(a.kind == b.kind == "number", where, "arithmetic requires two numbers")
            if isinstance(node.op, ast.Add):
                return Domain("number", a.low + b.low, a.high + b.high)
            if isinstance(node.op, ast.Sub):
                return Domain("number", a.low - b.high, a.high - b.low)
            values = (a.low * b.low, a.low * b.high, a.high * b.low, a.high * b.high)
            return Domain("number", min(values), max(values))
        raise PackError(f"{where}: binding grammar rejects {type(node).__name__}")

    return walk(tree.body)


def param_value(value, spec, where):
    kind = spec["kind"]
    if kind == "number":
        number(value, where, spec["min"], spec["max"])
    elif kind == "boolean":
        require(type(value) is bool, where, "expected boolean")
    else:
        require(isinstance(value, str) and len(value) <= spec["max_length"], where, "invalid parameter string")


def param_spec(spec, where):
    require(isinstance(spec, dict), where, "parameter specification must be an object")
    kind = spec.get("kind")
    require(kind in ("boolean", "number", "string"), where, "invalid parameter type")
    fields = ("min", "max") if kind == "number" else ("max_length",) if kind == "string" else ()
    object_keys(spec, ("kind", "default", *fields), where)
    if kind == "number":
        lo = number(spec["min"], where, -10000, 10000)
        number(spec["max"], where, lo, 10000)
    if kind == "string":
        integer(spec["max_length"], where, 1, 128)
    param_value(spec["default"], spec, where)


def binding_value(expr, spec, where):
    d = binding_domain(expr, where)
    require(d.kind == spec["kind"], where, "binding type disagrees with target")
    if d.kind == "number":
        require(frac(spec["min"]) <= d.low <= d.high <= frac(spec["max"]), where, "binding may exceed parameter range")
    if d.kind == "string":
        require(d.length <= spec["max_length"], where, "binding may exceed parameter length")


def unit_interval(a, where):
    vals = items(a, where, 2, 2)
    return frac(number(vals[0], where, 0, 1)), frac(number(vals[1], where, vals[0], 1))


def partition_points(intervals):
    coords = sorted({Fraction(0), Fraction(1), *(v for pair in intervals for v in pair)})
    return coords + [(left + right) / 2 for left, right in zip(coords, coords[1:])]


def asset_validate(name, raw):
    try:
        src = raw.decode("utf-8")
    except UnicodeError as e:
        raise PackError(f"{name}: expected UTF-8 asset") from e
    if name.endswith(".frag"):
        require(src.startswith("#version 300 es\n"), name, "expected GLSL ES 300")
        require(bool(re.search(r"\bvoid\s+main\s*\(", src)), name, "missing fragment main")
        require(not re.search(r"(?im)^\s*#\s*include\b", src), name, "external includes not supported")
        if "uGrain" in src:
            require(bool(re.search(r"\buniform\s+float\s+uTime\b", src)), name, "grain shader must declare uniform float uTime")
        return
    require("<!" not in src and "<?" not in src, name, "XML directives not supported")
    try:
        root = ET.fromstring(src)
    except ET.ParseError as e:
        raise PackError(f"{name}: invalid SVG") from e
    ns = "{http://www.w3.org/2000/svg}"
    require(root.tag == ns + "svg", name, "missing SVG root")
    for node in root.iter():
        require(node.tag in {ns + k for k in ("svg", "g", "path", "rect", "circle", "line", "polygon", "polyline", "ellipse")}, name, "SVG node not permitted")
        require(not any(k.lower().startswith("on") or "href" in k.lower() or "url(" in v.lower() for k, v in node.attrib.items()), name, "SVG external/active content is not permitted")


def validate(meta, payload):
    object_keys(meta, META, "manifest.src.json")
    require(bool(re.fullmatch(r"[a-z][a-z0-9-]{2,63}", valid_text(meta["id"], "pack id", 64))), "pack id", "invalid format")
    valid_text(meta["name"], "pack name", 128)
    require(bool(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", valid_text(meta["version"], "pack version", 32))), "pack version", "expected numeric major.minor.patch")
    require(meta["engine_dsl_version"] == "1.0", "manifest", "unsupported DSL version")

    for name in sorted(SOURCES):
        require(name in payload, "pack", f"missing {name}")
    assets = set(payload) - SOURCES
    for name in sorted(assets):
        require(asset_path(name), name, "unexpected payload path")
        asset_validate(name, payload[name])

    script = read_json(payload["scripts.json"], "scripts.json")
    matrix = read_json(payload["transition_matrix.json"], "transition_matrix.json")
    lexicon = read_json(payload["trigger_lexicon.json"], "trigger_lexicon.json")
    object_keys(script, ("schema_version", "primitives", "modules", "themes"), "scripts")
    require(script["schema_version"] == "1.0", "scripts", "unsupported schema version")
    primitives = unique_by_id(script["primitives"], "primitives")
    modules = unique_by_id(script["modules"], "modules", "MOD_", min_len=3)
    themes = unique_by_id(script["themes"], "themes", "THEME_", max_len=12)
    require(isinstance(meta["default_theme"], str) and meta["default_theme"] in themes, "manifest", "unknown default_theme")

    object_keys(matrix, ("groups", "probabilities", "forbidden"), "transition matrix")
    groups = set(unique_texts(matrix["groups"], "transition groups", 1, 24))
    for group in sorted(groups):
        identifier(group, "group")
    object_keys(matrix["probabilities"], groups, "transition matrix rows")
    black = set()
    for raw in items(matrix["forbidden"], "forbidden edges", 0, 576):
        seq = items(raw, "forbidden edge", 2, 2)
        require(all(isinstance(x, str) and x in groups for x in seq), "forbidden edge", "unknown group")
        pair = tuple(seq)
        require(pair not in black, "forbidden edge", f"duplicate {pair}")
        black.add(pair)
    probs = matrix["probabilities"]
    for older, row in probs.items():
        object_keys(row, groups, older)
        total = sum(frac(number(v, f"{older} → {newer}", 0, 1)) for newer, v in row.items())
        require(abs(total - 1) <= Fraction(1, 10**8), older, "transition probabilities must sum to one")
        for newer, v in row.items():
            require(not (v and (older, newer) in black), older, f"forbidden transition to {newer} must have probability zero")

    for pid, p in primitives.items():
        object_keys(p, ("id", "track", "operator", "parameters"), pid, ("shader",))
        require(p["track"] in TRACKS, pid, "unknown track")
        require(bool(re.fullmatch(r"[a-z][a-z0-9_]+", valid_text(p["operator"], pid, 64))), pid, "invalid operator")
        require(isinstance(p["parameters"], dict) and 2 <= len(p["parameters"]) <= 4, pid, "expected 2–4 parameter profiles")
        for param, spec in p["parameters"].items():
            require(bool(re.fullmatch(r"[a-z][a-z0-9_]*", param)), pid, "invalid parameter name")
            param_spec(spec, f"{pid}.{param}")
        if "shader" in p:
            require(asset_path(p["shader"]) and p["shader"].startswith("shaders/") and p["shader"] in assets, pid, "missing shader reference")

    for tid, theme in themes.items():
        object_keys(theme, ("id", "name", "palette", "font_family", "base_step_fps", "max_pair_complexity", "asset"), tid)
        valid_text(theme["name"], tid, 128)
        valid_text(theme["font_family"], tid, 64)
        object_keys(theme["palette"], ("primary", "secondary", "background", "text"), tid)
        for x in theme["palette"].values():
            require(bool(re.fullmatch(r"#[0-9a-fA-F]{6}", valid_text(x, tid, 7))), tid, "invalid palette color")
        integer(theme["base_step_fps"], tid, 1, 60)
        integer(theme["max_pair_complexity"], tid, 2, 20)
        require(asset_path(theme["asset"]) and theme["asset"].startswith("assets/") and theme["asset"] in assets, tid, "missing SVG reference")

    boxes, cooldown, blocked = {}, {}, {}
    for mid, m in modules.items():
        object_keys(m, ("id", "version", "group", "complexity_cost", "semantic_anchor", "trigger_keywords", "director_constraints", "tracks", "param_bindings"), mid)
        require(m["version"] == "1.0", mid, "unsupported module version")
        require(isinstance(m["group"], str) and m["group"] in groups, mid, "unknown module group")
        integer(m["complexity_cost"], mid, 1, 10)
        valid_text(m["semantic_anchor"], mid, 512)
        unique_texts(m["trigger_keywords"], mid, 1)
        c = object_keys(m["director_constraints"], ("tension_range", "tempo_range", "shot_scale", "cooldown_beats", "forbidden_prev_groups", "preferred_next_groups"), mid)
        boxes[mid] = unit_interval(c["tension_range"], f"{mid}.tension_range"), unit_interval(c["tempo_range"], f"{mid}.tempo_range")
        require(isinstance(c["shot_scale"], str) and c["shot_scale"] in SCALES, mid, "invalid shot scale")
        cooldown[mid] = integer(c["cooldown_beats"], mid, 0, 12)
        blocked[mid] = set(unique_texts(c["forbidden_prev_groups"], mid))
        prefer = unique_texts(c["preferred_next_groups"], mid)
        require(blocked[mid] <= groups and set(prefer) <= groups, mid, "unknown constraint group")
        require(all(probs[m["group"]][p] > 0 for p in prefer), mid, "preference points to a matrix-blocked group")

        object_keys(m["tracks"], TRACKS, mid)
        specs = {}
        for name, t in m["tracks"].items():
            where = f"{mid}.{name}"
            require(isinstance(t, dict), where, "invalid track")
            pid = t.get("primitive")
            require(isinstance(pid, str) and pid in primitives and primitives[pid]["track"] == name, where, "invalid primitive reference for track")
            specs[name] = primitives[pid]["parameters"]
            object_keys(t, ("primitive",), where, specs[name])
            for k, v in t.items():
                if k != "primitive":
                    param_value(v, specs[name][k], f"{where}.{k}")
        bindings = m["param_bindings"]
        require(isinstance(bindings, dict), mid, "expected bindings object")
        for target, expression in bindings.items():
            path = target.split(".")
            require(len(path) == 2 and path[0] in specs and path[1] in specs[path[0]], mid, f"invalid binding target {target}")
            binding_value(expression, specs[path[0]][path[1]], f"{mid}.{target}")

    require(groups == {m["group"] for m in modules.values()}, "groups", "every group must have a module")
    object_keys(lexicon, ("keywords", "punctuation"), "lexicon")
    for kind, terms in lexicon.items():
        require(isinstance(terms, dict) and terms, f"lexicon.{kind}", "expected terms")
        for term, entries in terms.items():
            valid_text(term, "term", 128)
            seen = set()
            for entry in items(entries, term, 1, 32):
                object_keys(entry, ("module_id", "weight"), term)
                mid = entry["module_id"]
                require(isinstance(mid, str) and mid in modules and mid not in seen, term, "unknown or repeated target")
                require(kind != "keywords" or term in modules[mid]["trigger_keywords"], term, "term missing from target module triggers")
                seen.add(mid)
                number(entry["weight"], term, 0, 1)
    for mid, m in modules.items():
        for term in m["trigger_keywords"]:
            require(any(item["module_id"] == mid for item in lexicon["keywords"].get(term, ())), mid, f"missing weight for keyword {term}")

    # Rectangles are closed. Membership is constant in each endpoint or
    # open interval (represented by its midpoint), so this test is exact.
    xs = partition_points(box[0] for box in boxes.values())
    ys = partition_points(box[1] for box in boxes.values())
    all_candidate_sets = set()
    for x in xs:
        for y in ys:
            matches = frozenset(mid for mid, ((a,b),(c,d)) in boxes.items() if a <= x <= b and c <= y <= d)
            require(bool(matches), "coverage", f"uncovered at tension={x}, tempo={y}")
            all_candidate_sets.add(matches)
    # Stronger conservative certificate: for each previous module, theme
    # and coverage region, there are >=2 legal targets that have zero
    # cooldown, so any earlier beat history cannot block those targets.
    # A previous module may itself be reused when its cooldown is zero.
    least = len(modules)
    for tid, theme in themes.items():
        for mid, previous in modules.items():
            p = previous["group"]
            available = {
                target for target, m in modules.items()
                if cooldown[target] == 0 and probs[p][m["group"]] > 0
                and p not in blocked[target]
                and m["complexity_cost"] + previous["complexity_cost"] <= theme["max_pair_complexity"]
                and min(m["complexity_cost"], previous["complexity_cost"]) < 8
            }
            low = min(len(available & matches) for matches in all_candidate_sets)
            require(low >= 2, "successors", f"{tid}/{mid} has only {low} safe successors in part of the control domain")
            least = min(least, low)
    return {"primitives": len(primitives), "modules": len(modules), "themes": len(themes),
            "groups": len(groups), "coverage_points": len(xs) * len(ys), "min_safe_successors": least,
            "shaders": sum(name.endswith(".frag") for name in assets), "assets": sum(name.endswith(".svg") for name in assets)}


def prepare(root):
    source = source_read(root)
    require("manifest.src.json" in source, str(root), "missing manifest.src.json")
    meta = read_json(source.pop("manifest.src.json"), "manifest.src.json")
    info = validate(meta, source)
    payload = {name: encode_json(read_json(raw, name)) if name in SOURCES else raw for name, raw in source.items()}
    return meta, payload, info


def payload_index(payload):
    return {name: {"sha256": hashlib.sha256(raw).hexdigest(), "size_bytes": len(raw)}
            for name, raw in payload.items()}


def write_pack(out, meta, payload):
    manifest = {**meta, "schema_version":"1.0", "mode":"rules_only", "embeddings":None, "files":payload_index(payload)}
    files = {**payload, "manifest.json":encode_json(manifest)}
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix=".diffpack-", dir=out.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        # ZIP_STORED avoids platform-specific compressor output.
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_STORED) as zf:
            for name in sorted(files):
                zi = zipfile.ZipInfo(name, TIMESTAMP)
                zi.create_system = 3
                zi.external_attr = (stat.S_IFREG | 0o644) << 16
                zf.writestr(zi, files[name])
        os.replace(temp, out)
    finally:
        temp.unlink(missing_ok=True)
    return hashlib.sha256(out.read_bytes()).hexdigest()


def verify_pack(source):
    require(source.is_file(), str(source), "missing pack")
    require(source.stat().st_size <= PAYLOAD_LIMIT + 64 * 1024, str(source), "pack too large")
    with zipfile.ZipFile(source) as zf:
        entries = zf.infolist()
        require(1 <= len(entries) <= MAX_FILES, "pack", "invalid entry count")
        files, total = {}, 0
        for item in entries:
            name = item.filename
            mode = (item.external_attr >> 16) & 0xffff
            require(allowed_path(name, "manifest.json") and not item.is_dir() and item.orig_filename == name,
                    name, "unexpected ZIP entry")
            require(name not in files, name, "duplicate ZIP entry")
            require(not item.flag_bits & 1 and stat.S_IFMT(mode) in (0, stat.S_IFREG), name, "invalid ZIP entry type")
            total += item.file_size
            require(item.file_size <= ENTRY_LIMIT and total <= PAYLOAD_LIMIT, name, "uncompressed size limit exceeded")
            files[name] = zf.read(item)
    require("manifest.json" in files, "pack", "missing manifest")
    manifest = object_keys(read_json(files.pop("manifest.json"), "manifest.json"), META | {"schema_version","mode","embeddings","files"}, "manifest.json")
    require(manifest["schema_version"] == "1.0" and manifest["mode"] == "rules_only" and manifest["embeddings"] is None, "pack", "requires rules_only envelope")
    require(manifest["files"] == payload_index(files), "pack", "manifest payload SHA-256/size check failed")
    info = validate({k: manifest[k] for k in META}, files)
    return {"pack_id":manifest["id"], "sha256":hashlib.sha256(source.read_bytes()).hexdigest(), **info}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    subp = cli.add_subparsers(dest="operation", required=True)
    for action in ("lint", "build"):
        parser = subp.add_parser(action)
        parser.add_argument("source", type=Path)
        if action == "build":
            parser.add_argument("output", type=Path)
    subp.add_parser("verify").add_argument("pack", type=Path)
    args = cli.parse_args(argv)
    try:
        if args.operation == "verify":
            info = verify_pack(args.pack)
        else:
            meta, payload, info = prepare(args.source)
            if args.operation == "build":
                require(args.output.suffix == ".diffpack", str(args.output), "output must have .diffpack suffix")
                require(not args.output.resolve().is_relative_to(args.source.resolve()), str(args.output), "output must be outside the source tree")
                info = {"output": str(args.output), "sha256": write_pack(args.output, meta, payload), **info}
    except (ValueError, OSError, zipfile.BadZipFile, NotImplementedError, RuntimeError) as e:
        print(f"diffpack: {e}", file=sys.stderr)
        return 1
    print(json.dumps(info, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
