"""Builds the animated demo video: docs/video/market-tracker-demo.mp4 (1920x1080, 30 fps).

Everything on the device's screen comes from docs/images/screens (renders of the real
firmware drawing code, see tools/preview); the intro/outro use docs/images/photos.
Needs Pillow and imageio-ffmpeg (pip install imageio-ffmpeg).

    python docs/video/make_demo_video.py            # whole video
    python docs/video/make_demo_video.py --stills   # a few PNG frames to check the layout
    python docs/video/make_demo_video.py --audio-only [--music song.mp3]   # redo only the sound
"""
import math
import os
import subprocess
import sys
import wave

import numpy as np

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.dirname(HERE)
SCREENS = os.path.join(DOCS, "images", "screens")
PHOTOS = os.path.join(DOCS, "images", "photos")
OUT = os.path.join(HERE, "market-tracker-demo.mp4")
SILENT = os.path.join(HERE, "market-tracker-demo-silent.mp4")   # video only, kept for --audio-only (gitignore it)

W, H, FPS = 1920, 1080, 30
ACCENT = (125, 50, 56)        # IEEE logo maroon, same as the spec sheet
TINT = (244, 236, 236)
INK = (27, 31, 35)
MUTED = (91, 101, 112)
WHITE = (255, 255, 255)

FONT_DIR = "C:/Windows/Fonts/"


def font(name, size):
    for n in (name, "segoeui.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(FONT_DIR + n, size)
        except OSError:
            continue
    return ImageFont.load_default()


F_REG = lambda s: font("segoeui.ttf", s)
F_SEMI = lambda s: font("seguisb.ttf", s)
F_BOLD = lambda s: font("segoeuib.ttf", s)


def ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def clamp01(x):
    return max(0.0, min(1.0, x))


def screen(name):
    return Image.open(os.path.join(SCREENS, name)).convert("RGB")


def spaced(draw, xy, text, fnt, fill, spacing):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=fnt, fill=fill)
        x += draw.textlength(ch, font=fnt) + spacing


def wrap(draw, text, fnt, width):
    lines, line = [], ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= width:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def with_alpha(layer, a):
    """Copy of an RGBA layer with its alpha scaled by a (0..1)."""
    if a >= 0.999:
        return layer
    out = layer.copy()
    out.putalpha(layer.getchannel("A").point(lambda v: int(v * a)))
    return out


# ------------------------------------------------------------------ device stage layout
SCALE = 2
SX, SY = 150, 220                      # screen top-left on the frame
SW, SH = 480 * SCALE, 320 * SCALE
BEZEL = 46


def build_stage():
    img = Image.new("RGB", (W, H), WHITE)
    # soft shadow under the device
    sh = Image.new("L", (W, H), 0)
    ImageDraw.Draw(sh).rounded_rectangle((SX - BEZEL + 14, SY - BEZEL + 34, SX + SW + BEZEL - 14, SY + SH + BEZEL + 26), 40, fill=95)
    sh = sh.filter(ImageFilter.GaussianBlur(26))
    img.paste((0, 0, 0), (0, 0), sh)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((SX - BEZEL, SY - BEZEL, SX + SW + BEZEL, SY + SH + BEZEL), 34, fill=(24, 24, 26))
    d.rounded_rectangle((SX - BEZEL + 3, SY - BEZEL + 3, SX + SW + BEZEL - 3, SY + SH + BEZEL - 3), 32, outline=(48, 48, 52), width=2)
    d.rectangle((SX - 8, SY - 8, SX + SW + 8, SY + SH + 8), fill=(8, 8, 9))
    for cx, cy in ((SX - BEZEL + 22, SY - BEZEL + 22), (SX + SW + BEZEL - 22, SY - BEZEL + 22),
                   (SX - BEZEL + 22, SY + SH + BEZEL - 22), (SX + SW + BEZEL - 22, SY + SH + BEZEL - 22)):
        d.ellipse((cx - 7, cy - 7, cx + 7, cy + 7), fill=(44, 44, 48), outline=(14, 14, 16), width=2)
    # wordmark, top left
    d.rectangle((110, 72, 116, 112), fill=ACCENT)
    d.text((132, 68), "ESP32 Market Tracker", font=F_BOLD(32), fill=INK)
    d.text((132, 108), "Lucas Tinter & Brandon Fulk", font=F_REG(20), fill=MUTED)
    return img


# ------------------------------------------------------------------ captions
CAP_X, CAP_Y, CAP_W = 1260, 300, 560


def build_caption(kicker, title, body):
    layer = Image.new("RGBA", (CAP_W + 20, 560), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    spaced(d, (0, 0), kicker.upper(), F_BOLD(22), ACCENT + (255,), 3)
    d.rectangle((0, 40, 56, 45), fill=ACCENT + (255,))
    y = 66
    for line in wrap(d, title, F_BOLD(60), CAP_W):
        d.text((0, y), line, font=F_BOLD(60), fill=INK + (255,))
        y += 74
    y += 14
    for line in wrap(d, body, F_REG(30), CAP_W):
        d.text((0, y), line, font=F_REG(30), fill=MUTED + (255,))
        y += 44
    return layer


# ------------------------------------------------------------------ animated screen helpers
def line_mask_blank(img, box):
    """img with the chart's green line removed inside box (for the draw-in effect)."""
    x0, y0, x1, y1 = box
    crop = img.crop(box)
    colors = crop.getcolors(1 << 16)
    bg = max(colors)[1]
    out = img.copy()
    px = out.load()
    for y in range(y0, y1):
        for x in range(x0, x1):
            r, g, b = px[x, y]
            if g > 140 and g > r + 50 and g > b + 30:
                px[x, y] = bg
    return out


def draw_in(img, box, start, dur):
    blank = line_mask_blank(img, box)
    x0, y0, x1, y1 = box

    def render(lt):
        p = ease((lt - start) / dur)
        if p >= 1:
            return img
        out = blank.copy()
        xr = int(x0 + (x1 - x0) * p)
        if xr > x0:
            out.paste(img.crop((x0, y0, xr, y1)), (x0, y0))
        return out
    return render


def banner_slide(base, banner, start, dur=0.35):
    strip = banner.crop((0, 0, 480, 30))

    def render(lt):
        p = ease((lt - start) / dur)
        if p <= 0:
            return base
        if p >= 1:
            return banner
        out = base.copy()
        out.paste(strip, (0, int(-30 + 30 * p)))
        return out
    return render


def typing(img, tap_times):
    """Keyboard screen with the entry text typed one letter per tap (text = 'AVGO_')."""
    px = img.load()
    cols = []
    for x in range(12, 300):
        cols.append(any(sum(px[x, y]) > 500 for y in range(38, 68)))
    runs, start = [], None
    for i, on in enumerate(cols + [False]):
        if on and start is None:
            start = i + 12
        if not on and start is not None:
            runs.append((start, i + 12))
            start = None
    if len(runs) != 5:          # layout changed: just show the finished text
        print("typing: expected 5 glyph runs, got", runs)
        return lambda lt: img
    bgc = px[300, 52]
    cursor = img.crop((runs[4][0], 38, runs[4][1], 68))

    def render(lt):
        k = sum(1 for t in tap_times if lt >= t)
        if k >= 4:
            return img
        out = img.copy()
        ImageDraw.Draw(out).rectangle((runs[k][0] - 1, 38, runs[4][1] + 1, 67), fill=bgc)
        out.paste(cursor, (runs[k][0], 38))
        return out
    return render


def theme_cycle(images, step):
    def render(lt):
        i = int(lt // step)
        f = lt - i * step
        cur = images[min(i, len(images) - 1)]
        if i + 1 < len(images) and f > step - 0.3:
            return Image.blend(cur, images[i + 1], ease((f - (step - 0.3)) / 0.3))
        return cur
    return render


# ------------------------------------------------------------------ device timeline (local seconds)
home = screen("02_home.png")
d1d = screen("03_detail_1d.png")
d5d = screen("05b_detail_5d.png")
PLOT = (9, 79, 404, 236)
themes = [screen(f"themes/home_{n}.png") for n in ("graphite", "amber", "classic", "phosphor", "ice")]
THEME_NAMES = ["GRAPHITE", "AMBER", "CLASSIC", "PHOSPHOR", "ICE"]

KEY_TAPS = [53.0, 53.45, 53.9, 54.35]
# (local start, renderer or image, transition into it: cut / black (backlight fade) / fade)
SHOTS = [
    (0.0, screen("01_splash.png"), "cut"),
    (4.0, home, "black"),
    (8.5, draw_in(d1d, PLOT, 8.65, 1.4), "cut"),
    (14.0, draw_in(d5d, PLOT, 14.15, 1.2), "cut"),
    (19.0, screen("04_detail_vs_spy.png"), "cut"),
    (24.0, screen("05_detail_stats.png"), "cut"),
    (29.0, home, "cut"),
    (30.2, screen("06_sectors.png"), "cut"),
    (33.6, screen("06b_sectors_grid.png"), "black"),
    (37.0, banner_slide(home, screen("08b_banner_up.png"), 37.8), "black"),
    (40.6, screen("08_banner_target.png"), "cut"),
    (43.0, screen("07_clock.png"), "black"),
    (48.0, screen("09_settings_p1.png"), "black"),
    (49.6, screen("10_watchlist.png"), "cut"),
    (51.0, screen("10b_watchlist_slot.png"), "cut"),
    (52.3, typing(screen("10d_keyboard.png"), KEY_TAPS), "cut"),
    (55.2, screen("10e_checking.png"), "cut"),
    (56.0, screen("10f_confirm.png"), "cut"),
    (58.2, theme_cycle(themes, 1.15), "black"),
]
SHOT_STARTS = [s[0] for s in SHOTS]
THEMES_START = 58.2

TAPS = [
    (8.5, 150, 64), (14.0, 168, 296), (19.0, 423, 296), (24.0, 320, 296), (29.0, 40, 14),
    (30.2, 420, 302), (49.6, 200, 45), (51.0, 200, 46), (52.3, 200, 46),
    (53.0, 28, 114), (53.45, 75, 214), (53.9, 310, 114), (54.35, 216, 164), (55.2, 397, 271), (57.6, 397, 271),
]

CAPTIONS = [
    (0.0, "Boot", "Power on", "Wi-Fi, clock and all seven prices on screen in 8 to 9 seconds."),
    (4.0, "Live watchlist", "Home", "Five stocks and two index ETFs with price, change and today's sparkline, refreshed every minute while the market is open."),
    (8.5, "Touch", "Tap a stock", "Its detail screen stays pinned until BACK. Dashed lines mark a price target (T) and the previous close (P)."),
    (14.0, "Chart ranges", "1H · 1D · 5D · 1M", "History is kept on the device; missing stretches are filled in from Twelve Data."),
    (19.0, "Compare", "VS SPY", "Both lines start at 0 %, so it's clear at a glance whether the stock is beating the S&P 500."),
    (24.0, "Stats", "Company stats", "Day range, 52-week range, P/E, market cap and the next earnings date. P/E and market cap follow the live price."),
    (30.2, "Sectors", "Sector heat map", "The 11 S&P 500 sectors, sized by index weight and colored by the day's move. Also available as a sorted grid."),
    (37.8, "Alerts", "Alerts", "Daily-move thresholds and one-shot price targets, each with its own buzzer sound. The screen keeps running under the banner."),
    (43.0, "Market closed", "Overnight clock", "After the close: the time, the next open, the last session's moves and this week's earnings."),
    (48.0, "On-device setup", "Change the watchlist", "No reflashing: type a ticker on the screen, and it's checked with Finnhub before it's saved."),
    (58.2, "Themes", "Five color themes", "Graphite, Amber, Classic, Phosphor and Ice, chosen in Settings."),
]
CAP_LAYERS = [build_caption(k, t, b) for _, k, t, b in CAPTIONS]
DEVICE_LEN = 64.0

STAGE = build_stage()


def screen_at(lt):
    i = max(0, sum(1 for s in SHOT_STARTS if s <= lt) - 1)

    def img_of(j, t):
        src = SHOTS[j][1]
        return src(t - SHOTS[j][0]) if callable(src) and SHOTS[j][0] == THEMES_START else (src(t) if callable(src) else src)

    cur = img_of(i, lt)
    start, _, trans = SHOTS[i]
    if i > 0 and trans == "black":
        # backlight fade: previous screen dims out, new one dims in (0.25 s each)
        if lt - start < 0.25:
            prev = img_of(i - 1, lt)
            return Image.blend(prev, Image.new("RGB", prev.size, 0), ease((lt - start) / 0.25))
        if lt - start < 0.5:
            return Image.blend(Image.new("RGB", cur.size, 0), cur, ease((lt - start - 0.25) / 0.25))
    return cur


def tap_layer(age):
    """Finger + ripple, age in seconds relative to the tap (-0.35 .. 0.5)."""
    size = 220
    lay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = size // 2
    if age < 0:
        p = ease((age + 0.35) / 0.35)
        r = 46 - 12 * p
        d.ellipse((c - r, c - r, c + r, c + r), fill=(255, 255, 255, int(150 * p)), outline=ACCENT + (int(255 * p),), width=5)
    else:
        p = clamp01(age / 0.5)
        r = 34 + 70 * ease(p)
        d.ellipse((c - r, c - r, c + r, c + r), outline=ACCENT + (int(230 * (1 - p)),), width=6)
        r2 = 34 * (1 - ease(p))
        if r2 > 1:
            d.ellipse((c - r2, c - r2, c + r2, c + r2), fill=(255, 255, 255, int(150 * (1 - p))))
    return lay


def render_device(lt):
    frame = STAGE.copy()
    scr = screen_at(lt).resize((SW, SH), Image.NEAREST)
    frame.paste(scr, (SX, SY))
    for t, x, y in TAPS:
        age = lt - t
        if -0.35 <= age <= 0.5:
            lay = tap_layer(age)
            frame.paste(lay, (SX + x * SCALE - 110, SY + y * SCALE - 110), lay)
    # caption: newest one, fading/sliding in
    ci = max(0, sum(1 for c in CAPTIONS if c[0] <= lt) - 1)
    a = ease((lt - CAPTIONS[ci][0]) / 0.45) if ci > 0 else ease(lt / 0.45)
    lay = with_alpha(CAP_LAYERS[ci], a)
    frame.paste(lay, (CAP_X, CAP_Y + int(24 * (1 - a))), lay)
    # theme name under the device during the theme cycle
    if lt >= THEMES_START:
        k = min(int((lt - THEMES_START) // 1.15), 4)
        d = ImageDraw.Draw(frame)
        label = THEME_NAMES[k]
        tw = d.textlength(label, font=F_BOLD(26))
        d.text((SX + SW / 2 - tw / 2, SY + SH + BEZEL + 34), label, font=F_BOLD(26), fill=ACCENT)
    return frame


# ------------------------------------------------------------------ intro / engineering / outro
def cover(img, w, h, zoom=1.0, focus=(0.5, 0.5)):
    s = max(w / img.width, h / img.height) * zoom
    r = img.resize((int(img.width * s), int(img.height * s)), Image.LANCZOS)
    x = int((r.width - w) * focus[0])
    y = int((r.height - h) * focus[1])
    return r.crop((x, y, x + w, y + h))


HERO = Image.open(os.path.join(PHOTOS, "hero-front.jpg")).convert("RGB")
PHOTO_X = 800                       # the photo fills the right part, the text sits on a dark panel
FADE_W = 260
GRAD = Image.new("L", (W - PHOTO_X, H))
for x in range(FADE_W):
    ImageDraw.Draw(GRAD).line((x, 0, x, H), fill=int(255 * ease(x / FADE_W)))
ImageDraw.Draw(GRAD).rectangle((FADE_W, 0, W, H), fill=255)
PANEL = (14, 14, 16)


def render_intro(lt):
    z = 1.0 + 0.05 * clamp01(lt / 6.0)
    frame = Image.new("RGB", (W, H), PANEL)
    photo = cover(HERO, W - PHOTO_X, H, z, (0.5, 0.5))
    frame.paste(photo, (PHOTO_X, 0), GRAD)
    a1, a2, a3 = ease((lt - 0.5) / 0.6), ease((lt - 0.9) / 0.6), ease((lt - 1.3) / 0.6)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lay)
    spaced(ld, (120, 330 + 20 * (1 - a1)), "ESP32-S3 · 3.5\" TOUCHSCREEN", F_BOLD(24), (232, 196, 200, int(255 * a1)), 4)
    ld.text((116, 372 + 20 * (1 - a1)), "ESP32 Market", font=F_BOLD(96), fill=(255, 255, 255, int(255 * a1)))
    ld.text((116, 482 + 20 * (1 - a1)), "Tracker", font=F_BOLD(96), fill=(255, 255, 255, int(255 * a1)))
    ld.text((120, 624 + 20 * (1 - a2)), "Live stock-market data on your desk.", font=F_REG(36), fill=(225, 225, 228, int(255 * a2)))
    ld.rectangle((120, 706, 176, 711), fill=ACCENT + (int(255 * a3),))
    ld.text((120, 730), "Lucas Tinter & Brandon Fulk", font=F_SEMI(30), fill=(255, 255, 255, int(255 * a3)))
    frame.paste(lay, (0, 0), lay)
    if lt < 0.6:
        frame = Image.blend(Image.new("RGB", (W, H), 0), frame, ease(lt / 0.6))
    return frame


TILES = [
    ("8–9", "s", "from power-on to every price on screen", None),
    ("70", "ms", "full-screen repaint, down from 595 ms with a custom SPI fast path", 70),
    ("2", "cores", "network task and UI, linked only by FreeRTOS queues", None),
    ("9", "/ 60", "API calls per minute while the market is open", 9),
    ("11", "h", "soak test: no restarts, no errors, flat memory", 11),
    ("80", "tests", "unit tests of the hardware-free logic, run on the PC", 80),
]


def render_engineering(lt):
    frame = Image.new("RGB", (W, H), WHITE)
    d = ImageDraw.Draw(frame)
    a = ease(lt / 0.5)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lay)
    spaced(ld, (150, 120), "UNDER THE HOOD", F_BOLD(24), ACCENT + (int(255 * a),), 4)
    ld.rectangle((150, 162, 206, 167), fill=ACCENT + (int(255 * a),))
    ld.text((146, 184), "Built to run all day on a free API tier", font=F_BOLD(64), fill=INK + (int(255 * a),))
    tw, th, gx, gy = 520, 270, 60, 50
    for i, (num, unit, label, count) in enumerate(TILES):
        p = ease((lt - 0.5 - i * 0.22) / 0.5)
        if p <= 0:
            continue
        col, row = i % 3, i // 3
        x = 150 + col * (tw + gx)
        y = 360 + row * (th + gy) + int(30 * (1 - p))
        al = int(255 * p)
        ld.rectangle((x, y, x + tw, y + th), fill=TINT + (al,))
        ld.rectangle((x, y, x + 8, y + th), fill=ACCENT + (al,))
        shown = num
        if count is not None:
            shown = str(int(round(count * ease((lt - 0.5 - i * 0.22) / 1.0))))
        ld.text((x + 40, y + 26), shown, font=F_BOLD(96), fill=ACCENT + (al,))
        nw = ld.textlength(shown, font=F_BOLD(96))
        ld.text((x + 52 + nw, y + 78), unit, font=F_SEMI(36), fill=ACCENT + (al,))
        yy = y + 160
        for line in wrap(ld, label, F_REG(28), tw - 80):
            ld.text((x + 40, yy), line, font=F_REG(28), fill=INK + (al,))
            yy += 38
    frame.paste(lay, (0, 0), lay)
    return frame


OUT_PHOTOS = [Image.open(os.path.join(PHOTOS, n)).convert("RGB") for n in ("crop-splash.jpg", "crop-side-buttons.jpg", "crop-clock.jpg")]
LOGO = Image.open(os.path.join(DOCS, "assets", "ieee-osu-logo-transparent.png")).convert("RGBA")


def render_outro(lt, total_len):
    frame = Image.new("RGB", (W, H), WHITE)
    pw, ph, gap = 520, 390, 40
    x0 = (W - 3 * pw - 2 * gap) // 2
    for i, ph_img in enumerate(OUT_PHOTOS):
        p = ease((lt - 0.2 - i * 0.2) / 0.6)
        if p <= 0:
            continue
        tile = cover(ph_img, pw, ph)
        y = 150 + int(30 * (1 - p))
        if p < 1:
            bg = frame.crop((x0 + i * (pw + gap), y, x0 + i * (pw + gap) + pw, y + ph))
            tile = Image.blend(bg, tile, p)
        frame.paste(tile, (x0 + i * (pw + gap), y))
    a = ease((lt - 0.9) / 0.6)
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lay)
    title = "ESP32 Market Tracker"
    tw = ld.textlength(title, font=F_BOLD(84))
    ld.text((W / 2 - tw / 2, 600), title, font=F_BOLD(84), fill=INK + (int(255 * a),))
    sub = "Designed and built by Lucas Tinter & Brandon Fulk"
    sw = ld.textlength(sub, font=F_REG(36))
    ld.text((W / 2 - sw / 2, 712), sub, font=F_REG(36), fill=MUTED + (int(255 * a),))
    ld.rectangle((W / 2 - 28, 780, W / 2 + 28, 785), fill=ACCENT + (int(255 * a),))
    lh = 120
    logo = LOGO.resize((int(LOGO.width * lh / LOGO.height), lh), Image.LANCZOS)
    logo = with_alpha(logo, ease((lt - 1.3) / 0.6))
    lay.paste(logo, (int(W / 2 - logo.width / 2), 830), logo)
    frame.paste(lay, (0, 0), lay)
    fade = clamp01((lt - (total_len - 0.9)) / 0.9)
    if fade > 0:
        frame = Image.blend(frame, Image.new("RGB", (W, H), WHITE), ease(fade))
    return frame


# ------------------------------------------------------------------ global timeline
INTRO_LEN, ENG_LEN, OUTRO_LEN, XF = 5.0, 7.5, 6.5, 0.6
SEGMENTS = [
    ("intro", 0.0, INTRO_LEN, render_intro),
    ("device", INTRO_LEN, DEVICE_LEN, render_device),
    ("eng", INTRO_LEN + DEVICE_LEN, ENG_LEN, render_engineering),
    ("outro", INTRO_LEN + DEVICE_LEN + ENG_LEN, OUTRO_LEN, lambda lt: render_outro(lt, OUTRO_LEN)),
]
TOTAL = INTRO_LEN + DEVICE_LEN + ENG_LEN + OUTRO_LEN


def progress(frame, t):
    d = ImageDraw.Draw(frame)
    d.rectangle((0, H - 6, int(W * t / TOTAL), H), fill=ACCENT)
    return frame


def render(t):
    for i, (name, start, length, fn) in enumerate(SEGMENTS):
        if start <= t < start + length or i == len(SEGMENTS) - 1:
            frame = fn(t - start)
            # dip through white between segments: previous one fades out, this one fades in
            if i > 0 and t - start < XF:
                white = Image.new("RGB", (W, H), WHITE)
                half = XF / 2
                if t - start < half:
                    _, ps, pl, pfn = SEGMENTS[i - 1]
                    frame = Image.blend(pfn(t - ps), white, ease((t - start) / half))
                else:
                    frame = Image.blend(white, frame, ease((t - start - half) / half))
            return progress(frame, t)


# ------------------------------------------------------------------ audio
# The buzzer sounds are the firmware's own patterns (src/hal/buzzer.cpp), synthesized as a
# piezo-like square wave; the background is a generated track (no licensed music):
# 104 BPM, A minor, kick/snare/hats, bass, pumping pad, plucked arpeggio with delay + reverb.
# --music <file> mixes your own track in place of the pad.
RATE = 44100


def square(freq, dur):
    t = np.arange(int(RATE * dur)) / RATE
    wave = np.zeros_like(t)
    k = 1
    while k * freq < 12000:                  # band-limited: odd harmonics only, below 12 kHz
        wave += np.sin(2 * np.pi * k * freq * t) / k
        k += 2
    env = np.ones_like(t)
    a, r = int(RATE * 0.002), int(RATE * 0.008)
    env[:a] = np.linspace(0, 1, a)
    env[-r:] = np.linspace(1, 0, r)
    return wave * env * 0.6


def notes(seq):
    """Queued tones, played back to back like the core's tone() queue."""
    return np.concatenate([square(f, ms / 1000) for f, ms in seq])


CLICK = notes([(2000, 15)])
ALERT_UP = notes([(880, 110), (1175, 110), (1568, 110)])
TARGET = notes([(1568, 90), (2093, 90), (1568, 90), (2093, 90)])
CHIME = notes([(880, 120), (1320, 180)])

SOUNDS = [(INTRO_LEN + t, CLICK, 0.45) for t, _, _ in TAPS] + [
    (INTRO_LEN + 37.8, ALERT_UP, 0.75),
    (INTRO_LEN + 40.6, TARGET, 0.75),
    (INTRO_LEN + 43.25, CHIME, 0.75),
]

BPM = 104
BEAT = 60.0 / BPM
# A minor: Am7, Fmaj7, C(add9), G, two bars each. (bass MIDI, pad MIDI notes)
PROGRESSION = [(45, [57, 60, 64, 67]), (41, [53, 57, 60, 64]), (48, [55, 60, 64, 62]), (43, [55, 59, 62, 67])]
BARS_PER_CHORD = 2
DRUMS_IN, DRUMS_OUT = INTRO_LEN - 0.6, INTRO_LEN + DEVICE_LEN + ENG_LEN   # beat while the device and the card are on


def hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def saw(f, t, harmonics):
    out = np.zeros_like(t)
    for k in range(1, harmonics + 1):
        out += np.sin(2 * np.pi * k * f * t) / k
    return out


def place(buf, start_s, snd, gain=1.0):
    """Adds a note; every note gets a 1 ms fade-in and 6 ms fade-out so cut-off notes don't click."""
    snd = snd.copy()
    fi, fo = min(len(snd), int(RATE * 0.001)), min(len(snd), int(RATE * 0.006))
    snd[:fi] *= np.linspace(0, 1, fi)
    snd[len(snd) - fo:] *= np.linspace(1, 0, fo)
    a = int(RATE * start_s)
    if a >= len(buf):
        return
    b = min(len(buf), a + len(snd))
    buf[a:b] += snd[: b - a] * gain


def chord_at(t):
    i = int(t // (BEAT * 4 * BARS_PER_CHORD)) % len(PROGRESSION)
    return PROGRESSION[i]


def reverb(x, seconds=1.8, seed=7):
    rng = np.random.default_rng(seed)
    n = int(RATE * seconds)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / (RATE * seconds / 6))
    ir /= np.sqrt(np.sum(ir ** 2))
    size = 1 << int(np.ceil(np.log2(len(x) + n)))
    y = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[: len(x)]
    return y


def music_track(total):
    n = int(RATE * total)
    t_all = np.arange(n) / RATE
    rng = np.random.default_rng(3)
    kick, snare, hats, bass, pad, arp = (np.zeros(n) for _ in range(6))

    # one-shot sounds
    kt = np.arange(int(RATE * 0.4)) / RATE
    kick_snd = np.sin(2 * np.pi * (45 * kt + (120 - 45) * 0.04 * (1 - np.exp(-kt / 0.04)))) * np.exp(-kt / 0.13)
    st = np.arange(int(RATE * 0.25)) / RATE
    sn_noise = rng.standard_normal(len(st))
    sn_noise -= np.convolve(sn_noise, np.ones(6) / 6, mode="same")          # thin out the lows
    snare_snd = sn_noise * np.exp(-st / 0.07) * 0.7 + np.sin(2 * np.pi * 190 * st) * np.exp(-st / 0.04) * 0.5
    ht = np.arange(int(RATE * 0.06)) / RATE
    hn = rng.standard_normal(len(ht))
    hn -= np.convolve(hn, np.ones(3) / 3, mode="same")
    hat_snd = hn * np.exp(-ht / 0.015)
    pt = np.arange(int(RATE * BEAT / 4 * 1.6)) / RATE

    beats = int(total / BEAT) + 1
    for b in range(beats):
        tb = b * BEAT
        drums = DRUMS_IN <= tb < DRUMS_OUT
        if drums:
            place(kick, tb, kick_snd)
            if b % 4 in (1, 3):
                place(snare, tb, snare_snd)
            place(hats, tb + BEAT / 2, hat_snd)
            if b % 2 == 1:
                place(hats, tb + BEAT * 0.75, hat_snd, 0.5)
        root, tones = chord_at(tb)
        # bass: eighth notes on the root, octave jump on the last eighth of the bar
        for e in range(2):
            te = tb + e * BEAT / 2
            m = root + (12 if (b % 4 == 3 and e == 1) else 0)
            bt = np.arange(int(RATE * BEAT / 2 * 0.9)) / RATE
            env = np.minimum(1, bt / 0.005) * np.exp(-bt / 0.18)
            place(bass, te, saw(hz(m), bt, 6) * env, 1.0 if drums else 0.0)
        # arpeggio: 16ths through the chord, two octaves up
        pattern = [0, 1, 2, 3, 2, 1, 2, 3]
        for q in range(4):
            idx = pattern[(b * 4 + q) % len(pattern)]
            f = hz(tones[idx % len(tones)] + 12)
            env = np.exp(-pt / 0.11) * np.minimum(1, pt / 0.003)
            snd = (np.sin(2 * np.pi * f * pt) + 0.45 * np.sin(4 * np.pi * f * pt) + 0.2 * np.sin(6 * np.pi * f * pt)) * env
            place(arp, tb + q * BEAT / 4, snd)

    # pad: chord per 2 bars, soft saws, crossfaded
    seg = BEAT * 4 * BARS_PER_CHORD
    i = 0
    while i * seg < total:
        start = i * seg
        a, b = max(0, int(RATE * (start - 0.4))), min(n, int(RATE * (start + seg + 0.6)))
        t = t_all[a:b]
        x = (t - (start - 0.4)) / (seg + 1.0)
        win = np.clip(np.minimum(x / 0.12, (1 - x) / 0.15), 0, 1)
        _, tones = PROGRESSION[i % len(PROGRESSION)]
        for m in tones:
            for det in (0.997, 1.003):
                pad[a:b] += saw(hz(m) * det, t, 5) * win
        i += 1

    # sidechain pump from the kick (only while the drums play)
    since = (t_all % BEAT)
    # the dip ramps in over 6 ms: an instant drop on every beat would click
    pump = 1 - 0.55 * np.exp(-since / 0.11) * np.minimum(1, since / 0.006)
    pump = np.where((t_all >= DRUMS_IN) & (t_all < DRUMS_OUT), pump, 1.0)

    def norm(x):
        return x / (np.max(np.abs(x)) + 1e-9)

    # dotted-eighth delay on the arp
    d = int(RATE * BEAT * 0.75)
    arp_d = arp.copy()
    arp_d[d:] += arp[:-d] * 0.35
    arp_d[2 * d:] += arp[:-2 * d] * 0.15

    dry = (0.55 * norm(kick) + 0.20 * norm(snare) + 0.04 * norm(hats) + 0.30 * norm(bass) * pump
           + 0.22 * norm(pad) * pump + 0.16 * norm(arp_d))
    wet = reverb(0.22 * norm(pad) + 0.16 * norm(arp_d) + 0.15 * norm(snare))
    mix = dry + 0.35 * norm(wet) * 0.5
    mix = np.tanh(0.8 * mix) / np.tanh(0.8)                                  # very light glue
    return norm(mix) * 0.42


def load_music(path, total):
    """Decodes any audio file with ffmpeg to mono float at RATE, looped/cut to total."""
    import imageio_ffmpeg
    raw = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-i", path, "-f", "s16le",
                          "-ac", "1", "-ar", str(RATE), "-"], capture_output=True, check=True).stdout
    m = np.frombuffer(raw, dtype=np.int16).astype(np.float64) / 32768
    n = int(RATE * total)
    m = np.tile(m, n // len(m) + 1)[:n]
    return m / (np.max(np.abs(m)) + 1e-9) * 0.22


def build_audio(path, music=None):
    n = int(RATE * TOTAL)
    bed = load_music(music, TOTAL) if music else music_track(TOTAL)
    sfx = np.zeros(n)
    duck = np.ones(n)
    for t, snd, gain in SOUNDS:
        a = int(RATE * t)
        b = min(n, a + len(snd))
        sfx[a:b] += snd[: b - a] * gain
        da, db = max(0, a - int(RATE * 0.05)), min(n, b + int(RATE * 0.25))
        duck[da:db] = np.minimum(duck[da:db], 0.4 if len(snd) > RATE * 0.1 else 0.7)
    k = int(RATE * 0.06)                         # smooth the ducking
    duck = np.convolve(duck, np.ones(k) / k, mode="same")
    mix = bed * duck + sfx
    fin, fout = int(RATE * 2.0), int(RATE * 2.5)
    mix[:fin] *= np.linspace(0, 1, fin)
    mix[-fout:] *= np.linspace(1, 0, fout)
    mix = np.clip(mix / (np.max(np.abs(mix)) + 1e-9) * 0.89, -1, 1)   # peak at -1 dB
    pcm = (mix * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())


def mux(video, audio, out):
    import imageio_ffmpeg
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", video, "-i", audio,
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", out], check=True)


def main():
    if "--stills" in sys.argv:
        for t in [float(x) for x in os.environ.get('STILLS', '2.5 7 11 16 21 33 40 46 54 61 66.5 75 82').split()]:
            out_dir = sys.argv[sys.argv.index("--stills") + 1] if len(sys.argv) > sys.argv.index("--stills") + 1 else HERE
            render(t).save(os.path.join(out_dir, f"still_{t:05.1f}.png"))
        print("stills written")
        return
    import imageio_ffmpeg
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [exe, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", OUT]
    music = sys.argv[sys.argv.index("--music") + 1] if "--music" in sys.argv else None
    if "--audio-only" not in sys.argv:          # --audio-only: reuse the last silent render
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        n = int(TOTAL * FPS)
        for f in range(n):
            proc.stdin.write(render(f / FPS).tobytes())
            if f % 300 == 0:
                print(f"frame {f}/{n}", flush=True)
        proc.stdin.close()
        proc.wait()
    wav = os.path.join(HERE, "demo-audio.wav")
    build_audio(wav, music)
    mux(SILENT, wav, OUT)
    os.remove(wav)
    print("wrote", OUT, f"({TOTAL:.1f} s, with sound)")


if __name__ == "__main__":
    main()
