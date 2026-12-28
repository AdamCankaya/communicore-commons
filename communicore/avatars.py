"""Safe avatar loading with content hashes for cache invalidation."""
from __future__ import annotations
import hashlib
from base64 import b64encode
from functools import lru_cache
import mimetypes
import re
from pathlib import Path
from .config import Config

BUNDLED = Path(__file__).resolve().parents[1] / "assets/avatars"


def portrait_sprite(config: Config, people: list[dict]) -> bytes | None:
    """Share one image across the browser's named SVG views."""
    if config.avatars.resolve() != BUNDLED:
        return None
    views = []
    members = []
    for person in people:
        name = person["avatar"]
        if not re.fullmatch(r"pavilion-\d{2}\.svg", name):
            continue
        path = (BUNDLED / name).resolve()
        if path.parent != BUNDLED:
            raise ValueError("Invalid portrait path")
        source = path.read_bytes()
        view = re.search(rb'viewBox="(\d+ \d+ \d+ \d+)"', source)
        if not view or b'href="pavilion-crew.png"' not in source:
            continue
        key = f"portrait-{len(views)}"
        views.append(f'<view id="{key}" viewBox="{view[1].decode()}"/>')
        members.append((person, key))
    if not views:
        return None
    data = (b'<svg xmlns="http://www.w3.org/2000/svg" width="320" height="320">'
            + "".join(views).encode() + b'<image width="1536" height="1024" '
            + _sheet_uri(_sheet()) + b'/></svg>')
    version = hashlib.sha256(data).hexdigest()
    for person, key in members:
        person["avatar_sprite"] = f"/art/pavilion.svg?v={version}#{key}"
    return data


def _sheet() -> bytes:
    sheet = (BUNDLED / "pavilion-crew.png").resolve()
    if sheet.parent != BUNDLED:
        raise ValueError("Invalid portrait sheet")
    return sheet.read_bytes()


@lru_cache(maxsize=1)
def _sheet_uri(sheet: bytes) -> bytes:
    return b'href="data:image/png;base64,' + b64encode(sheet) + b'"'


def read(config: Config, persona: dict) -> tuple[bytes, str, str]:
    name = Path(str(persona.get("avatar", "")))
    if name.is_absolute() or len(name.parts) != 1 or name.name in ("", ".", ".."):
        raise ValueError("avatar must be a filename within the configured avatar directory")
    root = config.avatars.resolve()
    target = (root / name.name).resolve()
    if target.parent != root or not target.is_file():
        raise FileNotFoundError("avatar is unavailable")
    data = target.read_bytes()
    # SVG images loaded by <img> cannot fetch external dependencies. Embed only
    # the bundled contact sheet, never an arbitrary URL or user-provided path.
    reference = b'href="pavilion-crew.png"'
    if (root == BUNDLED
            and target.suffix == ".svg" and reference in data):
        data = data.replace(reference, _sheet_uri(_sheet()), 1)
    digest = hashlib.sha256(data).hexdigest()
    media_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    if not media_type.startswith("image/"):
        raise ValueError("avatar file must have an image media type")
    return data, media_type, digest
