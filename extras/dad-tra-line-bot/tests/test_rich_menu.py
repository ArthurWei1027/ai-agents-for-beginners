from pathlib import Path

from scripts.create_rich_menu import build_image


def test_rich_menu_image_under_line_limit(tmp_path: Path):
    path = tmp_path / "rich-menu.jpg"
    build_image(path)
    assert path.exists()
    assert path.stat().st_size <= 1_000_000
