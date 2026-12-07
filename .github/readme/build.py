#!/usr/bin/env python3
"""Build Inboxkiln's README artwork: logo, hero, terminal demo, how-it-works diagram.

Identity: ember on cream, a kiln with an envelope inside. Font: Bricolage Grotesque (OFL), subset and
embedded, so every SVG renders the same on GitHub. The terminal uses the viewer's monospace font.

Run:  python3 .github/readme/build.py          (needs: pip install fonttools brotli)
      python3 .github/readme/build.py --static (no animation: final frames, for previews)
"""
import base64
import io
import sys
from pathlib import Path

from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".github" / "assets"
FONT = Path(__file__).resolve().parent / "fonts" / "bricolage.woff2"
STATIC = "--static" in sys.argv

EMBER, GLOW, INK, PAPER = "#FF5A1F", "#FFB347", "#16110D", "#FBF5EC"
THEMES = {
    "light": {"card": PAPER, "ink": INK, "mute": "#6F655C", "line": "#E6D8C4", "node": "#FFFFFF", "mouth": INK},
    "dark": {"card": "#1A1410", "ink": PAPER, "mute": "#B3A699", "line": "#3B3028", "node": "#231B16", "mouth": "#0B0806"},
}
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"
MISSING = set()


class Face:
    def __init__(self, family, axes):
        self.family = family
        f = instantiateVariableFont(TTFont(FONT), axes, inplace=False)
        self.font, self.upm = f, f["head"].unitsPerEm
        self.cmap, self.hmtx, self.used = f.getBestCmap(), f["hmtx"], set()

    def w(self, text, size, spacing=0.0):
        self.used.update(text)
        total = 0
        for ch in text:
            g = self.cmap.get(ord(ch))
            if not g:
                MISSING.add(ch)
            total += self.hmtx[g][0] if g else self.upm * 0.5
        return total * size / self.upm + spacing * len(text)

    def css(self):
        o = Options()
        o.flavor = "woff2"
        o.layout_features = ["kern", "liga", "tnum"]
        s = Subsetter(o)
        s.populate(text="".join(sorted(self.used)) + " ")
        buf = io.BytesIO()
        self.font.save(buf)
        buf.seek(0)
        f = TTFont(buf)
        s.subset(f)
        f.flavor = "woff2"
        out = io.BytesIO()
        f.save(out)
        return f"@font-face{{font-family:'{self.family}';src:url(data:font/woff2;base64,{base64.b64encode(out.getvalue()).decode()}) format('woff2');}}"


def faces():
    return {
        "mark": Face("IKm", {"wght": 800, "wdth": 78, "opsz": 96}),
        "disp": Face("IKd", {"wght": 760, "wdth": 82, "opsz": 72}),
        "body": Face("IKb", {"wght": 420, "wdth": 100, "opsz": 16}),
        "lab": Face("IKl", {"wght": 620, "wdth": 100, "opsz": 12}),
    }


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def svg(w, h, body, fx, title, defs=""):
    css = "".join(f.css() for f in (fx or {}).values() if f.used)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}">'
            f"<title>{esc(title)}</title><defs><style>{css}</style>{defs}</defs>{body}</svg>\n")


def anim(xml):
    return "" if STATIC else xml


def text(x, y, s, fam, size, fill, spacing=0, extra=""):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-family="{fam}" font-size="{size}" letter-spacing="{spacing}" fill="{fill}"{extra}>{esc(s)}</text>'


# ---------- the mark: a kiln with an envelope inside ----------
def mark(x, y, s, t, glow_anim=True):
    k = s / 100
    g = f'<g transform="translate({x:.1f} {y:.1f}) scale({k:.4f})">'
    g += f'<rect x="4" y="90" width="92" height="7" rx="3.5" fill="{t["ink"]}"/>'
    g += f'<path d="M12 90 V50 A38 38 0 0 1 88 50 V90 Z" fill="{EMBER}"/>'
    g += f'<path d="M31 90 V65 A19 19 0 0 1 69 65 V90 Z" fill="{t["mouth"]}"/>'
    g += f'<rect x="37" y="69" width="26" height="17" rx="2.5" fill="{GLOW}">'
    if glow_anim:
        g += anim('<animate attributeName="opacity" values="1;0.72;1" dur="2.4s" repeatCount="indefinite"/>')
    g += "</rect>"
    g += f'<path d="M37.5 70 L50 79 L62.5 70" fill="none" stroke="{INK}" stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round"/>'
    return g + "</g>"


def wordmark(fx, x, base, size, t):
    a, b = "inbox", "kiln"
    wa = fx["mark"].w(a, size, -1)
    fx["mark"].w(b, size, -1)
    return (text(x, base, a, "IKm", size, t["ink"], -1) + text(x + wa, base, b, "IKm", size, EMBER, -1)), wa + fx["mark"].w(b, size, -1)


def logo(t, name):
    fx = faces()
    body, ww = wordmark(fx, 104, 76, 68, t)
    w = int(104 + ww + 8)
    return svg(w, 100, mark(4, 2, 92, t) + body, fx, "Inboxkiln")


# ---------- hero ----------
def hero(t):
    fx = faces()
    W, H = 880, 462
    defs = (f'<radialGradient id="heat" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="{EMBER}" stop-opacity="0.30"/>'
            f'<stop offset="0.6" stop-color="{GLOW}" stop-opacity="0.10"/><stop offset="1" stop-color="{GLOW}" stop-opacity="0"/></radialGradient>'
            f'<clipPath id="card"><rect x="0" y="0" width="{W}" height="{H}" rx="22"/></clipPath>')
    p = [f'<rect x="0" y="0" width="{W}" height="{H}" rx="22" fill="{t["card"]}" stroke="{t["line"]}" stroke-width="1.5"/>',
         '<g clip-path="url(#card)">']
    # right: heat, cold blocks going in, warm envelopes coming out
    cx, cy = 724, 236
    p.append(f'<circle cx="{cx}" cy="{cy}" r="230" fill="url(#heat)">'
             + anim('<animate attributeName="r" values="215;240;215" dur="4s" repeatCount="indefinite"/>') + "</circle>")
    for i in range(3):  # cold domains slide into the kiln mouth
        block = f'<rect x="0" y="{cy + 26}" width="38" height="16" rx="5" fill="none" stroke="{t["mute"]}" stroke-width="1.6"/>'
        if STATIC:
            p.append(f'<g transform="translate({600 + i * 20} {-i * 0})" opacity="{0.35 + i * 0.25}">{block}</g>')
        else:
            p.append(f'<g opacity="0">{block}'
                     f'<animateTransform attributeName="transform" type="translate" values="586 0;676 0" dur="3s" begin="{i * 1.0}s" repeatCount="indefinite"/>'
                     f'<animate attributeName="opacity" values="0;0.85;0.85;0" keyTimes="0;0.25;0.7;1" dur="3s" begin="{i * 1.0}s" repeatCount="indefinite"/></g>')
    p.append(mark(cx - 95, cy - 110, 190, t))
    for i, dx in enumerate((-52, 4, 58)):  # warm envelopes rise out of the dome
        x0, y0 = cx - 15, cy - 104
        env = (f'<rect x="{x0}" y="{y0}" width="30" height="20" rx="3" fill="{GLOW}"/>'
               f'<path d="M{x0 + 1} {y0 + 1} L{x0 + 15} {y0 + 11} L{x0 + 29} {y0 + 1}" fill="none" stroke="{INK}" stroke-width="2" stroke-linejoin="round"/>')
        if STATIC:
            p.append(f'<g transform="translate({dx} {-40 - i * 22})">{env}</g>')
        else:
            p.append(f'<g opacity="0">{env}'
                     f'<animateTransform attributeName="transform" type="translate" values="0 30;{dx * 0.6:.0f} -30;{dx} -110" dur="3.6s" begin="{i * 1.2}s" repeatCount="indefinite"/>'
                     f'<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;0.2;0.7;1" dur="3.6s" begin="{i * 1.2}s" repeatCount="indefinite"/></g>')
    p.append("</g>")
    # left: wordmark, promise, sub, stats
    p.append(mark(48, 40, 46, t, glow_anim=False))
    wm, _ = wordmark(fx, 102, 78, 36, t)
    p.append(wm)
    fx["disp"].w("Cold domains in.Warm inboxes out.", 58, -1.5)
    p.append(text(46, 168, "Cold domains in.", "IKd", 58, t["ink"], -1.5))
    p.append(f'<text x="46" y="230" font-family="IKd" font-size="58" letter-spacing="-1.5" xml:space="preserve">'
             f'<tspan fill="{EMBER}">Warm</tspan><tspan fill="{t["ink"]}"> inboxes out.</tspan></text>')
    for i, line in enumerate(["Your Claude buys the domains, builds Google", "Workspace inboxes by API and warms them in", "Instantly. Nobody logs in to a mailbox."]):
        fx["body"].w(line, 17)
        p.append(text(48, 272 + i * 25, line, "IKb", 17, t["mute"]))
    p.append(f'<line x1="48" y1="352" x2="470" y2="352" stroke="{t["line"]}" stroke-width="1.5"/>')
    stats = [("40", "inboxes in 14 hours"), ("0", "mailbox logins"), ("155", "inboxes live")]
    x = 48
    for big, cap in stats:
        bw = fx["disp"].w(big, 40, -1)
        cw = fx["lab"].w(cap, 13.5)
        p.append(text(x, 400, big, "IKd", 40, EMBER, -1) + text(x + 1, 426, cap, "IKl", 13.5, t["ink"]))
        x += max(bw, cw) + 34
    return svg(W, H, "".join(p), fx, "Inboxkiln. Cold domains in. Warm inboxes out. Your Claude buys the domains, builds Google Workspace inboxes by API and warms them in Instantly. Nobody logs in to a mailbox. 40 inboxes in 14 hours, 0 mailbox logins, 155 inboxes live.", defs)


# ---------- terminal demo ----------
DEMO = [  # (seconds, kind, text)
    (0.6, "user", "Set up cold email inboxes for acme. 5,000 leads, done in January."),
    (2.6, "step", "Sizing it first"),
    (3.0, "cmd", "python3 kiln.py plan --leads 5000 --touches 3 --days 30"),
    (3.6, "out", "Fleet: 37 inboxes on 10 domains in 2 Workspace tenant(s), 39 seats"),
    (4.0, "out", "First cold email 26 Jan. Last email out 24 Feb."),
    (5.2, "step", "Buying 10 domains on Spaceship"),
    (5.6, "out", "TOTAL NOW: 96.80 USD. Approved by you, so I bought them."),
    (6.8, "step", "DNS, Workspace domains, delegation"),
    (7.2, "out", "10 of 10 domains: MX ok  SPF ok  DMARC ok  DKIM ok"),
    (8.4, "step", "Creating users, one every 40 to 60 minutes"),
    (8.9, "row", "alex@getacme.com      created  gmail ok  bridge  probe 354  LIVE"),
    (9.6, "row", "alex.r@getacme.com    created  gmail ok  bridge  probe 354  LIVE"),
    (10.3, "row", "arivera@getacme.com   created  gmail ok  bridge  probe 354  LIVE"),
    (11.6, "step", "Health"),
    (12.0, "win", "37 of 37 inboxes active. Warm-up on. 0 mailbox logins."),
]
LOOP = 17.0


def demo():
    W, LH, top = 880, 25, 64
    H = top + LH * (len(DEMO) + 2) + 10
    p = [f'<rect x="0" y="0" width="{W}" height="{H}" rx="16" fill="{INK}"/>',
         f'<rect x="0" y="0" width="{W}" height="40" rx="16" fill="#221A15"/><rect x="0" y="24" width="{W}" height="16" fill="#221A15"/>']
    for i, c in enumerate(["#FF5F57", "#FEBC2E", "#28C840"]):
        p.append(f'<circle cx="{24 + i * 20}" cy="20" r="6" fill="{c}"/>')
    p.append(f'<text x="{W / 2}" y="25" text-anchor="middle" font-family="{MONO}" font-size="12.5" fill="#8C7F73">claude · inboxkiln</text>')
    y = top
    for k, (t0, kind, s) in enumerate(DEMO):
        if kind == "user":
            line = (f'<tspan fill="{EMBER}">&gt; </tspan><tspan fill="{PAPER}">{esc(s)}</tspan>')
            y_line = y
            y += LH * 1.6
        elif kind == "step":
            line = f'<tspan fill="{EMBER}">● </tspan><tspan fill="{PAPER}" font-weight="700">{esc(s)}</tspan>'
            y_line = y + 6
            y += LH + 6
        elif kind == "cmd":
            line = f'<tspan fill="#8C7F73">  $ {esc(s)}</tspan>'
            y_line = y
            y += LH
        elif kind == "row":
            line = f'<tspan fill="#D9CFC4">  {esc(s[:-4])}</tspan><tspan fill="{GLOW}" font-weight="700">LIVE</tspan>'
            y_line = y
            y += LH
        elif kind == "win":
            line = f'<tspan fill="{GLOW}" font-weight="700">  {esc(s)}</tspan>'
            y_line = y
            y += LH
        else:
            line = f'<tspan fill="#D9CFC4">  {esc(s)}</tspan>'
            y_line = y
            y += LH
        a = t0 / LOOP
        show = "" if STATIC else (f'<animate attributeName="opacity" values="0;0;1;1;0" keyTimes="0;{a:.4f};{a + 0.004:.4f};0.97;1" '
                                  f'dur="{LOOP}s" repeatCount="indefinite"/>')
        op = "1" if STATIC else "0"
        p.append(f'<text x="28" y="{y_line:.1f}" font-family="{MONO}" font-size="14" opacity="{op}" xml:space="preserve">{line}{show}</text>')
    H = int(y + 18)
    p[0] = f'<rect x="0" y="0" width="{W}" height="{H}" rx="16" fill="{INK}"/>'
    if not STATIC:  # blinking cursor after the last line
        p.append(f'<rect x="28" y="{y - LH + 8:.1f}" width="9" height="17" fill="{EMBER}"><animate attributeName="opacity" values="1;0;1" dur="1s" repeatCount="indefinite"/></rect>')
    return svg(W, H, "".join(p), None, "Demo: you ask Claude for cold email inboxes. It sizes the fleet, buys the domains after your yes, sets up DNS and Workspace, creates users slowly, and every inbox goes live in Instantly with zero mailbox logins. Example run with placeholder domains.")


# ---------- how it works ----------
STEPS = [
    ("01", "Buy", ["Domains by the Spaceship API,", "only after your yes on the total."]),
    ("02", "DNS", ["MX, SPF, DKIM and DMARC", "on every domain, checked live."]),
    ("03", "Workspace", ["Users created by delegation,", "one every 40 to 60 minutes."]),
    ("04", "Bridge", ["One small server turns a", "password into a Google token."]),
    ("05", "Instantly", ["Every inbox connected,", "warm-up on from minute one."]),
    ("06", "Ramp", ["5 to 20 cold emails a day,", "with a daily bounce brake."]),
]


def how(t):
    fx = faces()
    W, H = 880, 470
    p = [f'<rect x="0" y="0" width="{W}" height="{H}" rx="22" fill="{t["card"]}" stroke="{t["line"]}" stroke-width="1.5"/>']
    nw, nh, gx = 246, 118, 31
    for i, (num, title, lines) in enumerate(STEPS):
        r, c = divmod(i, 3)
        x, y = 32 + c * (nw + gx), 32 + r * (nh + 44)
        p.append(f'<rect x="{x}" y="{y}" width="{nw}" height="{nh}" rx="14" fill="{t["node"]}" stroke="{t["line"]}" stroke-width="1.5"/>')
        fx["lab"].w(num, 12, 1.5)
        fx["disp"].w(title, 24, -0.4)
        p.append(text(x + 20, y + 30, num, "IKl", 12, EMBER, 1.5) + text(x + 48, y + 32, title, "IKd", 24, t["ink"], -0.4))
        for k, ln in enumerate(lines):
            fx["body"].w(ln, 14.5)
            p.append(text(x + 20, y + 68 + k * 22, ln, "IKb", 14.5, t["mute"]))
        if c < 2:
            ax = x + nw + 6
            p.append(f'<path d="M{ax} {y + nh / 2} h{gx - 14} m-6 -6 l6 6 l-6 6" fill="none" stroke="{EMBER}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>')
    # row 1 end to row 2 start
    p.append(f'<path d="M{32 + 2 * (nw + gx) + nw / 2} {32 + nh + 6} v12 H{32 + nw / 2} v14 m-6 -6 l6 6 l6 -6" fill="none" stroke="{EMBER}" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>')
    # the bridge, up close
    y0 = 360
    p.append(f'<line x1="32" y1="{y0 - 18}" x2="{W - 32}" y2="{y0 - 18}" stroke="{t["line"]}" stroke-width="1.5"/>')
    boxes = [("Instantly", 32), ("Your bridge", 336), ("Gmail", 640)]
    for name, x in boxes:
        fill = EMBER if name == "Your bridge" else t["node"]
        ink = INK if name == "Your bridge" else t["ink"]
        tw = fx["disp"].w(name, 20, -0.3)
        p.append(f'<rect x="{x}" y="{y0}" width="208" height="50" rx="12" fill="{fill}" stroke="{t["line"] if fill != EMBER else EMBER}" stroke-width="1.5"/>'
                 + text(x + 104 - tw / 2, y0 + 32, name, "IKd", 20, ink, -0.3))
    for (lbl, x1, x2) in [("password", 240, 336), ("token", 544, 640)]:
        lw = fx["lab"].w(lbl, 12.5)
        mid = (x1 + x2) / 2
        p.append(f'<path d="M{x1 + 6} {y0 + 25} H{x2 - 8} m-6 -6 l6 6 l-6 6" fill="none" stroke="{t["ink"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
                 + text(mid - lw / 2, y0 + 15, lbl, "IKl", 12.5, t["mute"]))
    note = "Google's own servers send every email, signed with your DKIM."
    nw2 = fx["body"].w(note, 14.5)
    p.append(text(W / 2 - nw2 / 2, y0 + 82, note, "IKb", 14.5, t["mute"]))
    return svg(W, H, "".join(p), fx, "How it works: buy domains, set DNS, create Workspace users by delegation, run the bridge, connect Instantly, ramp. The bridge takes Instantly's password and hands Gmail a delegation token; Google's servers send every email, signed with your DKIM.")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, t in THEMES.items():
        (OUT / f"logo-{name}.svg").write_text(logo(t, name))
        (OUT / f"hero-{name}.svg").write_text(hero(t))
        (OUT / f"how-{name}.svg").write_text(how(t))
    (OUT / "demo.svg").write_text(demo())
    if MISSING:
        raise SystemExit(f"glyphs missing from the font: {sorted(MISSING)}")
    print("built", len(list(OUT.glob("*.svg"))), "svgs in", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
