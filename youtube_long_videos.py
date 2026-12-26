import json
import os
import random
import subprocess
import textwrap
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import quote

import requests
from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------- CONFIG ----------
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")
YT_WEBHOOK_URL = (
    os.environ.get("YT_WEBHOOK_URL")
    or os.environ.get("POST_WEBHOOK_URL")
    or ""
).strip()

OUT_DIR = Path("output_yt_long")
OUT_DIR.mkdir(exist_ok=True)
SOUNDS_DIR = Path("assets/sounds")
HISTORY_FILE = Path("yt_long_history.json")

# 16:9 Horizontal Long-Form YouTube Specs (90 seconds = 1:30)
WIDTH, HEIGHT = 1920, 1080
FPS = 30
TRANSITION_DUR = 0.25

# 10 slides -> 5 + (8 * 10) + 5 = 90s total
SLIDE_COUNT = 10
SLIDE_DURATIONS = [5, 10, 10, 10, 10, 10, 10, 10, 10, 5]

# Tag & Hashtag Limits
MAX_HASHTAGS = 6        # Hashtags shown in description
MAX_KEYWORDS = 30       # Safety cap on number of tags
MAX_TAGS_CHARS = 300    # Total character limit for all keyword tags combined

SAFE_X = 110
SAFE_Y = 85

WAT = timezone(timedelta(hours=1))
NOW_WAT = datetime.now(WAT)

client = genai.Client(api_key=GEMINI_API_KEY)

MODES = ["football_trivia", "afrobeats_trivia", "goat_achievements"]

AFROBEATS_ARTISTS = [
    "Burna Boy", "Wizkid", "Davido", "Rema", "Tems", "Asake", "Ayra Starr",
    "Omah Lay", "Fireboy DML", "Olamide", "Kizz Daniel", "Adekunle Gold",
    "Simi", "Tiwa Savage", "Yemi Alade", "Ckay", "BNXN", "Victony", "Ruger",
    "Lojay", "Pheelz", "Young Jonn", "Seyi Vibez", "Shallipopi", "Odumodublvck",
    "Joeboy", "Mayorkun", "Zlatan", "Flavour", "Phyno", "Tekno", "Patoranking",
    "Mr Eazi", "Wande Coal", "D'banj", "2Baba", "Black Sherif", "Stonebwoy",
    "Sarkodie", "King Promise", "Gyakie", "Tyla", "Diamond Platnumz",
]

FOOTBALL_CLUBS_PLAYERS = [
    "Arsenal", "Liverpool", "Manchester United", "Manchester City", "Chelsea",
    "Real Madrid", "Barcelona", "Bayern Munich", "AC Milan", "Inter Milan",
    "Juventus", "PSG", "Borussia Dortmund", "Ajax", "Kylian Mbappe",
    "Erling Haaland", "Jude Bellingham", "Vinicius Junior", "Lamine Yamal",
    "Mohamed Salah", "Harry Kane", "Bukayo Saka", "Kevin De Bruyne",
    "Victor Osimhen", "Ademola Lookman", "Robert Lewandowski", "Luka Modric",
]

THEMES = [
    {"name": "obsidian_emerald", "bg": "#06110E", "card": "#0D1F1A", "accent": "#10B981", "accent2": "#ECFDF5"},
    {"name": "midnight_electric", "bg": "#060D1B", "card": "#0E1A33", "accent": "#38BDF8", "accent2": "#E0F2FE"},
    {"name": "charcoal_violet", "bg": "#0D091A", "card": "#191230", "accent": "#A78BFA", "accent2": "#F5F3FF"},
    {"name": "carbon_cyan", "bg": "#071216", "card": "#10232B", "accent": "#22D3EE", "accent2": "#ECFEFF"},
    {"name": "onyx_platinum", "bg": "#0A0A0C", "card": "#16161B", "accent": "#E5E7EB", "accent2": "#FFFFFF"},
]


def hex_to_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def load_history() -> dict:
    if HISTORY_FILE.exists():
        try:
            data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            return {"topics": data.get("topics", []), "used_subjects": data.get("used_subjects", [])}
        except Exception:
            pass
    return {"topics": [], "used_subjects": []}


def save_history(history: dict):
    history["topics"] = history.get("topics", [])[-40:]
    history["used_subjects"] = history.get("used_subjects", [])[-50:]
    HISTORY_FILE.write_text(json.dumps(history, indent=2), encoding="utf-8")


def enforce_tag_limits(hashtags: list[str], keywords: list[str]) -> tuple[list[str], list[str]]:
    clean_hashtags = []
    seen_h = set()
    for h in hashtags:
        tag = h.strip()
        if not tag:
            continue
        if not tag.startswith("#"):
            tag = f"#{tag.replace(' ', '')}"
        if tag.lower() not in seen_h:
            seen_h.add(tag.lower())
            clean_hashtags.append(tag)
        if len(clean_hashtags) >= MAX_HASHTAGS:
            break

    clean_keywords = []
    seen_k = set()
    total_chars = 0
    for kw in keywords:
        k = kw.lstrip("#").strip()
        if not k or k.lower() in seen_k:
            continue
        added_len = len(k) + (2 if clean_keywords else 0)  # account for ", "
        if total_chars + added_len > MAX_TAGS_CHARS:
            break
        seen_k.add(k.lower())
        clean_keywords.append(k)
        total_chars += added_len
        if len(clean_keywords) >= MAX_KEYWORDS:
            break

    return clean_hashtags, clean_keywords


def _call_groq(prompt: str) -> str:
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "openai/gpt-oss-120b",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.4,
        },
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


def generate_plan(mode: str, history: dict) -> tuple[dict, dict]:
    today_str = NOW_WAT.strftime("%A, %B %d, %Y")
    avoid_topics = ", ".join(history["topics"][-15:]) or "None"
    used_set = {s.lower() for s in history["used_subjects"]}

    if mode == "afrobeats_trivia":
        pool = [a for a in AFROBEATS_ARTISTS if a.lower() not in used_set]
        if len(pool) < 4:
            pool = AFROBEATS_ARTISTS.copy()
        picked = random.sample(pool, 4)
        mode_prompt = (
            "MODE: AFROBEATS TRIVIA (1:30 YOUTUBE VIDEO)\n"
            f"- Spotlight these 4 fresh artists across 4 Question/Answer rounds (Slides 2-9): {', '.join(picked)}.\n"
            "- Slides 2 & 3 = Round 1 (Q then A), Slides 4 & 5 = Round 2, Slides 6 & 7 = Round 3, Slides 8 & 9 = Round 4.\n"
            "- Make every question fun, accurate, and family-friendly."
        )
        history["used_subjects"].extend(picked)

    elif mode == "goat_achievements":
        mode_prompt = (
            "MODE: DID YOU KNOW — MESSI, RONALDO & NEYMAR ACHIEVEMENTS (1:30 YOUTUBE VIDEO)\n"
            "- Create 8 verified, jaw-dropping 'Did You Know?' achievement slides (Slides 2-9) "
            "balanced across Lionel Messi, Cristiano Ronaldo, and Neymar Jr.\n"
            "- Every slide headline should start with or evoke 'DID YOU KNOW...?' followed by the verified achievement.\n"
            "- Keep all 3 players respected, strictly factual, and neutral (no insults or negative comparisons)."
        )

    else:  # football_trivia
        pool = [f for f in FOOTBALL_CLUBS_PLAYERS if f.lower() not in used_set]
        if len(pool) < 4:
            pool = FOOTBALL_CLUBS_PLAYERS.copy()
        picked = random.sample(pool, 4)
        mode_prompt = (
            "MODE: EUROPEAN & WORLD FOOTBALL TRIVIA (1:30 YOUTUBE VIDEO)\n"
            f"- Include fresh trivia covering these subjects: {', '.join(picked)}.\n"
            "- Slides 2 & 3 = Round 1 (Q then A), Slides 4 & 5 = Round 2, Slides 6 & 7 = Round 3, Slides 8 & 9 = Round 4.\n"
            "- Double-check every stat, year, trophy count, and spelling."
        )
        history["used_subjects"].extend(picked)

    prompt = f"""
You are a senior YouTube scriptwriter and SEO specialist creating a 90-second (1:30) horizontal 16:9 YouTube video.
Date: {today_str}
Avoid repeating these recent topics: {avoid_topics}

{mode_prompt}

STRICT STRUCTURE (EXACTLY {SLIDE_COUNT} SLIDES):
- Slide 1 (Title Cover, 5s): Punchy cover headline and short subtitle.
- Slides 2 to 9 (Content/Trivia/Did You Know, 10s each): Crisp, verified, easy-to-read facts.
- Slide 10 (Closing, 5s): headline="THANKS FOR WATCHING", subtext="Subscribe for more daily football & Afrobeats trivia."

SEO REQUIREMENTS (REQUIRED):
- `title`: Click-worthy YouTube title under 90 characters (e.g., "Did You Know? 8 Insane Messi, Ronaldo & Neymar Records!").
- `caption`: Short 1-2 sentence hook for social previews.
- `description`: 2 short SEO-rich paragraphs summarizing the video + chapter timestamps (0:00 Intro, 0:05 ..., 1:25 Outro).
- `hashtags`: Array of EXACTLY {MAX_HASHTAGS} relevant hashtags WITH `#` (e.g. ["#FootballTrivia", "#Messi", "#Ronaldo"]).
- `keywords`: Array of YouTube Studio search tags WITHOUT `#`, totaling around {MAX_TAGS_CHARS} characters max.

SAFETY:
- 100% factual, family-friendly, neutral tone.
- In `image_prompt`, describe ONLY abstract textures, lighting, empty stadiums, or minimalist objects—NEVER mention any person, player, artist, face, crowd, silhouette, or body part.
- NO yellow, orange, or pink in any `image_prompt`.

Return ONLY valid JSON:
{{
  "topic": "Short internal topic name",
  "title": "SEO YouTube Title under 90 chars",
  "caption": "Short 1-2 sentence hook caption.",
  "description": "SEO description with timestamps...",
  "hashtags": ["#TagOne", "#TagTwo"],
  "keywords": ["search tag one", "search tag two"],
  "slides": [
    {{
      "tag": "DID YOU KNOW",
      "headline": "SHORT BOLD HEADLINE",
      "subtext": "Clear, verified 1-2 sentence fact or trivia clue.",
      "hero_stat": "91 GOALS",
      "image_prompt": "Abstract dark luxury 16:9 background texture, NO people, NO text, NO yellow/orange/pink"
    }}
  ]
}}
"""
    raw = None
    last_err = None
    for model_name in ("gemini-3.5-flash-lite", "gemini-3.5-flash"):
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.4),
            )
            raw = resp.text.strip()
            break
        except Exception as e:
            last_err = e
            time.sleep(4)

    if not raw and GROQ_API_KEY:
        raw = _call_groq(prompt)

    if not raw:
        raise last_err

    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    plan = json.loads(raw)
    if len(plan.get("slides", [])) != SLIDE_COUNT:
        raise ValueError(f"Expected {SLIDE_COUNT} slides, got {len(plan.get('slides', []))}")
    history["topics"].append(plan.get("title", plan.get("topic", "")))
    return plan, history


def render_gradient_bg(base_rgb, accent_rgb, seed: int) -> Image.Image:
    base = Image.new("RGB", (WIDTH, HEIGHT), base_rgb)
    draw = ImageDraw.Draw(base)
    br, bg, bb = base_rgb
    r, g, b = accent_rgb
    for y in range(HEIGHT):
        glow = max(0.0, 1.0 - abs((y / HEIGHT) - 0.45) * 1.4)
        draw.line(
            [(0, y), (WIDTH, y)],
            fill=(
                min(255, int(br + r * 0.25 * glow)),
                min(255, int(bg + g * 0.25 * glow)),
                min(255, int(bb + b * 0.30 * glow)),
            ),
        )
    orb = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    od = ImageDraw.Draw(orb)
    cx = int(WIDTH * (0.25 + (seed % 3) * 0.25))
    od.ellipse([cx - 460, 120, cx + 460, 1040], fill=accent_rgb + (58,))
    orb = orb.filter(ImageFilter.GaussianBlur(130))
    return Image.alpha_composite(base.convert("RGBA"), orb)


def generate_bg(safe_prompt: str, out_path: Path, base_rgb, accent_rgb, seed: int) -> Image.Image:
    # 1. Gemini (Nano Banana)
    try:
        resp = client.models.generate_content(
            model="gemini-nano-banana-3",
            contents=safe_prompt,
            config=types.GenerateContentConfig(response_modalities=["IMAGE"]),
        )
        for part in resp.candidates[0].content.parts:
            if part.inline_data and part.inline_data.data:
                out_path.write_bytes(part.inline_data.data)
                return Image.open(out_path).convert("RGBA").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    except Exception as e:
        print(f"[bg] Gemini fallback triggered: {e}")

    # 2. Pollinations.ai backup (&nologo=true + bottom 10% crop)
    try:
        url = f"https://image.pollinations.ai/prompt/{quote(safe_prompt)}?width=960&height=540&nologo=true"
        r = requests.get(url, timeout=90)
        r.raise_for_status()
        out_path.write_bytes(r.content)
        img = Image.open(out_path).convert("RGBA")
        img = img.crop((0, 0, img.width, int(img.height * 0.90)))
        return img.resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
    except Exception as e:
        print(f"[bg] Pollinations fallback triggered: {e}")

    # 3. Studio gradient + orb
    return render_gradient_bg(base_rgb, accent_rgb, seed)


def load_fonts():
    try:
        bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        reg = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
        return {
            "badge": ImageFont.truetype(bold, 26),
            "title": ImageFont.truetype(bold, 84),
            "head": ImageFont.truetype(bold, 64),
            "hero": ImageFont.truetype(bold, 110),
            "sub": ImageFont.truetype(reg, 38),
            "cta": ImageFont.truetype(bold, 42),
        }
    except OSError:
        f = ImageFont.load_default()
        return {k: f for k in ("badge", "title", "head", "hero", "sub", "cta")}


def build_slide_16x9(slide: dict, idx: int, theme: dict, mode_label: str) -> Path:
    base_rgb = hex_to_rgb(theme["bg"])
    card_rgb = hex_to_rgb(theme["card"])
    accent_rgb = hex_to_rgb(theme["accent"])
    accent2_rgb = hex_to_rgb(theme["accent2"])

    bg_path = OUT_DIR / f"bg_{idx:02d}.png"
    out_path = OUT_DIR / f"slide_{idx:02d}.png"

    prompt = (
        f"{slide.get('image_prompt', '')}. "
        "Abstract horizontal 16:9 widescreen luxury editorial background only: "
        "dark marble, brushed metal, frosted glass, subtle architectural stadium lights or acoustic sound waves. "
        "STRICTLY NO people, NO humans, NO faces, NO athletes, NO singers, NO hands, NO body parts, "
        "NO silhouettes, NO crowds, NO spectators, NO statues, NO portraits, "
        "NO yellow, NO orange, NO pink, NO text, NO letters, NO numbers, NO logos, NO watermarks."
    )
    img = generate_bg(prompt, bg_path, base_rgb, accent_rgb, idx)

    # Soft dark scrim so text pops while background stays vibrant
    scrim = Image.new("RGBA", (WIDTH, HEIGHT), base_rgb + (135,))
    img = Image.alpha_composite(img, scrim)
    draw = ImageDraw.Draw(img)
    fonts = load_fonts()

    # Top progress bar
    draw.rectangle([0, 0, WIDTH, 10], fill=(255, 255, 255, 30))
    draw.rectangle([0, 0, int(WIDTH * (idx / SLIDE_COUNT)), 10], fill=accent_rgb + (255,))

    # Category pill
    tag = str(slide.get("tag") or mode_label).upper()[:24]
    draw.rounded_rectangle([SAFE_X, SAFE_Y, SAFE_X + 360, SAFE_Y + 56], radius=28, fill=card_rgb + (235,), outline=accent_rgb + (230,), width=2)
    draw.text((SAFE_X + 180, SAFE_Y + 28), tag, fill=accent_rgb + (255,), font=fonts["badge"], anchor="mm")

    if idx == 1:
        title_txt = "\n".join(textwrap.wrap(slide["headline"].upper(), width=20))
        draw.multiline_text((WIDTH // 2, HEIGHT // 2 - 40), title_txt, fill=(255, 255, 255), font=fonts["title"], spacing=16, anchor="mm", align="center")
        sub_txt = "\n".join(textwrap.wrap(slide["subtext"], width=48))
        draw.multiline_text((WIDTH // 2, HEIGHT // 2 + 150), sub_txt, fill=accent2_rgb, font=fonts["sub"], spacing=12, anchor="mm", align="center")
    elif idx == SLIDE_COUNT:
        draw.text((WIDTH // 2, HEIGHT // 2 - 60), "THANKS FOR WATCHING", fill=(255, 255, 255), font=fonts["title"], anchor="mm")
        draw.rounded_rectangle([WIDTH // 2 - 280, HEIGHT // 2 + 40, WIDTH // 2 + 280, HEIGHT // 2 + 136], radius=48, fill=accent_rgb + (255,))
        draw.text((WIDTH // 2, HEIGHT // 2 + 88), "SUBSCRIBE FOR MORE", fill=base_rgb + (255,), font=fonts["cta"], anchor="mm")
    else:
        head_txt = "\n".join(textwrap.wrap(slide["headline"].upper(), width=18))
        draw.multiline_text((SAFE_X, 230), head_txt, fill=(255, 255, 255), font=fonts["head"], spacing=14)
        hb = draw.multiline_textbbox((SAFE_X, 230), head_txt, font=fonts["head"], spacing=14)
        draw.rounded_rectangle([SAFE_X, hb[3] + 24, SAFE_X + 160, hb[3] + 32], radius=4, fill=accent_rgb + (255,))
        sub_txt = "\n".join(textwrap.wrap(slide["subtext"], width=34))
        draw.multiline_text((SAFE_X, hb[3] + 64), sub_txt, fill=accent2_rgb, font=fonts["sub"], spacing=14)

        hero = str(slide.get("hero_stat", "FACT")).upper()[:12]
        cx1, cy1, cx2, cy2 = 1230, 290, WIDTH - SAFE_X, 760
        draw.rounded_rectangle([cx1, cy1, cx2, cy2], radius=34, fill=card_rgb + (215,), outline=accent_rgb + (210,), width=3)
        draw.text(((cx1 + cx2) // 2, (cy1 + cy2) // 2), hero, fill=accent_rgb + (255,), font=fonts["hero"] if len(hero) <= 7 else fonts["head"], anchor="mm")

    img.convert("RGB").save(out_path, format="PNG")
    return out_path


def compile_video_90s(slides: list[Path], out_mp4: Path) -> Path:
    xfades = ["slideleft", "fadeblack", "wipeleft", "smoothleft"]
    inputs, filters = [], []
    adj_durations = [d + TRANSITION_DUR for d in SLIDE_DURATIONS]

    for i, (s, dur) in enumerate(zip(slides, adj_durations)):
        frames = int(dur * FPS)
        inputs += ["-loop", "1", "-t", str(dur), "-i", str(s.resolve())]
        filters.append(
            f"[{i}:v]scale=2048:-1,"
            f"zoompan=z='min(zoom+0.00018,1.05)':d={frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={WIDTH}x{HEIGHT}:fps={FPS},"
            f"setsar=1,format=yuv420p[v{i}]"
        )

    prev = "v0"
    running = adj_durations[0]
    for i in range(1, len(slides)):
        offset = round(running - TRANSITION_DUR, 2)
        out_lbl = f"xf{i}"
        filters.append(f"[{prev}][v{i}]xfade=transition={xfades[(i - 1) % len(xfades)]}:duration={TRANSITION_DUR}:offset={offset}[{out_lbl}]")
        prev = out_lbl
        running = offset + adj_durations[i]

    tracks = list(SOUNDS_DIR.glob("*.mp3")) if SOUNDS_DIR.exists() else []
    cmd = ["ffmpeg", "-y", *inputs]
    if tracks:
        cmd += ["-stream_loop", "-1", "-i", str(random.choice(tracks))]
    else:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]

    cmd += [
        "-filter_complex", ";".join(filters),
        "-map", f"[{prev}]", "-map", f"{len(slides)}:a",
        "-t", "90",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "192k", "-shortest",
        str(out_mp4),
    ]
    subprocess.run(cmd, check=True)
    return out_mp4


def upload_release_asset(file_path: Path) -> str:
    subprocess.run(["gh", "release", "create", "yt-latest", "--title", "Latest YT Video", "--notes", "Auto-generated"], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["gh", "release", "upload", "yt-latest", str(file_path), "--clobber"], check=True)
    return f"https://github.com/{os.environ['GITHUB_REPOSITORY']}/releases/download/yt-latest/{file_path.name}"


def send_to_webhook(video_path: Path, plan: dict, mode: str):
    hashtags, keywords = enforce_tag_limits(
        plan.get("hashtags", []),
        plan.get("keywords", []),
    )
    hashtag_str = " ".join(hashtags)
    full_description = f"{plan.get('description', '').strip()}\n\n{hashtag_str}".strip()
    video_url = upload_release_asset(video_path)

    category_id = "24" if mode == "afrobeats_trivia" else "17"  # 24=Entertainment, 17=Sports

    payload = {
        "format": "youtube_long_16x9",
        "duration": "01:30",
        "category_id": category_id,
        "topic": plan.get("topic", ""),
        "title": plan.get("title", "")[:95],
        "caption": plan.get("caption", ""),
        "description": full_description,
        "hashtags": hashtags,
        "keywords": keywords,
        "video_url": video_url,
    }
    if not YT_WEBHOOK_URL:
        raise ValueError("Missing webhook URL: neither YT_WEBHOOK_URL nor POST_WEBHOOK_URL is set.")
    resp = requests.post(YT_WEBHOOK_URL, json=payload, timeout=60)
    resp.raise_for_status()
    print(f"Sent 1:30 YouTube video ({resp.status_code}): {payload['title']}")


if __name__ == "__main__":
    history = load_history()
    mode = random.choice(MODES)
    label_map = {
        "football_trivia": "FOOTBALL TRIVIA",
        "afrobeats_trivia": "AFROBEATS TRIVIA",
        "goat_achievements": "DID YOU KNOW",
    }
    print(f"[{NOW_WAT.isoformat()}] Mode: {mode}")

    plan, history = generate_plan(mode, history)
    save_history(history)

    theme = random.choice(THEMES)
    slides = [build_slide_16x9(s, i + 1, theme, label_map[mode]) for i, s in enumerate(plan["slides"])]
    out_mp4 = OUT_DIR / "final_youtube_1m30.mp4"
    compile_video_90s(slides, out_mp4)
    send_to_webhook(out_mp4, plan, mode)
