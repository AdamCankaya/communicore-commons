"""Build a local ZIP from tracked sources plus the compiled dashboard."""
from __future__ import annotations

import re
import subprocess
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from communicore.launcher import ROOT, WEB, build

_PEP440_PRE_RE = re.compile(
    r"^(?P<base>\d+\.\d+(?:\.\d+)?)(?P<pre>(?:a|b|rc)\d+)?(?:\.(?P<dev>dev\d+))?$"
)


def archive_version(project_version: str) -> str:
    """Map a PEP 440 pyproject version to the CommuniCore release label."""
    value = project_version.strip()
    match = _PEP440_PRE_RE.fullmatch(value)
    if not match:
        return value
    label = match.group("base")
    pre = match.group("pre")
    if pre:
        kind = {"a": "alpha", "b": "beta", "rc": "rc"}[pre[0]] if pre[0] in ("a", "b") else "rc"
        if pre.startswith("rc"):
            num = pre[2:]
            label += f"-rc{num}" if num != "0" else "-rc"
        else:
            num = pre[1:]
            label += f"-{kind}" if num == "0" else f"-{kind}{num}"
    if match.group("dev"):
        label += "-SNAPSHOT"
    return label


def read_archive_name(root: Path = ROOT) -> str:
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    version = str(data["project"]["version"])
    return f"CommuniCore-{archive_version(version)}"


def main():
    build()
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    name = read_archive_name(ROOT)
    target = ROOT / "dist" / f"{name}.zip"
    target.parent.mkdir(exist_ok=True)
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for path in filter(None, tracked):
            archive.write(ROOT / path, f"{name}/{path}")
        for path in WEB.parent.rglob("*"):
            if path.is_file():
                archive.write(path, f"{name}/{path.relative_to(ROOT).as_posix()}")
    print(target)


if __name__ == "__main__":
    main()
