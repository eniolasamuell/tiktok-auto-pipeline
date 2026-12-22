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

# Curated luxury color themes: (background_base_rgb, accent_rgb) — NO yellow, orange, or pink
CATEGORY_CONFIG = {
    "european_football": {
        "niche": "European Football (Premier League, La Liga, Serie A, Bundesliga, Ligue 1, Champions League) positive records, milestones, tactics, and verified match facts",
        "label": "EUROPEAN FOOTBALL",
        "bg_style": (
            "artistic luxury editorial texture, dark marble veining, architectural stadium glass, "
            "brushed gunmetal and velvet shadow aesthetic, ultra-premium European football atmosphere"
        ),
        "themes": [
            ((8, 12, 24), (96, 165, 250)),    # Obsidian Navy + Satin Blue
            ((10, 16, 26), (148, 163, 184)),  # Deep Slate + Brushed Silver
            ((6, 16, 24), (56, 189, 248)),    # Midnight Petrol + Ice Cyan
            ((9, 13, 28), (129, 140, 248)),   # Royal Velvet + Cool Indigo
            ((8, 18, 22), (45, 212, 191)),    # Dark Jade + Platinum Teal
        ],
    },
    "global_music": {
        "niche": "Global Music (Pop, Hip-Hop, R&B, Dance, Electronic) positive chart milestones, streaming records, album history, and verified production facts",
        "label": "GLOBAL MUSIC",
        "bg_style": (
            "fine art acoustic luxury texture, dark brushed aluminum, frosted smoked glass, "
            "subtle velvet wave ripples, gallery-grade minimalist recording studio aesthetic"
        ),
        "themes": [
            ((8, 14, 24), (103, 232, 249)),   # Deep Steel + Frosted Cyan
            ((10, 10, 26), (165, 180, 252)),  # Midnight Indigo + Pearl Lavender
            ((12, 14, 20), (226, 232, 240)),  # Matte Obsidian + Champagne Silver
            ((6, 16, 22), (94, 234, 212)),    # Smoked Ocean + Soft Aqua
            ((9, 13, 24), (125, 211, 252)),   # Deep Graphite + Silk Blue
        ],
    },
    "afrobeats": {
        "niche": "Afrobeats positive music charts, album milestones, streaming records, and UK/Nigeria crossover achievements with verified facts",
        "label": "AFROBEATS",
        "bg_style": (
            "luxury contemporary art texture, dark emerald marble, woven silk shadow relief, "
            "refined rhythmic acoustic lines, upscale midnight lounge aesthetic"
        ),
        "themes": [
            ((6, 20, 16), (52, 211, 153)),    # Deep Emerald + Satin Mint
            ((6, 18, 22), (45, 212, 191)),    # Midnight Teal + Luxe Teal
            ((8, 16, 14), (167, 243, 208)),   # Dark Forest + Soft Jade
            ((8, 14, 26), (56, 189, 248)),    # Velvet Navy + Crisp Azure
            ((10, 18, 18), (203, 213, 225)),  # Smoked Pine + Platinum Silver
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
- NO yellow, orange, or pink colors in any image_prompt. Use ONLY dark navy, obsidian black, royal blue, cyan, emerald green, deep teal, indigo, and silver.
- Exactly 10 slides.
- Each slide's image_prompt must describe a unique, artistic, luxurious textured background tailored specifically to that slide's fact.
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
      "image_prompt": "Artistic luxury textured background tailored to this slide's fact, NO people, NO text, NO yellow/orange/pink"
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


def apply_luxury_texture(img: Image.Image, seed: int) -> Image.Image:
    """Adds subtle fine-art film grain and delicate diagonal silk sheen."""
    rng = random.Random(seed * 997 + 17)

    # Fine grain overlay at low resolution upscaled smoothly for tactile paper/stone feel
    gw, gh = 270, 480
    grain = Image.new("RGBA", (gw, gh), (0, 0, 0, 0))
    px = grain.load()
    for y in range(gh):
        for x in range(gw):
            v = rng.randint(110, 145)
            a = rng.randint(8, 22)
            px[x, y] = (v, v, v, a)
    grain = grain.resize((WIDTH, HEIGHT), Image.Resampling.BILINEAR)
    img = Image.alpha_composite(img, grain)

    # Subtle diagonal brushed sheen
    sheen = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheen)
    for offset in range(-HEIGHT, WIDTH, 90):
        sd.line(
            [(offset, 0), (offset + HEIGHT // 2, HEIGHT)],
            fill=(255, 255, 255, 6),
            width=28,
        )
    return Image.alpha_composite(img, sheen)


def draw_editorial_frame(draw: ImageDraw.ImageDraw, accent_rgb: tuple[int, int, int]):
    """Draws a refined luxury hairline border with subtle corner ticks."""
    m = 48
    draw.rectangle([m, m, WIDTH - m, HEIGHT - m], outline=(255, 255, 255, 42), width=2)
    t = 34
    col = accent_rgb + (210,)
    # Top-left
    draw.line([(m, m), (m + t, m)], fill=col, width=4)
    draw.line([(m, m), (m, m + t)], fill=col, width=4)
    # Top-right
    draw.line([(WIDTH - m - t, m), (WIDTH - m, m)], fill=col, width=4)
    draw.line([(WIDTH - m, m), (WIDTH - m, m + t)], fill=col, width=4)
    # Bottom-left
    draw.line([(m, HEIGHT - m), (m + t, HEIGHT - m)], fill=col, width=4)
    draw.line([(m, HEIGHT - m - t), (m, HEIGHT - m)], fill=col, width=4)
    # Bottom-right
    draw.line([(WIDTH - m - t, HEIGHT - m), (WIDTH - m, HEIGHT - m)], fill=col, width=4)
    draw.line([(WIDTH - m, HEIGHT - m - t), (WIDTH - m, HEIGHT - m)], fill=col, width=4)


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

    center = 0.28 + (seed % 5) * 0.11
    for y in range(HEIGHT):
        ratio = y / HEIGHT
        glow = max(0.0, 1.0 - abs(ratio - center) * 1.8)
        cr = min(255, int(br + r * 0.30 * glow))
        cg = min(255, int(bg + g * 0.30 * glow))
        cb = min(255, int(bb + b * 0.35 * glow))
        draw.line([(0, y), (WIDTH, y)], fill=(cr, cg, cb))

    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)

    if category == "european_football":
        for y in range(200, HEIGHT, 220):
            od.line([(0, y), (WIDTH, y)], fill=(255, 255, 255, 16), width=1)
        od.ellipse([200, 620, 880, 1300], outline=accent_rgb + (48,), width=3)
        od.ellipse([250, 670, 830, 1250], outline=(255, 255, 255, 20), width=2)
    elif category == "afrobeats":
        for i in range(0, WIDTH, 44):
            h = 140 + ((i * 11 + seed * 97) % 420)
            y1 = HEIGHT - h - 190
            od.rectangle([i + 12, y1, i + 26, HEIGHT - 190], fill=accent_rgb + (38,))
    else:
        for rad in range(160, 960, 95):
            od.ellipse(
                [540 - rad, 960 - rad, 540 + rad, 960 + rad],
                outline=accent_rgb + (30,),
                width=2,
            )

    return Image.alpha_composite(base.convert("RGBA"), overlay)


def load_fonts():
    try:
        return (
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 26),
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", 76),
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 44),
            ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28),
        )
    except OSError:
        f = ImageFont.load_default()
        return f, f, f, f


def draw_shadow_text(draw: ImageDraw.ImageDraw, xy, text, font, fill, anchor=None, align="center", spacing=18):
    x, y = xy
    draw.multiline_text((x + 3, y + 4), text, fill=(0, 0, 0, 200), font=font, anchor=anchor, align=align, spacing=spacing)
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
        "Vertical 9:16 ultra clean artistic luxury editorial background, "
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

    # Dark overlay tinted subtly with chosen theme color so text is effortlessly readable
    scrim = Image.new("RGBA", (WIDTH, HEIGHT), base_rgb + (168,))
    img = Image.alpha_composite(img, scrim)

    # Apply artistic luxury grain & brushed sheen texture
    img = apply_luxury_texture(img, idx)
    draw = ImageDraw.Draw(img)

    # Refined editorial border
    draw_editorial_frame(draw, accent_rgb)

    font_badge, font_head, font_sub, font_counter = load_fonts()

    # Header: slide counter + crisp outlined category badge
    draw_shadow_text(draw, (96, 118), f"{idx:02d} / {SLIDE_COUNT:02d}", font_counter, (226, 232, 240), align="left", spacing=0)
    draw.rounded_rectangle([96, 178, 96 + 400, 234], radius=28, fill=base_rgb + (210,), outline=accent_rgb + (235,), width=2)
    draw.text((296, 206), cfg["label"], fill=accent_rgb + (255,), font=font_badge, anchor="mm")

    wrapped_head = "\n".join(textwrap.wrap(headline.upper(), width=14))
    wrapped_sub = "\n".join(textwrap.wrap(subtext, width=28))

    if layout == "center_card":
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle(
            [86, 610, WIDTH - 86, 1370],
            radius=28,
            fill=base_rgb + (218,),
            outline=accent_rgb + (190,),
            width=2,
        )
        cd.rounded_rectangle(
            [102, 626, WIDTH - 102, 1354],
            radius=20,
            outline=(255, 255, 255, 36),
            width=1,
        )
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)
        draw_shadow_text(draw, (540, 840), wrapped_head, font_head, (255, 255, 255), anchor="mm", align="center", spacing=18)
        draw.line([(430, 1020), (650, 1020)], fill=accent_rgb + (255,), width=4)
        draw_shadow_text(draw, (540, 1175), wrapped_sub, font_sub, (241, 245, 249), anchor="mm", align="center", spacing=18)

    elif layout == "left_broadcast":
        draw.rectangle([96, 690, 106, 1290], fill=accent_rgb + (255,))
        draw_shadow_text(draw, (148, 730), wrapped_head, font_head, (255, 255, 255), align="left", spacing=18)
        draw.line([(148, 1035), (360, 1035)], fill=accent_rgb + (255,), width=3)
        draw_shadow_text(draw, (148, 1070), wrapped_sub, font_sub, (241, 245, 249), align="left", spacing=18)

    elif layout == "bottom_poster":
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rectangle([50, 950, WIDTH - 50, 1660], fill=base_rgb + (222,))
        cd.line([(50, 950), (WIDTH - 50, 950)], fill=accent_rgb + (255,), width=4)
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)
        draw_shadow_text(draw, (104, 1035), wrapped_head, font_head, (255, 255, 255), align="left", spacing=18)
        draw_shadow_text(draw, (104, 1340), wrapped_sub, font_sub, (241, 245, 249), align="left", spacing=18)

    elif layout == "minimal_split":
        draw_shadow_text(draw, (540, 760), wrapped_head, font_head, (255, 255, 255), anchor="mm", align="center", spacing=18)
        draw.line([(200, 980), (WIDTH - 200, 980)], fill=accent_rgb + (255,), width=4)
        draw_shadow_text(draw, (540, 1145), wrapped_sub, font_sub, (241, 245, 249), anchor="mm", align="center", spacing=18)

    else:  # top_banner
        draw_shadow_text(draw, (540, 560), wrapped_head, font_head, (255, 255, 255), anchor="mm", align="center", spacing=18)
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle(
            [96, 910, WIDTH - 96, 1320],
            radius=24,
            fill=base_rgb + (222,),
            outline=accent_rgb + (185,),
            width=2,
        )
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)
        draw_shadow_text(draw, (540, 1115), wrapped_sub, font_sub, (241, 245, 249), anchor="mm", align="center", spacing=18)

    # Refined bottom progress bar
    bar_w = int((WIDTH - 192) * (idx / SLIDE_COUNT))
    draw.rectangle([96, 1762, WIDTH - 96, 1770], fill=(255, 255, 255, 45))
    draw.rectangle([96, 1762, 96 + bar_w, 1770], fill=accent_rgb + (255,))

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

    # Straight, crisp 3-second slides with zero effects or transitions
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file)]
    if audio:
        cmd += ["-stream_loop", "-1", "-i", str(audio)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]

    cmd += [
        "-t", str(total_sec),
        "-vf", f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,format=yuv420p",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", "30",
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
