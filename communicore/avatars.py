"""Safe avatar loading with content hashes for cache invalidation."""
from __future__ import annotations
import hashlib
import mimetypes
from pathlib import Path
from .config import Config


def read(config: Config, persona: dict) -> tuple[bytes, str, str]:
    name = Path(str(persona.get("avatar", "")))
    if name.is_absolute() or len(name.parts) != 1 or name.name in ("", ".", ".."):
        raise ValueError("avatar must be a filename within the configured avatar directory")
    root = config.avatars.resolve()
    target = (root / name.name).resolve()
    if target.parent != root or not target.is_file():
        raise FileNotFoundError("avatar is unavailable")
    data = target.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    media_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    if not media_type.startswith("image/"):
        raise ValueError("avatar file must have an image media type")
    return data, media_type, digest
