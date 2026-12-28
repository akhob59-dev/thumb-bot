"""Daily 65-minute sea relaxing-music video for channel 6 (habits2).

Builds one video per day from the existing building blocks:
  bot/music_lib.make_music   -> original calm piano, 65 minutes
  bot/gen_image.generate_image -> AI sea image (Pollinations et al.)
then renders a slow Ken Burns zoom with ffmpeg and a big-text
thumbnail.  Writes content_m6/<slug>.json + out_m6/<slug>.mp4/.jpg,
which factory/upload.py --channel 6 picks up and publishes.

Title/description/tags are generated per-video by factory/auto_meta
from the `topic` field, so every day gets a fresh, unique meta.
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "bot"))
sys.path.insert(0, str(HERE))

from music_lib import make_music          # noqa: E402
from gen_image import generate_image      # noqa: E402

DUR = int(os.environ.get("SEA_SECONDS", "3900"))  # 65 min by default (>1h)
CHANNEL = os.environ.get("SEA_CHANNEL", "6")
OUT = HERE / f"out_m{CHANNEL}"
CONTENT = HERE / f"content_m{CHANNEL}"
WORK = HERE / f"work_m{CHANNEL}"
OUT.mkdir(exist_ok=True); CONTENT.mkdir(exist_ok=True); WORK.mkdir(exist_ok=True)

# (topic, image prompt, thumbnail big line, thumbnail small line)
THEMES = [
    ("Ocean Relaxing Music",
     "serene ocean waves at golden sunset, calm sea, soft light, photorealistic, peaceful",
     "OCEAN", "RELAXING MUSIC  1 HOUR"),
    ("Sea Waves Meditation Music",
     "turquoise sea waves washing over a quiet sandy beach at dawn, mist, photorealistic",
     "SEA WAVES", "MEDITATION  1 HOUR"),
    ("Calm Piano by the Sea",
     "calm ocean horizon at blue hour, gentle ripples, dreamy sky, photorealistic",
     "CALM PIANO", "BY THE SEA  1 HOUR"),
    ("Deep Sleep Ocean Music",
     "moonlit ocean, gentle waves under a starry night sky, tranquil, photorealistic",
     "DEEP SLEEP", "OCEAN MUSIC  1 HOUR"),
    ("Morning Sea Relaxation",
     "sunrise over a quiet bay, soft waves, warm pastel sky, photorealistic",
     "MORNING SEA", "RELAXING MUSIC  1 HOUR"),
    ("Tropical Beach Relaxation",
     "tropical beach with palm shadows, crystal clear turquoise water, calm, photorealistic",
     "TROPICAL", "BEACH RELAXATION  1 HOUR"),
]

TAGS = ["relaxing music", "ocean music", "sleep music", "calm piano",
        "meditation music", "1 hour music", "study music", "relaxation",
        "ocean waves", "peaceful music", "ambient music", "deep sleep",
        "anxiety relief", "yoga music", "background music", "chill music",
        "nature sounds", "sea waves", "stress relief", "healing music"]


def _ffmpeg() -> str:
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def make_thumbnail(img: str, slug: str, big: str, small: str) -> Path:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFont
    bg = Image.open(img).convert("RGB").resize((1280, 720))
    bg = ImageEnhance.Color.enhance(bg, 1.15)
    bg = ImageEnhance.Contrast.enhance(bg, 1.1)
    ov = Image.new("RGBA", (1280, 720), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for y in range(720):
        a = int(200 * max(0, (y - 260) / 460))
        d.line([(0, y), (1280, y)], fill=(0, 20, 40, a))
    bg = Image.alpha_composite(bg.convert("RGBA"), ov).convert("RGB")
    d = ImageDraw.Draw(bg)

    def font(sz, bold=True):
        for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                  "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
                  r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf"):
            if os.path.exists(p):
                return ImageFont.truetype(p, sz)
        return ImageFont.load_default()

    d.text((64, 420), big, font=font(140), fill=(255, 255, 255),
           stroke_width=4, stroke_fill=(0, 60, 90))
    d.text((68, 575), small, font=font(50, bold=False), fill=(255, 230, 160),
           stroke_width=2, stroke_fill=(0, 60, 90))
    thumb = OUT / f"{slug}.jpg"
    bg.save(thumb, quality=92)
    return thumb


def main() -> int:
    now = datetime.now(timezone.utc)
    theme = THEMES[now.timetuple().tm_yday % len(THEMES)]
    topic, prompt, big, small = theme
    slug = f"sea_relax_{now.strftime('%Y%m%d')}_{now.timetuple().tm_yday % 97:02d}x"
    mp3 = WORK / f"{slug}.mp3"
    img = WORK / f"{slug}.jpg"

    print(f"[{slug}] music {DUR}s ...", flush=True)
    make_music(str(mp3), seconds=DUR, style="calm", gain=0.9,
               seed=now.timetuple().tm_yday)
    print(f"[{slug}] image ...", flush=True)
    generate_image(prompt, str(img), width=1920, height=1080,
                   tries=2, log=print)
    print(f"[{slug}] render ...", flush=True)
    subprocess.run([
        _ffmpeg(), "-y", "-loop", "1", "-i", str(img), "-i", str(mp3),
        "-filter_complex",
        (f"[0:v]scale=2112:1188,"
         f"crop=w='2112*(1-0.09*t/{DUR})':h='1188*(1-0.09*t/{DUR})'"
         f":x='(iw-ow)/2':y='(ih-oh)/2',"
         f"fps=30,fade=t=in:st=0:d=5,fade=t=out:st={DUR-5}:d=5,"
         f"scale=1920:1080,format=yuv420p[v]"),
        "-map", "[v]", "-map", "1:a",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-c:a", "aac", "-b:a", "192k", "-t", str(DUR),
        "-movflags", "+faststart", str(OUT / f"{slug}.mp4"),
    ], check=True, capture_output=True, text=True)
    make_thumbnail(str(img), slug, big, small)
    meta = {
        "slug": slug,
        "topic": topic,
        "title": f"{topic} 1 Hour | Calm Piano & Sea Waves for Sleep, Study & Meditation",
        "description": (
            f"ًںŒٹ {topic} â€” 65 minutes of gentle piano and soothing sea waves.\n"
            "Perfect for deep sleep, meditation, study, yoga and unwinding.\n"
            "ًںژ§ Best with headphones. No lyrics. No interruptions. Just peace.\n"
            "#RelaxingMusic #OceanMusic #SleepMusic #CalmPiano #MeditationMusic"),
        "tags": TAGS,
        "thumb_text": f"{big} {small}",
    }
    (CONTENT / f"{slug}.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[{slug}] done -> {OUT / (slug + '.mp4')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
