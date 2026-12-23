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

# Strict 50% European Football / 30% Global Music / 20% Afrobeats
CATEGORY_WEIGHTS = [
    ("european_football", 50),
    ("global_music", 30),
    ("afrobeats", 20),
]

CATEGORY_CONFIG = {
    "european_football": {
        "niche": "European Football (Premier League, La Liga, Serie A, Bundesliga, Ligue 1, Champions League) positive records, milestones, tactics, and verified match facts",
        "label": "EUROPEAN FOOTBALL",
        "bg_style": (
            "artistic luxury editorial texture, dark marble veining, architectural stadium glass, "
            "brushed gunmetal and velvet shadow aesthetic, ultra-premium European football atmosphere"
        ),
    },
    "global_music": {
        "niche": "Global Music (Pop, Hip-Hop, R&B, Dance, Electronic) positive chart milestones, streaming records, album history, and verified production facts",
        "label": "GLOBAL MUSIC",
        "bg_style": (
            "fine art acoustic luxury texture, dark brushed aluminum, frosted smoked glass, "
            "subtle velvet wave ripples, gallery-grade minimalist recording studio aesthetic"
        ),
    },
    "afrobeats": {
        "niche": "Afrobeats positive music charts, album milestones, streaming records, and UK/Nigeria crossover achievements with verified facts",
        "label": "AFROBEATS",
        "bg_style": (
            "luxury contemporary art texture, dark emerald marble, woven silk shadow relief, "
            "refined rhythmic acoustic lines, upscale midnight lounge aesthetic"
        ),
    },
}

# 104 luxury dark/neutral palettes — ZERO yellow, orange, or pink
THEMES = [
    # --- Obsidian, Onyx & Monochrome Luxury ---
    {"name": "obsidian_platinum",      "bg": "#0A0A0C", "card": "#151519", "accent": "#E5E7EB", "accent2": "#FFFFFF"},
    {"name": "onyx_silver",            "bg": "#0E0E10", "card": "#1B1B1F", "accent": "#CBD5E1", "accent2": "#FFFFFF"},
    {"name": "carbon_pearl",           "bg": "#0C0C0E", "card": "#18181C", "accent": "#D4D4D8", "accent2": "#FAFAFA"},
    {"name": "graphite_frost",         "bg": "#111214", "card": "#1D1F23", "accent": "#E2E8F0", "accent2": "#F8FAFC"},
    {"name": "charcoal_steel",         "bg": "#141517", "card": "#212327", "accent": "#9CA3AF", "accent2": "#F3F4F6"},
    {"name": "jet_chrome",             "bg": "#08080A", "card": "#131317", "accent": "#A1A1AA", "accent2": "#FFFFFF"},
    {"name": "matte_iron",             "bg": "#161719", "card": "#24262A", "accent": "#B4BBC5", "accent2": "#F1F5F9"},
    {"name": "shadow_quartz",          "bg": "#0F1013", "card": "#1C1E24", "accent": "#CBD5E1", "accent2": "#E2E8F0"},
    {"name": "brushed_titanium",       "bg": "#121417", "card": "#1E2227", "accent": "#94A3B8", "accent2": "#F8FAFC"},
    {"name": "basalt_mist",            "bg": "#15171A", "card": "#23262B", "accent": "#A8B2C1", "accent2": "#F4F6F8"},
    {"name": "void_ash",               "bg": "#070709", "card": "#121216", "accent": "#D1D5DB", "accent2": "#FFFFFF"},
    {"name": "gunmetal_ice",           "bg": "#101318", "card": "#1B2028", "accent": "#BFDBFE", "accent2": "#F8FAFC"},
    {"name": "slate_mercury",          "bg": "#13161B", "card": "#20252D", "accent": "#C7D2FE", "accent2": "#F8FAFC"},

    # --- Midnight, Sapphire & Electric Blue ---
    {"name": "midnight_sapphire",      "bg": "#060F1E", "card": "#0D1B33", "accent": "#38BDF8", "accent2": "#E0F2FE"},
    {"name": "carbon_cobalt",          "bg": "#090D16", "card": "#121B2E", "accent": "#60A5FA", "accent2": "#DBEAFE"},
    {"name": "deep_navy_sky",          "bg": "#050C18", "card": "#0C182D", "accent": "#0EA5E9", "accent2": "#E0F2FE"},
    {"name": "abyss_electric",         "bg": "#040B16", "card": "#0B172B", "accent": "#00A3FF", "accent2": "#E0F7FF"},
    {"name": "royal_blue_noir",        "bg": "#070D1D", "card": "#101B38", "accent": "#3B82F6", "accent2": "#EFF6FF"},
    {"name": "twilight_azure",         "bg": "#081221", "card": "#11223B", "accent": "#29B6F6", "accent2": "#E1F5FE"},
    {"name": "storm_blue_steel",       "bg": "#0B1420", "card": "#152336", "accent": "#7DD3FC", "accent2": "#F0F9FF"},
    {"name": "slate_ice",              "bg": "#0E1520", "card": "#192436", "accent": "#93C5FD", "accent2": "#F0F9FF"},
    {"name": "polar_midnight",         "bg": "#06101B", "card": "#0E1F33", "accent": "#56CCF2", "accent2": "#EDF9FE"},
    {"name": "oceanic_chrome",         "bg": "#07131F", "card": "#0F2235", "accent": "#4FC3F7", "accent2": "#E1F5FE"},
    {"name": "cobalt_phantom",         "bg": "#060B17", "card": "#0E182E", "accent": "#2563EB", "accent2": "#DBEAFE"},
    {"name": "marine_velvet",          "bg": "#081322", "card": "#11233B", "accent": "#64B5F6", "accent2": "#E3F2FD"},
    {"name": "denim_obsidian",         "bg": "#0A111C", "card": "#142033", "accent": "#90CAF9", "accent2": "#E3F2FD"},
    {"name": "nordic_blue",            "bg": "#0B141E", "card": "#152333", "accent": "#81D4FA", "accent2": "#E1F5FE"},
    {"name": "sapphire_glass",         "bg": "#071120", "card": "#10213A", "accent": "#1E90FF", "accent2": "#E6F2FF"},
    {"name": "glacier_slate",          "bg": "#0D1622", "card": "#18263A", "accent": "#A5D8FF", "accent2": "#F1F8FF"},
    {"name": "arctic_onyx",            "bg": "#091018", "card": "#131F2E", "accent": "#4DABF7", "accent2": "#E7F5FF"},
    {"name": "steel_cerulean",         "bg": "#0A1522", "card": "#14263B", "accent": "#339AF0", "accent2": "#E7F5FF"},
    {"name": "ink_blue_frost",         "bg": "#050A14", "card": "#0C1529", "accent": "#74C0FC", "accent2": "#EDF2FF"},
    {"name": "horizon_carbon",         "bg": "#0C131D", "card": "#172334", "accent": "#38BDF8", "accent2": "#F8FAFC"},

    # --- Emerald, Jade, Mint & Forest Green ---
    {"name": "emerald_noir",           "bg": "#061411", "card": "#0D241F", "accent": "#34D399", "accent2": "#ECFDF5"},
    {"name": "deep_jade",              "bg": "#081715", "card": "#112B27", "accent": "#10B981", "accent2": "#D1FAE5"},
    {"name": "forest_mint",            "bg": "#071510", "card": "#0F261E", "accent": "#4ADE80", "accent2": "#F0FDF4"},
    {"name": "charcoal_neon_green",    "bg": "#0E1412", "card": "#18221F", "accent": "#00E676", "accent2": "#E8FFF3"},
    {"name": "pine_obsidian",          "bg": "#06120D", "card": "#0E2119", "accent": "#22C55E", "accent2": "#DCFCE7"},
    {"name": "malachite_dark",         "bg": "#05140E", "card": "#0C241B", "accent": "#16A34A", "accent2": "#ECFDF5"},
    {"name": "cypress_shadow",         "bg": "#0A1613", "card": "#132923", "accent": "#6EE7B7", "accent2": "#ECFDF5"},
    {"name": "evergreen_chrome",       "bg": "#081512", "card": "#112621", "accent": "#52B788", "accent2": "#D8F3DC"},
    {"name": "moss_graphite",          "bg": "#0C1411", "card": "#16241F", "accent": "#74C69D", "accent2": "#ECFDF5"},
    {"name": "spruce_velvet",          "bg": "#071613", "card": "#102B25", "accent": "#2EC4B6", "accent2": "#E6FFFA"},
    {"name": "bamboo_onyx",            "bg": "#0A1510", "card": "#14261E", "accent": "#86EFAC", "accent2": "#F0FDF4"},
    {"name": "verdant_slate",          "bg": "#091714", "card": "#132A25", "accent": "#059669", "accent2": "#D1FAE5"},
    {"name": "alpine_emerald",         "bg": "#061612", "card": "#0E2922", "accent": "#10E59D", "accent2": "#E6FFF6"},
    {"name": "kelp_carbon",            "bg": "#0A1412", "card": "#152521", "accent": "#69DB7C", "accent2": "#EBFBEE"},
    {"name": "jadeite_night",          "bg": "#071716", "card": "#102B29", "accent": "#38D9A9", "accent2": "#E6FCF5"},
    {"name": "matrix_obsidian",        "bg": "#050E0B", "card": "#0C1D17", "accent": "#00F593", "accent2": "#E6FFF4"},
    {"name": "sage_steel",             "bg": "#0F1614", "card": "#1A2623", "accent": "#95D5B2", "accent2": "#F1FBF5"},
    {"name": "fern_charcoal",          "bg": "#0B1511", "card": "#15241E", "accent": "#40C057", "accent2": "#EBFBEE"},
    {"name": "viridian_void",          "bg": "#04120F", "card": "#0B211C", "accent": "#20C997", "accent2": "#E6FCF5"},
    {"name": "turf_midnight",          "bg": "#07130E", "card": "#10231B", "accent": "#51CF66", "accent2": "#F4FCE3"},

    # --- Teal, Cyan & Aqua Luxury ---
    {"name": "abyss_teal",             "bg": "#05141A", "card": "#0B242E", "accent": "#2DD4BF", "accent2": "#F0FDFA"},
    {"name": "charcoal_cyan",          "bg": "#0F1418", "card": "#1A2229", "accent": "#22D3EE", "accent2": "#ECFEFF"},
    {"name": "deep_lagoon",            "bg": "#051317", "card": "#0C232A", "accent": "#06B6D4", "accent2": "#CFFAFE"},
    {"name": "aqua_obsidian",          "bg": "#061519", "card": "#0D272E", "accent": "#14B8A6", "accent2": "#CCFBF1"},
    {"name": "aegean_night",           "bg": "#07151C", "card": "#102733", "accent": "#67E8F9", "accent2": "#ECFEFF"},
    {"name": "seafoam_slate",          "bg": "#0A1719", "card": "#14292C", "accent": "#5EEAD4", "accent2": "#F0FDFA"},
    {"name": "pacific_carbon",         "bg": "#061218", "card": "#0E222C", "accent": "#00D4FF", "accent2": "#E6FAFF"},
    {"name": "fjord_titanium",         "bg": "#0B161A", "card": "#15262C", "accent": "#3BC9DB", "accent2": "#E3FAFC"},
    {"name": "tundra_teal",            "bg": "#081417", "card": "#12252A", "accent": "#15AABF", "accent2": "#E3FAFC"},
    {"name": "reef_onyx",              "bg": "#051314", "card": "#0C2426", "accent": "#00E5CC", "accent2": "#E6FFF9"},
    {"name": "glacial_aqua",           "bg": "#09171C", "card": "#132931", "accent": "#66D9E8", "accent2": "#E3FAFC"},
    {"name": "baltic_graphite",        "bg": "#0D161A", "card": "#18262C", "accent": "#99E9F2", "accent2": "#F0FDFA"},
    {"name": "cerulean_teal",          "bg": "#06131B", "card": "#0F2430", "accent": "#12B886", "accent2": "#E6FCF5"},
    {"name": "vapor_cyan",             "bg": "#08131A", "card": "#11222E", "accent": "#00F0FF", "accent2": "#E5FDFF"},
    {"name": "harbor_mint",            "bg": "#081516", "card": "#112628", "accent": "#26C6DA", "accent2": "#E0F7FA"},
    {"name": "caspian_dark",           "bg": "#061116", "card": "#0E2028", "accent": "#4DD0E1", "accent2": "#E0F7FA"},
    {"name": "marine_teal",            "bg": "#071419", "card": "#10242C", "accent": "#00BFA5", "accent2": "#E0F2F1"},
    {"name": "ice_lagoon",             "bg": "#0A151A", "card": "#14252D", "accent": "#80DEEA", "accent2": "#E0F7FA"},
    {"name": "deep_petrol",            "bg": "#061317", "card": "#0E2329", "accent": "#4DB6AC", "accent2": "#E0F2F1"},
    {"name": "cyan_phantom",           "bg": "#050F14", "card": "#0C1E27", "accent": "#18FFFF", "accent2": "#E0FFFF"},

    # --- Indigo, Amethyst, Violet & Lavender Luxury ---
    {"name": "royal_amethyst",         "bg": "#110B1F", "card": "#1C1333", "accent": "#A78BFA", "accent2": "#F5F3FF"},
    {"name": "velvet_indigo",          "bg": "#0B0D1F", "card": "#141836", "accent": "#818CF8", "accent2": "#EEF2FF"},
    {"name": "obsidian_violet",        "bg": "#0E0A1A", "card": "#1A132E", "accent": "#8B5CF6", "accent2": "#F5F3FF"},
    {"name": "midnight_iris",          "bg": "#0C0E20", "card": "#161A38", "accent": "#6366F1", "accent2": "#EEF2FF"},
    {"name": "twilight_lavender",      "bg": "#100E1E", "card": "#1C1833", "accent": "#C4B5FD", "accent2": "#F5F3FF"},
    {"name": "plum_slate",             "bg": "#130F1D", "card": "#211A30", "accent": "#9775FA", "accent2": "#F3F0FF"},
    {"name": "dusk_periwinkle",        "bg": "#0D1021", "card": "#171C36", "accent": "#748FFC", "accent2": "#EDF2FF"},
    {"name": "carbon_indigo",          "bg": "#0B0D17", "card": "#15192B", "accent": "#A5B4FC", "accent2": "#EEF2FF"},
    {"name": "astral_purple",          "bg": "#0F0A1D", "card": "#1A1230", "accent": "#7C3AED", "accent2": "#EDE9FE"},
    {"name": "cosmic_silver_indigo",   "bg": "#0C0F1D", "card": "#161B31", "accent": "#91A7FF", "accent2": "#EDF2FF"},
    {"name": "shadow_lilac",           "bg": "#120F1C", "card": "#1F1A2E", "accent": "#B197FC", "accent2": "#F3F0FF"},
    {"name": "deep_ultraviolet",       "bg": "#090818", "card": "#13112B", "accent": "#7048E8", "accent2": "#F3F0FF"},
    {"name": "eclipse_iris",           "bg": "#0B0C18", "card": "#15172B", "accent": "#845EF7", "accent2": "#F3F0FF"},
    {"name": "mystic_slate",           "bg": "#10121F", "card": "#1B1E33", "accent": "#BAC8FF", "accent2": "#EDF2FF"},
    {"name": "indigo_quartz",          "bg": "#0A0D1C", "card": "#141931", "accent": "#5C7CFA", "accent2": "#EDF2FF"},
    {"name": "nightshade_chrome",      "bg": "#0E0C1A", "card": "#19162C", "accent": "#9999FF", "accent2": "#F2F2FF"},

    # --- Deep Blue-Green & Steel Hybrids ---
    {"name": "pewter_blue",            "bg": "#0F131A", "card": "#1B222D", "accent": "#748CAB", "accent2": "#F0F4F8"},
    {"name": "slate_emerald",          "bg": "#0C1514", "card": "#162422", "accent": "#38B2AC", "accent2": "#E6FFFA"},
    {"name": "cobalt_mint",            "bg": "#07111B", "card": "#0F2031", "accent": "#00D8A4", "accent2": "#E6FFF8"},
    {"name": "navy_jade",              "bg": "#07131A", "card": "#10232E", "accent": "#28C76F", "accent2": "#EAFAF1"},
    {"name": "indigo_cyan",            "bg": "#090F1E", "card": "#121D36", "accent": "#00D2FF", "accent2": "#E5F9FF"},
    {"name": "steel_sapphire",         "bg": "#0D131C", "card": "#182231", "accent": "#5C9CE6", "accent2": "#EEF5FC"},
    {"name": "graphite_teal",          "bg": "#101517", "card": "#1C2427", "accent": "#2EC4B6", "accent2": "#E8FAF8"},
    {"name": "obsidian_ice_blue",      "bg": "#080B10", "card": "#131922", "accent": "#7EC8E3", "accent2": "#F0F9FC"},
    {"name": "charcoal_spruce",        "bg": "#0F1514", "card": "#1A2422", "accent": "#48BB78", "accent2": "#F0FFF4"},
    {"name": "titanium_cobalt",        "bg": "#11141B", "card": "#1D222D", "accent": "#4C8BF5", "accent2": "#EDF4FF"},
    {"name": "deep_steel_aqua",        "bg": "#091318", "card": "#12222A", "accent": "#00BCD4", "accent2": "#E0F7FA"},
    {"name": "midnight_pine_blue",     "bg": "#071216", "card": "#0F2128", "accent": "#34D399", "accent2": "#E0F2FE"},
    {"name": "onyx_periwinkle",        "bg": "#0D0E14", "card": "#181A24", "accent": "#8FAADC", "accent2": "#F2F5FC"},
    {"name": "carbon_sea_glass",       "bg": "#0A1214", "card": "#142225", "accent": "#64DFDF", "accent2": "#EBFDFD"},
    {"name": "slate_amethyst",         "bg": "#11121A", "card": "#1D1F2B", "accent": "#9F7AEA", "accent2": "#FAF5FF"},
    {"name": "velvet_steel_cyan",      "bg": "#0B1117", "card": "#151F29", "accent": "#48CAE4", "accent2": "#EAF8FC"},
]

TEXTURES = [
    "brushed_metal",
    "carbon_fiber",
    "matte_grain",
    "dark_marble",
    "geometric_grid",
    "radial_spotlight",
]

LAYOUT_VARIANTS = [
    "center_card",
    "left_broadcast",
    "bottom_poster",
    "minimal_split",
    "top_banner",
]


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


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
- NEUTRALITY: Stay 100% neutral. Never favor one single club, league, or artist. Rotate subjects broadly across the video and across posts.
- NO BAD NEWS OR CRITICISM: Never bad-mouth, criticize, mock, or compare players, clubs, or artists negatively. Avoid injuries, losses, bans, tragedies, deaths, scandals, arrests, lawsuits, feuds, controversies, or negative gossip. Focus only on achievements, milestones, records, history, and inspiring facts.
- NO SOURCE ATTRIBUTION: Do NOT include data source names (e.g., no "Data:", "Source:", "Opta", "Spotify", "Kworb", etc.) anywhere in headlines or subtext.
- NO political content of any kind.
- NO banter, trolling, insults, rivalries meant to provoke, or hateful content.
- NO explicit content, NO explicit words, NO profanity, NO slang with vulgar meanings, and NO suggestive captions.
- NO copyrighted lyrics, NO trademarked logos, NO album covers, NO team crests.
- NO people's faces or realistic human figures in any image_prompt.
- NO yellow, orange, or pink colors in any image_prompt. Use ONLY dark navy, obsidian black, charcoal, royal blue, cyan, emerald green, deep teal, indigo, amethyst, and silver.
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


def apply_luxury_texture(img: Image.Image, seed: int, texture_style: str) -> Image.Image:
    """Applies one of 6 distinct luxury surface textures for visual variety."""
    rng = random.Random(seed * 997 + 17)
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)

    if texture_style in ("matte_grain", "dark_marble"):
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

    if texture_style == "brushed_metal":
        for y in range(0, HEIGHT, 12):
            alpha = rng.randint(3, 10)
            od.line([(0, y), (WIDTH, y)], fill=(255, 255, 255, alpha), width=2)
    elif texture_style == "carbon_fiber":
        for offset in range(-HEIGHT, WIDTH, 48):
            od.line([(offset, 0), (offset + HEIGHT // 2, HEIGHT)], fill=(255, 255, 255, 7), width=14)
    elif texture_style == "geometric_grid":
        for x in range(0, WIDTH, 90):
            od.line([(x, 0), (x, HEIGHT)], fill=(255, 255, 255, 10), width=1)
        for y in range(0, HEIGHT, 90):
            od.line([(0, y), (WIDTH, y)], fill=(255, 255, 255, 10), width=1)
    else:  # radial_spotlight / brushed diagonal sheen
        for offset in range(-HEIGHT, WIDTH, 90):
            od.line([(offset, 0), (offset + HEIGHT // 2, HEIGHT)], fill=(255, 255, 255, 6), width=28)

    return Image.alpha_composite(img, overlay)


def draw_editorial_frame(draw: ImageDraw.ImageDraw, accent_rgb: tuple[int, int, int]):
    """Draws a refined luxury hairline border with subtle corner ticks."""
    m = 48
    draw.rectangle([m, m, WIDTH - m, HEIGHT - m], outline=(255, 255, 255, 42), width=2)
    t = 34
    col = accent_rgb + (210,)
    draw.line([(m, m), (m + t, m)], fill=col, width=4)
    draw.line([(m, m), (m, m + t)], fill=col, width=4)
    draw.line([(WIDTH - m - t, m), (WIDTH - m, m)], fill=col, width=4)
    draw.line([(WIDTH - m, m), (WIDTH - m, m + t)], fill=col, width=4)
    draw.line([(m, HEIGHT - m), (m + t, HEIGHT - m)], fill=col, width=4)
    draw.line([(m, HEIGHT - m - t), (m, HEIGHT - m)], fill=col, width=4)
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
    theme: dict,
    texture_style: str,
    layout: str,
) -> Path:
    cfg = CATEGORY_CONFIG[category]
    base_rgb = hex_to_rgb(theme["bg"])
    card_rgb = hex_to_rgb(theme["card"])
    accent_rgb = hex_to_rgb(theme["accent"])
    accent2_rgb = hex_to_rgb(theme["accent2"])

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

    # Apply rotating luxury texture
    img = apply_luxury_texture(img, idx, texture_style)
    draw = ImageDraw.Draw(img)

    # Refined editorial border
    draw_editorial_frame(draw, accent_rgb)

    font_badge, font_head, font_sub, font_counter = load_fonts()

    # Header: slide counter + crisp outlined category badge
    draw_shadow_text(draw, (96, 118), f"{idx:02d} / {SLIDE_COUNT:02d}", font_counter, accent2_rgb, align="left", spacing=0)
    draw.rounded_rectangle([96, 178, 96 + 400, 234], radius=28, fill=card_rgb + (225,), outline=accent_rgb + (235,), width=2)
    draw.text((296, 206), cfg["label"], fill=accent_rgb + (255,), font=font_badge, anchor="mm")

    wrapped_head = "\n".join(textwrap.wrap(headline.upper(), width=14))
    wrapped_sub = "\n".join(textwrap.wrap(subtext, width=28))

    if layout == "center_card":
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle(
            [86, 610, WIDTH - 86, 1370],
            radius=28,
            fill=card_rgb + (222,),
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
        draw_shadow_text(draw, (540, 1175), wrapped_sub, font_sub, accent2_rgb, anchor="mm", align="center", spacing=18)

    elif layout == "left_broadcast":
        draw.rectangle([96, 690, 106, 1290], fill=accent_rgb + (255,))
        draw_shadow_text(draw, (148, 730), wrapped_head, font_head, (255, 255, 255), align="left", spacing=18)
        draw.line([(148, 1035), (360, 1035)], fill=accent_rgb + (255,), width=3)
        draw_shadow_text(draw, (148, 1070), wrapped_sub, font_sub, accent2_rgb, align="left", spacing=18)

    elif layout == "bottom_poster":
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rectangle([50, 950, WIDTH - 50, 1660], fill=card_rgb + (225,))
        cd.line([(50, 950), (WIDTH - 50, 950)], fill=accent_rgb + (255,), width=4)
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)
        draw_shadow_text(draw, (104, 1035), wrapped_head, font_head, (255, 255, 255), align="left", spacing=18)
        draw_shadow_text(draw, (104, 1340), wrapped_sub, font_sub, accent2_rgb, align="left", spacing=18)

    elif layout == "minimal_split":
        draw_shadow_text(draw, (540, 760), wrapped_head, font_head, (255, 255, 255), anchor="mm", align="center", spacing=18)
        draw.line([(200, 980), (WIDTH - 200, 980)], fill=accent_rgb + (255,), width=4)
        draw_shadow_text(draw, (540, 1145), wrapped_sub, font_sub, accent2_rgb, anchor="mm", align="center", spacing=18)

    else:  # top_banner
        draw_shadow_text(draw, (540, 560), wrapped_head, font_head, (255, 255, 255), anchor="mm", align="center", spacing=18)
        card = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle(
            [96, 910, WIDTH - 96, 1320],
            radius=24,
            fill=card_rgb + (225,),
            outline=accent_rgb + (185,),
            width=2,
        )
        img = Image.alpha_composite(img, card)
        draw = ImageDraw.Draw(img)
        draw_shadow_text(draw, (540, 1115), wrapped_sub, font_sub, accent2_rgb, anchor="mm", align="center", spacing=18)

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

    themes = THEMES.copy()
    textures = TEXTURES.copy()
    layouts = LAYOUT_VARIANTS.copy()
    random.shuffle(themes)
    random.shuffle(textures)
    random.shuffle(layouts)

    slide_paths = []
    for i, s in enumerate(plan["slides"]):
        slide_paths.append(
            build_slide_image(
                s["image_prompt"],
                s["headline"],
                s["subtext"],
                i + 1,
                category,
                themes[i % len(themes)],
                textures[i % len(textures)],
                layouts[i % len(layouts)],
            )
        )

    output_mp4 = OUT_DIR / "final_tiktok.mp4"
    compile_video(slide_paths, output_mp4)
    send_to_webhook(output_mp4, plan)
