#!/usr/bin/env python3
"""Check and package the ZERO: RPG behavior pack. Requires Python 3 and Node.js."""

import argparse
import json
from pathlib import Path
import re
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parent
IMPORT = re.compile(
    r"""^\s*(?:import\s*(?:[^;'"]*?\bfrom\s*)?|"""
    r"""export\s+(?:\*[^;'"]*?|\{[^}]*\})\s+from\s*)['"]([^'"]+)['"]""",
    re.MULTILINE,
)
PACK_DIRS = (
    "scripts", "items", "entities", "blocks", "functions", "recipes",
    "loot_tables", "trading", "spawn_rules", "structures", "features",
    "feature_rules", "biomes", "animations", "animation_controllers",
)


def build(output):
    manifest_path = ROOT / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    version = manifest["header"]["version"]
    if len(version) != 3 or any(type(n) is not int or n < 0 for n in version):
        raise SystemExit("manifest.json: invalid pack version")
    modules = [m for m in manifest["modules"] if m["type"] == "script"]
    if len(modules) != 1:
        raise SystemExit("manifest.json: expected one script module")
    entry = (ROOT / modules[0]["entry"]).resolve()
    files = [manifest_path]
    icon = ROOT / "pack_icon.png"
    if icon.is_file():
        files.append(icon)
    for folder in PACK_DIRS:
        files.extend(p for p in (ROOT / folder).rglob("*") if p.is_file())
    included = {p.resolve() for p in files}
    if entry not in included or entry.suffix != ".js":
        raise SystemExit("manifest.json: script entry is missing")
    dependencies = {d.get("module_name") for d in manifest.get("dependencies", [])}
    scripts = sorted(p for p in files if p.suffix == ".js")
    for path in scripts:
        source = path.read_text(encoding="utf-8")
        check = subprocess.run(
            ["node", "--input-type=module", "--check"], input=source,
            capture_output=True, text=True,
        )
        if check.returncode:
            raise SystemExit(f"{path.relative_to(ROOT)}: {check.stderr}")
        for specifier in IMPORT.findall(source):
            if specifier.startswith(("./", "../")):
                if (path.parent / specifier).resolve() not in included:
                    raise SystemExit(f"{path.relative_to(ROOT)}: missing {specifier}")
            elif specifier not in dependencies:
                raise SystemExit(f"{path.relative_to(ROOT)}: undeclared {specifier}")
    output = output or ROOT / "dist" / (
        "ZERO_RPG_" + ".".join(map(str, version)) + ".mcpack"
    )
    if output.suffix != ".mcpack" or output.resolve() in included:
        raise SystemExit("output must be a new .mcpack path, not a pack source file")
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w") as archive:
        for path in sorted(files):
            record = ZipInfo(path.relative_to(ROOT).as_posix())
            archive.writestr(record, path.read_bytes(), compress_type=ZIP_DEFLATED)
    with ZipFile(output) as archive:
        if archive.testzip() is not None or "manifest.json" not in archive.namelist():
            raise SystemExit("archive integrity check failed")
    print(f"{output}: {len(scripts)} JavaScript files checked, {len(files)} packed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    try:
        build(parser.parse_args().output)
    except FileNotFoundError as error:
        raise SystemExit(str(error)) from error
