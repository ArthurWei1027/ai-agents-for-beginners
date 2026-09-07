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
    "C:/Windows/Fonts/msjhbd.ttc",
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/msjh.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
]


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def _fit_font(
    draw: ImageDraw.ImageDraw, lines: list[str], max_w: int, max_h: int
) -> tuple[ImageFont.ImageFont, int, int]:
    """選能塞進格子的最大字級；回傳 font, stroke, line_gap。"""
    best = 80
    low, high = 80, 720
    while low <= high:
        mid = (low + high) // 2
        font = _font(mid)
        stroke = max(int(mid * 0.03), 3)
        gap = int(mid * 0.05)
        widths: list[int] = []
        heights: list[int] = []
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font, stroke_width=stroke)
            widths.append(bbox[2] - bbox[0])
            heights.append(bbox[3] - bbox[1])
        total_h = sum(heights) + gap * (len(lines) - 1)
        if widths and max(widths) <= max_w and total_h <= max_h:
            best = mid
            low = mid + 2
        else:
            high = mid - 2
    font = _font(best)
    return font, max(int(best * 0.03), 3), int(best * 0.05)


def build_image(path: Path) -> None:
    width, height = 2500, 1686
    image = Image.new("RGB", (width, height), "#1F2933")
    draw = ImageDraw.Draw(image)
    # 長句拆兩行，字才能放到接近整格
    cells = [
        ((0, 0, 1250, 843), "#8B1E3F", ["北上"]),
        ((1250, 0, 2500, 843), "#1D4E89", ["南下"]),
        ((0, 843, 1250, 1686), "#2F6F4E", ["今天有", "什麼車"]),
        ((1250, 843, 2500, 1686), "#6B4F2A", ["找人", "幫忙"]),
    ]
    pad = 20
    for box, color, lines in cells:
        draw.rectangle(box, fill=color)
        max_w = box[2] - box[0] - pad * 2
        max_h = box[3] - box[1] - pad * 2
        font, stroke, gap = _fit_font(draw, lines, max_w, max_h)
        line_sizes = [
            draw.textbbox((0, 0), line, font=font, stroke_width=stroke) for line in lines
        ]
        total_h = sum(item[3] - item[1] for item in line_sizes) + gap * (len(lines) - 1)
        cx = (box[0] + box[2]) // 2
        y = (box[1] + box[3] - total_h) // 2
        for line, line_box in zip(lines, line_sizes, strict=True):
            line_h = line_box[3] - line_box[1]
            draw.text(
                (cx, y + line_h // 2),
                line,
                font=font,
                fill="white",
                anchor="mm",
                stroke_width=stroke,
                stroke_fill="#111111",
            )
            y += line_h + gap
    draw.line((1250, 0, 1250, 1686), fill="white", width=16)
    draw.line((0, 843, 2500, 843), fill="white", width=16)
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
        chat_bar_text="點大按鈕訂票",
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
