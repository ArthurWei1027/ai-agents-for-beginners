#!/usr/bin/env python3
"""產生四格圖文選單並設成預設選單。"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from linebot.v3.messaging import (
    ApiClient,
    Configuration,
    MessagingApi,
    MessagingApiBlob,
    RichMenuArea,
    RichMenuBounds,
    RichMenuRequest,
    RichMenuSize,
    PostbackAction,
)
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env")

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "C:/Windows/Fonts/msjh.ttc",
]


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def build_image(path: Path) -> None:
    width, height = 2500, 1686
    image = Image.new("RGB", (width, height), "#1F2933")
    draw = ImageDraw.Draw(image)
    cells = [
        ((0, 0, 1250, 843), "#8B1E3F", "北上", "豐原 → 臺北"),
        ((1250, 0, 2500, 843), "#1D4E89", "南下", "臺北 → 豐原"),
        ((0, 843, 1250, 1686), "#2F6F4E", "今天有什麼車", "先選方向再列出"),
        ((1250, 843, 2500, 1686), "#6B4F2A", "找人幫忙", "通知家人接手"),
    ]
    title_font = _font(96)
    sub_font = _font(48)
    for box, color, title, subtitle in cells:
        draw.rectangle(box, fill=color)
        cx = (box[0] + box[2]) // 2
        cy = (box[1] + box[3]) // 2
        draw.text((cx, cy - 50), title, font=title_font, fill="white", anchor="mm")
        draw.text((cx, cy + 70), subtitle, font=sub_font, fill="#F5F5F5", anchor="mm")
    draw.line((1250, 0, 1250, 1686), fill="white", width=8)
    draw.line((0, 843, 2500, 843), fill="white", width=8)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="JPEG", quality=82, optimize=True)


def create_rich_menu(image_path: Path) -> str:
    token = os.getenv("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    if not token:
        raise SystemExit("請先在 .env 填 LINE_CHANNEL_ACCESS_TOKEN")
    configuration = Configuration(access_token=token)
    areas = [
        RichMenuArea(
            bounds=RichMenuBounds(x=0, y=0, width=1250, height=843),
            action=PostbackAction(label="北上", data="dir=N", display_text="北上"),
        ),
        RichMenuArea(
            bounds=RichMenuBounds(x=1250, y=0, width=1250, height=843),
            action=PostbackAction(label="南下", data="dir=S", display_text="南下"),
        ),
        RichMenuArea(
            bounds=RichMenuBounds(x=0, y=843, width=1250, height=843),
            action=PostbackAction(label="今天有什麼車", data="dir=ASK_TODAY", display_text="今天有什麼車"),
        ),
        RichMenuArea(
            bounds=RichMenuBounds(x=1250, y=843, width=1250, height=843),
            action=PostbackAction(label="找人幫忙", data="help=SON", display_text="找人幫忙"),
        ),
    ]
    request = RichMenuRequest(
        size=RichMenuSize(width=2500, height=1686),
        selected=True,
        name="dad-tra-main",
        chat_bar_text="點這裡訂火車",
        areas=areas,
    )
    with ApiClient(configuration) as api_client:
        api = MessagingApi(api_client)
        blob = MessagingApiBlob(api_client)
        rich_menu_id = api.create_rich_menu(request).rich_menu_id
        # line-bot-sdk v3 若沒設 Content-Type，會把圖片 bytes 當 JSON 送出而崩潰
        blob.set_rich_menu_image(
            rich_menu_id,
            body=image_path.read_bytes(),
            _headers={"Content-Type": "image/jpeg"},
        )
        api.set_default_rich_menu(rich_menu_id)
    return rich_menu_id


def main() -> None:
    parser = argparse.ArgumentParser(description="建立爸的火車助手圖文選單")
    parser.add_argument("--image-only", action="store_true", help="只產生圖片，不上傳")
    args = parser.parse_args()
    image_path = ROOT / "assets" / "rich-menu.jpg"
    build_image(image_path)
    print(f"已產生 {image_path}")
    if args.image_only:
        return
    rich_menu_id = create_rich_menu(image_path)
    print(f"已設為預設圖文選單：{rich_menu_id}")


if __name__ == "__main__":
    main()
