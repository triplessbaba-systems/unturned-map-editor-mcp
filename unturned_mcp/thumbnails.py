"""Asset thumbnail extraction for the preview/agent loop."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

CACHE_DIR = os.path.join("out", "thumbnails")
_BUNDLE_CACHE: dict[str, tuple] = {}


def _bundle(install):
    key = str(Path(install).resolve())
    if key not in _BUNDLE_CACHE:
        import UnityPy

        from .prefabs import _asset_folders, find_bundle

        bundles = Path(install) / "Bundles"
        bundle = find_bundle(bundles)
        if bundle is None:
            _BUNDLE_CACHE[key] = (None, {}, [])
        else:
            env = UnityPy.load(str(bundle))
            _BUNDLE_CACHE[key] = (
                env,
                _asset_folders(bundles),
                [(k, k.lower().replace("\\", "/")) for k in env.container],
            )
    return _BUNDLE_CACHE[key]


def _fallback(guid: str, name: str | None, size: int) -> Image.Image:
    digest = hashlib.sha256(guid.encode()).digest()
    bg = (60 + digest[0] % 90, 80 + digest[1] % 80, 70 + digest[2] % 80)
    image = Image.new("RGB", (size, size), bg)
    draw = ImageDraw.Draw(image)
    label = (name or guid[:8])[:2].upper()
    draw.rectangle([0, size - max(12, size // 8), size, size], fill=(20, 20, 20))
    draw.text((size // 2, size // 2), label, fill=(245, 245, 245), anchor="mm")
    return image


def _find_texture(go):
    for component in go.m_Component:
        try:
            obj = component.component.read()
        except Exception:
            continue
        kind = type(obj).__name__
        if kind in ("MeshRenderer", "SkinnedMeshRenderer"):
            for pointer in getattr(obj, "m_Materials", [])[:1]:
                try:
                    material = pointer.read()
                    props = material.m_SavedProperties.m_TexEnvs
                    for name, value in (props.items() if isinstance(props, dict) else props):
                        if name == "_MainTex":
                            return value.m_Texture.read().image.convert("RGBA")
                except Exception:
                    continue
        if kind == "Transform":
            for child in getattr(obj, "m_Children", []):
                try:
                    texture = _find_texture(child.read().m_GameObject.read())
                except Exception:
                    continue
                if texture is not None:
                    return texture
    return None


def make_thumbnail(guid: str, size: int = 128, name: str | None = None,
                   install=None, cache_dir: str = CACHE_DIR) -> str:
    guid = guid.replace("-", "").lower()
    if len(guid) != 32:
        raise ValueError("guid 32 karakter hex olmali")
    if not 16 <= size <= 512:
        raise ValueError("size 16..512")
    os.makedirs(cache_dir, exist_ok=True)
    out = os.path.abspath(os.path.join(cache_dir, f"{guid}_{size}.png"))
    if os.path.exists(out):
        return out

    image = None
    if install is not None:
        try:
            from .prefabs import _find_prefab

            env, folders, keys = _bundle(install)
            if env is not None:
                info = folders.get(guid)
                if info:
                    key, _ = _find_prefab(keys, info)
                    if key:
                        texture = _find_texture(env.container[key].read())
                        if texture is not None:
                            image = ImageOps.fit(texture, (size, size),
                                                 method=Image.Resampling.LANCZOS,
                                                 centering=(0.5, 0.5))
        except Exception:
            image = None
    if image is None:
        image = _fallback(guid, name, size).convert("RGBA")
    image.convert("RGB").save(out, quality=92)
    return out
