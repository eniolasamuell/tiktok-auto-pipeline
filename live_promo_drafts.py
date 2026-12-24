import json
import os
import random
import re
import subprocess
import textwrap
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import quote

import requests
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------- CONFIG ----------
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
POST_WEBHOOK_URL = os.environ["POST_WEBHOOK_URL"]
POST_MODE = os.environ.get("POST_MODE", "draft")

OUT_DIR = Path("output_live_promo")
OUT_DIR.mkdir(exist_ok=True)
SOUNDS_DIR = Path("assets/sounds")
DESKS_DIR = Path("assets/desks")  # Optional: drop real 9:16 desk photos here

WIDTH, HEIGHT = 1080, 1920
FPS = 30
TOTAL_DURATION = 39.0  # Exact 39-second video

# 4 segments: 3 overlaps of 0.25s = 0.75s -> raw sum = 39.75s -> final = 39.0s
TRANSITION_DUR = 0.25
SEG_DURATIONS = [
    4.5,   # 0.0 - 4.5s    : Strong instant opening hook
    11.5,  # 4.25 - 15.75s : Setup card
    12.0,  # 15.5 - 27.5s  : Clarity / value card
    11.75, # 27.25 - 39.0s : Arrow-only CTA pointing down-left (corner kept clear)
]

WAT = timezone(timedelta(hours=1))
NOW_WAT = datetime.now(WAT)

client = genai.Client(api_key=GEMINI_API_KEY)

# ---------- 100 DISTINCT LUXURY DESK ENVIRONMENTS (10 SURFACES × 10 LIGHTING MOODS) ----------
_DESK_SURFACES = [
    ("warm_oak",          "warm natural oak wood desk",            "minimalist keyboard and sleek ceramic mug near top edge"),
    ("dark_walnut",       "dark walnut wood studio desk",          "brushed aluminum laptop edge and matte desk mat"),
    ("obsidian_marble",   "dark matte obsidian marble desk",       "sleek wireless mouse and slim notebook"),
    ("smoked_glass",      "smoked glass creator desk",             "minimalist monitor stand and subtle plant shadow"),
    ("matte_graphite",    "matte graphite minimalist desk",        "over-ear headphones resting near the upper edge"),
    ("brushed_titanium",  "brushed titanium workstation desk",     "compact microphone arm softly blurred in background"),
    ("charcoal_slate",    "dark charcoal slate desk surface",      "minimalist desk clock and matte pen holder"),
    ("espresso_ash",      "deep espresso ash wood desk",           "clean leather desk pad and slim tablet edge"),
    ("carbon_weave",      "subtle dark carbon-fiber desk surface", "minimalist studio speaker edge blurred far back"),
    ("midnight_terrazzo", "dark midnight terrazzo stone desk",     "frosted glass coaster and minimalist lamp base"),
]

_LIGHTING_MOODS = [
    ("platinum_glow",   "#0B0C0E", "#16181D", "#E5E7EB", "#FFFFFF", "soft diffused platinum overhead studio light"),
    ("sapphire_rim",    "#060E1B", "#0F1D33", "#38BDF8", "#E0F2FE", "subtle cool sapphire ambient rim light behind desk"),
    ("cobalt_night",    "#080C17", "#131C30", "#60A5FA", "#DBEAFE", "calm midnight cobalt monitor glow"),
    ("emerald_lounge",  "#071310", "#10241F", "#34D399", "#ECFDF5", "gentle emerald ambient backlight"),
    ("teal_studio",     "#061318", "#0F242D", "#2DD4BF", "#F0FDFA", "clean teal indirect desk lamp light"),
    ("cyan_minimal",    "#071217", "#11222A", "#22D3EE", "#ECFEFF", "crisp low-key cyan edge glow"),
    ("amethyst_dusk",   "#100B1C", "#1B1330", "#A78BFA", "#F5F3FF", "soft amethyst dusk ambient lighting"),
    ("indigo_focus",    "#0B0D1D", "#151936", "#818CF8", "#EEF2FF", "deep indigo evening studio lighting"),
    ("silver_mist",     "#0F1114", "#1C2026", "#CBD5E1", "#F8FAFC", "gallery-grade silver frosted backlight"),
    ("periwinkle_calm", "#0D101E", "#181E34", "#93C5FD", "#EFF6FF", "quiet periwinkle twilight room glow"),
]

DESK_VARIANTS = []
for s_key, s_desc, s_props in _DESK_SURFACES:
    for l_key, bg, card, accent, accent2, l_desc in _LIGHTING_MOODS:
        DESK_VARIANTS.append(
            {
                "name": f"{s_key}__{l_key}",
                "bg": bg,
                "card": card,
                "accent": accent,
                "accent2": accent2,
                "prompt": (
                    f"Faceless POV vertical 9:16 photo of a {s_desc}, featuring {s_props}, "
                    f"illuminated by {l_desc}. Shallow depth of field, calm upscale editorial aesthetic. "
                    "Bottom-left corner is completely empty and uncluttered. "
                    "NO people, NO faces, NO hands, NO text, NO letters, NO numbers, NO logos, NO yellow/orange/pink neon."
                ),
            }
        )

# ---------- ROTATING HOOK & CALLOUT COPY (ENGLISH ONLY, ZERO ENGAGEMENT BAIT) ----------
COPY_VARIANTS = [
    {
        "hook": "Ready to go LIVE?",
        "hook_sub": "All it takes is your phone.",
        "card1_title": "SIMPLE SETUP",
        "card1_body": "No studio lights or big camera required. Just open your screen and begin.",
        "card2_title": "THIS SIMPLE",
        "card2_body": "Going LIVE starts with one tap and a calm, clear setup.",
        "caption": "Starting a LIVE session can be simple with a clean desk setup and just your phone.",
        "keywords": ["go live", "live setup", "creator desk", "mobile live", "minimal setup"],
    },
    {
        "hook": "Start from your desk.",
        "hook_sub": "Keep the setup effortless.",
        "card1_title": "ONE SCREEN",
        "card1_body": "Your phone and a quiet corner are more than enough to get started.",
        "card2_title": "CLEAN START",
        "card2_body": "Clear space, steady frame, and zero clutter before you begin.",
        "caption": "A quiet corner and a steady phone setup are all you need to kick off a LIVE session.",
        "keywords": ["live streaming", "desk setup", "simple live", "creator tips", "phone setup"],
    },
    {
        "hook": "Start in seconds.",
        "hook_sub": "Your phone is already ready.",
        "card1_title": "ZERO STRESS",
        "card1_body": "Skip the complicated gear. Keep your space calm and your focus sharp.",
        "card2_title": "ALL SET",
        "card2_body": "Everything you need to begin is right on your screen.",
        "caption": "Keeping your LIVE setup simple makes it easy to start right from your desk.",
        "keywords": ["live desk", "easy setup", "live creator", "minimalist desk", "go live"],
    },
    {
        "hook": "Keep it simple.",
        "hook_sub": "Great sessions start clean.",
        "card1_title": "CALM SPACE",
        "card1_body": "Soft light, tidy desk, and a clear lens set the tone right away.",
        "card2_title": "READY NOW",
        "card2_body": "No extra equipment needed to turn your desk into a live space.",
        "caption": "Soft lighting and a tidy desk create a clean atmosphere for any LIVE session.",
        "keywords": ["evening desk", "live studio", "minimal setup", "creator space", "go live"],
    },
    {
        "hook": "Just your phone.",
        "hook_sub": "That is all it takes.",
        "card1_title": "FAST START",
        "card1_body": "Set your phone down, check your angle, and you are ready.",
        "card2_title": "SMOOTH & EASY",
        "card2_body": "Going LIVE does not need a complex setup—keep it natural.",
        "caption": "Going LIVE stays effortless when you keep the setup clean and natural.",
        "keywords": ["live setup", "phone live", "creator desk", "clean setup", "start live"],
    },
    {
        "hook": "Going LIVE tonight?",
        "hook_sub": "A clear frame is enough.",
        "card1_title": "QUIET CORNER",
        "card1_body": "Find soft lighting, clear the surface, and keep your screen steady.",
        "card2_title": "NO CLUTTER",
        "card2_body": "Simple spaces help keep the entire session calm and focused.",
        "caption": "A quiet corner with soft light sets up a calm LIVE session from anywhere.",
        "keywords": ["live night", "clean desk", "mobile studio", "minimal desk", "go live"],
    },
]

# Rotating arrow-only geometry styles (strictly NO words near the arrow)
ARROW_STYLES = ["solid_sleek", "double_chevron", "outlined_bold", "curved_minimal"]


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def strip_engagement_sentences(text: str) -> str:
    """Strictly removes any sentence containing engagement-bait words."""
    banned = re.compile(
        r"\b(follow|follows|following|like|likes|comment|comments|commenting|"
        r"share|shares|sharing|subscribe|repost|save|tag|drop your)\b",
        re.IGNORECASE,
    )
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    kept = [s.strip() for s in sentences if s.strip() and not banned.search(s)]
    return " ".join(kept).strip()


def load_fonts():
    try:
        bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        reg = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        return {
            "hook": ImageFont.truetype(bold, 96),
            "sub": ImageFont.truetype(reg, 44),
            "card_title": ImageFont.truetype(bold, 58),
            "card_body": ImageFont.truetype(reg, 40),
        }
    except OSError:
        f = ImageFont.load_default()
        return {k: f for k in ("hook", "sub", "card_title", "card_body")}


def apply_gradient_scrim(bg: Image.Image, base_rgb: tuple[int, int, int], max_alpha: int = 155) -> Image.Image:
    """Darker behind text, lighter at edges so the desk surface stays clearly visible."""
    scrim = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(scrim)
    br, bg_c, bb = base_rgb
    for y in range(HEIGHT):
        t = y / HEIGHT
        alpha = int(max_alpha * (0.35 + 0.55 * (1.0 - abs(t - 0.42) * 1.4)))
        alpha = max(30, min(max_alpha, alpha))
        draw.line([(0, y), (WIDTH, y)], fill=(br, bg_c, bb, alpha))
    return Image.alpha_composite(bg, scrim)


def render_fallback_bg(base_rgb, accent_rgb) -> Image.Image:
    base = Image.new("RGB", (WIDTH, HEIGHT), base_rgb)
    draw = ImageDraw.Draw(base)
    br, bg, bb = base_rgb
    r, g, b = accent_rgb
    for y in range(HEIGHT):
        ratio = y / HEIGHT
        glow = max(0.0, 1.0 - abs(ratio - 0.38) * 1.5)
        draw.line(
            [(0, y), (WIDTH, y)],
            fill=(
                min(255, int(br + r * 0.28 * glow)),
                min(255, int(bg + g * 0.28 * glow)),
                min(255, int(bb + b * 0.32 * glow)),
            ),
        )
    orb = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(orb)
    od.ellipse([WIDTH // 2 - 420, 260, WIDTH // 2 + 420, 1100], fill=accent_rgb + (55,))
    orb = orb.filter(ImageFilter.GaussianBlur(120))
    return Image.alpha_composite(base.convert("RGBA"), orb)


def generate_desk_background(variant: dict, out_path: Path, rng: random.Random) -> Image.Image:
    # 0. Use local real desk photos first if present in assets/desks/
    if DESKS_DIR.exists():
        local_imgs = [p for p in DESKS_DIR.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
        if local_imgs:
            chosen = rng.choice(local_imgs)
            print(f"Using local desk photo: {chosen}")
            return Image.open(chosen).convert("RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)

    # 1. Primary: Gemini API (Nano Banana)
    try:
        resp = client.models.generate_content(
            model="gemini-nano-banana-3",
            contents=variant["prompt"],
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
            ),
        )
        for part in resp.candidates[0].content.parts:
            if part.inline_data and part.inline_data.data:
                out_path.write_bytes(part.inline_data.data)
                print(f"Generated Gemini (Nano Banana) desk photo: {variant['name']}")
                return Image.open(out_path).convert("RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
        raise ValueError("No image data returned by Gemini")
    except Exception as e:
        print(f"[WARNING] Gemini image generation failed ({type(e).__name__}: {e}). Trying Pollinations.ai...")

    # 2. Automatic backup: Free Pollinations.ai (no API key required)
    try:
        encoded = quote(variant["prompt"])
        url = f"https://image.pollinations.ai/prompt/{encoded}?width=432&height=768&nologo=true"
        r = requests.get(url, timeout=90)
        r.raise_for_status()
        out_path.write_bytes(r.content)
        print(f"Generated Pollinations.ai desk photo: {variant['name']}")
        img = Image.open(out_path).convert("RGBA")
        # Crop bottom 10% to guarantee any Pollinations watermark/logo is completely removed
        img = img.crop((0, 0, img.width, int(img.height * 0.90)))
        return img.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    except Exception as e:
        print(f"[WARNING] Pollinations.ai failed ({type(e).__name__}: {e}). Using studio gradient fallback.")

    # 3. Last-resort studio gradient fallback
    base_rgb = hex_to_rgb(variant["bg"])
    accent_rgb = hex_to_rgb(variant["accent"])
    return render_fallback_bg(base_rgb, accent_rgb)


def draw_shadow_text(draw, xy, text, font, fill, anchor="ma", align="center", spacing=14):
    x, y = xy
    draw.multiline_text((x + 4, y + 6), text, fill=(0, 0, 0, 180), font=font, spacing=spacing, anchor=anchor, align=align)
    draw.multiline_text((x, y), text, fill=fill, font=font, spacing=spacing, anchor=anchor, align=align)


def draw_arrow_only(img: Image.Image, style: str, color: tuple[int, int, int, int]) -> Image.Image:
    """Draws a crisp, anti-aliased, softly glowing downward-left arrow with NO words."""
    scale = 4  # 4x supersampling for silky-smooth edges
    w, h = 520 * scale, 520 * scale
    offset_x, offset_y = 60, 1080

    def render_shape(layer_color, extra_width=0):
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)

        if style == "solid_sleek":
            p0, p1, p2 = (340, 80), (260, 210), (135, 340)
            pts = []
            for i in range(41):
                t = i / 40.0
                x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
                y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
                pts.append((x * scale, y * scale))
            lw = (18 + extra_width) * scale
            d.line(pts, fill=layer_color, width=lw, joint="curve")
            r = lw // 2
            sx, sy = pts[0]
            d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=layer_color)
            ex, ey = pts[-1]
            d.polygon([
                (ex - 16 * scale, ey + 16 * scale),
                (ex + 54 * scale, ey + 2 * scale),
                (ex + 18 * scale, ey - 10 * scale),
                (ex + 2 * scale, ey - 54 * scale),
            ], fill=layer_color)

        elif style == "double_chevron":
            lw = (18 + extra_width) * scale
            for i, dy in enumerate((0, 72)):
                alpha_scale = 0.55 if i == 0 else 1.0
                c = (layer_color[0], layer_color[1], layer_color[2], int(layer_color[3] * alpha_scale))
                cx, cy = 225 * scale, (215 + dy) * scale
                pts = [
                    (cx - 64 * scale, cy - 38 * scale),
                    (cx, cy + 28 * scale),
                    (cx + 64 * scale, cy - 38 * scale),
                ]
                d.line(pts, fill=c, width=lw, joint="curve")
                r = lw // 2
                for px, py in pts:
                    d.ellipse([px - r, py - r, px + r, py + r], fill=c)

        elif style == "outlined_bold":
            p0, p1 = (325, 100), (140, 330)
            lw = (20 + extra_width) * scale
            d.line([(p0[0] * scale, p0[1] * scale), (p1[0] * scale, p1[1] * scale)], fill=layer_color, width=lw)
            ex, ey = p1[0] * scale, p1[1] * scale
            d.polygon([
                (ex - 14 * scale, ey + 18 * scale),
                (ex + 58 * scale, ey + 4 * scale),
                (ex + 14 * scale, ey - 58 * scale),
            ], fill=layer_color)

        else:  # curved_minimal
            p0, p1, p2 = (365, 90), (305, 240), (140, 335)
            pts = []
            for i in range(41):
                t = i / 40.0
                x = (1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t ** 2 * p2[0]
                y = (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t ** 2 * p2[1]
                pts.append((x * scale, y * scale))
            lw = (16 + extra_width) * scale
            d.line(pts, fill=layer_color, width=lw, joint="curve")
            ex, ey = pts[-1]
            d.polygon([
                (ex - 16 * scale, ey + 12 * scale),
                (ex + 58 * scale, ey + 12 * scale),
                (ex + 16 * scale, ey - 10 * scale),
                (ex + 8 * scale, ey - 56 * scale),
            ], fill=layer_color)

        return layer

    glow = render_shape((color[0], color[1], color[2], 120), extra_width=10)
    glow = glow.filter(ImageFilter.GaussianBlur(radius=18 * scale))
    glow = glow.resize((520, 520), Image.Resampling.LANCZOS)

    core_color = (
        min(255, color[0] + 35),
        min(255, color[1] + 35),
        min(255, color[2] + 35),
        255,
    )
    core = render_shape(core_color, extra_width=0)
    core = core.resize((520, 520), Image.Resampling.LANCZOS)

    img.alpha_composite(glow, dest=(offset_x, offset_y))
    img.alpha_composite(core, dest=(offset_x, offset_y))
    return img


def build_segment_image(
    bg_img: Image.Image,
    variant: dict,
    copy: dict,
    seg_idx: int,
    arrow_style: str,
) -> Path:
    base_rgb = hex_to_rgb(variant["bg"])
    card_rgb = hex_to_rgb(variant["card"])
    accent_rgb = hex_to_rgb(variant["accent"])
    accent2_rgb = hex_to_rgb(variant["accent2"])

    img = apply_gradient_scrim(bg_img.copy(), base_rgb, max_alpha=155)
    draw = ImageDraw.Draw(img)
    fonts = load_fonts()

    # Subtle top progress bar
    progress_w = int(WIDTH * ((seg_idx + 1) / len(SEG_DURATIONS)))
    draw.rectangle([0, 0, WIDTH, 10], fill=(255, 255, 255, 35))
    draw.rectangle([0, 0, progress_w, 10], fill=accent_rgb + (255,))

    if seg_idx == 0:
        # Clean, bold shadowed hook headline (no top pill badge)
        hook_wrapped = "\n".join(textwrap.wrap(copy["hook"], width=12))
        draw_shadow_text(draw, (WIDTH // 2, 390), hook_wrapped, fonts["hook"], (255, 255, 255))
        hb = draw.multiline_textbbox((WIDTH // 2, 390), hook_wrapped, font=fonts["hook"], spacing=14, anchor="ma", align="center")
        draw.rounded_rectangle([WIDTH // 2 - 100, hb[3] + 38, WIDTH // 2 + 100, hb[3] + 48], radius=5, fill=accent_rgb + (255,))
        draw_shadow_text(draw, (WIDTH // 2, hb[3] + 95), copy["hook_sub"], fonts["sub"], accent2_rgb)

    elif seg_idx in (1, 2):
        title = copy["card1_title"] if seg_idx == 1 else copy["card2_title"]
        body = copy["card1_body"] if seg_idx == 1 else copy["card2_body"]
        card_box = [95, 650, WIDTH - 95, 1130]
        draw.rounded_rectangle(card_box, radius=32, fill=card_rgb + (205,), outline=accent_rgb + (200,), width=3)
        draw.rounded_rectangle([card_box[0] + 28, card_box[1] + 54, card_box[0] + 38, card_box[3] - 54], radius=5, fill=accent_rgb + (255,))
        draw.text((WIDTH // 2 + 10, 755), title, fill=accent_rgb, font=fonts["card_title"], anchor="mm")
        body_wrapped = "\n".join(textwrap.wrap(body, width=25))
        draw_shadow_text(draw, (WIDTH // 2 + 10, 860), body_wrapped, fonts["card_body"], (255, 255, 255))

    else:
        # Segment 4: Crisp glowing arrow ONLY pointing toward bottom-left corner
        img = draw_arrow_only(img, arrow_style, accent_rgb + (255,))

    out_path = OUT_DIR / f"seg_{seg_idx:02d}.png"
    img.convert("RGB").save(out_path, format="PNG")
    return out_path


def pick_audio_track() -> Path | None:
    if not SOUNDS_DIR.exists():
        return None
    tracks = list(SOUNDS_DIR.glob("*.mp3"))
    return random.choice(tracks) if tracks else None


def compile_39s_video(segments: list[Path], out_mp4: Path) -> Path:
    xfade_styles = ["fade", "slideleft", "smoothleft"]
    inputs = []
    filter_parts = []

    for i, (seg_path, dur) in enumerate(zip(segments, SEG_DURATIONS)):
        frames = int(round(dur * FPS))
        zoom_step = round(0.08 / max(1, frames), 6)
        inputs += ["-loop", "1", "-t", str(dur), "-i", str(seg_path.resolve())]
        filter_parts.append(
            f"[{i}:v]scale=1200:-1,"
            f"zoompan=z='min(zoom+{zoom_step},1.08)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={WIDTH}x{HEIGHT}:fps={FPS},"
            f"setsar=1,format=yuv420p[v{i}]"
        )

    prev = "v0"
    running_offset = SEG_DURATIONS[0]
    for i in range(1, len(segments)):
        offset = round(running_offset - TRANSITION_DUR, 2)
        trans = xfade_styles[(i - 1) % len(xfade_styles)]
        out_label = f"xf{i}"
        filter_parts.append(
            f"[{prev}][v{i}]xfade=transition={trans}:duration={TRANSITION_DUR}:offset={offset}[{out_label}]"
        )
        prev = out_label
        running_offset = offset + SEG_DURATIONS[i]

    audio = pick_audio_track()
    audio_idx = len(segments)
    cmd = ["ffmpeg", "-y", *inputs]
    if audio:
        cmd += ["-stream_loop", "-1", "-i", str(audio)]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]

    cmd += [
        "-filter_complex", ";".join(filter_parts),
        "-map", f"[{prev}]",
        "-map", f"{audio_idx}:a",
        "-t", str(TOTAL_DURATION),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-shortest",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    return out_mp4


def upload_release_asset(file_path: Path) -> str:
    subprocess.run(
        ["gh", "release", "create", "live-drafts", "--title", "Evening LIVE Drafts", "--notes", "Auto-generated 39s drafts"],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    subprocess.run(
        ["gh", "release", "upload", "live-drafts", str(file_path), "--clobber"],
        check=True,
    )
    repo = os.environ["GITHUB_REPOSITORY"]
    return f"https://github.com/{repo}/releases/download/live-drafts/{file_path.name}"


def send_draft_webhook(video_path: Path, copy: dict, variant_name: str):
    clean_caption = strip_engagement_sentences(copy["caption"])
    clean_keywords = [kw.lstrip("#").strip() for kw in copy["keywords"] if kw.strip()]
    keywords_str = ", ".join(clean_keywords)
    full_caption = f"{clean_caption}\n\n{keywords_str}" if keywords_str else clean_caption

    video_url = upload_release_asset(video_path)
    print(f"Uploaded 39s draft URL: {video_url}")

    resp = requests.post(
        POST_WEBHOOK_URL,
        json={
            "topic": f"LIVE Promo ({variant_name})",
            "caption": full_caption,
            "keywords": clean_keywords,
            "is_aigc": "false",
            "post_mode": POST_MODE,  # Routes strictly to draft
            "video_url": video_url,
        },
        timeout=60,
    )
    resp.raise_for_status()
    print(f"Sent to webhook ({resp.status_code}) [mode={POST_MODE}]: {variant_name}")


if __name__ == "__main__":
    # Deterministic per-slot seed so 9:30 PM, 10:00 PM, 10:30 PM, 11:00 PM, and 11:30 PM WAT always differ
    slot_seed = int(NOW_WAT.strftime("%Y%m%d%H%M"))
    rng = random.Random(slot_seed)
    variant = rng.choice(DESK_VARIANTS)
    copy = rng.choice(COPY_VARIANTS)
    arrow_style = rng.choice(ARROW_STYLES)

    print(f"[{NOW_WAT.isoformat()}] Building 39s LIVE promo draft: {variant['name']} | arrow={arrow_style}")
    bg_path = OUT_DIR / "bg_raw.png"
    bg_img = generate_desk_background(variant, bg_path, rng)

    seg_paths = [
        build_segment_image(bg_img, variant, copy, i, arrow_style)
        for i in range(len(SEG_DURATIONS))
    ]

    output_mp4 = OUT_DIR / f"live_promo_{NOW_WAT.strftime('%Y%m%d_%H%M')}.mp4"
    compile_39s_video(seg_paths, output_mp4)
    send_draft_webhook(output_mp4, copy, variant["name"])
