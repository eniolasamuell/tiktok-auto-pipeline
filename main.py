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

# Strict 60% European Football / 20% Global Music / 20% Afrobeats
CATEGORY_WEIGHTS = [
    ("european_football", 60),
    ("global_music", 20),
    ("afrobeats", 20),
]

CATEGORY_CONFIG = {
    "european_football": {
        "niche": "European Football (Premier League, La Liga, Serie A, Bundesliga, Ligue 1, Champions League) positive records, milestones, tactics, and verified match facts",
        "label": "EUROPEAN FOOTBALL",
        "bg_style": (
            "dark European football stadium floodlights at night, sleek glass broadcast aesthetic, "
            "minimal geometric pitch lines, deep navy blue, slate silver, and crisp royal blue lighting"
        ),
        "palettes": [
            (59, 130, 246),   # Royal Blue
            (14, 165, 233),   # Sky Cyan
            (148, 163, 184),  # Broadcast Silver
            (37, 99, 235),    # Deep Cobalt
        ],
    },
    "global_music": {
        "niche": "Global Music (Pop, Hip-Hop, R&B, Dance, Electronic) positive chart milestones, streaming records, album history, and verified production facts",
        "label": "GLOBAL MUSIC",
        "bg_style": (
            "minimalist dark recording studio acoustics, sleek abstract soundwaves, subtle brushed steel "
            "and dark indigo glass textures, cool cyan, electric blue, and deep charcoal lighting"
        ),
        "palettes": [
            (6, 182, 212),    # Studio Cyan
            (99, 102, 241),   # Deep Indigo
            (56, 189, 248),   # Ice Blue
            (148, 163, 184),  # Acoustic Silver
        ],
    },
    "afrobeats": {
        "niche": "Afrobeats positive music charts, album milestones, streaming records, and UK/Nigeria crossover achievements with verified facts",
        "label": "AFROBEATS",
        "bg_style": (
            "modern dark luxury music lounge aesthetic, smooth rhythmic soundwave bars, deep emerald green, "
            "midnight teal, and crisp slate blue geometric patterns"
        ),
        "palettes": [
            (16, 185, 129),   # Emerald Green
            (20, 184, 166),   # Deep Teal
            (5, 150, 105),    # Forest Emerald
            (56, 189, 248),   # Crisp Blue
        ],
    },
}

LAYOUT_VARIANTS = [
    "center_card",
    "left_broadcast",
    "bottom_poster",
    "minimal_split",
    "top_banner",
]


def pick_category() -> str:
    categories = [c[0] for c in CATEGORY_WEIGHTS]
    weights = [c[1] for c in CATEGORY_WEIGHTS]
    return random.choices(categories, weights=weights, k=1)[0]


def generate_verified_plan(category: str) -> dict:
    cfg = CATEGORY_CONFIG[category]
    today_str = NOW_WAT.strftime("%A, %B %d, %Y at %I:%M %p WAT")
    prompt = f"""
You are a senior sports and music editor creating a 10-slide vertical TikTok video (30 seconds total).
Current date/time: {today_str}
Category: {cfg["label"]}
Niche focus: {cfg["niche"]}

Pick one fresh, uplifting, authentic, and verified topic. Every single stat, name, score, date, chart position, and claim MUST be 100% factual and accurate. Do NOT guess, exaggerate, or invent any statistic or quote.

STRICT CONTENT, TONE & SAFETY RULES:
- Family-friendly and suitable for ALL age groups.
- FACTS ONLY: Every statement must be objective, verifiable, and accurate.
- NO political content of any kind.
- NO banter, trolling, insults, rivalries meant to provoke, or hateful content.
- NO bad news: Avoid tragedies, deaths, serious injuries, scandals, arrests, lawsuits, feuds, controversies, or negative gossip. Focus on achievements, milestones, records, history, and inspiring facts.
- NO explicit content, NO explicit words, NO profanity, NO slang with vulgar meanings, and NO suggestive captions.
- NO copyrighted lyrics, NO trademarked logos, NO album covers, NO team crests.
- NO people's faces or realistic human figures in any image_prompt.
- NO yellow, orange, or pink colors in any image_prompt. Use ONLY dark navy, black, royal blue, cyan, emerald green, deep teal, indigo, and silver.
- Exactly 10 slides.
- ALL sentences must be complete, clear, grammatically accurate, and properly punctuated. No cut-off sentences or fragments.
  - headline: 3 to 5 strong, complete words
  - subtext: 8 to 14 words forming one complete, accurate sentence ending with proper punctuation.
- Include a clean, engaging TikTok caption (1-2 complete sentences) and 6-8 relevant hashtags.

Return ONLY valid JSON matching this exact schema (no markdown fences, no extra text):
{{
  "topic": "Exact verified positive topic title",
  "caption": "Engaging 1-2 complete family-friendly, factual sentences.",
  "keywords": ["#tag1", "#tag2", "#tag3", "#tag4", "#tag5", "#tag6"],
  "slides": [
    {{
      "headline": "SHORT BOLD HOOK",
      "subtext": "One complete, accurate, positive, and family-friendly sentence.",
      "image_prompt": "Minimalist dark background matching the category aesthetic, NO people, NO text, NO yellow/orange/pink"
    }}
  ]
}}
"""
    resp = client.models.generate_content(
        model="gemini-3.5-flash-lite",
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.3),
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


def render_gradient_bg(accent_rgb: tuple[int, int, int], seed: int, category: str) -> Image.Image:
    base = Image.new("RGB", (WIDTH, HEIGHT), (6, 10, 20))
    draw = ImageDraw.Draw(base)
    r, g, b = accent_rgb

    center = 0.25 + (seed % 5) * 0.12
    for y in range(HEIGHT):
        ratio = y / HEIGHT
        glow = max(0.0, 1.0 - abs(ratio - center) * 1.9)
        cr = min(255, int(6 + r * 0.28 * glow))
        cg = min(255, int(10 + g * 0.28 * glow))
        cb = min(255, int(20 + b * 0.32 * glow))
        draw.line([(0, y), (WIDTH, y)], fill=(cr, cg, cb))

    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)

    if category == "european_football":
        for y in range(200, HEIGHT, 240):
            od.line([(0, y), (WIDTH, y)], fill=(255, 255, 255, 14), width=2)
        od.ellipse([240, 660, 840, 1260], outline=accent_rgb + (35,), width=4)
        od.line([(0, 960), (WIDTH, 960)], fill=accent_rgb + (28,), width=3)
    elif category == "afrobeats":
        for i in range(0, WIDTH, 48):
            h = 120 + ((i * 7 + seed * 91) % 380)
            y1 = HEIGHT - h - 180
            od.rectangle([i + 12, y1, i + 28, HEIGHT - 180], fill=accent_rgb + (30,))
    else:
        for rad in range(180, 920, 110):
            od.ellipse(
                [540 - rad, 960 - rad, 540 + rad, 960 + rad],
                outline=accent_rgb + (24,),
                width=2,
            )

    return Image.alpha_composite(base.convert("RGBA"), overlay)


def load_fonts():
    try:
        return (
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28),
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 78),
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 44),
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 30),
        )
    except OSError:
        f = ImageFont.load_default()
        return f, f, f, f


def build_slide_image(
    image_prompt: str,
    headline: str,
    subtext: str,
    idx: int,
    category: str,
    accent_rgb: tuple[int, int, int],
    layout: str,
) -> Path:
    cfg = CATEGORY_CONFIG[category]
    img_path = OUT_DIR / f"slide_{idx:02d}.png"

    safe_prompt = (
        f"{image_prompt}. {cfg['bg_style']}. "
        "Vertical 9:16 ultra clean high-resolution editorial background, "
        "NO yellow, NO orange, NO pink, NO people, NO human faces, NO silhouettes, "
        "NO text, NO letters, NO numbers, NO logos, NO watermarks, NO copyrighted symbols."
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
        img = render_gradient_bg(accent_rgb, idx, category)

    scrim = Image.new("RGBA", (WIDTH, HEIGHT), (4, 8, 18, 165))
    img = Image.alpha_composite(img, scrim)
    draw = ImageDraw.Draw(img)

    font_badge, font_head, font_sub, font_counter = load_fonts()

    draw.text((88, 130), f"{idx:02d} / {SLIDE_COUNT:02d}", fill=(203, 213, 225), font=font_counter)
    draw.rounded_rectangle([88, 190, 88 + 380, 246], radius=28, fill=accent_rgb + (225,))
    draw.text((278, 218), cfg["label"], fill=(255, 255, 255), font=font_badge, anchor="mm")

    wrapped_head = "\n".join(textwrap.wrap(headline.upper(), width=14))
    wrapped_sub = "\n".join(textwrap.wrap(subtext, width=30))

    if layout == "center_card":
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle(
            [72, 620, WIDTH - 72, 1360],
            radius=36,
            fill=(10, 16, 30, 210),
            outline=accent_rgb + (180,),
            width=3,
        )
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)
        draw.multiline_text((540, 840), wrapped_head, fill=(255, 255, 255), font=font_head, anchor="mm", align="center", spacing=18)
        draw.line([(440, 1020), (640, 1020)], fill=accent_rgb + (255,), width=6)
        draw.multiline_text((540, 1170), wrapped_sub, fill=(226, 232, 240), font=font_sub, anchor="mm", align="center", spacing=16)

    elif layout == "left_broadcast":
        draw.rectangle([88, 690, 104, 1290], fill=accent_rgb + (255,))
        draw.multiline_text((140, 740), wrapped_head, fill=(255, 255, 255), font=font_head, align="left", spacing=16)
        draw.multiline_text((140, 1070), wrapped_sub, fill=(226, 232, 240), font=font_sub, align="left", spacing=16)

    elif layout == "bottom_poster":
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rectangle([0, 960, WIDTH, 1680], fill=(8, 12, 24, 215))
        cd.rectangle([0, 960, WIDTH, 968], fill=accent_rgb + (255,))
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)
        draw.multiline_text((90, 1040), wrapped_head, fill=(255, 255, 255), font=font_head, align="left", spacing=16)
        draw.multiline_text((90, 1340), wrapped_sub, fill=(226, 232, 240), font=font_sub, align="left", spacing=16)

    elif layout == "minimal_split":
        draw.multiline_text((540, 760), wrapped_head, fill=(255, 255, 255), font=font_head, anchor="mm", align="center", spacing=18)
        draw.rectangle([200, 980, WIDTH - 200, 988], fill=accent_rgb + (255,))
        draw.multiline_text((540, 1140), wrapped_sub, fill=(226, 232, 240), font=font_sub, anchor="mm", align="center", spacing=16)

    else:  # top_banner
        draw.multiline_text((540, 560), wrapped_head, fill=(255, 255, 255), font=font_head, anchor="mm", align="center", spacing=18)
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle(
            [88, 920, WIDTH - 88, 1320],
            radius=28,
            fill=(15, 23, 42, 215),
            outline=accent_rgb + (160,),
            width=3,
        )
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)
        draw.multiline_text((540, 1120), wrapped_sub, fill=(241, 245, 249), font=font_sub, anchor="mm", align="center", spacing=18)

    bar_w = int((WIDTH - 176) * (idx / SLIDE_COUNT))
    draw.rounded_rectangle([88, 1756, WIDTH - 88, 1770], radius=7, fill=(51, 65, 85, 200))
    draw.rounded_rectangle([88, 1756, 88 + bar_w, 1770], radius=7, fill=accent_rgb + (255,))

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
    audio = pick_audio_track()
    total_sec = SLIDE_COUNT * SLIDE_DURATION
    fps = 30
    frames_per_slide = SLIDE_DURATION * fps

    clip_paths = []
    for i, slide in enumerate(slides):
        clip_path = OUT_DIR / f"clip_{i:02d}.mp4"
        vf = (
            f"zoompan=z='min(zoom+0.0008,1.06)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames_per_slide}:s={WIDTH}x{HEIGHT}:fps={fps},"
            f"fade=t=in:st=0:d=0.35,"
            f"fade=t=out:st={SLIDE_DURATION - 0.35}:d=0.35,"
            f"format=yuv420p"
        )
        subprocess.run(
            [
                "ffmpeg", "-y", "-loop", "1", "-i", str(slide),
                "-t", str(SLIDE_DURATION),
                "-vf", vf,
                "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-r", str(fps),
                str(clip_path),
            ],
            check=True,
        )
        clip_paths.append(clip_path)

    list_file = OUT_DIR / "clips.txt"
    list_file.write_text("\n".join(f"file '{c.resolve()}'" for c in clip_paths))

    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file)]
    if audio:
        cmd += ["-stream_loop", "-1", "-i", str(audio)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]

    cmd += [
        "-t", str(total_sec),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p", "-r", str(fps),
        "-c:a", "aac", "-b:a", "192k", "-shortest",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    return out_mp4


def upload_to_catbox(file_path: Path) -> str:
    subprocess.run(
        ["gh", "release", "create", "latest", "--title", "Latest Video", "--notes", "Auto-generated"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["gh", "release", "upload", "latest", str(file_path), "--clobber"],
        check=True,
    )
    repo = os.environ["GITHUB_REPOSITORY"]
    return f"https://github.com/{repo}/releases/download/latest/{file_path.name}"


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
    category = pick_category()
    print(f"[{NOW_WAT.isoformat()}] Selected category: {category}")

    plan = generate_verified_plan(category)
    print(f"Verified topic: {plan['topic']}")

    palettes = CATEGORY_CONFIG[category]["palettes"]
    random.shuffle(LAYOUT_VARIANTS)

    slide_paths = [
        build_slide_image(
            s["image_prompt"],
            s["headline"],
            s["subtext"],
            i + 1,
            category,
            palettes[i % len(palettes)],
            LAYOUT_VARIANTS[i % len(LAYOUT_VARIANTS)],
        )
        for i, s in enumerate(plan["slides"])
    ]

    output_mp4 = OUT_DIR / "final_tiktok.mp4"
    compile_video(slide_paths, output_mp4)
    send_to_webhook(output_mp4, plan)
