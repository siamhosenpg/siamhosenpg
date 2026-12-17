"""Builds the animated SVGs and README.md. Run: python generate.py [--demo]"""
import base64, io, re, shutil, datetime as dt, json, os, random, sys, urllib.parse, urllib.request
from html import escape
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

BG, PANEL, LINE = "#020806", "#06140d", "#12452c"
NEON, MID, PALE, DIM = "#00ff9c", "#12b76a", "#d6ffe9", "#5f9c7d"
FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
W = 900
random.seed(7)

CFG = json.load(open("config.json", encoding="utf-8"))
ICONS = json.load(open("icons.json", encoding="utf-8"))
USER = os.getenv("GITHUB_REPOSITORY_OWNER") or "your-username"
DEMO = "--demo" in sys.argv

def text(x, y, s, size=16, fill=PALE, extra=""):
    return f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" {extra}>{escape(str(s))}</text>'

def cut(s, n):
    return s if len(s) <= n else s[: n - 1] + "…"

def cutbox(x, y, w, h, c, extra):
    return f'<path d="M{x+c} {y}H{x+w}V{y+h-c}L{x+w-c} {y+h}H{x}V{y+c}Z" {extra}/>'

def icon(name, x, y, size, fill=NEON):
    d = ICONS.get(name)
    if not d:
        return f'<rect x="{x}" y="{y}" width="{size}" height="{size}" fill="none" stroke="{fill}" stroke-width="2"/>'
    return f'<path d="{d}" fill="{fill}" transform="translate({x} {y}) scale({size/24:.3f})"/>'

LIGHT = {PALE: "#0b2e1f", NEON: "#00854f", MID: "#0b7a49", DIM: "#4a6b5b", LINE: "#c4e4d4", PANEL: "#e9f5ee",
         "#0a1f14": "#e3f1e9", "#0b5a37": "#a5e4c3", "#0f8a54": "#55c992", "#ffffff": "#00452a"}

def title(s, note=""):
    """Section heading with a thin divider and a light running along it. No box."""
    return (f'<rect x="20" y="4" width="860" height="1" fill="{LINE}"/><rect class="run" x="20" y="3" width="120" height="3" fill="{NEON}"/>'
            + text(20, 50, s, 26, PALE, 'font-weight="700"') + (text(880, 49, note, 13, DIM, 'text-anchor="end"') if note else ""))

def svg(name, h, body, css="", w=W, swaps=None):
    out = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="{FONT}">
<style>.run{{animation:run 5s ease-in-out infinite alternate}}@keyframes run{{to{{transform:translateX(740px)}}}}
{css}
@media (prefers-reduced-motion: reduce){{*{{animation:none!important}}}}</style>
{body}</svg>'''
    colors = {**LIGHT, **(swaps or {})}
    light = re.sub("|".join(map(re.escape, colors)), lambda m: colors[m.group()], out)
    for suffix, data in (("", out), ("-light", light)):
        open(f"assets/{name}{suffix}.svg", "w", encoding="utf-8").write(data)

# ---------- data ----------
def api(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body else None, headers={
        "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
        "Accept": "application/vnd.github+json", "User-Agent": "profile-readme"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def demo_data():
    today = dt.date.today()
    days = [(today - dt.timedelta(d), random.choice([0, 0, 1, 2, 3, 5, 8])) for d in range(370, -1, -1)]
    msgs = ["feat: add email OTP login", "fix: token refresh on mobile", "ui: dark mode for dashboard",
            "refactor: split auth routes", "docs: update setup guide"]
    pinned = [{"name": f"demo-project-{i}", "desc": "Sample description of a pinned repository.", "url": "https://github.com",
               "stars": 3 - i, "forks": 1, "lang": lang} for i, lang in enumerate(["TypeScript", "JavaScript", "Python"])]
    return {"pinned": pinned, "days": days, "total": sum(c for _, c in days), "repos": 12, "stars": 8, "followers": 15,
            "langs": {"JavaScript": 48, "TypeScript": 30, "Python": 14, "CSS": 8},
            "commits": [("a1b2c3d", m, "demo-project", str(today - dt.timedelta(i))) for i, m in enumerate(msgs)]}

def live_data():
    q = '''query($u:String!){user(login:$u){followers{totalCount}
      repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC,orderBy:{field:PUSHED_AT,direction:DESC}){
        totalCount nodes{stargazerCount languages(first:8,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}
      pinnedItems(first:6,types:REPOSITORY){nodes{... on Repository{name description url stargazerCount forkCount primaryLanguage{name}}}}
      contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}'''
    res = api("https://api.github.com/graphql", {"query": q, "variables": {"u": USER}})
    if res.get("errors"):
        raise SystemExit(res["errors"])
    u = res["data"]["user"]
    cal = u["contributionsCollection"]["contributionCalendar"]
    langs, stars = {}, 0
    for r in u["repositories"]["nodes"]:
        stars += r["stargazerCount"]
        for e in r["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    found = api("https://api.github.com/search/commits?" + urllib.parse.urlencode(
        {"q": f"author:{USER}", "sort": "author-date", "order": "desc", "per_page": 6}))
    commits = [(i["sha"][:7], (i["commit"]["message"].splitlines() or [""])[0], i["repository"]["name"],
                i["commit"]["author"]["date"][:10]) for i in found["items"]]
    pinned = [{"name": p["name"], "desc": p["description"] or "", "url": p["url"], "stars": p["stargazerCount"],
               "forks": p["forkCount"], "lang": (p["primaryLanguage"] or {}).get("name", "")} for p in u["pinnedItems"]["nodes"] if p]
    return {"pinned": pinned, "days": [(dt.date.fromisoformat(d["date"]), d["contributionCount"]) for w in cal["weeks"] for d in w["contributionDays"]],
            "total": cal["totalContributions"], "repos": u["repositories"]["totalCount"], "stars": stars,
            "followers": u["followers"]["totalCount"], "langs": langs, "commits": commits}

# ---------- hero: portrait drawn with 1 and 0 ----------
def load_photo(cols, rows):
    """Returns (brightness, alpha) grids. Transparent pixels stay empty."""
    if os.path.exists(CFG["photo"]):
        im = ImageOps.exif_transpose(Image.open(CFG["photo"])).convert("RGBA")
    else:
        im = Image.new("RGBA", (400, 420), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.ellipse((110, 40, 290, 260), fill=(200, 200, 200, 255))
        d.ellipse((30, 280, 370, 600), fill=(110, 110, 110, 255))
    alpha = im.getchannel("A")
    size = (cols, rows)
    gray = im.convert("L").filter(ImageFilter.UnsharpMask(16, 90)).resize(size, Image.LANCZOS)
    gray = gray.filter(ImageFilter.UnsharpMask(1, 140))
    gray = gray.point(lambda v: round(255 * min(1, max(0, (v - 20) / 225)) ** 1.25))
    return gray.load(), alpha.resize(size, Image.LANCZOS).load()

def hero():
    cols, rows, cw, rh, ox, oy = 112, 84, 4.2, 5.85, 8, 44
    px, al = load_photo(cols, rows)
    shades = ["#%02x%02x%02x" % (0, 58 + i * 197 // 15, 36 + i * 134 // 15) for i in range(16)]
    body, sparks = [], []
    for r in range(rows):
        for c0 in (0,):
            runs = []
            for c in range(cols):
                if al[c, r] < 110:
                    lvl, ch = -1, " "
                else:
                    lvl, ch = min(15, int(px[c, r] / 16)), random.choice("01")
                    if lvl > 6 and random.random() < 0.012:
                        sparks.append(f'<text class="s" style="animation-delay:-{random.random()*3:.2f}s" x="{ox+c*cw:.1f}" y="{oy+r*rh:.1f}" fill="#ffffff">{random.choice("01")}</text>')
                if runs and runs[-1][0] == lvl:
                    runs[-1][1] += ch
                else:
                    runs.append([lvl, ch])
            if any(l >= 0 for l, _ in runs):
                spans = "".join(f'<tspan fill="{shades[max(l,0)]}">{t}</tspan>' for l, t in runs)
                body.append(f'<text xml:space="preserve" x="{ox}" y="{oy+r*rh:.1f}" textLength="{cols*cw:.1f}" lengthAdjust="spacing">{spans}</text>')
    def tone_uri(color):
        tone = Image.new("RGBA", (cols, rows), (0, 0, 0, 0))
        for r in range(rows):
            for c in range(cols):
                if al[c, r] >= 110:
                    tone.putpixel((c, r), color(px[c, r] / 255) + (255,))
        buf = io.BytesIO()
        tone.save(buf, "PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    dark_uri = tone_uri(lambda t: (0, int(12 + 200 * t), int(8 + 120 * t)))
    swaps = {dark_uri: tone_uri(lambda t: (int(190 * t), int(55 + 190 * t), int(33 + 185 * t)))}
    for i, shade in enumerate(shades):
        swaps[shade] = "#%02x%02x%02x" % (0, 40 + i * 150 // 15, 24 + i * 100 // 15)
    under = (f'<image x="{ox}" y="{oy-rh*0.8:.1f}" width="{cols*cw:.1f}" height="{rows*rh:.1f}" preserveAspectRatio="none" opacity=".6" '
             f'style="image-rendering:pixelated" href="{dark_uri}"/>')
    rain = []
    for i in range(36):
        x, dur = 14 + i * 25, random.uniform(5, 12)
        col = "".join(f'<text x="{x}" y="{k*18}" opacity="{(k+1)/14:.2f}">{random.choice("01")}</text>' for k in range(12))
        rain.append(f'<g class="r" style="animation-duration:{dur:.1f}s;animation-delay:-{random.random()*dur:.1f}s">{col}</g>')
    name = CFG["name"]
    size = min(96, int(380 / max(len(name), 1) / 0.62))
    X = 494
    info = [text(X, 166, "> hello world, I am", 18, MID),
            text(X-4, 256, name, size, NEON, 'font-weight="700" class="g"'),
            text(X-4, 256, name, size, PALE, 'font-weight="700" class="n"'),
            f'<rect x="{X}" y="276" width="370" height="3" fill="{LINE}"/><rect class="sw" x="{X}" y="276" width="90" height="3" fill="{NEON}"/>',
            text(X, 314, CFG["role"], 19, PALE, 'font-weight="700"')]
    for i, line in enumerate(CFG["bio"][:4]):
        info.append(f'<g class="t" style="animation-delay:{0.6+i*0.9:.1f}s">{text(X, 350+i*27, cut(line, 45), 14, DIM)}</g>')
    y = 350 + len(CFG["bio"][:4]) * 27 + 18
    info.append(text(X, y, f"github.com/{USER}", 15, MID) + f'<rect class="c" x="{X+(len(USER)+11)*9.1:.0f}" y="{y-13}" width="8" height="17" fill="{NEON}"/>')
    css = """.r{animation:fall linear infinite}@keyframes fall{from{transform:translateY(-230px)}to{transform:translateY(540px)}}
.s{opacity:0;animation:spark 3s steps(1) infinite}@keyframes spark{0%,12%{opacity:1}13%,100%{opacity:0}}
.scan{animation:scan 4.5s linear infinite}@keyframes scan{from{transform:translateY(-70px)}to{transform:translateY(540px)}}
.g{opacity:0;animation:glitch 6s steps(1) infinite}@keyframes glitch{0%,92%{opacity:0;transform:none}93%{opacity:.8;transform:translate(-8px,2px)}95%{opacity:.8;transform:translate(7px,-2px)}97%,100%{opacity:0}}
.t{animation:in .8s ease-out both}@keyframes in{from{opacity:0;transform:translateX(24px)}}
.sw{animation:sw 3s ease-in-out infinite alternate}@keyframes sw{to{transform:translateX(280px)}}
.c{animation:blink 1s steps(1) infinite}@keyframes blink{50%{opacity:0}}"""
    svg("hero", 536, f'''<defs><linearGradient id="f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000"/><stop offset=".25" stop-color="#fff"/>
<stop offset=".7" stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient><mask id="m"><rect width="900" height="536" fill="url(#f)"/></mask></defs>
<g mask="url(#m)"><g font-size="13" fill="{MID}" opacity=".16">{"".join(rain)}</g></g>
{under}<g font-size="7" font-weight="700">{"".join(body)}{"".join(sparks)}</g>{"".join(info)}''', css, swaps=swaps)

# ---------- tech stack ----------
ICON_OF = {"JavaScript": "javascript", "TypeScript": "typescript", "Python": "python", "HTML": "html5", "CSS": "css3",
           "React": "react", "Next.js": "nextdotjs", "Tailwind CSS": "tailwindcss", "Node.js": "nodedotjs",
           "Express": "express", "MongoDB": "mongodb", "Expo": "expo", "React Native": "react", "Git": "git",
           "GitHub": "github", "VS Code": "visualstudiocode"}

def stack():
    items = [(i, g) for g, group in CFG["stack"].items() for i in group]
    per, tw, th, gap = 6, 130, 108, 12
    body = [title("Tech stack")]
    for n, (item, group) in enumerate(items):
        row, col = divmod(n, per)
        x, y = 30 + col * (tw + gap), 80 + row * (th + gap)
        delay = f"animation-delay:{n*0.22:.2f}s"
        body.append(f'<g class="f" style="{delay}">{icon(ICON_OF.get(item, ""), x+tw/2-22, y+14, 44)}</g>'
                    + text(x + tw/2, y + 82, item, 14, PALE, 'text-anchor="middle"')
                    + f'<rect class="p" style="{delay}" x="{x+tw/2-20}" y="{y+92}" width="40" height="3" fill="{NEON}"/>')
    rows = (len(items) + per - 1) // per
    cyc = max(4, len(items) * 0.22 + 1)
    svg("stack", 80 + rows * (th + gap) + 10, "".join(body),
        ".p{opacity:0;animation:pulse %.1fs infinite}@keyframes pulse{0%%,100%%{opacity:0}6%%{opacity:1}14%%{opacity:0}}"
        ".f{animation:float %.1fs ease-in-out infinite}@keyframes float{0%%,14%%,100%%{transform:none}7%%{transform:translateY(-7px)}}" % (cyc, cyc))

# ---------- latest commits ----------
def commits(d):
    body = [title("Latest commits", "git log --oneline")]
    rows = d["commits"][:6]
    if not rows:
        body.append(text(30, 96, "No public commits found yet.", 16, DIM))
    for i, (sha, msg, repo, day) in enumerate(rows):
        y = 92 + i * 40
        body.append(f'<g class="l" style="animation-delay:{i*0.45:.2f}s"><path d="M38 {y-11}l6 6-6 6-6-6z" fill="{NEON}"/>'
                    + (f'<path d="M38 {y+2}V{y+28}" stroke="{LINE}" stroke-width="2"/>' if i < len(rows) - 1 else "")
                    + text(58, y, sha, 15, MID) + text(140, y, cut(msg, 46), 15)
                    + text(725, y, cut(repo, 16), 14, DIM, 'text-anchor="end"') + text(870, y, day, 14, DIM, 'text-anchor="end"') + "</g>")
    svg("commits", 92 + max(len(rows), 1) * 40, "".join(body),
        ".l{animation:type 12s ease-out infinite both}@keyframes type{0%{opacity:0;transform:translateX(-30px)}5%,94%{opacity:1;transform:none}100%{opacity:0}}")

# ---------- stats, heatmap, languages ----------
def activity(d):
    body = [title("GitHub activity", "updated " + str(dt.date.today()))]
    counts = [c for _, c in d["days"]]
    best = run = 0
    for c in counts:
        run = run + 1 if c else 0
        best = max(best, run)
    past = counts if counts[-1] else counts[:-1]     # today may still be empty
    current = next((i for i, c in enumerate(reversed(past)) if not c), len(past))
    for i, (v, label) in enumerate([(d["total"], "contributions"), (current, "day streak"), (best, "best streak"),
                                    (d["repos"], "public repos"), (d["stars"], "stars"), (d["followers"], "followers")]):
        x = 30 + i * 142
        body.append(text(x+65, 103, f"{v:,}", 28, NEON, 'font-weight="700" text-anchor="middle"')
                    + text(x+65, 125, label, 11, DIM, 'text-anchor="middle"'))
    days = d["days"]
    lead = (days[0][0].weekday() + 1) % 7      # weeks start on Sunday
    top = max([c for _, c in days] + [1])
    shades = ["#0a1f14", "#0b5a37", "#0f8a54", "#12b76a", "#00ff9c"]
    for i, (_, c) in enumerate(days):
        col, row = divmod(i + lead, 7)
        lvl = 0 if not c else min(4, 1 + int(c / top * 3.999))
        body.append(f'<rect class="d" style="animation-delay:{col*0.06+row*0.03:.2f}s" x="{30+col*15.8:.1f}" y="{160+row*15.8:.1f}" width="12" height="12" fill="{shades[lvl]}"/>')
    total = sum(d["langs"].values()) or 1
    top5 = sorted(d["langs"].items(), key=lambda kv: -kv[1])[:5]
    body.append(text(30, 304, "Most used languages", 15, DIM))
    for i, (lang, size) in enumerate(top5):
        y, pct = 334 + i * 28, size / total * 100
        body.append(text(30, y, cut(lang, 16), 15) + f'<rect x="200" y="{y-11}" width="580" height="10" fill="{PANEL}"/>'
                    f'<rect class="bar" style="animation-delay:{i*0.2}s" x="200" y="{y-11}" width="{max(6,pct*5.8):.0f}" height="10" fill="{NEON}"/>'
                    + text(870, y, f"{pct:.1f}%", 14, MID, 'text-anchor="end"'))
    svg("activity", 344 + max(len(top5), 1) * 28, "".join(body),
        """.d{animation:wave 7s ease-in-out infinite}@keyframes wave{0%,100%{opacity:1}6%{opacity:.15}14%{opacity:1}}
.bar{transform-origin:200px 0;animation:grow 9s cubic-bezier(.2,.8,.2,1) infinite both}@keyframes grow{0%{transform:scaleX(0)}18%,94%{transform:scaleX(1)}100%{transform:scaleX(0)}}""")

# ---------- social icons + README ----------
SOCIALS = [("facebook", "Facebook"), ("instagram", "Instagram"), ("youtube", "YouTube"), ("x", "Twitter"), ("linkedin", "LinkedIn")]

def social_icons():
    for n, (key, label) in enumerate(SOCIALS):
        svg(f"social-{key}", 92, f'<g class="f" style="animation-delay:{n*0.3}s">{icon(key, 30, 18, 36)}</g>'
            + text(48, 76, label, 11, PALE, 'text-anchor="middle"'),
            ".f{animation:float 3s ease-in-out infinite}@keyframes float{50%{transform:translateY(-5px)}}", w=96)

def pinned(d):
    svg("pinned-title", 70, title("Pinned repositories"))
    for n, p in enumerate(d["pinned"]):
        meta = "   ".join(x for x in (p["lang"], f'★ {p["stars"]}', f'forks {p["forks"]}') if x)
        svg(f"pin-{n}", 84,
            f'<g class="in" style="animation-delay:{n*0.3}s">{icon("github", 24, 18, 26)}'
            + text(68, 34, cut(p["name"], 40), 19, NEON, 'font-weight="700"')
            + text(68, 60, cut(p["desc"] or "No description", 66), 13, DIM)
            + text(880, 34, meta, 13, PALE, 'text-anchor="end" xml:space="preserve"') + "</g>"
            + f'<rect x="68" y="80" width="812" height="1" fill="{LINE}"/>',
            ".in{animation:in .9s ease-out both}@keyframes in{from{opacity:0;transform:translateX(-30px)}}")

def pic(name, alt, width="100%"):
    return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/{name}.svg"/>'
            f'<img src="assets/{name}-light.svg" width="{width}" alt="{escape(alt)}"/></picture>')

def link(url, inner):
    return f'<a href="{escape(url)}">{inner}</a>' if url else inner

def readme(d):
    parts = [pic("hero", CFG["name"] + ", " + CFG["role"]),
             "".join(link(CFG["socials"].get(k, "").strip(), pic(f"social-{k}", label, "88")) for k, label in SOCIALS),
             pic("stack", "Tech stack")]
    if d["pinned"]:
        parts.append(pic("pinned-title", "Pinned repositories"))
        parts += [link(p["url"], pic(f"pin-{n}", p["name"])) for n, p in enumerate(d["pinned"])]
    parts += [pic("commits", "Latest commits"), pic("activity", "GitHub activity")]
    open("README.md", "w", encoding="utf-8").write('<div align="center">\n\n' + "\n\n".join(parts) + "\n\n</div>\n")

shutil.rmtree("assets", ignore_errors=True)
os.makedirs("assets")
data = demo_data() if DEMO else live_data()
hero(); social_icons(); stack(); pinned(data); commits(data); activity(data); readme(data)
print("done")
