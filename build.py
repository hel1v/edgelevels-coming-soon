#!/usr/bin/env python3
"""Edge Levels site builder.

Reads every content/levels/<folder>/index.md (+ its images) and writes the
whole static site to ./public:

  public/index.html                     home with the Latest Levels rail
  public/levels/index.html              every level, wins and losses
  public/levels/<slug>/index.html       one page per level (shareable, indexable)
  public/lessons/ + /lessons/<slug>     lessons from content/lessons/<folder>/index.md
  public/sitemap.xml, robots.txt, 404.html

  python build.py              production build (drafts are skipped)
  PREVIEW=1 python build.py    also builds levels marked draft: true

Any error in an analysis file stops the build with a clear message, so a
broken file never reaches the live site.
"""
import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from io import BytesIO

import markdown
import yaml

try:
    from PIL import Image
except ImportError:  # sizes are optional
    Image = None

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(ROOT, "src")
CONTENT = os.path.join(ROOT, "content", "levels")
LESSONS = os.path.join(ROOT, "content", "lessons")
OUT = os.path.join(ROOT, "public")
PREVIEW = os.environ.get("PREVIEW", "").strip() == "1"

with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
    CFG = json.load(f)
SITE = CFG["site_url"].rstrip("/")

STATUSES = {
    "active": ("Active", "Price has yet to reach the zone."),
    "triggered": ("Touched", "Price has reached the zone. We track how far it moves, in R."),
    "worked": ("Respected", "After reaching the zone, a 4-hour candle closed at least 1R away in the expected direction."),
    "failed": ("Invalidated", "A 4-hour candle closed beyond the invalidation level before the zone reached 1R."),
    "cancelled": ("Cancelled", "Market conditions changed before price reached the zone, for example the Daily trend turned."),
    "expired": ("Expired", "Price did not reach the zone within 10 trading days, or reached the target without reaching the zone first."),
}
# names used in level files -> internal keys
STATUS_ALIASES = {"touched": "triggered", "respected": "worked", "invalidated": "failed"}
GROUP = {"active": "active", "triggered": "active", "worked": "worked", "failed": "failed",
         "cancelled": "closed", "expired": "closed"}
CRITERIA = [
    ("imbalance", "Strong departure"),
    ("structure_break", "Break of structure"),
    ("fresh", "Fresh zone"),
    ("daily_aligned", "Higher timeframe alignment"),
    ("clear_invalidation", "Clear invalidation"),
]
TOPICS = ["Market Mechanics", "Supply & Demand", "Market Structure", "Trading Math", "Risk Management",
          "Execution", "Psychology"]
# older names still accepted in lesson files
TOPIC_ALIASES = {"Basics": "Market Mechanics", "Zones": "Supply & Demand", "Trend": "Market Structure",
                 "Risk": "Risk Management", "Mindset": "Psychology"}
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

errors = []
esc = html.escape


# ---------------------------------------------------------------- helpers
def fail(folder, msg):
    errors.append(f"  content/levels/{folder}/index.md: {msg}")


def unescape_md(t):
    """Text pasted into the admin's rich editor arrives as \\*\\*bold\\*\\*; turn it back into markdown."""
    return re.sub(r"\\([*_#>`-])", r"\1", t)


def truthy(v):
    return str(v).strip().lower() in ("true", "yes", "1", "y")


def parse_date(s):
    s = str(s).strip().replace("T", " ").rstrip("Z").replace(" UTC", "")
    s = re.sub(r"[+-]00:?00$", "", s)
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, fmt), fmt != "%Y-%m-%d"
        except ValueError:
            pass
    raise ValueError(f'invalid date "{s}" (use 2026-12-14 or 2026-12-14 08:00)')


def nice_date(d, with_time=False):
    s = f"{MONTHS[d.month - 1]} {d.day}, {d.year}"
    return s + (f" · {d:%H:%M} UTC" if with_time else "")


def decimals(s):
    s = str(s).strip()
    return len(s.split(".")[1]) if "." in s else 0


def num(s, field, folder):
    try:
        return float(str(s).strip().replace(",", ""))
    except ValueError:
        fail(folder, f'"{field}" must be a number, got "{s}"')
        return 0.0


def youtube_id(v):
    v = str(v or "").strip()
    if not v:
        return ""
    m = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})", v)
    if m:
        return m.group(1)
    return v if re.fullmatch(r"[A-Za-z0-9_-]{11}", v) else ""


def img_size(path):
    if not Image:
        return None
    try:
        with Image.open(path) as im:
            return im.size
    except Exception:
        return None


def tv_clean(data):
    """TradingView snapshots come inside a grey frame with "<user> created with TradingView.com"
    on top and a logo strip at the bottom. Crop to the chart itself. Anything that does not
    look like a TradingView snapshot is returned untouched. Returns (bytes, cropped?)."""
    if not Image:
        return data, False
    try:
        im = Image.open(BytesIO(data))
        im.load()
        fmt = (im.format or "PNG").upper()
        rgb = im.convert("RGB")
    except Exception:
        return data, False
    W, H = rgb.size
    if W < 400 or H < 250:
        return data, False
    px = rgb.load()
    frame = px[0, 0]
    r, g, b = frame
    # the frame is a flat, neutral, dark grey and fills the whole top row
    if not (abs(r - g) < 4 and abs(g - b) < 4 and r < 60):
        return data, False
    step = max(1, W // 300)
    def off_row(y):  # share of the row that is NOT frame colour
        xs = range(0, W, step)
        return sum(1 for x in xs if px[x, y] != frame) / len(xs)
    if off_row(0) > 0.01:
        return data, False
    y0 = next((y for y in range(H // 4) if off_row(y) > 0.9), None)
    y1 = next((y for y in range(H - 1, H * 3 // 4, -1) if off_row(y) > 0.9), None)
    if y0 is None or y1 is None or y1 - y0 < H * 0.7:
        return data, False
    rows = range(y0, y1, max(1, (y1 - y0) // 200))
    def off_col(x):
        return sum(1 for y in rows if px[x, y] != frame) / len(rows)
    x0 = next((x for x in range(W // 6) if off_col(x) > 0.9), 0)
    x1 = next((x for x in range(W - 1, W * 5 // 6, -1) if off_col(x) > 0.9), W - 1)
    # header must actually exist (a strip with text), otherwise leave it alone
    if y0 < H * 0.015 or y0 > H * 0.12:
        return data, False
    # drop the 1-3 px border line the chart sits in (edge line clearly different from 4 px inside)
    def diff_row(y, y2):
        xs = range(x0 + 4, x1 - 4, step)
        return sum(sum(abs(p - q) for p, q in zip(px[x, y], px[x, y2])) for x in xs) / len(xs)
    def diff_col(x, x2):
        ys = range(y0 + 4, y1 - 4, max(1, (y1 - y0) // 200))
        return sum(sum(abs(p - q) for p, q in zip(px[x, y], px[x2, y])) for y in ys) / len(ys)
    for _ in range(3):
        if diff_row(y0, y0 + 4) > 12: y0 += 1
        if diff_row(y1, y1 - 4) > 12: y1 -= 1
        if diff_col(x0, x0 + 4) > 12: x0 += 1
        if diff_col(x1, x1 - 4) > 12: x1 -= 1
    out = BytesIO()
    crop = rgb.crop((x0, y0, x1 + 1, y1 + 1))
    if fmt in ("JPEG", "JPG"):
        crop.save(out, "JPEG", quality=92)
    else:
        crop.save(out, "PNG")
    return out.getvalue(), True


UA = {"User-Agent": "Mozilla/5.0 (EdgeLevels site build)"}


def fetch(url, timeout=12):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
            return r.read(), None
    except Exception as e:  # network is optional for most of the build
        return None, str(e)


def tv_image(v):
    """TradingView snapshot link (tradingview.com/x/AbC123/) or a direct image URL -> image URL."""
    v = str(v or "").strip()
    if not v:
        return ""
    m = re.search(r"tradingview\.com/x/([A-Za-z0-9]+)", v)
    if m:
        i = m.group(1)
        return f"https://s3.tradingview.com/snapshots/{i[0].lower()}/{i}.png"
    return v if re.match(r"^https://.+\.(png|jpe?g|webp)(\?.*)?$", v, re.I) else ""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def is_short(vid):
    try:
        op = urllib.request.build_opener(_NoRedirect)
        r = op.open(urllib.request.Request(f"https://www.youtube.com/shorts/{vid}", headers=UA, method="HEAD"), timeout=6)
        return r.status == 200
    except Exception:
        return False


def youtube_videos():
    """Latest channel videos from the public RSS feed. Never breaks the build."""
    want = int(CFG.get("youtube_videos", 3))
    pinned = [youtube_id(v) for v in CFG.get("youtube_pinned") or [] if youtube_id(v)]
    vids = [{"id": v, "title": "", "date": None} for v in pinned]
    cid = CFG.get("youtube_channel_id", "").strip()
    if cid and len(vids) < want:
        data, err = fetch(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}")
        if err:
            print(f"Note: YouTube feed not reachable ({err}); the videos section shows the channel link only.")
        else:
            ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
            try:
                for e in ET.fromstring(data).findall("a:entry", ns)[:15]:
                    vid = e.findtext("yt:videoId", "", ns)
                    if not vid or vid in pinned:
                        continue
                    if CFG.get("youtube_skip_shorts", True) and is_short(vid):
                        continue
                    pub = e.findtext("a:published", "", ns)[:10]
                    d = dt.datetime.strptime(pub, "%Y-%m-%d") if pub else None
                    vids.append({"id": vid, "title": e.findtext("a:title", "", ns), "date": d})
                    if len(vids) >= want:
                        break
            except ET.ParseError as e:
                print(f"Note: YouTube feed could not be read ({e}).")
    return vids[:want]


def videos_html(vids):
    yt = esc(CFG["youtube_url"])
    if not vids:
        return f'''<a class="vcard vcta" href="{yt}" target="_blank" rel="noopener" data-yt-loc="videos">
 <span class="vplay"><svg viewBox="0 0 68 48" aria-hidden="true"><rect width="68" height="48" rx="14" fill="#ED939E"/><path d="M27 15v18l16-9z" fill="#fff"/></svg></span>
 <h3>Lessons, market analysis and trading research.</h3><p>New videos every week on the channel.</p></a>'''
    out = []
    for v in vids:
        title = esc(v["title"]) if v["title"] else "Watch on YouTube"
        date = f'<time>{nice_date(v["date"])}</time>' if v["date"] else ""
        out.append(f'''<a class="vcard" href="https://www.youtube.com/watch?v={v["id"]}" target="_blank" rel="noopener" data-yt-loc="videos">
 <div class="vthumb"><img src="https://i.ytimg.com/vi/{v["id"]}/hqdefault.jpg" alt="" loading="lazy" decoding="async"><span class="vplay"><svg viewBox="0 0 68 48" aria-hidden="true"><rect width="68" height="48" rx="14" fill="#ED939E"/><path d="M27 15v18l16-9z" fill="#fff"/></svg></span></div>
 <h3>{title}</h3>{date}</a>''')
    return "".join(out)


def email_preview(levels):
    rows = levels[:3]
    sample = not rows
    if sample:
        rows = [{"symbol": "EURUSD", "tf": "H4", "dir": "long", "zone_word": "demand", "status": "active"},
                {"symbol": "XAUUSD", "tf": "H1", "dir": "short", "zone_word": "supply", "status": "active"},
                {"symbol": "GBPJPY", "tf": "H4", "dir": "long", "zone_word": "demand", "status": "worked"}]
    li = "".join(
        f'<li><span class="sym">{esc(r["symbol"])}</span><span class="tf">{esc(r["tf"])}</span>'
        f'<span class="dir {r["dir"]}">{"▲" if r["dir"] == "long" else "▼"}<em> {r["zone_word"].title()}</em></span>{chip(r["status"])}</li>' for r in rows)
    names = ", ".join(r["symbol"] for r in rows)
    return f'''<div class="mail" aria-hidden="true">
 <div class="mail-top"><span class="mail-av"><svg viewBox="8 4 48 56"><path d="M16 10v43M32 6v52M48 13v40" stroke="#06100c" stroke-width="4" stroke-linecap="round"/><rect x="10" y="25" width="12" height="19" rx="2" fill="#06100c"/><rect x="26" y="15" width="12" height="25" rx="2" fill="#06100c"/><rect x="42" y="30" width="12" height="14" rx="2" fill="#06100c"/></svg></span>
  <div><b>Edge Levels</b><span>Sunday, 08:00</span></div>{'<em>Example</em>' if sample else ""}</div>
 <p class="mail-subj">This week's levels: {esc(names)}</p>
 <p class="mail-line">This week's key zones, market context and a review of previous setups.</p>
 <ul class="mail-list">{li}</ul>
 <p class="mail-foot">Charts and analysis · 3 min read</p>
</div>'''


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(rel, text):
    path = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def asset_version(name):
    with open(os.path.join(SRC, "assets", name), "rb") as f:
        return hashlib.md5(f.read()).hexdigest()[:8]


# ---------------------------------------------------------------- load levels
def load_level(folder):
    path = os.path.join(CONTENT, folder, "index.md")
    raw = read(path).lstrip("﻿")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", raw, re.S)
    if not m:
        fail(folder, "missing the --- header block at the top")
        return None
    try:
        fm = yaml.load(m.group(1), Loader=yaml.BaseLoader) or {}
    except yaml.YAMLError as e:
        fail(folder, f"header is not valid (check indentation and colons): {e}")
        return None
    draft = truthy(fm.get("draft", "false"))
    if draft and not PREVIEW:
        return None
    n_err = len(errors)

    for key in ("symbol", "timeframe", "published", "direction", "status", "zone",
                "invalidation", "summary"):
        if not fm.get(key):
            fail(folder, f'missing "{key}"')
    if len(errors) > n_err:
        return None

    L = {"folder": folder, "draft": draft}
    L["symbol"] = str(fm["symbol"]).strip().upper()
    L["tf"] = str(fm["timeframe"]).strip().upper()
    try:
        L["date"], L["has_time"] = parse_date(fm["published"])
    except ValueError as e:
        fail(folder, f'"published": {e}')
        return None

    L["dir"] = str(fm["direction"]).strip().lower()
    if L["dir"] not in ("long", "short"):
        fail(folder, '"direction" must be long or short')
    L["status"] = str(fm["status"]).strip().lower()
    L["status"] = STATUS_ALIASES.get(L["status"], L["status"])
    if L["status"] not in STATUSES:
        fail(folder, f'"status" must be one of: {", ".join(STATUSES)}')

    zone = fm.get("zone")
    if not isinstance(zone, dict) or "top" not in zone or "bottom" not in zone:
        fail(folder, '"zone" needs "top" and "bottom"')
        return None
    has_tgt = bool(str(fm.get("target") or "").strip())
    raw_nums = [zone["top"], zone["bottom"], fm["invalidation"]] + ([fm["target"]] if has_tgt else []) + ([fm["entry"]] if fm.get("entry") else [])
    dp = max(decimals(x) for x in raw_nums)
    top, bot = num(zone["top"], "zone.top", folder), num(zone["bottom"], "zone.bottom", folder)
    inv = num(fm["invalidation"], "invalidation", folder)
    long_ = L["dir"] == "long"
    tgt = num(fm["target"], "target", folder) if has_tgt else ((top if long_ else bot) + (1 if long_ else -1) * 2 * abs((top if long_ else bot) - inv))
    if top < bot:  # typed the other way round in the admin: just swap
        top, bot = bot, top
    if top == bot:
        fail(folder, "zone top and bottom are the same price")
    entry = num(fm["entry"], "entry", folder) if fm.get("entry") else (top if long_ else bot)
    if long_ and not (inv < bot and tgt > top):
        fail(folder, "for a long: invalidation goes below the zone and target above it")
    if not long_ and not (inv > top and tgt < bot):
        fail(folder, "for a short: invalidation goes above the zone and target below it")
    risk, reward = abs(entry - inv), abs(tgt - entry)
    rr = reward / risk if risk else 0
    if has_tgt and round(rr, 6) < 2:
        fail(folder, f"risk:reward is 1:{rr:.2f}. Edge Levels need at least 1:2")
    fmt = lambda v: f"{v:,.{dp}f}"
    L.update(top=fmt(top), bottom=fmt(bot), inv=fmt(inv), target=fmt(tgt) if has_tgt else "", entry=fmt(entry),
             rr=f"{rr:.1f}" if has_tgt else "", one_r=fmt(risk))
    mr = str(fm.get("max_r") or "").strip()
    try:
        L["max_r"] = round(float(mr), 1) if mr else None
    except ValueError:
        fail(folder, f'"max_r" must be a number, like 2.4 (got {mr})')
        L["max_r"] = None
    L["grade"] = str(fm.get("grade") or "").strip().upper()
    if L["grade"] and L["grade"] not in ("S", "A", "B"):
        fail(folder, '"grade" must be S, A or B')
    L["tier"] = str(fm.get("tier") or "free").strip().lower()
    if L["tier"] not in ("free", "pro"):
        fail(folder, '"tier" must be free or pro')
    # Pro levels stay locked while they are open; once closed they are public, with their result
    L["locked"] = L["tier"] == "pro" and L["status"] in ("active", "triggered")

    crit = fm.get("criteria") or {}
    missing = [label for key, label in CRITERIA if not truthy(crit.get(key, "false"))]
    if missing:
        fail(folder, "an Edge Level must pass all 5 checks. Not passing: " + "; ".join(missing))

    L["summary"] = " ".join(str(fm["summary"]).split())
    if len(L["summary"]) > 220:
        fail(folder, f'"summary" is {len(L["summary"])} characters; keep it under 220')
    L["zone_word"] = "demand" if long_ else "supply"
    L["title"] = str(fm.get("title") or f'{L["symbol"]} {L["tf"]} {L["zone_word"]} zone').strip()
    L["slug"] = (str(fm.get("slug") or "").strip().lower()
                 or f'{L["symbol"]}-{L["tf"]}-{L["date"]:%Y-%m-%d}'.lower())
    L["slug"] = re.sub(r"[^a-z0-9-]+", "-", L["slug"]).strip("-")
    L["url"] = f'/levels/{L["slug"]}'
    L["yt"] = youtube_id(fm.get("youtube"))
    if fm.get("youtube") and not L["yt"]:
        fail(folder, f'"youtube" not recognised: {fm.get("youtube")} (paste the video link or its 11-character id)')

    folder_path = os.path.join(CONTENT, folder)
    chart = str(fm.get("chart") or "chart.png").strip().removeprefix("./")
    thumb_in = str(fm.get("thumb") or "").strip().removeprefix("./")
    # print dropped into "Card thumbnail" instead of "Chart image": use it as the chart
    if (not os.path.isfile(os.path.join(folder_path, chart)) and not str(fm.get("chart_url") or "").strip()
            and thumb_in and os.path.isfile(os.path.join(folder_path, thumb_in))):
        chart, fm["thumb"] = thumb_in, ""
    L["download"] = None
    if not os.path.isfile(os.path.join(folder_path, chart)):
        url = tv_image(fm.get("chart_url"))
        if fm.get("chart_url") and not url:
            fail(folder, f'"chart_url" not recognised: {fm.get("chart_url")}')
        elif url:
            data, err = fetch(url)
            if err:
                fail(folder, f"could not download chart_url ({err})")
            else:
                chart = "chart" + (os.path.splitext(url.split("?")[0])[1] or ".png")
                L["download"] = (chart, tv_clean(data)[0])
        else:
            fail(folder, f'chart image "{chart}" not found in the folder (or set "chart_url")')
    L["chart"] = chart
    L["chart_size"] = img_size(BytesIO(L["download"][1]) if L["download"] else os.path.join(folder_path, chart))
    thumb = str(fm.get("thumb") or "").strip().removeprefix("./")
    if thumb and not os.path.isfile(os.path.join(folder_path, thumb)):
        fail(folder, f'thumb image "{thumb}" not found in the folder')
    L["thumb"] = thumb or chart
    L["thumb_size"] = img_size(os.path.join(folder_path, thumb)) if thumb else L["chart_size"]
    after = str(fm.get("chart_after") or "").strip().removeprefix("./")
    if after and not os.path.isfile(os.path.join(folder_path, after)):
        fail(folder, f'chart_after image "{after}" not found in the folder')
    L["chart_after"] = after
    L["chart_after_size"] = img_size(os.path.join(folder_path, after)) if after else None
    # TradingView frame + author line: crop uploaded prints too
    L["cleaned"] = {}
    for key, name in (("chart", None if L["download"] else chart), ("thumb", thumb), ("chart_after", after)):
        if name and name not in L["cleaned"] and os.path.isfile(os.path.join(folder_path, name)):
            with open(os.path.join(folder_path, name), "rb") as fh:
                data, done = tv_clean(fh.read())
            if done:
                L["cleaned"][name] = data
    for key in ("chart", "thumb", "chart_after"):
        n = L[key]
        if n and n in L["cleaned"]:
            L[key + "_size"] = img_size(BytesIO(L["cleaned"][n]))

    ups = []
    for i, u in enumerate(fm.get("updates") or []):
        if not isinstance(u, dict) or not u.get("date"):
            fail(folder, f"update #{i + 1} needs a date")
            continue
        try:
            d, t = parse_date(u["date"])
        except ValueError as e:
            fail(folder, f"update #{i + 1}: {e}")
            continue
        st = str(u.get("status") or "").strip().lower()
        st = STATUS_ALIASES.get(st, st)
        if st and st not in STATUSES:
            fail(folder, f'update #{i + 1}: status "{st}" is not valid')
        ups.append({"date": d, "has_time": t, "status": st, "note": " ".join(str(u.get("note") or "").split())})
    L["updates"] = sorted(ups, key=lambda u: u["date"])
    L["lead"] = ""
    hit = next((u for u in L["updates"] if u["status"] in ("triggered", "worked", "failed")), None)
    if hit and hit["date"] > L["date"]:
        hrs = (hit["date"] - L["date"]).total_seconds() / 3600
        span = f"{round(hrs)} hour{'s' if round(hrs) != 1 else ''}" if hrs < 36 else f"{round(hrs / 24)} days"
        L["lead"] = f"Published {span} before price reached the zone"

    L["body"] = markdown.markdown(unescape_md(m.group(2).strip()), extensions=["extra", "sane_lists"])
    L["files"] = [n for n in os.listdir(folder_path) if n != "index.md" and not n.startswith(".")
                  and os.path.isfile(os.path.join(folder_path, n))]
    return None if len(errors) > n_err else L


# ---------------------------------------------------------------- render
def partial(name):
    return read(os.path.join(SRC, "partials", name))


def head(title, desc, canonical, og_image, og_type="website", extra=""):
    h = partial("head.html")
    analytics = ""
    if CFG.get("umami_website_id"):
        analytics = (f'<script defer src="https://cloud.umami.is/script.js" '
                     f'data-website-id="{esc(CFG["umami_website_id"])}"></script>')
    rep = {
        "{{TITLE}}": esc(title), "{{DESC}}": esc(desc), "{{CANONICAL}}": esc(canonical),
        "{{OG_IMAGE}}": esc(og_image), "{{OG_TYPE}}": og_type, "{{ANALYTICS}}": analytics,
        "{{EL_CONFIG}}": json.dumps({"kitAction": CFG.get("kit_form_action", "").strip(),
                                     "kitProAction": (CFG.get("kit_pro_form_action") or CFG.get("kit_form_action", "")).strip()}),
        "{{CSS_V}}": asset_version("site.css"), "{{JS_V}}": asset_version("site.js"),
        "{{EXTRA}}": extra,
    }
    for k, v in rep.items():
        h = h.replace(k, v)
    return h


LESSONS_LIVE = [0]


def chrome(page):
    nav = '<a href="/lessons" class="hide-xs">Learn</a>' if LESSONS_LIVE[0] else ""
    foot = '<a href="/lessons">Learn</a>' if LESSONS_LIVE[0] else ""
    top = partial("topbar.html").replace("{{LESSONS_NAV}}", nav)
    if LESSONS_LIVE[0]:
        top = top.replace('<header class="top"', '<header class="top has-lessons"', 1)
    page = page.replace("{{TOPBAR}}", top)
    page = page.replace("{{FOOTER}}", partial("footer.html").replace("{{LESSONS_FOOT}}", foot))
    page = re.sub(r"\{\{SIGNUP:(\w+)\}\}", lambda m: partial("signup.html").replace("{{LOC}}", m.group(1)), page)
    page = page.replace("{{YOUTUBE_URL}}", esc(CFG["youtube_url"]))
    page = page.replace("{{MARKETS}}", esc(CFG.get("markets", ""))).replace("{{TIMEFRAMES}}", esc(CFG.get("timeframes", "")))
    page = page.replace("{{CONTACT_EMAIL}}", esc(CFG.get("contact_email", "")))
    page = page.replace("{{PRO_FOUNDING}}", esc(CFG.get("pro_price_founding", ""))).replace("{{PRO_REGULAR}}", esc(CFG.get("pro_price_regular", "")))
    page = page.replace("{{PRO_SPOTS}}", str(CFG.get("pro_founding_spots", "")))
    page = page.replace("{{JS_V}}", asset_version("site.js"))
    return page


def trend_row(symbol, free, example=None):
    locked = symbol not in free
    classes = "trow is-locked" if locked else "trow"
    score = (f'<span class="tscore tlock" aria-label="Pro score">{LOCK_SVG}</span>' if locked
             else '<span class="tscore" data-score>–</span>')
    attr, direction, style = f'data-sym="{esc(symbol)}"', "–", ""
    if example:
        side, value = example
        attr = 'data-example'
        classes += " " + side
        direction = "▲ Up" if side == "up" else "▼ Down"
        score = f'<span class="tscore">{value:.1f}</span>'
        style = f' style="width:{value * 10:g}%"'
    return (f'<button type="button" class="{classes}" {attr} aria-haspopup="dialog" aria-controls="trend-guide">'
            f'<b class="tsym">{esc(symbol)}</b><span class="tdirx" data-dir>{direction}</span>'
            f'<span class="tbar"><i{style}></i></span>{score}</button>')


def trend_panel():
    free = {a.upper() for a in CFG.get("trend_free", [])}
    rows = [trend_row(a.upper(), free) for a in CFG.get("trend_assets", [])]
    samples = trend_row("EURUSD", free, ("down", 8)) + trend_row("XAUUSD", free, ("up", 4.5))
    return f'''<section class="trend" id="trend">
 <div class="sec-head">
  <div>
   <div class="eyebrow">Market context</div>
   <h2>Trend strength</h2>
   <p class="intro">A falling market can score just as high as a rising one. The arrow shows direction. The score measures strength from 0 to 10.</p>
  </div>
  <button type="button" class="more" data-guide aria-haspopup="dialog" aria-controls="trend-guide">How to read the score →</button>
 </div>
 <div class="trend-sample">
  <p>Sample scores · Not live data</p>
  <div class="tgrid">{samples}</div>
 </div>
 <div class="tgrid" data-trend>{"".join(rows)}</div>
 <button class="tmore" type="button" data-tmore>Show all {len(rows)} markets</button>
 <div class="tfoot"><p class="tnote"><span data-trend-upd></span>Daily scores for {" and ".join(sorted(free))} are free. Pro adds scores for the other markets.</p>
 <a class="more" href="/pro" data-cta="trend-unlock">Compare plans →</a></div>
</section>'''


def hero_panel(levels):
    free = [a.upper() for a in CFG.get("trend_free", [])]
    rows = "".join(trend_row(a, free) for a in free)
    L = next((x for x in levels if not x["locked"]), None)
    zone = ""
    if L:
        res = (f'<span class="hp-r"><b>{L["max_r"]:g}R</b> max reached</span>' if L["max_r"] is not None
               else f'<span class="hp-r">{chip(L["status"])}</span>')
        chart = img_tag(f'{L["url"]}/{L["chart"]}', f'{L["symbol"]} {L["tf"]} chart', L["chart_size"], cls="hp-chart")
        zone = (f'<div class="hp-zone"><div class="hp-ztop"><a href="{L["url"]}" data-slug="{L["slug"]}"><b>{esc(L["symbol"])}</b></a>'
                f'<span class="tf">{esc(L["tf"])}</span>{dir_tag(L)}</div>'
                f'<button type="button" class="zoomable" aria-label="Expand {esc(L["symbol"])} chart">{chart}<span class="zoom-hint">Expand chart</span></button><div class="hp-band {L["dir"]}"><span>{L["zone_word"].title()} zone</span><b>{L["bottom"]} – {L["top"]}</b></div>'
                f'<div class="hp-zfoot"><span>Invalidation <b>{L["inv"]}</b></span>{res}</div></div>')
    return (f'<div class="hero-panel" data-trend aria-label="Market preview">'
            f'<div class="hp-head"><span class="hp-dot"></span>Trend strength · Daily</div>{rows}'
            f'<div class="hp-head hp-head2">Latest zone{(" · " + nice_date(L["date"])) if L else ""}</div>{zone}</div>')


def how_section():
    steps = [("Mark the zone", "We check the daily chart first. We look for demand in an uptrend and supply in a downtrend."),
             ("Wait for a retest", "Tracking begins when price returns to the zone. Untouched zones expire after 10 trading days."),
             ("Measure the move", "We measure each four-hour close in R. One R is the distance from the reference price to invalidation.")]
    li = "".join(f'<li><i>0{n}</i><h3>{t}</h3><p>{d}</p></li>' for n, (t, d) in enumerate(steps, 1))
    return (f'<section class="how-home" id="how-it-works"><div class="sec-head reveal"><div><div class="eyebrow">How it works</div>'
            f'<h2>How we track a zone</h2></div></div><ol class="steps" data-stagger>{li}</ol>{checks_row()}</section>')


def chip(status):
    label, tip = STATUSES[status]
    return f'<span class="chip st-{status}" title="{esc(tip)}"><i></i>{label}</span>'


def dir_tag(L):
    arrow = "▲" if L["dir"] == "long" else "▼"
    return f'<span class="dir {L["dir"]}">{arrow} {L["dir"].title()}</span>'


def img_tag(src, alt, size, cls="", lazy=True):
    wh = f' width="{size[0]}" height="{size[1]}"' if size else ""
    ld = ' loading="lazy" decoding="async"' if lazy else ""
    src = urllib.parse.quote(src, safe="/:?=&%")
    return f'<img src="{esc(src)}" alt="{esc(alt)}"{wh}{ld}{(" class=" + chr(34) + cls + chr(34)) if cls else ""}>'


PRO_SUMMARY = "A Pro level. The zone and its invalidation are published for everyone when the setup closes."
LOCK_SVG = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" '
            'stroke-linejoin="round" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2.5"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/></svg>')


def r_text(L):
    """How far price moved from the zone, in R."""
    if L["max_r"] is None:
        return ""
    if L["status"] == "failed" and L["max_r"] < 1:
        return "invalidated · −1R"
    return f'reached {L["max_r"]:g}R'


def grade_tag(L):
    return f'<span class="grade g-{L["grade"].lower()}" title="Zone grade">{L["grade"]}</span>' if L["grade"] else ""


def card(L):
    draft = '<span class="draft-tag">Draft</span>' if L["draft"] else ""
    pro = '<span class="pro-tag">Pro</span>' if L["tier"] == "pro" else ""
    if L["locked"]:
        thumb = (f'<div class="thumb locked">{LOCK_SVG}<b>Pro level</b>'
                 f'<span>Zone and invalidation unlock for everyone when the setup closes.</span></div>')
        foot = f'<span>Zone <b class="lockd">{LOCK_SVG}Pro</b></span>'
    else:
        thumb = f'<div class="thumb">{img_tag(f'{L["url"]}/{L["thumb"]}', f'{L["symbol"]} {L["tf"]} chart', L["thumb_size"])}</div>'
        right = (f'<b class="big-r">{L["max_r"]:g}R</b>' if L["max_r"] is not None and L["status"] != "failed"
                 else f'Invalidation <b>{L["inv"]}</b>')
        foot = f'<span>Zone <b>{L["bottom"]} – {L["top"]}</b></span><span>{right}</span>'
    filter_group = "triggered" if L["status"] == "triggered" else GROUP[L["status"]]
    return f'''<a class="card{" is-locked" if L["locked"] else ""}" href="{L["url"]}" data-slug="{L["slug"]}" data-group="{filter_group}">
 <div class="card-top"><span class="sym">{esc(L["symbol"])}</span><span class="tf">{esc(L["tf"])}{(" · " + L["grade"]) if L["grade"] else ""}</span>{pro}{draft}{chip(L["status"])}</div>
 <div class="card-meta">{dir_tag(L)}<span>{nice_date(L["date"])}</span></div>
 {thumb}{('<p class="lead-t">' + L["lead"] + '</p>') if L["lead"] and not L["locked"] else ""}
 <div class="card-foot">{foot}</div>
</a>'''


def detail_locked(L, h):
    return f'''<article class="lv" data-slug="{L["slug"]}">
 <header class="lv-head">
  <div class="lv-kicker">{dir_tag(L)}<span>{L["zone_word"].title()} zone</span><span>Published {nice_date(L["date"], L["has_time"])}</span></div>
  <div class="lv-titlerow"><{h} class="lv-title">{esc(L["symbol"])} <b>{esc(L["tf"])}</b></{h}>{grade_tag(L)}<span class="pro-tag">Pro</span>{chip(L["status"])}</div>
 </header>
 <div class="lv-locked">{LOCK_SVG}
  <h3>This is a Pro level</h3>
  <p>While the setup is open, the zone, the invalidation and the chart are for Edge Levels Pro members. When it closes, the full analysis is published here for everyone, with how far price moved in R.</p>
  <a class="btn primary" href="/pro" data-cta="locked-level">Join the Pro waitlist</a>
 </div>
 <p class="lv-risk">Educational example of a method, not a trade instruction. Levels and outcomes are hypothetical and do not represent live trading results.</p>
</article>'''


def detail(L, standalone):
    h = "h1" if standalone else "h2"
    if L["locked"]:
        return detail_locked(L, h)
    abs_url = SITE + L["url"]
    checks = "".join(
        f'<li><svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3.5 8.5l3 3 6-7" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>{esc(label)}</li>'
        for _, label in CRITERIA)
    video = ""
    if L["yt"]:
        video = f'''<section class="lv-sec"><h3>The breakdown on YouTube</h3>
 <button class="yt-lite" data-yt="{L["yt"]}" data-level="{L["slug"]}" aria-label="Play the video breakdown">
  <img src="https://i.ytimg.com/vi/{L["yt"]}/hqdefault.jpg" alt="" loading="lazy">
  <span class="yt-play"><svg viewBox="0 0 68 48" aria-hidden="true"><rect width="68" height="48" rx="14" fill="#ED939E"/><path d="M27 15v18l16-9z" fill="#fff"/></svg></span>
 </button></section>'''
    after = ""
    if L["chart_after"]:
        after = f'''<section class="lv-sec"><h3>How it played out</h3>
 <figure class="lv-chart zoomable" tabindex="0" role="button" aria-label="Open the chart full screen">{img_tag(f'{L["url"]}/{L["chart_after"]}', f'{L["symbol"]} {L["tf"]} chart after the level played out', L["chart_after_size"])}</figure></section>'''
    log = [f'<li><time>{nice_date(L["date"], L["has_time"])}</time>{chip("active")}<span>Level published.</span></li>']
    for u in L["updates"]:
        log.append(f'<li><time>{nice_date(u["date"], u["has_time"])}</time>{chip(u["status"]) if u["status"] else ""}<span>{esc(u["note"])}</span></li>')
    label, tip = STATUSES[L["status"]]
    return f'''<article class="lv" data-slug="{L["slug"]}">
 <header class="lv-head">
  <div class="lv-kicker">{dir_tag(L)}<span>{L["zone_word"].title()} zone</span><span>Published {nice_date(L["date"], L["has_time"])}</span></div>
  <div class="lv-titlerow"><{h} class="lv-title">{esc(L["symbol"])} <b>{esc(L["tf"])}</b></{h}>{grade_tag(L)}{chip(L["status"])}</div>
  <p class="lv-summary">{esc(L["summary"])}</p>
 </header>
 <figure class="lv-chart zoomable" tabindex="0" role="button" aria-label="Open the chart full screen">{img_tag(f'{L["url"]}/{L["chart"]}', f'{L["symbol"]} {L["tf"]} {L["zone_word"]} zone chart', L["chart_size"], lazy=False)}<span class="zoom-hint"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M6.5 11.5a5 5 0 1 1 0-10 5 5 0 0 1 0 10zM10.2 10.2L14.5 14.5M4.5 6.5h4M6.5 4.5v4"/></svg>Expand chart</span></figure><p class="chart-credit">Chart: TradingView</p>
 <dl class="lv-nums">
  <div><dt>Zone</dt><dd>{L["bottom"]} – {L["top"]}</dd></div>
  <div><dt>Invalidation</dt><dd class="red">{L["inv"]}</dd></div>
  {(f'<div><dt>Original target</dt><dd>{L["target"]}</dd></div>') if L["target"] else (f'<div><dt>1R</dt><dd>{L["one_r"]}</dd></div>')}
  <div><dt>Max reached</dt><dd class="mint">{(f'{L["max_r"]:g}R') if L["max_r"] is not None else ("Not touched yet" if L["status"] == "active" else "Tracking")}</dd></div>
 </dl>
 <details class="r-detail">
  <summary>How we calculated 1R · {L["one_r"]}</summary>
  <p>Reference price <b>{L["entry"]}</b> · Invalidation <b>{L["inv"]}</b></p>
  <p>1R = |{L["entry"]} − {L["inv"]}| = <b>{L["one_r"]}</b> in price units.</p>
  <a class="more" href="/levels#one-r">Read the tracking rules →</a>
 </details>
 <p class="lv-status-note">{chip(L["status"])} {esc(tip)}{(' <b class="lead-t">' + L["lead"] + '.</b>') if L["lead"] else ""}</p>
 <section class="lv-sec"><h3>Setup criteria</h3><ul class="lv-checks">{checks}</ul></section>
 <section class="lv-sec lv-body"><h3>Market analysis</h3>{L["body"]}</section>
 {video}
 {after}
 <section class="lv-sec"><h3>Analysis history</h3><ol class="lv-log">{"".join(log)}</ol>
  <p class="lv-fine">The original analysis is preserved. Subsequent updates are listed here.</p></section>
 <div class="lv-share"><button class="btn ghost sm copy-link" data-url="{abs_url}" data-title="{esc(L["title"])}" data-level="{L["slug"]}"><svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true"><path d="M6.5 9.5l3-3M5 8l-1.5 1.5a2.5 2.5 0 0 0 3.5 3.5L8.5 11.5M11 8l1.5-1.5a2.5 2.5 0 0 0-3.5-3.5L7.5 4.5"/></svg><span>Copy link</span></button></div>
 <p class="lv-risk">Educational example of a method, not a trade instruction. Levels and outcomes are hypothetical and do not represent live trading results.</p>
</article>'''


def scoreboard(levels, link=True, note=False):
    closed = sum(1 for L in levels if L["status"] in ("worked", "failed") and not L["locked"])
    if not levels or closed < int(CFG.get("scoreboard_min_closed", 5)):
        if note:
            return (f'<p class="score-note">Tracking since <b>{esc(CFG.get("tracking_since", ""))}</b>. '
                    f'Summary statistics will be available after the first {int(CFG.get("scoreboard_min_closed", 5))} completed setups.</p>')
        return ""
    n = len(levels)
    c = {g: sum(1 for L in levels if GROUP[L["status"]] == g) for g in ("active", "worked", "failed")}
    return (f'<div class="score"><span class="sc"><b>{n}</b> level{"s" if n != 1 else ""} published</span>'
            f'<span class="sc st-active-t"><b>{c["active"]}</b> active</span>'
            f'<span class="sc st-worked-t"><b>{c["worked"]}</b> respected</span>'
            f'<span class="sc st-failed-t"><b>{c["failed"]}</b> invalidated</span>'
            + avg_r(levels)
            + (f'<a class="sc-link" href="/levels#how">Explore the methodology →</a>' if link else "") + '</div>'
            '<p class="score-note">Hypothetical setups for education, not live trades. Small samples can change quickly.</p>')


def avg_r(levels):
    rs = [L["max_r"] for L in levels if L["status"] in ("worked", "failed") and L["max_r"] is not None]
    return f'<span class="sc"><b>{sum(rs) / len(rs):.1f}R</b> average max reach</span>' if rs else ""


CHECK_TIPS = {
    "imbalance": "Price moved sharply away from the zone, leaving a visible imbalance.",
    "structure_break": "The move broke a previous swing high or low.",
    "fresh": "Price has yet to revisit the zone since the initial move.",
    "daily_aligned": "The setup aligns with the prevailing Daily trend.",
    "clear_invalidation": "A specific price level defines when the original analysis is no longer valid.",
}


def checks_row():
    items = "".join(
        f'<div class="ck"><i>0{n}</i><h3>{esc(label)}</h3><p>{esc(CHECK_TIPS[k])}</p></div>'
        for n, (k, label) in enumerate(CRITERIA, 1))
    controls = "".join(
        f'<button type="button" class="ctl" data-step="{step}" aria-label="{name} criterion">'
        f'<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="{path}"/></svg></button>'
        for step, name, path in [(-1, "Previous", "M10 3L5 8l5 5"), (1, "Next", "M6 3l5 5-5 5")])
    return (f'<div class="checks reveal" role="region" aria-label="Selection criteria">'
            f'<div class="checks-lead"><b>Selection criteria</b><div class="ck-nav">{controls}</div></div>'
            f'<div class="ck-window"><div class="checks-row">{items}</div></div>'
            f'<span class="sr" aria-live="polite" aria-atomic="true"></span>'
            f'<a class="sc-link" href="/levels#how">Explore the methodology →</a></div>')


def data_blob(levels):
    data = {L["slug"]: {"url": L["url"], "title": f'{L["title"]} · {nice_date(L["date"])} | Edge Levels',
                        "label": f'{L["symbol"]} {L["tf"]}', "status": L["status"], "statusLabel": STATUSES[L["status"]][0],
                        "html": detail(L, False)} for L in levels}
    return '<script type="application/json" id="level-data">' + json.dumps(data).replace("</", "<\\/") + "</script>"


def rss(levels):
    items = []
    for L in [l for l in levels if not l["draft"]][:30]:
        items.append(f"""  <item>
   <title>{esc(page_title(L))}</title>
   <link>{SITE}{L["url"]}</link>
   <guid isPermaLink="true">{SITE}{L["url"]}</guid>
   <pubDate>{L["date"]:%a, %d %b %Y %H:%M:00} +0000</pubDate>
   <description>{esc(PRO_SUMMARY if L["locked"] else L["summary"])}</description>
  </item>""")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
 <channel>
  <title>Edge Levels</title>
  <link>{SITE}/levels</link>
  <atom:link href="{SITE}/levels/feed.xml" rel="self" type="application/rss+xml"/>
  <description>Supply and demand levels marked before the move. Wins and losses stay up.</description>
  <language>en</language>
{chr(10).join(items)}
 </channel>
</rss>
"""


def weekly_email(levels, lessons=()):
    """The Sunday email: an email-safe HTML block (tables + inline styles) for Kit's HTML block."""
    now = dt.datetime.utcnow()
    since = now - dt.timedelta(days=7)
    fresh = [L for L in levels if L["date"] >= since and not L["locked"]]
    pro_new = sum(1 for L in levels if L["date"] >= since and L["locked"])
    moved = [L for L in levels if L not in fresh and any(u["date"] >= since for u in L["updates"])]
    utm = "?utm_source=newsletter&utm_medium=email&utm_campaign=weekly-" + now.strftime("%Y-%m-%d")
    names = ", ".join(dict.fromkeys(L["symbol"] for L in fresh)) or "no new zones"
    subject = f"This week's levels: {names}"
    pre = (f"{len(fresh)} new level{'s' if len(fresh) != 1 else ''}"
           + (f" + how {len(moved)} from before played out" if moved else "") + ". Zones, invalidation and the reasoning.")
    F = "font-family:'DM Sans',Arial,Helvetica,sans-serif"
    H = "font-family:Manrope,'DM Sans',Arial,Helvetica,sans-serif"
    INK, MUTED, LINE = "#1d2733", "#6b7785", "#e3e9ef"
    PILL = {"worked": ("#e3f7f0", "#0f7a5c"), "failed": ("#fce9ec", "#b4404f"),
            "triggered": ("#e6f1fa", "#2b6f9e"), "active": ("#efebfb", "#6a55b8"),
            "cancelled": ("#eef1f4", "#5b6773"), "expired": ("#eef1f4", "#5b6773")}

    def pill(txt, bg, fg):
        return (f'<span style="display:inline-block;padding:4px 10px;border-radius:999px;background:{bg};color:{fg};'
                f'{H};font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase">{txt}</span>')

    def button(txt, href):
        return (f'<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>'
                f'<td style="border-radius:10px;background:#090E17">'
                f'<a href="{href}" style="display:inline-block;padding:12px 20px;{H};font-size:14px;font-weight:700;'
                f'color:#82DCC1;text-decoration:none;border-radius:10px">{txt}</a></td></tr></table>')

    def stat(label, value, color=INK, right=True, top=False):
        bd = (f"border-right:1px solid {LINE};" if right else "") + (f"border-top:1px solid {LINE};" if top else "")
        return (f'<td width="50%" valign="top" style="padding:10px 12px;{bd}">'
                f'<div style="{H};font-size:10px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:{MUTED}">{label}</div>'
                f'<div style="{F};font-size:15px;font-weight:700;color:{color};margin-top:4px">{value}</div></td>')

    h, t = [], []
    date_txt = (now + dt.timedelta(days=(6 - now.weekday()) % 7)).strftime("%B %-d")
    h.append(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;margin:0 auto">')
    # header band
    h.append(f'<tr><td style="background:#090E17;border-radius:14px;padding:22px 24px">'
             f'<a href="{SITE}/{utm}" style="text-decoration:none"><img src="{SITE}/assets/email-logo.png" width="148" height="32" '
             f'alt="Edge Levels" style="display:block;width:148px;height:32px;border:0"></a>'
             f'<div style="{H};font-size:11px;font-weight:700;letter-spacing:.14em;text-transform:uppercase;color:#82DCC1;margin-top:18px">'
             f'Week of {date_txt}</div>'
             f'<div style="{H};font-size:24px;line-height:1.25;font-weight:700;color:#EDF3F8;margin-top:6px">'
             f'This week\'s levels.</div>'
             f'<div style="{F};font-size:15px;line-height:1.55;color:#A9B6C6;margin-top:6px">'
             f'Every zone meets the five setup criteria. We track how far price moves from each one, in R.</div>'
             f'</td></tr>')
    t.append("Hi,\n\nHere are this week's Edge Levels. Every zone meets the five setup criteria. We track how far price moves from each one, in R.\n")
    if fresh:
        t.append("NEW THIS WEEK\n")
        for L in fresh:
            link = SITE + L["url"] + utm
            long_ = L["dir"] == "long"
            bg, fg = ("#e3f7f0", "#0f7a5c") if long_ else ("#fce9ec", "#b4404f")
            arrow = "▲" if long_ else "▼"
            h.append(f'<tr><td style="padding-top:18px">'
                     f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
                     f'style="border:1px solid {LINE};border-radius:14px;border-collapse:separate;overflow:hidden">'
                     f'<tr><td style="padding:16px 18px 12px">'
                     f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>'
                     f'<td style="{H};font-size:19px;font-weight:700;color:#0d1420">{esc(L["symbol"])} '
                     f'<span style="{F};font-size:13px;font-weight:700;color:{MUTED}">&nbsp;{esc(L["tf"])} · {L["zone_word"]}</span></td>'
                     f'<td align="right">{pill(arrow + " " + L["dir"].title(), bg, fg)}</td></tr></table></td></tr>'
                     f'<tr><td style="padding:0 18px"><a href="{link}"><img src="{SITE}{L["url"]}/{L["chart"]}" '
                     f'alt="{esc(L["symbol"])} {esc(L["tf"])} chart" width="562" style="display:block;width:100%;max-width:562px;height:auto;border:0;border-radius:10px"></a></td></tr>'
                     f'<tr><td style="padding:14px 18px 0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
                     f'style="border:1px solid {LINE};border-radius:10px;border-collapse:separate"><tr>'
                     + stat("Zone", f'{L["bottom"]} – {L["top"]}') + stat("Invalidation", L["inv"], right=False) + '</tr><tr>'
                     + stat("1R", L["one_r"], top=True) + stat("Grade", L["grade"] or "–", "#0f7a5c", right=False, top=True)
                     + f'</tr></table></td></tr>'
                     f'<tr><td style="padding:14px 18px 0;{F};font-size:15px;line-height:1.6;color:{INK}">{esc(L["summary"])}</td></tr>'
                     f'<tr><td style="padding:14px 18px 18px">{button("Read the reasoning →", link)}</td></tr>'
                     f'</table></td></tr>')
            t.append(f"{arrow} {L['symbol']} {L['tf']} · {L['dir'].title()} ({L['zone_word']})\n"
                     f"Zone {L['bottom']} – {L['top']} · Invalidation {L['inv']}\n"
                     f"{L['summary']}\nRead the reasoning: {link}\n")
    if moved:
        h.append(f'<tr><td style="padding-top:26px;{H};font-size:18px;font-weight:700;color:#0d1420">How earlier levels played out</td></tr>'
                 f'<tr><td style="padding-top:8px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">')
        t.append("HOW EARLIER LEVELS PLAYED OUT\n")
        for L in moved:
            u = [x for x in L["updates"] if x["date"] >= since][-1]
            key = u["status"] or L["status"]
            st = STATUSES[key][0]
            link = SITE + L["url"] + utm
            bg, fg = PILL.get(key, PILL["cancelled"])
            h.append(f'<tr><td style="padding:12px 0;border-bottom:1px solid {LINE};{F};font-size:15px;line-height:1.5;color:{INK}">'
                     f'{pill(st, bg, fg)}&nbsp; <strong>{esc(L["symbol"])} {esc(L["tf"])}</strong> {esc(u["note"])} '
                     f'<a href="{link}" style="color:#0f9f77;font-weight:700;text-decoration:none">See it →</a></td></tr>')
            t.append(f"- {L['symbol']} {L['tf']}: {st}. {u['note']} {link}")
        h.append('</table></td></tr>')
    new_lessons = [X for X in lessons if X["date"] >= since]
    for X in new_lessons:
        link = SITE + X["url"] + utm
        h.append(f'<tr><td style="padding-top:26px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
                 f'style="border:1px solid {LINE};border-radius:14px;border-collapse:separate;background:#f6faf8"><tr>'
                 f'<td style="padding:16px 18px"><div style="{H};font-size:11px;font-weight:700;letter-spacing:.14em;'
                 f'text-transform:uppercase;color:#0f7a5c">New lesson · {esc(X["topic"])}</div>'
                 f'<div style="{H};font-size:18px;font-weight:700;color:#0d1420;margin-top:6px">{esc(X["title"])}</div>'
                 f'<div style="{F};font-size:15px;line-height:1.55;color:{INK};margin-top:6px">{esc(X["summary"])}</div>'
                 f'<div style="padding-top:12px">{button(("Watch the lesson" if X["yt"] else "Read the lesson") + " →", link)}</div>'
                 f'</td></tr></table></td></tr>')
        t.append(f"\nNEW LESSON ({X['topic']}): {X['title']}\n{X['summary']}\n{link}")
    if not fresh and not moved:
        h.append(f'<tr><td style="padding-top:18px;{F};font-size:15px;color:{MUTED}"><em>No levels in the last 7 days yet. '
                 f'Publish this week\'s levels, then reload this page.</em></td></tr>')
    h.append(f'<tr><td style="padding-top:26px;{F};font-size:15px;color:{INK}">All levels, wins and losses: '
             f'<a href="{SITE}/levels{utm}" style="color:#0f9f77;font-weight:700;text-decoration:none">edgelevels.com/levels</a></td></tr>'
             f'<tr><td style="padding-top:18px;{F};font-size:12px;line-height:1.5;color:{MUTED}">Educational content only. '
             f'Not a recommendation to buy or sell. Trading leveraged products carries a high risk of loss.</td></tr></table>')
    t.append(f"\nAll levels, wins and losses: {SITE}/levels{utm}\n\nEducational content only. Not a recommendation to buy or sell. Trading leveraged products carries a high risk of loss.")
    return subject, pre, "".join(h), "\n".join(t), len(fresh), len(moved)


def page_title(L):
    return f'{L["title"]} · {nice_date(L["date"])} | Edge Levels'


# ---------------------------------------------------------------- build

# ---------------------------------------------------------------- lessons
def lfail(folder, msg):
    errors.append(f"  content/lessons/{folder}/index.md: {msg}")


def slugify(v):
    return re.sub(r"[^a-z0-9]+", "-", str(v).lower()).strip("-")


def load_lesson(folder):
    folder_path = os.path.join(LESSONS, folder)
    raw = read(os.path.join(folder_path, "index.md")).lstrip("﻿")
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", raw, re.S)
    if not m:
        lfail(folder, "missing the --- header block at the top")
        return None
    try:
        fm = yaml.load(m.group(1), Loader=yaml.BaseLoader) or {}
    except yaml.YAMLError as e:
        lfail(folder, f"header is not valid (check indentation and colons): {e}")
        return None
    draft = truthy(fm.get("draft", "false"))  # drafts get an unlisted preview page, nothing else
    n_err = len(errors)
    for key in ("title", "summary", "published", "topic"):
        if not str(fm.get(key) or "").strip():
            lfail(folder, f'missing "{key}"')
    if len(errors) > n_err:
        return None
    X = {"folder": folder, "draft": draft}
    X["title"] = str(fm["title"]).strip()
    X["summary"] = " ".join(str(fm["summary"]).split())
    if len(X["summary"]) > 240:
        lfail(folder, f'"summary" is {len(X["summary"])} characters; keep it under 220')
    d = parse_date(fm["published"])
    if not d:
        lfail(folder, f'"published" not understood: {fm["published"]} (use 2026-12-14 08:00)')
        return None
    X["date"], X["has_time"] = d
    X["topic"] = str(fm["topic"]).strip()
    X["topic"] = TOPIC_ALIASES.get(X["topic"], X["topic"])
    if X["topic"] not in TOPICS:
        lfail(folder, f'"topic" must be one of: {", ".join(TOPICS)}')
    num_raw = str(fm.get("number") or "").strip()
    X["number"] = int(num_raw) if num_raw.isdigit() else None
    if num_raw and X["number"] is None:
        lfail(folder, '"number" should be a whole number, e.g. 3')
    X["yt"] = youtube_id(fm.get("youtube"))
    if fm.get("youtube") and not X["yt"]:
        lfail(folder, f'"youtube" not recognised: {fm.get("youtube")} (paste the video link or its 11-character id)')
    X["slug"] = slugify(fm.get("slug") or X["title"]) or slugify(folder)
    X["url"] = f'/lessons/{X["slug"]}'
    body_md = m.group(2).strip()
    words = len(re.findall(r"\w+", body_md))
    mins = str(fm.get("minutes") or "").strip()
    X["minutes"] = int(mins) if mins.isdigit() else max(1, round(words / 220))
    X["time_label"] = f'{X["minutes"]} min ' + ("watch" if X["yt"] and words < 120 else "read")
    body = markdown.markdown(unescape_md(body_md), extensions=["extra", "sane_lists"])
    # images inside the text: make relative paths absolute (pages are served without a trailing slash)
    body = re.sub(r'(<img[^>]*\ssrc=")(?!https?:|/|data:)(?:\./)?([^"]+)"',
                  lambda mm: f'{mm.group(1)}{X["url"]}/{mm.group(2)}" loading="lazy" decoding="async"', body)
    # images on their own line become zoomable figures with a caption (the alt text)
    def figure(mm):
        tag = mm.group(1)
        alt = re.search(r'alt="([^"]*)"', tag)
        cap = f"<figcaption>{alt.group(1)}</figcaption>" if alt and alt.group(1) else ""
        return (f'<figure class="lfig zoomable" tabindex="0" role="button" aria-label="Open the image full screen">{tag}'
                f'<span class="zoom-hint"><svg viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" '
                f'stroke-linecap="round"><path d="M6.5 11.5a5 5 0 1 1 0-10 5 5 0 0 1 0 10zM10.2 10.2L14.5 14.5M4.5 6.5h4M6.5 4.5v4"/>'
                f'</svg>Expand</span>{cap}</figure>')
    body = re.sub(r"<p>\s*(<img[^>]*>)\s*</p>", figure, body)
    X["body"] = body
    cover = str(fm.get("cover") or "").strip().removeprefix("./")
    if cover and not os.path.isfile(os.path.join(folder_path, cover)):
        lfail(folder, f'cover image "{cover}" not found in the folder')
        cover = ""
    X["cover"] = cover
    X["files"] = [n for n in os.listdir(folder_path) if n != "index.md" and not n.startswith(".")
                  and os.path.isfile(os.path.join(folder_path, n))]
    X["cleaned"] = {}
    for n in X["files"]:
        if n.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
            with open(os.path.join(folder_path, n), "rb") as fh:
                data, done = tv_clean(fh.read())
            if done:
                X["cleaned"][n] = data
    X["cover_size"] = None
    if cover:
        X["cover_size"] = (img_size(BytesIO(X["cleaned"][cover])) if cover in X["cleaned"]
                           else img_size(os.path.join(folder_path, cover)))
    return X


def lesson_art(X):
    """Branded placeholder when a lesson has no cover and no video."""
    n = f'{X["number"]:02d}' if X["number"] else ""
    return ('<svg class="lart" viewBox="0 0 320 180" aria-hidden="true">'
            '<rect width="320" height="180" fill="#141d2a"/>'
            '<rect x="0" y="70" width="320" height="26" fill="rgba(130,220,193,.10)"/>'
            '<path d="M0 70H320M0 96H320" stroke="rgba(130,220,193,.45)" stroke-dasharray="6 6"/>'
            '<rect x="0" y="126" width="320" height="22" fill="rgba(237,147,158,.08)"/>'
            '<path d="M0 126H320M0 148H320" stroke="rgba(237,147,158,.35)" stroke-dasharray="6 6"/>'
            f'<text x="22" y="54" font-family="Manrope, system-ui, sans-serif" font-weight="800" font-size="38" fill="#EDF3F8">{esc(n)}</text>'
            f'<text x="24" y="168" font-family="Manrope, system-ui, sans-serif" font-weight="700" font-size="11" letter-spacing="2" fill="#82DCC1">{esc(X["topic"].upper())}</text>'
            '</svg>')


PLAY_SVG = ('<svg viewBox="0 0 68 48" aria-hidden="true"><rect width="68" height="48" rx="14" fill="#ED939E"/>'
            '<path d="M27 15v18l16-9z" fill="#fff"/></svg>')


def lesson_media(X):
    if X["cover"]:
        return img_tag(f'{X["url"]}/{X["cover"]}', "", X["cover_size"])
    if X["yt"]:
        return f'<img src="https://i.ytimg.com/vi/{X["yt"]}/hqdefault.jpg" alt="" loading="lazy" decoding="async">'
    return lesson_art(X)


def lesson_card(X):
    draft = '<span class="draft-tag">Draft</span>' if X["draft"] else ""
    num = f'<span class="lnum">Lesson {X["number"]}</span>' if X["number"] else ""
    play = f'<span class="lplay">{PLAY_SVG}</span>' if X["yt"] else ""
    return (f'<a class="card lcard" href="{X["url"]}" data-group="{slugify(X["topic"])}">'
            f'<div class="lthumb">{lesson_media(X)}{play}</div>'
            f'<div class="card-meta"><span class="lmeta"><span class="ltopic">{esc(X["topic"])}</span>{num}{draft}</span>'
            f'<span>{X["time_label"]}</span></div>'
            f'<h3>{esc(X["title"])}</h3><p>{esc(X["summary"])}</p></a>')


def lesson_page(X, prev, nxt):
    kick = [f'<span class="ltopic">{esc(X["topic"])}</span>']
    if X["number"]:
        kick.append(f'<span>Lesson {X["number"]}</span>')
    kick += [f'<span>{X["time_label"]}</span>', f'<span>{nice_date(X["date"])}</span>']
    media = ""
    if X["yt"]:
        yt = X["yt"]
        media = (f'<button class="yt-lite lvideo" data-yt="{yt}" data-level="lesson:{X["slug"]}" aria-label="Play the lesson video">'
                 f'<img src="https://i.ytimg.com/vi/{yt}/maxresdefault.jpg" alt="" '
                 f'onerror="this.onerror=null;this.src=\'https://i.ytimg.com/vi/{yt}/hqdefault.jpg\'">'
                 f'<span class="yt-play">{PLAY_SVG}</span></button>')
    elif X["cover"] and f'/{X["cover"]}"' not in X["body"]:  # skip the hero if the cover also appears in the text
        media = f'<figure class="lcover">{img_tag(X["url"] + "/" + X["cover"], "", X["cover_size"], lazy=False)}</figure>'
    pn = ""
    if prev or nxt:
        pn = '<nav class="lpn" aria-label="More lessons">'
        pn += (f'<a class="lpn-prev" href="{prev["url"]}"><small>← Previous</small><b>{esc(prev["title"])}</b></a>'
               if prev else "<span></span>")
        pn += (f'<a class="lpn-next" href="{nxt["url"]}"><small>Next →</small><b>{esc(nxt["title"])}</b></a>'
               if nxt else "<span></span>")
        pn += "</nav>"
    abs_url = SITE + X["url"]
    share = ('<div class="lv-share"><button class="btn ghost sm copy-link" '
             f'data-url="{abs_url}" data-title="{esc(X["title"])}" data-level="lesson:{X["slug"]}">'
             '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" '
             'stroke-linecap="round" aria-hidden="true"><path d="M6.5 9.5l3-3M5 8l-1.5 1.5a2.5 2.5 0 0 0 3.5 3.5L8.5 11.5'
             'M11 8l1.5-1.5a2.5 2.5 0 0 0-3.5-3.5L7.5 4.5"/></svg><span>Copy link</span></button></div>')
    return (f'<article class="lesson"><header class="lesson-head"><div class="lv-kicker">{"".join(kick)}</div>'
            f'<h1 class="lesson-title">{esc(X["title"])}</h1><p class="lesson-lead">{esc(X["summary"])}</p></header>'
            f'{media}<div class="lesson-body">{X["body"]}</div>{share}{pn}'
            '<p class="lv-risk">Educational content about a trading method. Not financial advice or a recommendation to buy or sell.</p>'
            '</article>')


def load_lessons():
    if not os.path.isdir(LESSONS):
        return []
    out, seen = [], {}
    for folder in sorted(os.listdir(LESSONS)):
        if folder.startswith(("_", ".")) or not os.path.isfile(os.path.join(LESSONS, folder, "index.md")):
            continue
        X = load_lesson(folder)
        if not X:
            continue
        if X["slug"] in seen:
            lfail(folder, f'same link as "{seen[X["slug"]]}" ({X["url"]}). Add a different "slug:"')
            continue
        seen[X["slug"]] = folder
        out.append(X)
    # course order: numbered lessons first (1, 2, 3...), then the rest newest first
    out.sort(key=lambda X: (0, X["number"], 0) if X["number"] else (1, 0, -X["date"].timestamp()))
    return out


def build_lessons(all_lessons, og_default):
    lessons = [X for X in all_lessons if not X["draft"] or PREVIEW]
    LESSONS_LIVE[0] = len(lessons)
    tpl = read(os.path.join(SRC, "lessons.html"))
    topics = [t for t in TOPICS if any(X["topic"] == t for X in lessons)]
    filters = ""
    if len(topics) > 1:
        filters = ('<div class="filters" role="group" aria-label="Filter lessons" data-filter-for="lgrid">'
                   '<button class="fchip on" data-filter="all">All</button>'
                   + "".join(f'<button class="fchip" data-filter="{slugify(t)}">{esc(t)}</button>' for t in topics)
                   + '</div>')
    empty = ('<div class="card empty"><h3>The first lesson is on its way.</h3>'
             '<p>Short lessons on the full method, from marking a zone to managing the trade. '
             'The email list hears first when they go up.</p></div>')
    pg = tpl.replace("{{HEAD}}", head("Lessons: supply and demand, the trend and risk | Edge Levels",
                                      "Short lessons on trading supply and demand zones with the trend: how to mark a zone, "
                                      "what makes it worth trading and how to manage the risk.",
                                      SITE + "/lessons", og_default))
    pg = (pg.replace("{{FILTERS}}", filters)
          .replace("{{LESSON_CARDS}}", "".join(lesson_card(X) for X in lessons) if lessons else empty))
    write("lessons/index.html", chrome(pg))

    tpl = read(os.path.join(SRC, "lesson.html"))
    for X in all_lessons:
        listed = X in lessons
        i = lessons.index(X) if listed else -1
        prev = lessons[i - 1] if listed and i > 0 else None
        nxt = lessons[i + 1] if listed and i + 1 < len(lessons) else None
        image = (SITE + X["url"] + "/" + X["cover"]) if X["cover"] else (
            f'https://i.ytimg.com/vi/{X["yt"]}/hqdefault.jpg' if X["yt"] else og_default)
        ld = {"@context": "https://schema.org", "@type": "Article", "headline": X["title"],
              "description": X["summary"], "datePublished": X["date"].strftime("%Y-%m-%dT%H:%M:00Z"),
              "image": image, "url": SITE + X["url"], "articleSection": X["topic"],
              "author": {"@type": "Organization", "name": "Edge Levels", "url": SITE},
              "publisher": {"@type": "Organization", "name": "Edge Levels", "url": SITE}}
        blocks = [ld]
        if X["yt"]:
            blocks.append({"@context": "https://schema.org", "@type": "VideoObject", "name": X["title"],
                           "description": X["summary"], "uploadDate": X["date"].strftime("%Y-%m-%dT%H:%M:00Z"),
                           "thumbnailUrl": f'https://i.ytimg.com/vi/{X["yt"]}/hqdefault.jpg',
                           "embedUrl": f'https://www.youtube.com/embed/{X["yt"]}'})
        extra = "".join('<script type="application/ld+json">' + json.dumps(b).replace("</", "<\\/") + "</script>"
                        for b in blocks) + ('<meta name="robots" content="noindex">' if X["draft"] else "")
        others = [o for o in lessons if o is not X and o is not prev and o is not nxt][:3]
        p = tpl.replace("{{HEAD}}", head(f'{X["title"]} | Edge Levels lessons', X["summary"], SITE + X["url"],
                                         image, "article", extra))
        page_html = lesson_page(X, prev, nxt)
        if X["draft"]:
            page_html = ('<div class="draft-banner"><b>Draft preview.</b> Only people with this link can see it. '
                         'It is not listed on the site, in the sitemap or in the email. Untick "Draft" in the admin to publish.</div>'
                         + page_html)
        p = (p.replace("{{LESSON}}", page_html).replace("{{CRUMB}}", esc(X["title"]))
             .replace("{{MORE}}", ('<section class="more-levels"><div class="eyebrow">More lessons</div><div class="grid lgrid">'
                                   + "".join(lesson_card(o) for o in others)
                                   + '</div><a class="more" href="/lessons">All lessons →</a></section>') if others else ""))
        write(f'lessons/{X["slug"]}/index.html', chrome(p))
        for name in X["files"]:
            dst = os.path.join(OUT, "lessons", X["slug"], name)
            if name in X["cleaned"]:
                with open(dst, "wb") as f:
                    f.write(X["cleaned"][name])
            else:
                shutil.copy2(os.path.join(LESSONS, X["folder"], name), dst)


def main():
    if not os.path.isdir(CONTENT):
        os.makedirs(CONTENT)
    levels, seen = [], {}
    for folder in sorted(os.listdir(CONTENT)):
        if folder.startswith(("_", ".")) or not os.path.isfile(os.path.join(CONTENT, folder, "index.md")):
            continue
        L = load_level(folder)
        if not L:
            continue
        if L["slug"] in seen:
            fail(folder, f'same link as "{seen[L["slug"]]}" ({L["url"]}). Add a different "slug:"')
            continue
        seen[L["slug"]] = folder
        levels.append(L)
    all_lessons = load_lessons()
    lessons = [X for X in all_lessons if not X["draft"] or PREVIEW]
    LESSONS_LIVE[0] = len(lessons)

    if errors:
        print("\nBUILD STOPPED: fix these and upload again (the live site was not changed):\n", file=sys.stderr)
        print("\n".join(errors), file=sys.stderr)
        sys.exit(1)

    levels.sort(key=lambda L: L["date"], reverse=True)

    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    shutil.copytree(os.path.join(SRC, "assets"), os.path.join(OUT, "assets"))
    for name in os.listdir(SRC):
        p = os.path.join(SRC, name)
        if os.path.isfile(p) and not name.endswith(".html"):
            shutil.copy2(p, OUT)
    if os.path.isdir(os.path.join(SRC, "files")):
        shutil.copytree(os.path.join(SRC, "files"), os.path.join(OUT, "files"))
    if os.path.isdir(os.path.join(SRC, "admin")):
        shutil.copytree(os.path.join(SRC, "admin"), os.path.join(OUT, "admin"))

    og_default = SITE + "/og-image.png"
    empty = partial("empty.html")

    # home
    latest = levels[: int(CFG.get("home_latest_count", 12))]
    home = read(os.path.join(SRC, "index.html"))
    site_ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": "Edge Levels",
                "alternateName": ["EdgeLevels", "edgelevels.com"], "url": SITE + "/"},
               {"@context": "https://schema.org", "@type": "Organization", "name": "Edge Levels",
                "url": SITE + "/", "logo": SITE + "/favicon-180.png",
                "sameAs": ["https://www.youtube.com/@EdgeLevels"]}]
    site_extra = "".join('<script type="application/ld+json">' + json.dumps(b).replace("</", "<\\/") + "</script>"
                         for b in site_ld)
    home = home.replace("{{HEAD}}", head("Edge Levels — Weekly Forex Supply & Demand Levels",
                                         "Browse weekly supply and demand zones for forex, indices and gold. Each chart includes our reasoning, the invalidation price and dated updates.",
                                         SITE + "/", og_default, "website", site_extra))
    home = home.replace("{{SCOREBOARD}}", scoreboard(levels, link=False))
    home = home.replace("{{CARDS}}", "".join(card(L) for L in latest) if latest else empty)
    home = home.replace("{{HAS_LEVELS}}", "has-levels" if latest else "no-levels")
    home = home.replace("{{LEVEL_DATA}}", data_blob(latest))
    home = home.replace("{{TREND}}", trend_panel())
    home = home.replace("{{HERO_PANEL}}", hero_panel(levels)).replace("{{HOW}}", how_section())
    home = home.replace("{{EMAIL_PREVIEW}}", email_preview(levels))
    home = home.replace("{{VIDEOS}}", videos_html(youtube_videos()))
    recent = sorted(lessons, key=lambda X: X["date"], reverse=True)[:3]
    home = home.replace("{{LATEST_LESSONS}}", "".join(lesson_card(X) for X in recent))
    home = home.replace("{{HAS_LESSONS}}", "" if recent else "hidden")
    write("index.html", chrome(home))

    # archive
    arch = read(os.path.join(SRC, "levels.html"))
    arch = arch.replace("{{HEAD}}", head("Supply and Demand Levels — Forex, Indices and Gold | Edge Levels",
                                         "Current and historical supply and demand setups across forex, indices and gold, each with a chart, the reasoning and the conditions that would invalidate it.",
                                         SITE + "/levels", og_default))
    arch = arch.replace("{{SCOREBOARD}}", scoreboard(levels, note=True))
    arch = arch.replace("{{CARDS}}", "".join(card(L) for L in levels) if levels else empty)
    arch = arch.replace("{{STATUS_LIST}}", "".join(
        f'<li>{chip(k)}<span>{esc(v[1])}</span></li>' for k, v in STATUSES.items()))
    arch = arch.replace("{{HAS_LEVELS}}", "has-levels" if levels else "no-levels")
    arch = arch.replace("{{LEVEL_DATA}}", data_blob(levels))
    write("levels/index.html", chrome(arch))

    # level pages
    tpl = read(os.path.join(SRC, "level.html"))
    for L in levels:
        others = [o for o in levels if o is not L][:3]
        ld = {"@context": "https://schema.org", "@type": "Article", "headline": page_title(L),
              "description": L["summary"], "datePublished": L["date"].strftime("%Y-%m-%dT%H:%M:00Z"),
              "image": (og_default if L["locked"] else SITE + L["url"] + "/" + L["chart"]), "url": SITE + L["url"],
              "author": {"@type": "Organization", "name": "Edge Levels", "url": SITE},
              "publisher": {"@type": "Organization", "name": "Edge Levels", "url": SITE}}
        if L["updates"]:
            ld["dateModified"] = L["updates"][-1]["date"].strftime("%Y-%m-%dT%H:%M:00Z")
        extra = ('<script type="application/ld+json">' + json.dumps(ld).replace("</", "<\\/") + "</script>"
                 + ('<meta name="robots" content="noindex">' if L["draft"] else ""))
        desc = PRO_SUMMARY if L["locked"] else L["summary"]
        if L["locked"]:
            ld["description"] = desc
        p = tpl.replace("{{HEAD}}", head(page_title(L), desc, SITE + L["url"],
                                         og_default if L["locked"] else SITE + L["url"] + "/" + L["chart"], "article", extra))
        p = p.replace("{{DETAIL}}", detail(L, True)).replace("{{SLUG}}", L["slug"]).replace("{{CRUMB}}", esc(f'{L["symbol"]} {L["tf"]}'))
        p = p.replace("{{MORE}}", ('<section class="more-levels"><div class="eyebrow">Related levels</div><div class="grid" data-stagger>'
                                   + "".join(card(o) for o in others) + '</div><a class="more" href="/levels">See all levels →</a></section>')
                      if others else "")
        p = p.replace("{{LEVEL_DATA}}", data_blob(others))
        write(f'levels/{L["slug"]}/index.html', chrome(p))
        for name in ([] if L["locked"] else L["files"]):
            dst = os.path.join(OUT, "levels", L["slug"], name)
            if name in L["cleaned"]:
                with open(dst, "wb") as f:
                    f.write(L["cleaned"][name])
            else:
                shutil.copy2(os.path.join(CONTENT, L["folder"], name), dst)
        if L["download"] and not L["locked"]:
            with open(os.path.join(OUT, "levels", L["slug"], L["download"][0]), "wb") as f:
                f.write(L["download"][1])

    # lessons
    build_lessons(all_lessons, og_default)

    # pro
    pr = read(os.path.join(SRC, "pro.html")).replace("{{HEAD}}", head("Edge Levels Pro — Live Zone Alerts and Trend Dashboard",
        "Compare the free watchlist with the planned Pro alerts, zone grades and trend dashboard. Join the waitlist for launch updates.",
        SITE + "/pro", og_default))
    pr = pr.replace("{{STATUS_LIST}}", "")
    write("pro/index.html", chrome(pr))

    # Follow the actual lesson URL even if the editor changes its title.
    case_url = next((x["url"] for x in lessons if x["folder"] == "trend-first-daily-picks-the-side"), "/levels#how")
    about = read(os.path.join(SRC, "about.html")).replace("{{HEAD}}", head("About Edge Levels | How we build our watchlist",
        "Why we skipped a EURJPY supply zone and how we choose the charts for Sunday’s watchlist.", SITE + "/about", og_default))
    write("about/index.html", chrome(about.replace("{{TREND_LESSON}}", esc(case_url))))

    # privacy
    pv = read(os.path.join(SRC, "privacy.html")).replace("{{HEAD}}", head("Privacy Policy | Edge Levels",
        "How Edge Levels handles your email address and site statistics.", SITE + "/privacy", og_default))
    pv = pv.replace("{{UPDATED}}", nice_date(dt.datetime.utcnow()))
    write("privacy/index.html", chrome(pv))

    # thank-you page after the email is confirmed (Kit redirects here)
    wl = read(os.path.join(SRC, "welcome.html")).replace("{{HEAD}}", head("You're in | Edge Levels",
        "Your Edge Level checklist.", SITE + "/welcome", og_default, extra='<meta name="robots" content="noindex">'))
    write("welcome/index.html", chrome(wl))

    # rss
    write("levels/feed.xml", rss(levels))

    # weekly email draft (unlisted, not indexed)
    subj, pre, html_body, text_body, n_new, n_moved = weekly_email(levels, lessons)
    em = read(os.path.join(SRC, "email.html")).replace("{{HEAD}}", head("Weekly email draft | Edge Levels", "Draft",
        SITE + "/email/", og_default, extra='<meta name="robots" content="noindex,nofollow">'))
    em = (em.replace("{{SUBJECT}}", esc(subj)).replace("{{PREHEADER}}", esc(pre)).replace("{{EMAIL_HTML}}", html_body)
          .replace("{{EMAIL_TEXT}}", esc(text_body)).replace("{{COUNTS}}", f"{n_new} new · {n_moved} updated")
          .replace("{{BUILT}}", nice_date(dt.datetime.utcnow(), True)))
    write("email/index.html", chrome(em))

    # 404
    nf = read(os.path.join(SRC, "404.html")).replace("{{HEAD}}", head("Page not found | Edge Levels",
                                                                       "This page doesn't exist.", SITE + "/", og_default,
                                                                       extra='<meta name="robots" content="noindex">'))
    write("404.html", chrome(nf))

    # sitemap + robots
    today = dt.date.today().isoformat()
    urls = [(SITE + "/", today), (SITE + "/levels", today), (SITE + "/pro", today), (SITE + "/about", today), (SITE + "/privacy", today)]
    urls += [(SITE + L["url"], (L["updates"][-1]["date"] if L["updates"] else L["date"]).date().isoformat())
             for L in levels if not L["draft"]]
    if lessons:
        urls.append((SITE + "/lessons", today))
        urls += [(SITE + X["url"], X["date"].date().isoformat()) for X in lessons if not X["draft"]]
    write("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
          + "".join(f"  <url><loc>{esc(u)}</loc><lastmod>{d}</lastmod></url>\n" for u, d in urls) + "</urlset>\n")
    write("robots.txt", f"User-agent: *\nAllow: /\nDisallow: /admin/\nDisallow: /email/\n\nSitemap: {SITE}/sitemap.xml\n")

    drafts = sum(1 for L in levels if L["draft"])
    print(f"Built {len(levels)} level(s){f' ({drafts} draft, preview mode)' if drafts else ''} and {len(lessons)} lesson(s) -> public/")
    if not CFG.get("kit_form_action"):
        print("Note: kit_form_action is empty in config.json, so the email forms are not connected yet.")
    elif not re.match(r"^https://[a-z0-9.-]+/forms/\d+/subscriptions/?$", CFG["kit_form_action"].strip()):
        errors.append("  config.json: kit_form_action should look like https://app.kit.com/forms/1234567/subscriptions")
        print("\n".join(errors), file=sys.stderr); sys.exit(1)
    if not CFG.get("umami_website_id"):
        print("Note: umami_website_id is empty in config.json, so analytics is off.")


if __name__ == "__main__":
    main()
