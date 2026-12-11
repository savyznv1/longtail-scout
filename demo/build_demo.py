#!/usr/bin/env python3
"""Build the LongTail Scout demo video (slides + Piper TTS narration)."""
import json
import math
import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo"
SLIDES = DEMO / "slides"
AUDIO = DEMO / "audio"
VOICE = "/tmp/piper-voices/en_US-lessac-medium.onnx"
W, H = 1920, 1080
BG = (7, 10, 15)
PANEL = (13, 18, 27)
MINT = (45, 212, 191)
VIOLET = (139, 124, 246)
TEXT = (230, 237, 243)
MUTED = (139, 152, 169)
RED = (248, 113, 113)
AMBER = (251, 191, 36)

FONTS = "/usr/share/fonts/truetype/dejavu/"
def font(name, size):
    return ImageFont.truetype(FONTS + name, size)
F = {
    "huge": font("DejaVuSans-Bold.ttf", 96),
    "h1": font("DejaVuSans-Bold.ttf", 64),
    "h2": font("DejaVuSans-Bold.ttf", 44),
    "body": font("DejaVuSans.ttf", 34),
    "small": font("DejaVuSans.ttf", 28),
    "mono": font("DejaVuSansMono.ttf", 27),
    "mono_b": font("DejaVuSansMono-Bold.ttf", 30),
    "kicker": font("DejaVuSansMono-Bold.ttf", 26),
}

scan = json.loads((ROOT / "data" / "scan.json").read_text())
tokens = scan["tokens"]
brief = scan["briefing"]
counts = {v: sum(1 for t in tokens if t["verdict"] == v)
          for v in ("Watch", "Caution", "Avoid")}


def base(kicker):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    for x in range(0, W, 96):  # faint grid
        d.line([(x, 0), (x, H)], fill=(12, 17, 25))
    for y in range(0, H, 96):
        d.line([(0, y), (W, y)], fill=(12, 17, 25))
    d.ellipse([W - 700, -420, W + 200, 380], outline=(16, 42, 44), width=90)
    d.ellipse([-380, H - 300, 320, H + 320], outline=(26, 22, 52), width=90)
    d.text((110, 78), kicker, font=F["kicker"], fill=MINT)
    d.text((110, H - 74), "LongTail Scout · CoinGecko × Superteam · Long Tail Hackathon",
           font=F["small"], fill=MUTED)
    return img, d


def wrap(d, text, fnt, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if d.textlength(trial, font=fnt) > width and cur:
            lines.append(cur); cur = w
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines


def para(d, text, x, y, fnt, fill, width=1600, leading=1.35):
    for line in wrap(d, text, fnt, width):
        d.text((x, y), line, font=fnt, fill=fill)
        y += int(fnt.size * leading)
    return y


def bullets(d, items, x, y, fnt=None, gap=26, color=TEXT, width=1580):
    fnt = fnt or F["body"]
    for it in items:
        d.ellipse([x, y + 14, x + 12, y + 26], fill=MINT)
        y = para(d, it, x + 38, y, fnt, color, width=width) + gap
    return y


def panel(d, box, outline=(28, 38, 52)):
    d.rounded_rectangle(box, radius=22, fill=PANEL, outline=outline, width=2)


def spark(d, points, x, y, w, h, up):
    if len(points) < 2:
        return
    lo, hi = min(points), max(points)
    span = (hi - lo) or hi or 1
    coords = [(x + i * w / (len(points) - 1),
               y + h - (p - lo) / span * h) for i, p in enumerate(points)]
    d.line(coords, fill=MINT if up else RED, width=4, joint="curve")


SLIDE_DEFS = []

# 1 — title
img, d = base("AI AGENTS TRACK · SOLANA MAINNET")
d.text((110, 300), "LongTail Scout", font=F["huge"], fill=TEXT)
d.text((110, 430), "Intelligence for the long tail of Solana.", font=F["h1"], fill=MINT)
para(d, "An autonomous agent that discovers trending and brand-new Solana "
        "pools through CoinGecko, verifies every mint on-chain, and scores "
        "risk versus opportunity — with the reasoning shown.",
     110, 560, F["body"], MUTED, width=1450)
SLIDE_DEFS.append((img,
    "Meet LongTail Scout: an autonomous agent that brings intelligence to "
    "the long tail of Solana."))

# 2 — problem
img, d = base("THE PROBLEM")
d.text((110, 170), "Thousands of new tokens.", font=F["h1"], fill=TEXT)
d.text((110, 252), "Almost no signal.", font=F["h1"], fill=MINT)
bullets(d, [
    "New Solana pools launch every minute — most never get a listing page, "
    "an analyst, or a second look.",
    "The long tail is where early opportunity lives, and where honeypots, "
    "rug pulls and insider-controlled supply hide.",
    "Manually checking liquidity, holders and mint authority for every "
    "token does not scale. An agent can.",
], 110, 420)
SLIDE_DEFS.append((img,
    "Every day, thousands of new Solana tokens launch with almost no signal. "
    "The long tail hides early opportunity, and also honeypots, rug pulls, "
    "and insider-controlled supply. Checking every token by hand does not "
    "scale. An agent can."))

# 3 — discover
img, d = base("STEP 01 · DISCOVER — COINGECKO ON-CHAIN")
d.text((110, 170), "Discovery starts with CoinGecko", font=F["h1"], fill=TEXT)
bullets(d, [
    "Trending and brand-new Solana pools from CoinGecko's on-chain "
    "(GeckoTerminal) endpoints.",
    "Token-info enrichment: holders, top-10 concentration, honeypot and "
    "developer-holding signals, listing status.",
    "Hourly OHLCV per pool powers the 24-hour sparkline on every card.",
    "Cross-checked against CoinGecko-wide trending search.",
], 110, 330)
panel(d, [110, 800, 1810, 960])
for i, ep in enumerate(scan["endpoints_used"][:4]):
    d.text((150, 828 + i * 34), ep, font=F["mono"], fill=MUTED)
SLIDE_DEFS.append((img,
    "Discovery starts with CoinGecko. The agent pulls trending and "
    "brand-new Solana pools from the on-chain endpoints, enriches each "
    "token with holder and honeypot signals, and fetches hourly OHLCV "
    "for a live price sparkline."))

# 4 — verify
img, d = base("STEP 02 · VERIFY — SOLANA MAINNET RPC")
d.text((110, 170), "Then it verifies on-chain", font=F["h1"], fill=TEXT)
bullets(d, [
    "Every candidate mint is checked directly against Solana mainnet RPC.",
    "Mint authority: can supply still be inflated?",
    "Freeze authority: can wallets still be frozen?",
    "Supply, decimals and the DEX program that owns each pool.",
    "No trust in metadata — the chain is the source of truth.",
], 110, 330)
SLIDE_DEFS.append((img,
    "Then it verifies on-chain. Every mint is checked against Solana "
    "mainnet RPC: can supply still be inflated, can wallets still be "
    "frozen, and which DEX owns the pool. The chain is the source of truth."))

# 5 — score
img, d = base("STEP 03 · SCORE — TRANSPARENT, NO BLACK BOX")
d.text((110, 170), "A 0–100 score you can audit", font=F["h1"], fill=TEXT)
rows = [("Momentum", 25), ("Liquidity & turnover", 25), ("Holder spread", 20),
        ("Authority safety", 15), ("Trust & age", 15)]
y = 330
for label, pts in rows:
    d.text((110, y), label, font=F["body"], fill=TEXT)
    d.rounded_rectangle([760, y + 6, 760 + pts * 34, y + 34], radius=8, fill=MINT)
    d.text((800 + pts * 34, y), str(pts), font=F["mono_b"], fill=MINT)
    y += 78
para(d, "Verdict: Watch ≥ 65 · Caution 45–64 · Avoid < 45 — always with "
        "plain-language reasons and explicit risk flags.",
     110, y + 24, F["body"], MUTED)
SLIDE_DEFS.append((img,
    "Each token gets a transparent zero-to-one-hundred score across five "
    "weighted components, and a verdict: Watch, Caution, or Avoid. Every "
    "sub-score, reason and risk flag is published. No black box."))

# 6 — briefing (live data)
img, d = base("AGENT BRIEFING · LATEST LIVE SCAN")
d.text((110, 170), "The agent briefs you first", font=F["h1"], fill=TEXT)
para(d, brief["summary"], 110, 300, F["body"], MUTED)
panel(d, [110, 430, 930, 950], outline=(24, 66, 60))
d.text((150, 462), "TOP PICKS", font=F["kicker"], fill=MINT)
y = 520
for p in brief["top_picks"]:
    y = para(d, p["line"], 150, y, F["small"], TEXT, width=730) + 22
panel(d, [990, 430, 1810, 950], outline=(74, 34, 38))
d.text((1030, 462), "HANDLE WITH CARE", font=F["kicker"], fill=RED)
y = 520
for p in brief["danger"]:
    y = para(d, p["line"], 1030, y, F["small"], TEXT, width=730) + 22
SLIDE_DEFS.append((img,
    "Before the full list, the agent briefs you: its top picks, the tokens "
    "to handle with care, what is new since the last scan, and the biggest "
    "score movers. This is the latest live scan."))

# 7 — top cards with sparklines (live data)
img, d = base("LIVE DASHBOARD · TOP OF THE SCAN")
d.text((110, 170), f"{scan['tokens_scanned']} tokens scanned · "
       f"{counts['Watch']} Watch · {counts['Caution']} Caution · "
       f"{counts['Avoid']} Avoid", font=F["h2"], fill=TEXT)
x = 110
for t in tokens[:3]:
    panel(d, [x, 300, x + 540, 940])
    d.text((x + 36, 336), f"#{t['rank']}  {t['symbol']}", font=F["h2"], fill=TEXT)
    col = MINT if t["verdict"] == "Watch" else AMBER if t["verdict"] == "Caution" else RED
    d.text((x + 36, 412), f"{t['score']:.0f} / 100 · {t['verdict'].upper()}",
           font=F["mono_b"], fill=col)
    spark(d, t.get("sparkline_24h") or [], x + 36, 490, 468, 110,
          (t["price_change_h24"] or 0) >= 0)
    d.text((x + 36, 624), f"24h {t['price_change_h24']:+.0f}% · "
           f"liquidity ${t['reserve_usd']/1000:.0f}k", font=F["small"], fill=MUTED)
    d.text((x + 36, 672), f"{(t['holders_count'] or 0):,} holders · "
           f"top-10 {(t['holders_top10_pct'] or 0):.0f}%", font=F["small"], fill=MUTED)
    para(d, t["reasons"][0] if t["reasons"] else "", x + 36, 736,
         F["small"], TEXT, width=468)
    x += 580
SLIDE_DEFS.append((img,
    "Every token gets a card like these: score ring, twenty-four-hour "
    "sparkline, liquidity, holder concentration, authority tags, and the "
    "agent's reasoning, with links to CoinGecko and Solscan."))

# 8 — closing
img, d = base("ALWAYS ON · OPEN SOURCE")
d.text((110, 260), "Scanning every six hours.", font=F["h1"], fill=TEXT)
d.text((110, 348), "Judged on reasoning, not hype.", font=F["h1"], fill=MINT)
bullets(d, [
    "GitHub Actions re-runs the agent every 6 hours and republishes the "
    "dashboard — data is never stale.",
    "Live: savyznv1.github.io/longtail-scout",
    "Code: github.com/savyznv1/longtail-scout",
    "Built for the Long Tail hackathon — CoinGecko × Superteam, AI Agents track.",
], 110, 510)
SLIDE_DEFS.append((img,
    "The agent re-scans every six hours and republishes the dashboard, so "
    "the data is never stale. LongTail Scout is live and open source. "
    "Thank you."))

SLIDES.mkdir(parents=True, exist_ok=True)
AUDIO.mkdir(parents=True, exist_ok=True)
segments = []
for i, (img, narration) in enumerate(SLIDE_DEFS, 1):
    slide = SLIDES / f"slide-{i:02d}.png"
    img.save(slide)
    wav = AUDIO / f"voice-{i:02d}.wav"
    subprocess.run(["python3", "-m", "piper", "-m", VOICE, "-f", str(wav)],
                   input=narration.encode(), check=True)
    dur = float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(wav)]))
    seg = DEMO / f"seg-{i:02d}.mp4"
    total = dur + 0.9
    subprocess.run([
        "ffmpeg", "-y", "-loop", "1", "-i", str(slide), "-i", str(wav),
        "-filter_complex",
        f"[0:v]scale=1920:1080,fps=30,fade=t=in:st=0:d=0.4,"
        f"fade=t=out:st={total-0.4:.2f}:d=0.4[v];"
        f"[1:a]adelay=350|350,apad[a]",
        "-map", "[v]", "-map", "[a]", "-t", f"{total:.2f}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-ar", "48000", str(seg)], check=True, capture_output=True)
    segments.append(seg)
    print(f"segment {i}: narration {dur:.1f}s")

concat = DEMO / "concat.txt"
concat.write_text("".join(f"file '{s.name}'\n" for s in segments))
out = DEMO / "longtail-scout-demo.mp4"
subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat),
                "-c", "copy", str(out)], check=True, capture_output=True)
total = float(subprocess.check_output(
    ["ffprobe", "-v", "error", "-show_entries", "format=duration",
     "-of", "csv=p=0", str(out)]))
print(f"FINAL {out} duration={total:.1f}s")

script = ["# LongTail Scout — demo video script (English, ≤3 min)\n",
          f"Voice: Piper TTS en_US-lessac-medium (offline). "
          f"Final duration: {total:.0f}s. Slides in `slides/`, "
          f"build script `build_demo.py`.\n"]
for i, (_, narration) in enumerate(SLIDE_DEFS, 1):
    script.append(f"\n## Scene {i}\n\n{narration}\n")
(DEMO / "demo-script.md").write_text("".join(script))
print("script written")
