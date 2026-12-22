import json
import os
import random
import subprocess
import textwrap
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFont

# ---------- CONFIG ----------
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
POST_WEBHOOK_URL = os.environ["POST_WEBHOOK_URL"]

OUT_DIR = Path("output")
OUT_DIR.mkdir(exist_ok=True)
SOUNDS_DIR = Path("assets/sounds")

SLIDE_COUNT = 10
SLIDE_DURATION = 3  # 10 slides * 3 sec = 30 sec video
WIDTH, HEIGHT = 1080, 1920

WAT = timezone(timedelta(hours=1))
NOW_WAT = datetime.now(WAT)

client = genai.Client(api_key=GEMINI_API_KEY)

NICHE_POOL = [
    "Premier League and European Football news, stats, and match facts",
    "Afrobeats music charts, album milestones, and UK/Nigeria crossover hits",
    "UK Rap, Grime, Hip-Hop, and Nigerian street-pop cultural facts and stats",
    "Manchester United, Arsenal, Chelsea, and top football club records",
    "Rising music genres, streaming records, and producer spotlights in UK & Nigeria",
]


def generate_verified_plan(niche: str) -> dict:
    today_str = NOW_WAT.strftime("%A, %B %d, %Y at %I:%M %p WAT")
    prompt = f"""
You are a factual sports and music editor creating a 10-slide vertical TikTok video (30 seconds total).
Current date/time: {today_str}
Target audience regions: UK and Nigeria.
Niche focus for this run: {niche}

Pick one fresh, real, authentic, and accurate topic from today or this week (or verified all-time/season records if breaking news is slow). Every single stat, name, score, date, chart position, and claim MUST be 100% factual and verified.

Rules:
- Exactly 10 slides.
- NO people's faces or realistic human figures in any image_prompt. Use only abstract dark gradients, stadium lights, soundwaves, vinyl textures, minimal geometric shapes, neon accents, or moody architectural scenes.
- Keep slide text punchy and fast to read in 3 seconds:
  - headline: max 5 words
  - subtext: max 11 words
- Include a catchy TikTok caption and 6-8 SEO keywords/hashtags targeting UK & Nigeria football/music fans.

Return ONLY valid JSON matching this exact schema (no markdown fences, no extra text):
{{
  "topic": "Exact verified topic title",
  "caption": "Engaging 1-2 sentence caption",
  "keywords": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5", "#tag6"],
  "accent_hex": "#3B82F6",
  "slides": [
    {{
      "headline": "SHORT BOLD HOOK",
      "subtext": "One clear verified fact or line.",
      "image_prompt": "Dark abstract moody 9:16 background with subtle lighting, NO people, NO text"
    }}
  ]
}}
"""
    resp = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(
            temperature=0.4,
        ),
    )

    raw = resp.text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    plan = json.loads(raw)
    if len(plan.get("slides", [])) != SLIDE_COUNT:
        raise ValueError(f"Expected {SLIDE_COUNT} slides, got {len(plan.get('slides', []))}")
    return plan


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return (59, 130, 246)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def render_gradient_bg(accent_rgb: tuple[int, int, int], seed: int) -> Image.Image:
    base = Image.new("RGB", (WIDTH, HEIGHT), (8, 12, 24))
    draw = ImageDraw.Draw(base)
    r, g, b = accent_rgb
    for y in range(HEIGHT):
        ratio = y / HEIGHT
        glow = max(0.0, 1.0 - abs(ratio - (0.35 + (seed % 3) * 0.1)) * 2.2)
        cr = min(255, int(8 + r * 0.25 * glow))
        cg = min(255, int(12 + g * 0.25 * glow))
        cb = min(255, int(24 + b * 0.30 * glow))
        draw.line([(0, y), (WIDTH, y)], fill=(cr, cg, cb))
    return base.convert("RGBA")


def build_slide_image(
    image_prompt: str,
    headline: str,
    subtext: str,
    idx: int,
    accent_hex: str,
    topic_label: str,
) -> Path:
    img_path = OUT_DIR / f"slide_{idx:02d}.png"
    accent_rgb = hex_to_rgb(accent_hex)

    safe_prompt = (
        f"{image_prompt}. Vertical 9:16 dark aesthetic graphic background, "
        "deep blue and black tones, high contrast, minimalist, "
        "NO people, NO human faces, NO silhouettes of people, NO athletes, NO singers, NO text, NO logos, NO watermarks."
    )

    try:
        img_resp = client.models.generate_images(
            model="imagen-3.0-generate-002",
            prompt=safe_prompt,
            config=types.GenerateImagesConfig(number_of_images=1, aspect_ratio="9:16"),
        )
        raw_bytes = img_resp.generated_images[0].image.image_bytes
        img_path.write_bytes(raw_bytes)
        img = Image.open(img_path).convert("RGBA").resize((WIDTH, HEIGHT))
    except Exception:
        img = render_gradient_bg(accent_rgb, idx)

    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (5, 8, 18, 150))
    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    try:
        font_badge = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 30)
        font_head = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 84)
        font_sub = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 48)
        font_counter = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 32)
    except OSError:
        font_badge = font_head = font_sub = font_counter = ImageFont.load_default()

    draw.rectangle([90, 210, 210, 222], fill=accent_rgb + (255,))
    draw.text((90, 150), f"{idx:02d} / {SLIDE_COUNT:02d}", fill=(200, 210, 225), font=font_counter)

    short_label = topic_label.upper()[:34]
    draw.text((90, 250), short_label, fill=accent_rgb + (255,), font=font_badge)

    wrapped_head = "\n".join(textwrap.wrap(headline.upper(), width=15))
    wrapped_sub = "\n".join(textwrap.wrap(subtext, width=28))

    draw.multiline_text(
        (540, 840), wrapped_head, fill=(255, 255, 255), font=font_head, anchor="mm", align="center", spacing=18
    )
    draw.multiline_text(
        (540, 1140), wrapped_sub, fill=(225, 232, 245), font=font_sub, anchor="mm", align="center", spacing=16
    )

    bar_w = int((WIDTH - 180) * (idx / SLIDE_COUNT))
    draw.rectangle([90, 1740, WIDTH - 90, 1752], fill=(40, 50, 72, 200))
    draw.rectangle([90, 1740, 90 + bar_w, 1752], fill=accent_rgb + (255,))

    img.convert("RGB").save(img_path, format="PNG")
    return img_path


def pick_audio_track() -> Path | None:
    if not SOUNDS_DIR.exists():
        return None
    tracks = list(SOUNDS_DIR.glob("*.mp3"))
    if not tracks:
        return None
    return random.choice(tracks)


def compile_video(slides: list[Path], out_mp4: Path) -> Path:
    list_file = OUT_DIR / "slides.txt"
    lines = []
    for s in slides:
        lines.append(f"file '{s.resolve()}'")
        lines.append(f"duration {SLIDE_DURATION}")
    lines.append(f"file '{slides[-1].resolve()}'")
    list_file.write_text("\n".join(lines))

    audio = pick_audio_track()
    total_sec = SLIDE_COUNT * SLIDE_DURATION

    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file)]
    if audio:
        cmd += ["-stream_loop", "-1", "-i", str(audio)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]

    cmd += [
        "-t", str(total_sec),
        "-vf", "scale=1080:1920:force_original_aspect_ratio=decrease,pad=1080:1920:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
        "-c:v", "libx264", "-preset", "fast", "-crf", "22", "-r", "30",
        "-c:a", "aac", "-b:a", "192k", "-shortest",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    return out_mp4


def upload_to_catbox(file_path: Path) -> str:
    headers = {"User-Agent": "curl/8.5.0"}

    # 1. Try 0x0.st (direct link, works great with GitHub Actions & Buffer)
    try:
        with open(file_path, "rb") as f:
            r = requests.post(
                "https://0x0.st",
                files={"file": ("tiktok_post.mp4", f, "video/mp4")},
                headers=headers,
                timeout=120,
            )
        r.raise_for_status()
        return r.text.strip()
    except Exception as e:
        print(f"0x0.st failed: {e}")

    # 2. Fallback: Litterbox (24h direct link)
    try:
        with open(file_path, "rb") as f:
            r = requests.post(
                "https://litterbox.catbox.moe/resources/internals/api.php",
                data={"reqtype": "fileupload", "time": "24h"},
                files={"fileToUpload": ("tiktok_post.mp4", f, "video/mp4")},
                headers=headers,
                timeout=120,
            )
        r.raise_for_status()
        return r.text.strip()
    except Exception as e:
        print(f"Litterbox failed: {e}")

    # 3. Fallback: Catbox permanent
    with open(file_path, "rb") as f:
        r = requests.post(
            "https://catbox.moe/user/api.php",
            data={"reqtype": "fileupload"},
            files={"fileToUpload": ("tiktok_post.mp4", f, "video/mp4")},
            headers=headers,
            timeout=120,
        )
    r.raise_for_status()
    return r.text.strip()


def send_to_webhook(video_path: Path, plan: dict):
    caption = plan["caption"].strip()
    keywords = " ".join(plan["keywords"])
    full_caption = f"{caption}\n\n{keywords}"

    video_url = upload_to_catbox(video_path)
    print(f"Uploaded video URL: {video_url}")

    resp = requests.post(
        POST_WEBHOOK_URL,
        json={
            "topic": plan["topic"],
            "caption": full_caption,
            "is_aigc": "false",
            "video_url": video_url,
        },
        timeout=60,
    )
    resp.raise_for_status()
    print(f"Published to webhook ({resp.status_code}): {plan['topic']}")


if __name__ == "__main__":
    niche = random.choice(NICHE_POOL)
    print(f"[{NOW_WAT.isoformat()}] Selected niche: {niche}")

    plan = generate_verified_plan(niche)
    print(f"Verified topic: {plan['topic']}")

    slide_paths = [
        build_slide_image(
            s["image_prompt"],
            s["headline"],
            s["subtext"],
            i + 1,
            plan.get("accent_hex", "#3B82F6"),
            plan["topic"],
        )
        for i, s in enumerate(plan["slides"])
    ]

    output_mp4 = OUT_DIR / "final_tiktok.mp4"
    compile_video(slide_paths, output_mp4)
    send_to_webhook(output_mp4, plan)
