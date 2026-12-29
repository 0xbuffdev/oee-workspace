"""Build a deterministic, source-only Python application from reviewed Git files."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FIXED = {
    "AUTHORS", "LICENSE", "LICENSE-MIT", "NOTICE", "TRADEMARKS.md",
    "oee-curriculum.lock.json", "oee-toolkit.lock.json", "oee-release-requirements.txt",
    "oee_workspace/workspace.css", "oee_workspace/workspace.js", "oee_workspace/favicon.ico",
    "evidence/schemas/attempt-v2.schema.json",
    "scripts/check-resources.py", "scripts/install-official-curriculum.py",
    "scripts/render-resource-guides.py", "scripts/run-pinned-toolkit.py",
    "scripts/setup-workspace.py", "scripts/verify-assessment-context.py",
    "scripts/verify-oee-export.py", "scripts/workspace-command.py",
}
INCLUDE = re.compile(
    r"oee_workspace/[a-z_]+\.py|templates/(course|project)-workspace/[\w-]+\.md|"
    r"resources/(catalog/(books|online)/[BR]\d+|schemas/[\w.-]+|mappings/[A-Z]+/[A-Z]+\d+)\.json"
)


def build(output):
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    files = FIXED | {name for name in tracked if INCLUDE.fullmatch(name)}
    # Only public proposals for the selected release can enter the review view.
    # They stay outside the mappings directory and cannot generate study guides.
    release = json.loads((ROOT / "oee-curriculum.lock.json").read_bytes())["releaseId"]
    preview_paths = runpy.run_path(str(ROOT / "scripts/check-resources.py"))["preview_paths"]
    files.update(preview_paths(release).values())
    files.add("scripts/installer.py")
    if files.difference(tracked) or "oee_workspace/cli.py" not in files:
        raise ValueError("missing tracked application files")
    entries = {}
    for name in sorted(files):
        path = ROOT / name
        if path.resolve(strict=True) != path or not path.is_file():
            raise ValueError("unsafe installer input: " + name)
        key = "__main__.py" if name == "scripts/installer.py" else "app/" + name
        data = path.read_bytes()
        # Binary assets (favicon.ico) keep exact bytes: CRLF folding would
        # corrupt ICO entry lengths and embedded PNG CRCs.
        entries[key] = data if name.endswith(".ico") else data.replace(b"\r\n", b"\n")
    manifest = {key: sha256(data).hexdigest() for key, data in entries.items()}
    entries["files.json"] = json.dumps(manifest, sort_keys=True).encode()
    # Stored entries avoid platform-dependent compression and timestamps.
    with zipfile.ZipFile(output, "x") as archive:
        for name, data in sorted(entries.items()):
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    return sha256(output.read_bytes()).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(build(args.output), args.output.name)
