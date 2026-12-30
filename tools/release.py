"""Build a local ZIP from tracked sources plus the compiled dashboard."""
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

from communicore.launcher import ROOT, WEB, build


def main():
    build()
    tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    name = "CommuniCore-0.5-alpha-SNAPSHOT"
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
