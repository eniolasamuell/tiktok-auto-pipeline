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

# Curated color themes: (background_base_rgb, accent_rgb) — NO yellow, orange, or pink
CATEGORY_CONFIG = {
    "european_football": {
        "niche": "European Football (Premier League, La Liga, Serie A, Bundesliga, Ligue 1, Champions League) positive records, milestones, tactics, and verified match facts",
        "label": "EUROPEAN FOOTBALL",
        "bg_style": (
            "European football stadium floodlights at night, sleek glass broadcast aesthetic, "
            "minimal geometric pitch lines, moody sports atmosphere"
        ),
        "themes": [
            ((8, 14, 28), (59, 130, 246)),    # Midnight Navy + Royal Blue
            ((10, 18, 30), (14, 165, 233)),   # Deep Slate + Sky Cyan
            ((12, 16, 26), (148, 163, 184)),  # Charcoal + Broadcast Silver
            ((6, 20, 28), (45, 212, 191)),    # Dark Petrol + Crisp Teal
            ((10, 12, 34), (99, 102, 241)),   # Deep Indigo + Soft Indigo
        ],
    },
    "global_music": {
        "niche": "Global Music (Pop, Hip-Hop, R&B, Dance, Electronic) positive chart milestones, streaming records, album history, and verified production facts",
        "label": "GLOBAL MUSIC",
        "bg_style": (
            "modern recording studio acoustics, sleek abstract soundwaves, subtle brushed steel "
            "and glass textures, calm atmospheric lighting"
        ),
        "themes": [
            ((8, 16, 26), (6, 182, 212)),     # Dark Steel + Studio Cyan
            ((12, 12, 30), (129, 140, 248)),  # Midnight Indigo + Ice Indigo
            ((10, 15, 24), (56, 189, 248)),   # Graphite + Ice Blue
            ((14, 16, 22), (203, 213, 225)),  # Matte Charcoal + Acoustic Silver
            ((6, 18, 22), (20, 184, 166)),    # Deep Ocean + Cool Teal
        ],
    },
    "afrobeats": {
        "niche": "Afrobeats positive music charts, album milestones, streaming records, and UK/Nigeria crossover achievements with verified facts",
        "label": "AFROBEATS",
        "bg_style": (
            "modern luxury music lounge aesthetic, smooth rhythmic soundwave bars, "
            "deep atmospheric textures, refined minimal lighting"
        ),
        "themes": [
            ((6, 22, 18), (16, 185, 129)),    # Deep Forest + Emerald Green
            ((6, 20, 24), (20, 184, 166)),    # Midnight Teal + Bright Teal
            ((8, 18, 14), (52, 211, 153)),    # Dark Pine + Mint Emerald
            ((10, 16, 28), (56, 189, 248)),   # Deep Navy + Crisp Blue
            ((10, 20, 20), (148, 163, 184)),  # Slate Green + Silver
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
- Each slide's image_prompt must describe a unique background visual tailored specifically to that slide's fact.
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
      "image_prompt": "Specific visual background tailored to this slide's fact, NO people, NO text, NO yellow/orange/pink"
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


def render_gradient_bg(
    base_rgb: tuple[int, int, int],
    accent_rgb: tuple[int, int, int],
    seed: int,
    category: str,
) -> Image.Image:
    base = Image.new("RGB", (WIDTH, HEIGHT), base_rgb)
    draw = ImageDraw.Draw(base)
    br, bg, bb = base_rgb
    r, g, b = accent_rgb

    center = 0.25 + (seed % 5) * 0.12
    for y in range(HEIGHT):
        ratio = y / HEIGHT
        glow = max(0.0, 1.0 - abs(ratio - center) * 1.9)
        cr = min(255, int(br + r * 0.30 * glow))
        cg = min(255, int(bg + g * 0.30 * glow))
        cb = min(255, int(bb + b * 0.34 * glow))
        draw.line([(0, y), (WIDTH, y)], fill=(cr, cg, cb))

    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)

    if category == "european_football":
        for y in range(200, HEIGHT, 240):
            od.line([(0, y), (WIDTH, y)], fill=(255, 255, 255, 16), width=2)
        od.ellipse([240, 660, 840, 1260], outline=accent_rgb + (42,), width=4)
        od.line([(0, 960), (WIDTH, 960)], fill=accent_rgb + (30,), width=3)
    elif category == "afrobeats":
        for i in range(0, WIDTH, 48):
            h = 120 + ((i * 7 + seed * 91) % 380)
            y1 = HEIGHT - h - 180
            od.rectangle([i + 12, y1, i + 28, HEIGHT - 180], fill=accent_rgb + (34,))
    else:
        for rad in range(180, 920, 110):
            od.ellipse(
                [540 - rad, 960 - rad, 540 + rad, 960 + rad],
                outline=accent_rgb + (28,),
                width=2,
            )

    return Image.alpha_composite(base.convert("RGBA"), overlay)


def load_fonts():
    try:
        return (
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28),
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 78),
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 46),
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 30),
        )
    except OSError:
        f = ImageFont.load_default()
        return f, f, f, f


def draw_shadow_text(draw: ImageDraw.ImageDraw, xy, text, font, fill, anchor=None, align="center", spacing=18):
    x, y = xy
    # Subtle drop shadow for crisp readability
    draw.multiline_text((x + 4, y + 5), text, fill=(0, 0, 0, 190), font=font, anchor=anchor, align=align, spacing=spacing)
    draw.multiline_text((x, y), text, fill=fill, font=font, anchor=anchor, align=align, spacing=spacing)


def build_slide_image(
    image_prompt: str,
    headline: str,
    subtext: str,
    idx: int,
    category: str,
    base_rgb: tuple[int, int, int],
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
        img = render_gradient_bg(base_rgb, accent_rgb, idx, category)

    # Dark overlay tinted subtly with the chosen background color so text stays readable
    scrim = Image.new("RGBA", (WIDTH, HEIGHT), base_rgb + (175,))
    img = Image.alpha_composite(img, scrim)
    draw = ImageDraw.Draw(img)

    font_badge, font_head, font_sub, font_counter = load_fonts()

    # Header: slide counter + decorated category pill
    draw_shadow_text(draw, (88, 130), f"{idx:02d} / {SLIDE_COUNT:02d}", font_counter, (226, 232, 240), align="left", spacing=0)
    draw.rounded_rectangle([88, 190, 88 + 390, 248], radius=29, fill=accent_rgb + (235,))
    draw.text((283, 219), cfg["label"], fill=(255, 255, 255), font=font_badge, anchor="mm")

    wrapped_head = "\n".join(textwrap.wrap(headline.upper(), width=14))
    wrapped_sub = "\n".join(textwrap.wrap(subtext, width=28))

    if layout == "center_card":
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle(
            [72, 610, WIDTH - 72, 1370],
            radius=36,
            fill=base_rgb + (215,),
            outline=accent_rgb + (200,),
            width=4,
        )
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)
        draw_shadow_text(draw, (540, 835), wrapped_head, font_head, (255, 255, 255), anchor="mm", align="center", spacing=18)
        draw.rounded_rectangle([420, 1015, 660, 1025], radius=5, fill=accent_rgb + (255,))
        draw_shadow_text(draw, (540, 1175), wrapped_sub, font_sub, (241, 245, 249), anchor="mm", align="center", spacing=18)

    elif layout == "left_broadcast":
        draw.rounded_rectangle([88, 680, 106, 1300], radius=9, fill=accent_rgb + (255,))
        draw_shadow_text(draw, (142, 725), wrapped_head, font_head, (255, 255, 255), align="left", spacing=16)
        draw.line([(142, 1030), (360, 1030)], fill=accent_rgb + (255,), width=5)
        draw_shadow_text(draw, (142, 1065), wrapped_sub, font_sub, (241, 245, 249), align="left", spacing=18)

    elif layout == "bottom_poster":
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rectangle([0, 950, WIDTH, 1680], fill=base_rgb + (220,))
        cd.rectangle([0, 950, WIDTH, 960], fill=accent_rgb + (255,))
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)
        draw_shadow_text(draw, (90, 1030), wrapped_head, font_head, (255, 255, 255), align="left", spacing=16)
        draw_shadow_text(draw, (90, 1335), wrapped_sub, font_sub, (241, 245, 249), align="left", spacing=18)

    elif layout == "minimal_split":
        draw_shadow_text(draw, (540, 755), wrapped_head, font_head, (255, 255, 255), anchor="mm", align="center", spacing=18)
        draw.rounded_rectangle([190, 975, WIDTH - 190, 985], radius=5, fill=accent_rgb + (255,))
        draw_shadow_text(draw, (540, 1145), wrapped_sub, font_sub, (241, 245, 249), anchor="mm", align="center", spacing=18)

    else:  # top_banner
        draw_shadow_text(draw, (540, 560), wrapped_head, font_head, (255, 255, 255), anchor="mm", align="center", spacing=18)
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle(
            [88, 910, WIDTH - 88, 1330],
            radius=28,
            fill=base_rgb + (220,),
            outline=accent_rgb + (185,),
            width=4,
        )
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)
        draw_shadow_text(draw, (540, 1120), wrapped_sub, font_sub, (241, 245, 249), anchor="mm", align="center", spacing=18)

    # Bottom progress bar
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

    # Simple, clean fade-in/fade-out transitions only (no complex effects or zoom)
    clip_paths = []
    for i, slide in enumerate(slides):
        clip_path = OUT_DIR / f"clip_{i:02d}.mp4"
        vf = (
            f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
            f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,"
            f"fade=t=in:st=0:d=0.3,"
            f"fade=t=out:st={SLIDE_DURATION - 0.3}:d=0.3,"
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

    # Pick a random (background, accent) theme for this post so posts vary in color
    themes = CATEGORY_CONFIG[category]["themes"].copy()
    random.shuffle(themes)
    random.shuffle(LAYOUT_VARIANTS)

    slide_paths = []
    for i, s in enumerate(plan["slides"]):
        base_rgb, accent_rgb = themes[i % len(themes)]
        slide_paths.append(
            build_slide_image(
                s["image_prompt"],
                s["headline"],
                s["subtext"],
                i + 1,
                category,
                base_rgb,
                accent_rgb,
                LAYOUT_VARIANTS[i % len(LAYOUT_VARIANTS)],
            )
        )

    output_mp4 = OUT_DIR / "final_tiktok.mp4"
    compile_video(slide_paths, output_mp4)
    send_to_webhook(output_mp4, plan)
