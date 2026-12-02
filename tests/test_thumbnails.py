import pytest
from PIL import Image

from unturned_mcp.thumbnails import make_thumbnail


def test_thumbnail_fallback_and_cache(tmp_path):
    cache = tmp_path / "thumbs"
    first = make_thumbnail("ab" * 16, 64, name="Fence", cache_dir=str(cache))
    second = make_thumbnail("ab" * 16, 64, name="Fence", cache_dir=str(cache))
    assert first == second
    with Image.open(first) as image:
        assert image.size == (64, 64)
    with pytest.raises(ValueError):
        make_thumbnail("nope", 64, cache_dir=str(cache))
