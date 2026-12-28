# -*- coding: utf-8 -*-
"""Render one chess episode for channel 2, on the runner.

A chess episode is a JSON file in content_chess/ that already names the exact
puzzles it uses (they are picked from puzzles_pool.jsonl when the script is
written, never at render time), so a re-render is byte-for-byte predictable
and two episodes can never share a puzzle.

    python chess_factory.py --list  --channel 2
    python chess_factory.py --batch --channel 2 --only chess_part03 chess_part03_short

Everything it produces - <slug>.mp4, <slug>_short.mp4 and both thumbnails -
lands in the channel's out folder, which is exactly what factory/upload.py
picks up.  Nothing here talks to YouTube.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOT = HERE.parent / "bot"
for p in (str(HERE), str(BOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

# the Windows box has Arial; the Linux runner gets DejaVu, close enough
# that the shrink-to-fit loops still land the same way
_LINUX_FONTS = {"arialbd.ttf": "DejaVuSans-Bold.ttf",
                "arial.ttf": "DejaVuSans.ttf",
                "tahomabd.ttf": "DejaVuSans-Bold.ttf"}


def _font_path(name: str):
    win = Path(r"C:\Windows\Fonts") / name
    if win.exists():
        return win
    lin = Path("/usr/share/fonts/truetype/dejavu") / _LINUX_FONTS[name]
    return lin if lin.exists() else None


import channels as channel_profiles  # noqa: E402
from board_renderer import render_board  # noqa: E402
from music_lib import get_ffmpeg, make_short, make_video  # noqa: E402

LONG_SEG = 60        # seconds a puzzle is on screen in the long video
SHORT_SEG = 45       # seconds for the vertical Short
BAND_TOP = 0.55      # the thumbnail house style, shared with factory.py
GOLD = (255, 214, 10)
# the owner's rule for this channel: every bed is the calm style - still
# unique per video (seeded by tag) but always the same gentle, wordless mood
CALM_MUSIC = "calm"


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


HOOKS = (
    "YOU CAN'T SPOT THIS {}",
    "99% MISS THIS {}",
    "YOU'LL NEVER SOLVE THIS {}",
    "CAN YOU SOLVE THIS {}?",
    "NO WAY YOU SEE THIS {}",
    "PROVE YOU CAN FIND THIS {}",
    "YOU'LL CHOKE ON THIS {}",
    "FIND THIS {} — I'LL WAIT",
)


def hook_text(script: dict) -> str:
    """A dare for the thumbnail: 'YOU CAN'T SPOT THIS MATE IN 3'.

    The variant is picked from the slug so the long and its shorts never
    repeat the same line, and regeneration always gives the same result.
    """
    base = str(script.get("thumb_text") or script.get("title", "")).strip().upper()
    key = str(script.get("slug", script.get("title", "")))
    pick = HOOKS[sum(ord(c) for c in key) % len(HOOKS)]
    if base and base not in pick:
        return pick.format(base)
    return pick.format("").replace("  ", " ").strip()


def _edge_mask(w: int, h: int, thick: int, blur: int):
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    steps = 12
    for i in range(steps):
        inset = int(thick * i / steps)
        d.rectangle([inset, inset, w - inset, h - inset],
                    fill=int(255 * (1 - i / steps)))
    d.rectangle([thick, thick, w - thick, h - thick], fill=0)  # true core
    return mask.filter(ImageFilter.GaussianBlur(blur))


def _fire_rim(img) -> None:
    """The approved 11_fire_only style: house layout untouched, only a
    fire rim on the frame.  Cold is pure black and the mask core is a
    true zero, so outside the rim the screen-blend changes nothing."""
    import random
    from PIL import ImageChops, ImageDraw, ImageOps
    w, h = img.size
    glow = _edge_mask(w, h, 90, 14)
    glow = ImageChops.multiply(ImageChops.multiply(glow, glow), glow)
    hot = ImageOps.colorize(glow, (0, 0, 0), (255, 226, 130), mid=(255, 92, 10))
    img.paste(ImageChops.screen(img, hot))
    rim = ImageOps.colorize(_edge_mask(w, h, 9, 3), (0, 0, 0),
                            (255, 250, 200), mid=(255, 150, 30))
    img.paste(ImageChops.screen(img, rim))
    d = ImageDraw.Draw(img, "RGBA")
    for _ in range(30):
        side = random.randrange(4)
        if side < 2:
            x = random.randrange(w)
            y = random.randrange(0, h // 5) if side == 0 \
                else random.randrange(h * 4 // 5, h)
        else:
            x = random.randrange(0, w // 6) if side == 2 \
                else random.randrange(w * 5 // 6, w)
            y = random.randrange(h)
        r = random.randrange(2, 7)
        c = random.choice([(255, 150, 30), (255, 225, 95), (255, 90, 12)])
        d.ellipse([x - r, y - r, x + r, y + r],
                  fill=c + (random.randrange(120, 255),))


def _player_bg(w: int, h: int, slug: str):
    """The chess-player photo, cover-fit and graded differently per slug.

    Returns ``None`` when the asset is absent so a thumbnail still renders
    board-only instead of crashing a job during a long batch.
    """
    from PIL import Image, ImageEnhance
    asset = HERE / "assets" / "chess_player.jpg"
    if not asset.exists():
        return None
    im = Image.open(asset).convert("RGB")
    seed = sum(ord(c) for c in str(slug))
    # one of three subtle grades so consecutive episodes never feel identical
    grade = seed % 3
    if grade == 1:
        im = ImageEnhance.Color(im).enhance(0.88)
        r, g, b = im.split()
        b = b.point(lambda v: min(255, int(v * 1.12)))
        im = Image.merge("RGB", (r, g, b))
    elif grade == 2:
        im = ImageEnhance.Contrast(im).enhance(1.10)
        r, g, b = im.split()
        r = r.point(lambda v: min(255, int(v * 1.08)))
        im = Image.merge("RGB", (r, g, b))
    scale = max(w / im.width, h / im.height)
    im = im.resize((max(w, int(im.width * scale) + 1),
                    max(h, int(im.height * scale) + 1)), Image.LANCZOS)
    # keep the player's face in frame: it sits right of centre in the source
    fx = 0.62 if w > h else 0.56
    ox = int((im.width - w) * fx)
    oy = int((im.height - h) * (0.30 if w > h else 0.18))
    return im.crop((ox, oy, ox + w, oy + h))


def _vignette(img) -> None:
    """Dark left/bottom wash so the board and hook text pop off the photo."""
    from PIL import Image, ImageDraw
    w, h = img.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    # bottom gradient (band + falloff)
    top = int(h * (0.62 if w > h else 0.58))
    for y in range(top, h):
        a = int(165 * ((y - top) / max(1, h - top)))
        d.line([(0, y), (w, y)], fill=(0, 0, 0, a))
    # left wash behind the board on landscape
    if w > h:
        for x in range(0, int(w * 0.48)):
            a = int(120 * (1 - x / (w * 0.48)))
            d.line([(x, 0), (x, h)], fill=(0, 0, 0, a))
    img.paste(Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB"))


def _paste_board(canvas, fen: str, side: int, x: int, y: int) -> None:
    """Board with a soft drop shadow and a thin gold frame."""
    from PIL import Image, ImageDraw, ImageFilter
    board = render_board(fen, size=side).convert("RGB")
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle([x - 10, y + 8, x + side + 10, y + side + 18],
                         radius=18, fill=(0, 0, 0, 190))
    canvas.paste(Image.alpha_composite(canvas.convert("RGBA"),
                                       shadow.filter(ImageFilter.GaussianBlur(12))
                                       ).convert("RGB"))
    frame = Image.new("RGBA", (side + 16, side + 16), (0, 0, 0, 0))
    fd = ImageDraw.Draw(frame)
    fd.rounded_rectangle([0, 0, side + 15, side + 15], radius=10,
                         fill=GOLD + (255,))
    canvas.paste(frame, (x - 8, y - 8), frame)
    canvas.paste(board, (x, y))


def make_thumb(script: dict, pz: dict, dest: Path, w: int, h: int,
               part: int) -> Path:
    """The owner's own thumbnail art + a soft dark band + PART stamp.

    The long uses assets/chess_thumb_long.jpg (1920x1080), the Short uses
    assets/chess_thumb_short.jpg (1080x1920).  A gentle gradient (not a
    solid slab) darkens the bottom so the English caption - "CHESS PUZZLES"
    over "PART <n>" - stays readable without burying the art, and the part
    number always matches the episode being published.
    """
    from PIL import Image, ImageDraw, ImageFont

    asset = HERE / "assets" / ("chess_thumb_long.jpg" if w > h
                               else "chess_thumb_short.jpg")
    if asset.exists():
        im = Image.open(asset).convert("RGB")
        scale = max(w / im.width, h / im.height)
        if scale > 1.0 or scale < 1.0:
            im = im.resize((round(im.width * scale), round(im.height * scale)),
                           Image.LANCZOS)
        ox, oy = (im.width - w) // 2, (im.height - h) // 2
        canvas = im.crop((ox, oy, ox + w, oy + h))
    else:
        canvas = Image.new("RGB", (w, h), (30, 31, 33))
    draw = ImageDraw.Draw(canvas, "RGBA")

    # Glassy black band sitting just below the middle.  The old floor
    # gradient buried the caption under the YouTube duration/Shorts UI -
    # the owner could not see it at all - so the band is now a bounded
    # semi-transparent slab (alpha 150, rounded corners) centred around
    # 59% of the height: clearly visible, still letting the art breathe
    # above and below it.
    band_top = int(h * (0.485 if w > h else 0.495))
    band_bot = int(h * (0.695 if w > h else 0.700))
    band = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    inset = max(8, int(w * 0.02))
    radius = max(12, int(h * 0.018))
    bd.rounded_rectangle([inset, band_top, w - inset, band_bot],
                         radius=radius, fill=(0, 0, 0, 150))
    canvas = Image.alpha_composite(canvas.convert("RGBA"), band).convert("RGB")
    draw = ImageDraw.Draw(canvas, "RGBA")

    face = _font_path("arialbd.ttf")
    face = str(face) if face else None
    band_h = band_bot - band_top

    line1 = "CHESS PUZZLES"
    line2 = f"PART {part}" if part else ""
    fsize = int(h * (0.078 if w > h else 0.055))
    while True:
        font = ImageFont.truetype(face, fsize) if face else ImageFont.load_default()
        fits = ((not face)
                or (draw.textlength(line1, font=font) <= w * 0.90
                    and (not line2 or draw.textlength(line2, font=font) <= w * 0.90)))
        two = 2 * fsize * 1.16
        if (fits and two <= band_h * 0.95) or fsize <= 30 or not face:
            break
        fsize = int(fsize * 0.92)

    line_h = int(fsize * 1.16)
    y = band_top + max(6, (band_h - (line_h * (2 if line2 else 1))) // 2)
    lw = draw.textlength(line1, font=font)
    draw.text(((w - lw) / 2 + 4, y + 4), line1, font=font, fill=(0, 0, 0, 200))
    draw.text(((w - lw) / 2, y), line1, font=font, fill=GOLD + (255,))
    if line2:
        y += line_h
        lw = draw.textlength(line2, font=font)
        draw.text(((w - lw) / 2 + 4, y + 4), line2, font=font, fill=(0, 0, 0, 200))
        draw.text(((w - lw) / 2, y), line2, font=font, fill=(255, 255, 255, 255))

    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest, quality=93)
    return dest


def part_number(script: dict, folder: Path) -> int:
    """Episode number; a short carries the same number as its long.

    Sorted numerically: zero padding stops at part9999, and plain string
    sorting would file part10010 between part10001 and part1002."""
    slug = str(script.get("slug", ""))
    stem = re.sub(r"_short\d*$", "", slug)

    def order(s: str) -> int:
        digits = re.sub(r"\D", "", s)
        return int(digits) if digits else 0

    longs = sorted((p.stem for p in folder.glob("*.json")
                    if "_short" not in p.stem), key=order)
    try:
        return longs.index(stem) + 1
    except ValueError:
        return 0


def is_short(slug: str) -> bool:
    """True for every short form: _short, _short2, _short3 ..."""
    return "_short" in slug


def episodes(folder: Path) -> list[tuple[str, list[str]]]:
    """(long slug, every short slug belonging to it) in queue order."""
    stems = sorted(p.stem for p in folder.glob("*.json"))
    out = []
    for stem in stems:
        if is_short(stem):
            continue
        shorts = [s for s in stems if s.startswith(stem + "_short")]
        out.append((stem, shorts))
    return out


def build_one(slug: str, prof: dict, work: Path, ff: str) -> Path | None:
    """Render one script (long or short) into the channel's out folder."""
    is_short_slug = is_short(slug)
    script = load(prof["content"] / f"{slug}.json")
    puzzles = script["puzzles"]
    out_dir = prof["out"]
    out_dir.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    tag = f"{script['slug']}"
    part = part_number(script, prof["content"])

    # one never-before-used title / hook / description / thumb hook package
    try:
        import auto_meta
        rec = auto_meta.assign(prof.get("channel", "2"), script, part=part)
        script["title"] = rec["title"]
        script["description"] = rec["description"]
        script["tags"] = rec["tags"]
        script["_auto_thumb"] = rec["thumb_text"]
    except Exception as exc:                                # noqa: BLE001
        print(f"  auto_meta skipped: {type(exc).__name__}: {exc}")

    if is_short_slug:
        pz = puzzles[0]
        raw = make_short(pz, str(work), tag, 1, ff=ff, seg=SHORT_SEG,
                         style=CALM_MUSIC)
        thumb = make_thumb(script, pz, out_dir / f"{slug}.jpg", 1080, 1920, part)
    else:
        raw = make_video(puzzles, str(work), tag, seg=LONG_SEG, ff=ff,
                         style=CALM_MUSIC)
        thumb = make_thumb(script, puzzles[0], out_dir / f"{slug}.jpg",
                           1920, 1080, part)

    dest = out_dir / f"{slug}.mp4"
    if Path(raw).resolve() != dest.resolve():
        shutil.move(str(raw), str(dest))
    print(f"  rendered {slug} -> {dest.name} "
          f"({dest.stat().st_size/1e6:.1f} MB, thumb {thumb.name})")
    return dest


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--channel", default=None)
    args = ap.parse_args()

    prof = channel_profiles.profile(args.channel)
    channel_profiles.ensure(prof)
    folder = Path(prof["content"])
    eps = episodes(folder)
    print(f"channel {prof['channel']} ({prof['label']}) -> {folder.name}/ "
          f"({len(eps)} episodes)")

    if args.list:
        for lng, sht in eps:
            s = load(folder / f"{lng}.json")
            print(f"  {lng:24} puzzles={len(s['puzzles']):3}  "
                  f"{str(s.get('title',''))[:52]}")
        return 0

    todo = []
    for lng, shts in eps:
        todo.append(lng)
        todo.extend(shts)
    if args.only:
        want = set(args.only.split())
        todo = [t for t in todo if t in want]
    if not args.batch and not args.only:
        print("pass --batch or --only")
        return 1

    work = Path(prof["work"])
    ff = get_ffmpeg()
    for slug in todo:
        if not (folder / f"{slug}.json").exists():
            print(f"  SKIP no script {slug}")
            continue
        build_one(slug, prof, work, ff)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
