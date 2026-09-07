from pathlib import Path

from PIL import Image

from scripts.create_rich_menu import build_image


def test_rich_menu_image_under_line_limit(tmp_path: Path):
    path = tmp_path / "rich-menu.jpg"
    build_image(path)
    assert path.exists()
    assert path.stat().st_size <= 1_000_000
    with Image.open(path) as image:
        assert image.size == (2500, 1686)
