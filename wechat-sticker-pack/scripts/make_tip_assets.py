# -*- coding: utf-8 -*-
"""生成微信表情包的赞赏引导图（750×560）与赞赏致谢图（750×750）。

用法：
    python make_tip_assets.py --manifest pack.json
    python make_tip_assets.py --manifest pack.json --guide-char 08 --thanks-char 03 \
        --guide-text "喜欢的话，赞赏支持一下吧" --thanks-title "谢谢喜欢！"

角色图取自 <workdir>/cutout/<id>.png，输出到 <workdir>/final/。
"""

import argparse
import json
import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:
    print("需要 Pillow：python -m pip install Pillow")
    sys.exit(1)

FONT_STATUS = True

BOLD_CANDIDATES = [
    "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "/System/Library/Fonts/PingFang.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
]
REGULAR_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/Deng.ttf",
    "/System/Library/Fonts/PingFang.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
]

# 命令行指定 --font 时覆盖上面的候选列表
USER_FONT = None


def pick_font(candidates, size):
    pool = [USER_FONT] + candidates if USER_FONT else candidates
    for p in pool:
        if p and os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    global FONT_STATUS
    FONT_STATUS = False
    return ImageFont.load_default()


def text_center(draw, cx, y, text, font, fill):
    bbox = draw.textbbox((0, 0), text, font=font)
    w = bbox[2] - bbox[0]
    draw.text((cx - w / 2, y), text, font=font, fill=fill)
    return bbox[3] - bbox[1]


def text_width(draw, text, font):
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0]


def heart(draw, cx, cy, size, fill):
    """用两圆一角绘制爱心，避免字体缺 ♡ 字形。"""
    r = size * 0.26
    draw.ellipse([cx - r * 2, cy - r, cx, cy + r], fill=fill)
    draw.ellipse([cx, cy - r, cx + r * 2, cy + r], fill=fill)
    draw.polygon(
        [(cx - r * 2, cy + r * 0.15), (cx + r * 2, cy + r * 0.15), (cx, cy + size * 0.62)],
        fill=fill,
    )


def star4(draw, cx, cy, size, fill):
    s = size / 2
    k = size * 0.16
    draw.polygon(
        [(cx, cy - s), (cx + k, cy - k), (cx + s, cy), (cx + k, cy + k),
         (cx, cy + s), (cx - k, cy + k), (cx - s, cy), (cx - k, cy - k)],
        fill=fill,
    )


def paste_char(canvas, char_path, box_size, center_xy):
    if not os.path.exists(char_path):
        print("缺少角色图：", char_path)
        return
    im = Image.open(char_path).convert("RGBA")
    bbox = im.getchannel("A").getbbox()
    if bbox:
        im = im.crop(bbox)
    w, h = im.size
    scale = box_size / max(w, h)
    im = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    canvas.paste(im, (round(center_xy[0] - im.width / 2), round(center_xy[1] - im.height / 2)), im)


def bg_layer(w, h, top, bottom):
    img = Image.new("RGB", (1, h))
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        px[0, y] = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
    return img.resize((w, h), Image.BILINEAR).convert("RGBA")


def make_guide(theme, char_path, text, sub, out_path):
    w, h = 750, 560
    img = bg_layer(w, h, theme["bg_top"], theme["bg_bottom"])
    d = ImageDraw.Draw(img)

    ink = theme["ink"]
    accent = theme["accent"]
    soft = theme["soft"]

    d.ellipse([w / 2 - 150, 30, w / 2 + 150, 330], fill=soft + (120,))

    for cx, cy, s in [(110, 420, 26), (640, 130, 30), (600, 430, 22), (150, 120, 20)]:
        heart(d, cx, cy, s, accent + (150,))
    for cx, cy, s in [(90, 250, 26), (665, 290, 22), (350, 60, 18)]:
        star4(d, cx, cy, s, (255, 255, 255, 200))

    paste_char(img, char_path, 300, (w / 2, 200))

    f_main = pick_font(BOLD_CANDIDATES, 48)
    f_sub = pick_font(REGULAR_CANDIDATES, 26)
    text_center(d, w / 2, 350, text, f_main, ink + (255,))
    text_center(d, w / 2, 420, sub, f_sub, theme["ink_sub"] + (255,))

    tw = text_width(d, sub, f_sub)
    heart(d, w / 2 - tw / 2 - 26, 434, 18, accent + (255,))
    heart(d, w / 2 + tw / 2 + 26, 434, 18, accent + (255,))

    img.convert("RGB").save(out_path, optimize=True)
    print("已生成：", out_path, f"{os.path.getsize(out_path) / 1024:.1f}KB")


def make_thanks(theme, char_path, title, text, out_path):
    w = h = 750
    img = bg_layer(w, h, theme["bg_top"], theme["bg_bottom"])
    d = ImageDraw.Draw(img)

    ink = theme["ink"]
    accent = theme["accent"]
    soft = theme["soft"]

    d.ellipse([w / 2 - 190, 40, w / 2 + 190, 420], fill=soft + (120,))

    for cx, cy, s in [(120, 150, 28), (630, 520, 26), (640, 200, 22), (105, 560, 24)]:
        heart(d, cx, cy, s, accent + (150,))
    for cx, cy, s in [(100, 320, 26), (655, 350, 28), (375, 60, 20)]:
        star4(d, cx, cy, s, (255, 255, 255, 210))

    paste_char(img, char_path, 340, (w / 2, 240))

    f_title = pick_font(BOLD_CANDIDATES, 58)
    f_text = pick_font(REGULAR_CANDIDATES, 28)

    text_center(d, w / 2, 440, title, f_title, ink + (255,))
    text_center(d, w / 2, 530, text, f_text, theme["ink_sub"] + (255,))

    tw = text_width(d, text, f_text)
    heart(d, w / 2 - tw / 2 - 28, 545, 20, accent + (255,))
    heart(d, w / 2 + tw / 2 + 28, 545, 20, accent + (255,))

    img.convert("RGB").save(out_path, optimize=True)
    print("已生成：", out_path, f"{os.path.getsize(out_path) / 1024:.1f}KB")


DEFAULT_THEME = {
    "bg_top": [255, 247, 243],
    "bg_bottom": [252, 231, 234],
    "ink": [122, 70, 84],
    "ink_sub": [178, 124, 136],
    "accent": [240, 150, 172],
    "soft": [255, 214, 224],
}


def main():
    global USER_FONT

    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--workdir", default=None)
    ap.add_argument("--font", default=None, help="指定中文字体文件，自动探测失败时用")
    ap.add_argument("--guide-char", default=None)
    ap.add_argument("--thanks-char", default=None)
    ap.add_argument("--guide-text", default="喜欢的话，赞赏支持一下吧")
    ap.add_argument("--guide-sub", default="您的支持是我更新的动力")
    ap.add_argument("--thanks-title", default="谢谢喜欢！")
    ap.add_argument("--thanks-text", default="感谢您的赞赏，比心")
    args = ap.parse_args()

    if args.font:
        if not os.path.exists(args.font):
            raise SystemExit(f"字体文件不存在：{args.font}")
        USER_FONT = args.font

    manifest_path = os.path.abspath(args.manifest)
    workdir = os.path.abspath(args.workdir or os.path.dirname(manifest_path))
    with open(manifest_path, encoding="utf-8") as f:
        manifest = json.load(f)

    theme = dict(DEFAULT_THEME)
    theme.update(manifest.get("theme_assets", {}))
    for k in ("bg_top", "bg_bottom", "ink", "ink_sub", "accent", "soft"):
        theme[k] = tuple(theme.get(k) or DEFAULT_THEME[k])

    ids = [it["id"] for it in manifest["items"]]
    guide_id = args.guide_char or (ids[7] if len(ids) > 7 else ids[0])
    thanks_id = args.thanks_char or (ids[2] if len(ids) > 2 else ids[0])

    cut_dir = os.path.join(workdir, "cutout")
    out_dir = os.path.join(workdir, "final")
    os.makedirs(out_dir, exist_ok=True)

    make_guide(theme, os.path.join(cut_dir, f"{guide_id}.png"),
               args.guide_text, args.guide_sub,
               os.path.join(out_dir, "赞赏引导图_750x560.png"))
    make_thanks(theme, os.path.join(cut_dir, f"{thanks_id}.png"),
                args.thanks_title, args.thanks_text,
                os.path.join(out_dir, "赞赏致谢图_750x750.png"))

    if not FONT_STATUS:
        print("警告：未找到中文字体，文字可能显示异常，请手动指定系统字体。")


if __name__ == "__main__":
    main()