#!/usr/bin/env python3
"""Build the public development site (ttdev) from this repo.

    python3 devsite/build.py <out-dir>

Everything on the site comes from files already in this repo, so it can never
disagree with what devices are served:

    releases/<v>/NOTES.md, SOURCE.txt, *.bin   one card per firmware release
    releases/<v>/WITHDRAWN                     optional; its text is the reason
    channels/stable, channels/beta, channels/alpha             what each channel serves now
    channels/history.log                       when each promotion happened
    changelog/configurator.md, feeds.md        hand-written, reader-facing

The one live number, trackers connected now, is fetched by the page from
/live/counts.json, which ttdash/collect.py writes next to the published tree.

Settings arrive as environment variables from release.sh (channel.conf):
SITE_URL, DEV_SITE_URL, CONTACT_EMAIL, GITHUB_ORG. The last two may be empty;
the page leaves their sections out.
"""
import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import sys
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
TZ = ZoneInfo("America/Edmonton")
VERSION_RE = re.compile(r"^v(\d+\.\d+\.\d+)-etr\.(\d+)$")

SITE_URL = os.environ.get("SITE_URL", "").rstrip("/")
DEV_SITE_URL = os.environ.get("DEV_SITE_URL", "").rstrip("/")
CONTACT_EMAIL = os.environ.get("CONTACT_EMAIL", "")
GITHUB_ORG = os.environ.get("GITHUB_ORG", "")

# Bootstrap Icons 1.11.3 (MIT), inlined: the public sites use no emoji.
ICONS = json.load(open(os.path.join(HERE, "icons.json")))


def icon(name, cls="bi"):
    return (f'<svg class="{cls}" viewBox="0 0 16 16" width="16" height="16" '
            f'fill="currentColor" aria-hidden="true">{ICONS[name]}</svg>')


def esc(s):
    return html.escape(str(s), quote=True)


# ---------------------------------------------------------------- markdown --
# Just enough for release notes and changelogs: headings, bullet lists,
# paragraphs, **bold**, `code`, [text](url) and bare https:// links.

def inline(text):
    out, pos = [], 0
    for m in re.finditer(r"`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\((https?://[^)\s]+)\)|(https?://[^\s)<]+)", text):
        out.append(esc(text[pos:m.start()]))
        if m.group(1) is not None:
            out.append(f"<code>{esc(m.group(1))}</code>")
        elif m.group(2) is not None:
            out.append(f"<strong>{inline(m.group(2))}</strong>")
        elif m.group(3) is not None:
            out.append(f'<a href="{esc(m.group(4))}">{esc(m.group(3))}</a>')
        else:
            url = m.group(5).rstrip(".,;:")
            out.append(f'<a href="{esc(url)}">{esc(url)}</a>{esc(m.group(5)[len(url):])}')
        pos = m.end()
    out.append(esc(text[pos:]))
    return "".join(out)


def markdown(src, base_level=3):
    out, para, items = [], [], []

    def flush():
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items.clear()

    for line in src.splitlines():
        s = line.strip()
        h = re.match(r"^(#{1,6})\s+(.*)$", s)
        if not s:
            flush()
        elif h:
            flush()
            lvl = min(6, base_level + len(h.group(1)) - 1)
            out.append(f"<h{lvl}>{inline(h.group(2))}</h{lvl}>")
        elif s.startswith("- "):
            if para:
                flush()
            items.append(s[2:])
        elif items and line.startswith("  "):
            items[-1] += " " + s          # wrapped bullet
        else:
            if items:
                flush()
            para.append(s)
    flush()
    return "\n".join(out)


# -------------------------------------------------------------------- data --

def vkey(v):
    m = VERSION_RE.match(v)
    return int(m.group(2)) if m else -1


def read(path, default=""):
    try:
        with open(path) as f:
            return f.read()
    except FileNotFoundError:
        return default


def local_date(iso):
    t = dt.datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    return t.astimezone(TZ)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def load_history():
    events = []
    for line in read(os.path.join(REPO, "channels/history.log")).splitlines():
        m = re.match(r"^(\S+) (alpha|beta|stable) (\S+) -> (\S+)$", line.strip())
        if m:
            events.append({"at": m.group(1), "channel": m.group(2), "from": m.group(3), "to": m.group(4)})
    return events


def load_releases(events, channels):
    rels = []
    root = os.path.join(REPO, "releases")
    for v in sorted(os.listdir(root), key=vkey, reverse=True):
        d = os.path.join(root, v)
        m = VERSION_RE.match(v)
        if not m or not os.path.isdir(d):
            continue
        src = {}
        for line in read(os.path.join(d, "SOURCE.txt")).splitlines():
            k, _, val = line.partition(":")
            src[k.strip()] = val.strip()
        to_alpha = next((e["at"] for e in events if e["channel"] == "alpha" and e["to"] == v), None)
        to_beta = next((e["at"] for e in events if e["channel"] == "beta" and e["to"] == v), None)
        to_stable = next((e["at"] for e in events if e["channel"] == "stable" and e["to"] == v), None)
        # Superseded = the last channel holding it moved on. A release can sit on
        # both channels at once (promoted to stable while still the beta).
        left = None
        if v not in channels.values():
            moves = [e["at"] for e in events if e["from"] == v]
            left = moves[-1] if moves else None
        withdrawn = read(os.path.join(d, "WITHDRAWN")).strip() or None
        if withdrawn:
            status = "withdrawn"
        elif channels.get("stable") == v:
            status = "stable"
        elif channels.get("beta") == v:
            status = "beta"
        elif channels.get("alpha") == v:
            status = "alpha"
        elif to_alpha or to_beta or to_stable:
            status = "superseded"
        else:
            status = "built"
        files = []
        for kind in ("factory", "ota"):
            name = f"firmware-{v}.{kind}.bin"
            p = os.path.join(d, name)
            if os.path.exists(p):
                files.append({"kind": kind, "name": name, "bytes": os.path.getsize(p),
                              "sha256": sha256(p), "url": f"{SITE_URL}/firmware/{name}"})
        esphome = src.get("esphome image", "").rpartition(":")[2] or None
        rels.append({
            "version": v, "upstream": "v" + m.group(1), "etr": int(m.group(2)),
            "status": status, "withdrawn": withdrawn,
            "built": src.get("built", "").split(" ")[0] or None,
            "to_alpha": to_alpha, "to_beta": to_beta, "to_stable": to_stable, "superseded": left,
            "esphome": esphome,
            "firmware_commit": src.get("firmware repo", "").split(" ")[0] or None,
            "component_commit": src.get("component repo", "").split(" ")[0] or None,
            "notes_md": read(os.path.join(d, "NOTES.md")).strip(),
            "files": files,
        })
    return rels


def load_changelog(component):
    """`## YYYY-MM-DD — Title` blocks; anything before the first is preamble."""
    text = read(os.path.join(REPO, "changelog", f"{component}.md"))
    entries = []
    for block in re.split(r"(?m)^## ", text)[1:]:
        head, _, body = block.partition("\n")
        m = re.match(r"^(\d{4}-\d{2}-\d{2})\s*[—-]+\s*(.+)$", head.strip())
        if not m:
            sys.exit(f"changelog/{component}.md: bad heading '## {head.strip()}' (want '## YYYY-MM-DD — Title')")
        entries.append({"component": component, "date": m.group(1), "title": m.group(2).strip(),
                        "body_md": body.strip()})
    entries.sort(key=lambda e: e["date"], reverse=True)
    return entries


# ------------------------------------------------------------------- pages --

NAV = [("index", "Overview"), ("firmware", "Firmware"), ("configurator", "Configurator"),
       ("feeds", "Feeds"), ("print", "Print a frame")]

# Print files for the residential frame, served from devsite/print/ (committed
# copies; the Bambu project files had the author's Bambu account id blanked).
# Status words are reader-facing: say only what has been printed.
PRINT_FILES = [
    ("etr-residential-frame_bambu-0.4-nozzle_10-up.3mf", "Bambu Lab, 0.4 mm nozzle, 10 frames",
     "Bambu Studio project for the A1 (256 mm bed): 0.20 mm layers, slowdown already turned off. "
     "The plate ETR used for its 2026 production run.", "Used in production"),
    ("etr-residential-frame_bambu-0.6-nozzle_10-up.3mf", "Bambu Lab, 0.6 mm nozzle, 10 frames",
     "Same plate for a 0.6 mm nozzle: 0.30 mm layers, gyroid infill, and a small bevel at the bed "
     "edge so the brim peels off cleanly.", "Being test-printed"),
    ("etr-residential-frame_prusa_6-up.3mf", "Prusa, 6 frames",
     "Six frames placed for a Prusa MK4S, CORE One or XL bed. Holds the parts only; "
     "enter the settings below in PrusaSlicer.", "Not yet test-printed"),
    ("etr-residential-frame_single.stl", "One frame (STL)",
     "A single frame already standing in its print orientation, for any other printer or slicer.", ""),
]


WOOD_FILE = ("etr-wood-frame-2x1_single.stl", "Wood-frame tray, one (STL)",
             "One printed tray. Fit it to your picture frame’s opening before printing a batch.", "Printed and fitted")
WOOD_DRIVE_URL = "https://drive.google.com/drive/folders/1hn8VPIz-Wa0pfesDLg7m1XYY-Lhf7lv0"


def file_card(fn, label, desc, status):
    p = os.path.join(HERE, "print", fn)
    size = os.path.getsize(p) / 1e6
    pill = f' <span class="pill">{esc(status)}</span>' if status else ""
    return f"""<div class="card">
<div class="k">{icon("download")} {esc(fn.rsplit(".", 1)[1].upper())} · {size:.1f} MB</div>
<h3 style="margin:4px 0"><a href="/print/{esc(fn)}" download>{esc(label)}</a>{pill}</h3>
<p class="small" style="margin:4px 0">{esc(desc)}</p>
<details><summary>SHA-256</summary><code>{sha256(p)}</code></details>
</div>"""


def wood_card():
    return file_card(*WOOD_FILE)


def print_body():
    rows = []
    for fn, label, desc, status in PRINT_FILES:
        p = os.path.join(HERE, "print", fn)
        size = os.path.getsize(p) / 1e6
        pill = f' <span class="pill">{esc(status)}</span>' if status else ""
        rows.append(f"""<div class="card">
<div class="k">{icon("download")} {esc(fn.rsplit(".", 1)[1].upper())} · {size:.1f} MB</div>
<h3 style="margin:4px 0"><a href="/print/{esc(fn)}" download>{esc(label)}</a>{pill}</h3>
<p class="small" style="margin:4px 0">{esc(desc)}</p>
<details><summary>SHA-256</summary><code>{sha256(p)}</code></details>
</div>""")
    return f"""<h2>Print a residential frame</h2>
<p class="lede">The residential Transit Tracker frame is a single printed part. It holds two 64×32 P2.5 LED panels
side by side and hangs portrait from two keyholes on the wall. It prints standing on its edge with no supports, about
36 × 115 mm on the bed and 203 mm tall.</p>

<div class="callout warn"><p style="margin:0">{icon("exclamation-triangle-fill")} <strong>Print one frame before a full plate.</strong>
The fits (the M3 screws into the panels’ brass inserts, the panel pocket and the keyholes) have been checked on a Bambu Lab A1.
Another printer can come out slightly tighter or looser. Delete all but one frame in your slicer, print it, check a panel
fits, then print the plate. A failed 10-frame plate costs about 36 hours of printing.</p></div>

<h2>Files</h2>
<div class="grid">{"".join(rows)}</div>
<p class="small muted">Leave the frames standing the way they are in the file. Don’t use auto-orient or “lay on face”: lying flat,
the frame needs a lot of support.</p>

<h2 id="wood">Wood-frame version</h2>
<p>A design by <a href="https://www.instagram.com/mamerong/">Max Amerongen</a>: a printed tray for the same two 64×32 P2.5 panels that sits inside a wooden picture frame,
with the wood as the bezel. About 202 × 115 × 22 mm. ETR’s copy has the wire channel 6 mm deeper and is reinforced.</p>
<div class="grid">{wood_card()}</div>
<p class="small">Also in ETR’s shared folder:
<a href="{WOOD_DRIVE_URL}">3D Print Files – Wood 2×1 on Google Drive</a>.</p>

<h2>Which file for your printer</h2>
<dl class="facts">
<dt>Bambu Lab A1 / P1 / X1</dt><dd>Either Bambu file. Use the 0.4 file unless you have a 0.6 mm nozzle fitted.</dd>
<dt>Bambu Lab X2D</dt><dd>Either Bambu file. The X2D has the same 256 mm bed, so the plate fits as-is.
See <a href="#x2d">Bambu Lab X2D</a>.</dd>
<dt>Prusa MK4S, CORE One, XL</dt><dd>The Prusa file. It is laid out for the MK4S bed (250 × 210 mm, 220 mm tall), the smallest
of the three. Not the MINI: its bed is too short for a 203 mm frame.</dd>
<dt>Anything else</dt><dd>The STL. You need at least 210 mm of build height.</dd>
</dl>

<h2 id="slowdown">The filament slowdown setting (stops a glossy top)</h2>
<p class="lede">The top 25 mm of the frame is a narrow tongue. Each of those layers takes a second or two, so the
filament’s minimum-layer-time cooling slows the printer to a crawl there. <strong>Matte PLA turns glossy when it’s laid
slowly</strong>, and the top of the frame comes out shiny. The fix is in the filament settings, not the model.
Fans stay as they are.</p>

<h3>Bambu Studio and OrcaSlicer</h3>
<ol class="steps">
<li>Open the filament’s settings (the edit icon next to the filament) and turn on <strong>Advanced</strong>. The setting is hidden without it.</li>
<li>Go to the <strong>Cooling</strong> tab.</li>
<li>Untick <strong>Slow printing down for better layer cooling</strong>. Or, if you’d rather keep it,
lower its <strong>Layer time</strong> to about 2 s.</li>
<li>Save it as your own preset (ETR’s is called “PLA Matte – no slowdown”) so you don’t have to do this again.</li>
</ol>
<p class="small muted">The two Bambu files already have this turned off on the filament the frames use (filament 3). It’s
saved in the project, but Bambu Studio drops it when you switch to a different printer. Check it after any printer change.</p>

<h3>PrusaSlicer</h3>
<ol class="steps">
<li>Switch to <strong>Expert</strong> mode (top right).</li>
<li><strong>Filament Settings</strong> tab, then <strong>Cooling</strong>.</li>
<li>Set <strong>Slow down if layer print time is below</strong> to about 2 s.</li>
<li>Save the filament preset under a new name.</li>
</ol>
<p class="small muted">Check the result in the slicer’s preview with the colour scheme set to speed. The top of the frame should
print at about the same speed as the rest.</p>

<h2>Settings at a glance</h2>
<p class="small muted">Already set in the Bambu files. Enter them by hand for PrusaSlicer or the STL.</p>
<dl class="facts">
<dt>Material</dt><dd>PLA (ETR prints matte PLA at 220 °C on a textured PEI plate)</dd>
<dt>Layer height</dt><dd>0.20 mm with a 0.4 nozzle, 0.30 mm with a 0.6 nozzle</dd>
<dt>Walls / infill</dt><dd>2 walls, 15 % infill. Gyroid is best (the 0.4 file uses grid).</dd>
<dt>Supports</dt><dd>Off</dd>
<dt>Brim</dt><dd>5 mm, outer only. Gap to the part (Bambu: <em>Brim-object gap</em>; PrusaSlicer: <em>Brim separation gap</em>):
0.1 mm with a 0.4 nozzle, 0.3 mm with a 0.6 nozzle. At 0.6, a 0.1 mm gap fused the brim to the frame.</dd>
<dt>Spacing</dt><dd>About 3 mm between frames, so the brims merge into one</dd>
<dt>Filament slowdown</dt><dd>Off, or about 2 s. See <a href="#slowdown">above</a>.</dd>
</dl>

<h2 id="x2d">Bambu Lab X2D</h2>
<ol class="steps">
<li>Open one of the Bambu files and switch the printer to the X2D with the matching nozzle size. When asked, keep the project’s settings.</li>
<li>Print everything on <strong>one nozzle</strong>. The frame is one colour, and using both nozzles makes the bed narrower.</li>
<li>Redo the <a href="#slowdown">filament slowdown setting</a>. The printer switch resets the filament preset.</li>
<li>Leave the door and top lid open for PLA, or the heat inside the enclosure can clog the nozzle.</li>
</ol>

<h2>Credits</h2>
<p class="small">Based on the Transit Tracker frame by <a href="https://github.com/EastsideUrbanism/transit-tracker">Eastside Urbanism</a>,
used with their permission. Thickened one-piece residential version by Mike Kunicki. Wood-frame version by <a href="https://www.instagram.com/mamerong/">Max Amerongen</a>.</p>
"""
COMPONENT_NAMES = {"firmware": "Firmware", "configurator": "Configurator", "feeds": "Feeds"}
STATUS_LABEL = {"stable": "Stable", "beta": "Beta", "alpha": "Alpha", "superseded": "Superseded",
                "withdrawn": "Withdrawn", "built": "Built, not released"}

CSS = """
:root{--bg:#0e1020;--panel:#161a2e;--panel2:#1b2040;--line:#262c4a;--text:#eef0f8;--muted:#8b91ad;
--ok:#3fb950;--warn:#d29922;--bad:#f85149;--etr:#5b8cff;--led:#2346c8;--navy:#27368f;color-scheme:dark}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
a{color:var(--etr)}a:hover{color:#8fb0ff}
code{font:.86em/1.4 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:#0b0d1a;border:1px solid var(--line);border-radius:4px;padding:1px 5px;overflow-wrap:anywhere}
.bi{width:1em;height:1em;vertical-align:-.125em;flex:none}
header{background:linear-gradient(90deg,#1b2668,var(--navy));border-bottom:3px solid var(--led)}
.bar{max-width:980px;margin:0 auto;padding:14px 16px;display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.bar img{height:34px;width:auto;filter:brightness(0) invert(1)}
.bar .rule{width:1px;height:30px;background:rgba(255,255,255,.35)}
.bar h1{font-size:1.1rem;margin:0;color:#fff;line-height:1.2}
.bar .sub{color:#c5cbef;font-size:.82rem}
nav{background:#12162a;border-bottom:1px solid var(--line)}
nav ul{max-width:980px;margin:0 auto;padding:0 8px;list-style:none;display:flex;flex-wrap:wrap}
nav a{display:block;padding:10px 10px;color:var(--muted);text-decoration:none;font-size:.9rem;border-bottom:2px solid transparent}
nav a:hover{color:var(--text)}
nav a[aria-current=page]{color:#fff;border-bottom-color:var(--etr)}
nav li.ext{margin-left:auto}nav li.ext a,nav li.ext~li a{display:inline-flex;align-items:center;gap:5px}
nav .bi{width:.75em;height:.75em;opacity:.7}
main{max-width:980px;margin:0 auto;padding:8px 16px 40px}
h2{font-size:1.15rem;margin:30px 0 10px}
h3{font-size:1rem;margin:18px 0 6px}
h4{font-size:.8rem;margin:14px 0 4px;color:var(--muted);text-transform:uppercase;letter-spacing:.06em}
.lede{color:#c9cde3;max-width:68ch}
.muted{color:var(--muted)}.small{font-size:.84rem}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:14px 0;align-items:start}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px 16px;min-width:0}
.card.stable{border-color:#1f5f3a}.card.beta{border-color:#4d3b12}.card.alpha{border-color:#5a2f6e}.card.live{border-color:var(--led)}
.card .k{color:var(--muted);font-size:.8rem;display:flex;align-items:center;gap:6px}
.card .v{font-size:1.35rem;font-weight:600;margin:2px 0;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.pill{display:inline-block;font-size:.72rem;font-weight:600;padding:1px 8px;border-radius:999px;border:1px solid var(--line);color:var(--muted);vertical-align:2px;white-space:nowrap}
.pill.stable{color:#7ee2a0;border-color:#1f5f3a;background:#10261a}
.pill.beta{color:#f0c35a;border-color:#4d3b12;background:#2a210c}
.pill.alpha{color:#dba6ff;border-color:#5a2f6e;background:#24132e}
.pill.withdrawn{color:#ff9b94;border-color:#5c1f1c;background:#2a1110}
.pill.c-firmware{color:#9db8ff;border-color:#2a3a78}.pill.c-configurator{color:#c9a7ff;border-color:#43307a}.pill.c-feeds{color:#7fd6e0;border-color:#1e5560}
.rel{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:4px 18px 14px;margin:14px 0}
.rel.stable{border-left:4px solid var(--ok)}.rel.beta{border-left:4px solid var(--warn)}.rel.alpha{border-left:4px solid #b06fe0}.rel.withdrawn{border-left:4px solid var(--bad)}
.rel h3{display:flex;flex-wrap:wrap;align-items:center;gap:8px;font-size:1.1rem;margin:14px 0 4px}
.rel h3 a{color:inherit;text-decoration:none}
.timeline{display:flex;flex-wrap:wrap;gap:4px 18px;color:var(--muted);font-size:.84rem;margin-bottom:6px}
.notes ul{padding-left:1.2em;margin:6px 0}.notes p{margin:6px 0}
details{margin-top:8px;border-top:1px solid var(--line);padding-top:8px}
summary{cursor:pointer;color:var(--muted);font-size:.86rem}
dl.facts{display:grid;grid-template-columns:max-content 1fr;gap:4px 14px;margin:10px 0;font-size:.86rem}
dl.facts dt{color:var(--muted)}dl.facts dd{margin:0;min-width:0;overflow-wrap:anywhere}
.entry{border-left:2px solid var(--line);padding:2px 0 2px 16px;margin:18px 0}
.entry .when{color:var(--muted);font-size:.84rem;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.entry h3{margin:2px 0 4px}
.entry ul{padding-left:1.2em;margin:4px 0}
.feed{list-style:none;padding:0;margin:8px 0}
.feed li{display:grid;grid-template-columns:6.5em 1fr;gap:4px 12px;padding:9px 0;border-bottom:1px solid var(--line)}
.feed .d{color:var(--muted);font-size:.84rem;font-variant-numeric:tabular-nums}
.bars{list-style:none;padding:0;margin:10px 0 0;font-size:.84rem}
.bars li{display:grid;grid-template-columns:minmax(0,1fr) 2.5em;gap:2px 10px;margin:6px 0}
.bars .track{grid-column:1/-1;height:6px;background:#0b0d1a;border-radius:3px;overflow:hidden}
.bars .fill{height:100%;background:var(--etr);border-radius:3px}
.bars .n{text-align:right;font-variant-numeric:tabular-nums}
.callout{background:var(--panel2);border:1px solid var(--line);border-radius:10px;padding:12px 16px;margin:14px 0}
.callout.warn{border-color:#4d3b12}
.cta{display:flex;gap:12px;align-items:center;background:var(--panel2);border:1px solid var(--led);border-radius:10px;padding:12px 16px;margin:14px 0;color:var(--text);text-decoration:none;max-width:68ch}
.cta:hover,.cta:focus-visible{border-color:var(--etr);color:var(--text);background:#20275a}
.cta>.bi{width:1.5em;height:1.5em;color:var(--etr)}
.cta>span{display:flex;flex-direction:column;gap:2px}
.hero{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:14px 24px;margin:22px 0 0;align-items:start}
.hero-main>.lede{margin-top:0}.hero .cta{max-width:none}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin:14px 0 0}
.hero .note{margin:12px 0 0}
.card.live .bars li{margin:3px 0}.card.live .bars .track{height:5px}
@media (max-width:760px){.hero{grid-template-columns:1fr}}
@media (max-width:400px){.pair{grid-template-columns:1fr}}
.links{display:flex;flex-wrap:wrap;gap:8px 18px;margin:10px 0}
.links a{display:inline-flex;align-items:center;gap:6px}
ol.steps{padding-left:1.3em}ol.steps li{margin:6px 0}
footer{border-top:1px solid var(--line);margin-top:30px}
footer .in{max-width:980px;margin:0 auto;padding:18px 16px 28px;color:var(--muted);font-size:.84rem}
footer p{margin:4px 0}
footer p.ack{margin:0 0 12px;max-width:72ch;line-height:1.5}
#map{height:440px;border:1px solid var(--line);border-radius:10px;background:var(--panel);margin:14px 0}
.mk{width:16px;height:16px;border-radius:50%;background:var(--etr);border:2px solid #fff;box-shadow:0 0 0 4px rgba(91,140,255,.35),0 0 12px var(--etr);cursor:pointer;padding:0}
#map .maplibregl-popup-content{background:var(--panel2);color:var(--text);border:1px solid var(--line);border-radius:10px;padding:12px 30px 12px 14px;font:14px/1.45 system-ui,sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.5)}
#map .maplibregl-popup-content strong{display:block;font-size:15px}
#map .maplibregl-popup-anchor-bottom .maplibregl-popup-tip,#map .maplibregl-popup-anchor-bottom-left .maplibregl-popup-tip,#map .maplibregl-popup-anchor-bottom-right .maplibregl-popup-tip{border-top-color:var(--panel2)}
#map .maplibregl-popup-anchor-top .maplibregl-popup-tip,#map .maplibregl-popup-anchor-top-left .maplibregl-popup-tip,#map .maplibregl-popup-anchor-top-right .maplibregl-popup-tip{border-bottom-color:var(--panel2)}
#map .maplibregl-popup-anchor-left .maplibregl-popup-tip{border-right-color:var(--panel2)}
#map .maplibregl-popup-anchor-right .maplibregl-popup-tip{border-left-color:var(--panel2)}
#map .maplibregl-popup-close-button{color:var(--muted);font-size:20px;width:28px;height:28px;right:2px;top:2px}
#map .maplibregl-popup-close-button:hover{color:var(--text);background:transparent}
#map .etr-skin-ctrl{display:flex}
#map .etr-skin-ctrl .etr-skin-btn{width:auto;height:29px;padding:0 10px;font:600 12px system-ui,sans-serif;color:#27368f}
#map .etr-skin-ctrl .etr-skin-btn+.etr-skin-btn{border-top:0;border-left:1px solid #ddd}
#map .maplibregl-ctrl.etr-skin-ctrl .etr-skin-btn[aria-pressed="true"]{background:#27368f;color:#fff}
#map .addr{color:var(--muted);font-size:.84rem;margin-top:2px}
.dir{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}
.dir a{display:inline-flex;align-items:center;gap:6px;padding:5px 10px;border:1px solid var(--line);border-radius:999px;background:#0b0d1a;color:var(--text);text-decoration:none;font-size:.82rem;white-space:nowrap}
.dir a:hover,.dir a:focus-visible{border-color:var(--etr);color:#fff}
.dir .bi{color:var(--etr)}
#map .dir{flex-direction:column;align-items:stretch}#map .dir a{justify-content:flex-start}
.sites{list-style:none;padding:0;margin:8px 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:10px}
.sites li{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 14px;display:flex;gap:10px;align-items:flex-start}
.sites li .bi{color:var(--etr);margin-top:3px}
.sites button{all:unset;cursor:pointer;font-weight:600;color:var(--text)}
.sites button:hover,.sites button:focus-visible{color:var(--etr);text-decoration:underline}
.sites .addr{color:var(--muted);font-size:.86rem}
.tbl{overflow-x:auto;margin:14px 0 22px}
table.cov{width:100%;border-collapse:collapse;font-size:.9rem}
table.cov caption{text-align:left;font-weight:600;padding:0 0 6px}
table.cov th,table.cov td{text-align:left;padding:6px 10px;border-bottom:1px solid var(--line);vertical-align:top}
table.cov thead th{color:var(--muted);font-size:.78rem;text-transform:uppercase;letter-spacing:.05em}
table.cov tr.grp th{background:var(--panel2);color:var(--text);font-size:.84rem;padding-top:8px}
table.cov td.lv{color:var(--ok);white-space:nowrap}table.cov td.lv .bi{vertical-align:-2px}
table.cov td.muted,table.cov td.rdy{white-space:nowrap}table.cov .area{color:var(--muted);font-size:.82rem}
table.cov td.rdy,.rdy{color:var(--warn)}table.cov .num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
table.cov .rail{font-size:.82rem;margin-top:3px}table.cov .rail .lv{color:var(--ok)}table.cov .rail .bi{vertical-align:-2px}
table.cov a.fn{color:inherit;text-decoration:none;margin-left:2px}
@media (max-width:560px){table.cov th,table.cov td{padding:6px 6px}}
@media (max-width:560px){#map{height:340px}.bar .rule,.bar .sub{display:none}.bar img{height:28px}nav li.ext,nav li.ext~li{display:none}.feed li{grid-template-columns:1fr}.rel{padding:2px 14px 12px}}
"""


def page(name, title, body, counts_js=False):
    nav = "".join(
        f'<li><a href="{"/" if k == "index" else "/" + k}"{" aria-current=page" if k == name else ""}>{esc(label)}</a></li>'
        for k, label in NAV)
    credits = ('Built on <a href="https://github.com/EastsideUrbanism/transit-tracker">Transit Tracker</a> '
               'by Eastside Urbanism and <a href="https://github.com/tjhorner">TJ Horner</a>, used with their permission. '
               'ETR’s changes were developed with AI assistance (Claude) and are tested on ETR hardware.')
    extra = [f'<a href="https://edmontontransitriders.org/">{icon("box-arrow-up-right")} edmontontransitriders.org</a>',
             f'<a href="https://edmontontransitriders.org/transittracker/">{icon("box-arrow-up-right")} About Transit Tracker</a>']
    if GITHUB_ORG:
        extra.append(f'<a href="https://github.com/{esc(GITHUB_ORG)}">{icon("github")} Source on GitHub</a>')
    if CONTACT_EMAIL:
        extra.append(f'<a href="mailto:{esc(CONTACT_EMAIL)}">{icon("envelope")} {esc(CONTACT_EMAIL)}</a>')
    extra.append(f'<a href="/feed.xml">{icon("rss")} Atom feed</a>')
    extra.append('<a href="/releases.json">releases.json</a>')
    canonical = f'<link rel="canonical" href="{DEV_SITE_URL}/{"" if name == "index" else name}">' if DEV_SITE_URL else ""
    nav += ('<li class="ext"><a href="https://edmontontransitriders.org/transittracker/">About Transit Tracker '
            f'{icon("box-arrow-up-right")}</a></li>'
            '<li><a href="https://edmontontransitriders.org/">Edmonton Transit Riders '
            f'{icon("box-arrow-up-right")}</a></li>')
    return f"""<!doctype html>
<html lang="en-CA">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="Release log, beta status and changelogs for Edmonton Transit Riders' Transit Tracker.">
<meta name="theme-color" content="#27368f">
{canonical}
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="alternate" type="application/atom+xml" title="ETR Transit Tracker development" href="/feed.xml">
<style>{CSS}</style>
</head>
<body>
<header><div class="bar">
  <a href="/"><img src="/etr-logo.svg?v=2" alt="Edmonton Transit Riders" width="213" height="34"></a>
  <span class="rule"></span>
  <div><h1>Transit Tracker development</h1><div class="sub">Releases, test builds and what changed</div></div>
</div></header>
<nav aria-label="Sections"><ul>{nav}</ul></nav>
<main>
{body}
</main>
<footer><div class="in">
  <p>{credits}</p>
  <p class="ack">Thankful to reside, ride, work and play in ᐊᒥᐢᑿᒌᐚᐢᑲᐦᐃᑲᐣ (Amiskwacîwâskahikan). We acknowledge that we are on the traditional lands, referred to as Treaty 6 Territory and that the City of Edmonton and all the people here are beneficiaries of this peace and friendship treaty. Only through learning can we move forward in truth and reconciliation, and to a better future together.</p>
  <div class="links small">{"".join(extra)}</div>
</div></footer>
{COUNTS_JS if counts_js else ""}
</body>
</html>
"""


EMBED_CSS = """
:root.light{color-scheme:light;--bg:transparent;--panel:#f4f6fc;--panel2:#fff;--line:#d9ddef;--text:#1b2040;--muted:#5b6285;--etr:#2346c8}
:root.light .dir a{background:#fff}
:root.light .lede{color:var(--text)}
:root.light a{color:var(--etr)}
:root.light .dir a{color:var(--text)}
:root.light .dir a:hover,:root.light .dir a:focus-visible{color:#1b2668}
:root.light .mk{box-shadow:0 0 0 4px rgba(35,70,200,.25),0 0 10px rgba(35,70,200,.5)}
html,body{background:var(--bg)}
body{margin:0}
main.embed{max-width:none;margin:0;padding:2px 2px 8px}
main.embed h2{margin-top:0}
"""


def embed_page(where):
    """Stand-alone "Where to see one" for an iframe (see /embed/where above)."""
    body = where.replace('<a href="https://waitlist.', '<a target="_top" href="https://waitlist.', 1)
    return f"""<!doctype html>
<html lang="en-CA" class="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>Where to see a Transit Tracker · Edmonton Transit Riders</title>
<script>(function(){{var q=new URLSearchParams(location.search),r=document.documentElement;
if(q.get('theme')==='dark')r.className='';
if(q.get('heading')==='0')r.setAttribute('data-noheading','');}})();</script>
<style>{CSS}{EMBED_CSS}[data-noheading] #where{{display:none}}</style>
</head>
<body>
<main class="embed">
{body}
</main>
<script>
// Tell the WordPress page how tall this is, so its iframe needs no scrollbar.
(function(){{
  var last=0;
  // Measure the content, not the document: inside an iframe the document is
  // never shorter than the frame, so it could grow but never shrink.
  var main=document.querySelector('main.embed');
  function send(){{var h=Math.ceil(main.offsetTop+main.offsetHeight+4);
    if(h!==last){{last=h;parent.postMessage({{etrEmbed:'where',height:h}},'*');}}}}
  if(window.ResizeObserver)new ResizeObserver(send).observe(main);
  window.addEventListener('load',send); setTimeout(send,1500);
}})();
</script>
</body>
</html>
"""


# Fills the "connected now" card from /live/counts.json (written each minute by
# the fleet collector). Only totals per firmware version, never a device.
COUNTS_JS = """<script>
(function(){
  var el=document.getElementById('live'); if(!el) return;
  var ch=JSON.parse(document.getElementById('channels').textContent);
  function label(g){
    var on=['stable','beta','alpha'].filter(function(c){return g.version&&g.version===ch[c];});
    return on.length?g.label+' ('+on.join(' + ')+')':g.label;
  }
  function ago(ms){var m=Math.round((Date.now()-ms)/60000);return m<1?'just now':m===1?'1 minute ago':m<120?m+' minutes ago':'over 2 hours ago';}
  fetch('/live/counts.json',{cache:'no-store'}).then(function(r){if(!r.ok)throw 0;return r.json();}).then(function(d){
    var n=document.getElementById('live-n'); n.textContent=d.total;
    var stale=Date.now()-d.updated_ms>15*60000;
    document.getElementById('live-when').textContent=(stale?'Not updating. Last count ':'Updated ')+ago(d.updated_ms);
    var ul=document.getElementById('live-bars'); ul.textContent='';
    var max=Math.max.apply(null,d.groups.map(function(g){return g.count;}).concat([1]));
    d.groups.forEach(function(g){
      var li=document.createElement('li');
      var a=document.createElement('span'); a.textContent=label(g);
      var b=document.createElement('span'); b.className='n'; b.textContent=g.count;
      var t=document.createElement('span'); t.className='track';
      var f=document.createElement('span'); f.className='fill'; f.style.width=(100*g.count/max)+'%'; f.style.display='block';
      t.appendChild(f); li.appendChild(a); li.appendChild(b); li.appendChild(t); ul.appendChild(li);
    });
  }).catch(function(){document.getElementById('live-when').textContent='Live count unavailable right now.';});
})();
</script>"""


def fmt_date(iso):
    return local_date(iso).strftime("%Y-%m-%d") if iso else None


def long_date(iso_or_date):
    if not iso_or_date:
        return ""
    d = local_date(iso_or_date) if "T" in iso_or_date else dt.date.fromisoformat(iso_or_date)
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def short(sha):
    return sha[:7] if sha else "unknown"


def commit_link(repo, sha):
    if not sha:
        return "unknown"
    if GITHUB_ORG:
        return f'<a href="https://github.com/{esc(GITHUB_ORG)}/{repo}/commit/{esc(sha)}"><code>{short(sha)}</code></a>'
    return f"<code>{short(sha)}</code>"


def release_card(r):
    tl = []
    if r["to_alpha"]:
        tl.append(f"Alpha {fmt_date(r['to_alpha'])}")
    if r["to_beta"]:
        tl.append(f"Beta {fmt_date(r['to_beta'])}")
    if r["to_stable"]:
        tl.append(f"Stable {fmt_date(r['to_stable'])}")
    if r["superseded"]:
        tl.append(f"Superseded {fmt_date(r['superseded'])}")
    if not tl and r["built"]:
        tl.append(f"Built {fmt_date(r['built'])}")
    withdrawn = (f'<div class="callout warn">{icon("exclamation-triangle-fill")} <strong>Withdrawn.</strong> '
                 f'{inline(r["withdrawn"])}</div>') if r["withdrawn"] else ""
    files = "".join(
        f'<dt>{"Factory image" if f["kind"] == "factory" else "Update image"}</dt>'
        f'<dd><a href="{esc(f["url"])}">{esc(f["name"])}</a> <span class="muted">({f["bytes"] / 1048576:.2f} MB)</span>'
        f'<br><span class="small muted">SHA-256</span> <code>{f["sha256"]}</code></dd>'
        for f in r["files"])
    return f"""<article class="rel {r['status']}" id="{esc(r['version'])}">
<h3><a href="#{esc(r['version'])}">{esc(r['version'])}</a> <span class="pill {r['status']}">{STATUS_LABEL[r['status']]}</span></h3>
<div class="timeline">{"".join(f"<span>{icon('clock-history')} {esc(t)}</span>" for t in tl)}</div>
{withdrawn}
<div class="notes">{markdown(r['notes_md'], base_level=4)}</div>
<details><summary>Build details and downloads</summary>
<dl class="facts">
<dt>Based on upstream</dt><dd><a href="https://github.com/EastsideUrbanism/transit-tracker/releases/tag/{esc(r['upstream'])}">{esc(r['upstream'])}</a></dd>
<dt>ESPHome</dt><dd>{esc(r['esphome'] or 'unknown')}</dd>
<dt>Firmware source</dt><dd>{commit_link('transit-tracker', r['firmware_commit'])} <span class="muted">badge-layout</span></dd>
<dt>Display component</dt><dd>{commit_link('esphome-transit-tracker', r['component_commit'])} <span class="muted">badge-layout</span></dd>
{files}
</dl>
<p class="small muted">Most people never need these files: trackers update themselves, and the configurator’s
<a href="https://configurator.edmontontransitriders.org/setup">Initial setup</a> flashes a new one from the browser.
The factory image is for a first install over USB; the update image is what trackers download.</p>
</details>
</article>"""


def entry_html(e):
    return f"""<article class="entry" id="{e['component']}-{e['date']}">
<div class="when">{long_date(e['date'])}</div>
<h3>{inline(e['title'])}</h3>
{markdown(e['body_md'], base_level=4)}
</article>"""


def build(out):
    channels = {c: read(os.path.join(REPO, "channels", c)).strip() for c in ("stable", "beta", "alpha")}
    channels = {k: v for k, v in channels.items() if v}
    events = load_history()
    releases = load_releases(events, channels)
    changes = {c: load_changelog(c) for c in ("configurator", "feeds")}
    by_v = {r["version"]: r for r in releases}

    # One combined "what changed" stream: firmware promotions + changelog entries.
    stream = []
    for e in events:
        r = by_v.get(e["to"])
        first_line = next((l.strip() for l in (r["notes_md"] if r else "").splitlines() if l.strip()), "")
        stream.append({"component": "firmware", "date": fmt_date(e["at"]), "at": e["at"],
                       "title": f"{e['to']} released to {e['channel']}",
                       "summary": first_line, "href": f"/firmware#{e['to']}"})
    for c, entries in changes.items():
        for e in entries:
            stream.append({"component": c, "date": e["date"], "at": e["date"] + "T12:00:00Z",
                           "title": e["title"], "summary": "", "href": f"/{c}#{c}-{e['date']}"})
    stream.sort(key=lambda s: s["at"], reverse=True)

    def since(channel):
        v = channels.get(channel)
        at = next((e["at"] for e in reversed(events) if e["channel"] == channel and e["to"] == v), None)
        return v, at

    stable_v, stable_at = since("stable")
    beta_v, beta_at = since("beta")
    beta_note = ("Same build as stable" if beta_v and beta_v == stable_v
                 else f"since {long_date(beta_at)}" if beta_v else "No beta right now; beta trackers follow stable")
    alpha_v, alpha_at = since("alpha")
    alpha_note = ("Same build as beta" if alpha_v and alpha_v == beta_v
                  else f"since {long_date(alpha_at)}" if alpha_v else "No alpha right now; alpha trackers follow beta")

    # ------------------------------------------------------------ overview --
    recent = "".join(
        f'<li><span class="d">{esc(s["date"])}</span><span><span class="pill c-{s["component"]}">{COMPONENT_NAMES[s["component"]]}</span> '
        f'<a href="{s["href"]}">{inline(s["title"])}</a>'
        f'{"<br><span class=small>" + inline(s["summary"]) + "</span>" if s["summary"] else ""}</span></li>'
        for s in stream[:10])
    overview = f"""
<div class="hero">
<div class="hero-main">
<p class="lede">Transit Tracker is an LED sign that shows live departure times for nearby
stops. <a href="https://edmontontransitriders.org/">Edmonton Transit Riders</a> builds and runs its own version
for signs in homes, shops and community spaces (<a href="https://edmontontransitriders.org/transittracker/">find out
more or get one</a>). This page tracks what’s being released, what’s in testing, and what changed.</p>
<a class="cta" href="https://configurator.edmontontransitriders.org/wificheck">{icon("wifi")}
  <span><strong>Thinking of getting one? Check your Wi-Fi first</strong>
  <span class="small muted">A five-minute test in your browser shows whether a tracker can use your network.</span></span></a>
<div class="pair">
  <div class="card stable"><div class="k">{icon("check-circle-fill")} Stable firmware</div>
    <div class="v"><a href="/firmware#{esc(stable_v)}" style="color:inherit">{esc(stable_v or "none")}</a></div>
    <div class="small muted">{"since " + long_date(stable_at) if stable_at else ""}</div></div>
  <div class="card beta"><div class="k">{icon("bug")} Beta firmware</div>
    <div class="v"><a href="/firmware#{esc(beta_v)}" style="color:inherit">{esc(beta_v or "none")}</a></div>
    <div class="small muted">{esc(beta_note)}</div></div>
</div>
<p class="small muted note">The connected count covers every tracker on ETR’s data servers, including ones running
stock upstream firmware. No locations or device details are published.</p>
</div>
  <div class="card live" id="live"><div class="k">{icon("broadcast")} Trackers connected now</div>
    <div class="v" id="live-n">&ndash;</div>
    <div class="small muted" id="live-when">Loading&hellip;</div>
    <ul class="bars" id="live-bars"></ul>
</div>
</div>
<script type="application/json" id="channels">{json.dumps(channels)}</script>

<h2>Recent changes</h2>
<ul class="feed">{recent}</ul>

<h2>What’s here</h2>
<div class="grid">
  <a class="card" href="/firmware" style="text-decoration:none;color:inherit"><div class="k">{icon("cpu")} Firmware</div>
    <p class="small" style="margin:6px 0 0">Every release, its status, release notes and checksums.</p></a>
  <a class="card" href="/configurator" style="text-decoration:none;color:inherit"><div class="k">{icon("window-sidebar")} Configurator</div>
    <p class="small" style="margin:6px 0 0">The web app for setting up a tracker.</p></a>
  <a class="card" href="/feeds" style="text-decoration:none;color:inherit"><div class="k">{icon("database")} Feeds</div>
    <p class="small" style="margin:6px 0 0">The data servers trackers get departures from, and which transit systems they cover.</p></a>
  <a class="card" href="/firmware#testing" style="text-decoration:none;color:inherit"><div class="k">{icon("bug")} Alpha and beta testing</div>
    <p class="small" style="margin:6px 0 0">Run new builds early and help catch problems.</p></a>
</div>
"""

    # ------------------------------------------- testing (beta + alpha) --
    report = (f'Email <a href="mailto:{esc(CONTACT_EMAIL)}">{esc(CONTACT_EMAIL)}</a> with the version '
              f'(shown on the tracker’s web page), what you saw, and when.' if CONTACT_EMAIL
              else 'Tell the ETR volunteer who set up your tracker, with the version (shown on the tracker’s web page), what you saw, and when.')
    testing = f"""
<h3 id="testing">Testing new builds: the beta and alpha programs</h3>
<p>Beta trackers get new firmware before stable, usually by a week or more. If something is wrong with a build, we
want to find out on a handful of trackers, not on every sign in the city.</p>

<h4>Beta: who should join</h4>

<p>Trackers in a home or anywhere someone will notice a problem and tell us. Signs in businesses and public spaces
that nobody watches day to day should stay on stable.</p>

<h4>Beta: how to join</h4>
<ol class="steps">
<li>Open the tracker’s own web page: type its address (for example <code>http://192.168.1.50</code>) into a browser
on the same Wi-Fi. Your router’s device list shows the address.</li>
<li>Set <strong>Update Channel</strong> to <strong>Beta</strong>.</li>
<li>Leave <strong>Auto-Update</strong> on. The tracker checks every few hours and installs the beta when it next checks.</li>
</ol>
<p>Your routes and display settings are kept through every update.</p>

<h4>Beta: how to leave</h4>
<p>Set <strong>Update Channel</strong> back to <strong>Stable</strong>. At its next check, the tracker installs the
current stable build, even if that is older than the beta it was running. That’s intended: it’s how a tracker
gets back to a known-good build.</p>

<h4>Alpha: by invitation</h4>
<p>Alpha trackers get a build as soon as it leaves the bench, days before beta. They are a few signs that ETR
volunteers see every day, in homes and private offices where an outage costs nothing. Alpha is not open for sign-up:
a build at this stage has only run on test units, and the point is that someone from ETR is standing in front of the
sign when it updates. If you host a tracker and want builds early, the beta channel is the one to join.</p>
<p class="small muted">The Alpha option appears under <strong>Update Channel</strong> on trackers running
<code>v3.3.2-etr.6</code> or later. A tracker set to Alpha when no alpha build is out simply follows beta.</p>

<h4>Reporting a problem</h4>
<p>{report}</p>

<h4>The first install needs a cable</h4>
<p class="small muted">Trackers running ETR builds from before the update channel (etr.1 and etr.2, which report
<code>dev</code>) can’t update themselves. They join the channel once they’re flashed with a current build
over USB, from <a href="https://configurator.edmontontransitriders.org/setup">Initial setup</a>.</p>
"""

    # ------------------------------------------------------------ firmware --
    firmware = f"""
<h2>Firmware</h2>
<p class="lede">Trackers check for new firmware every few hours and install it on their own, unless
<strong>Auto-Update</strong> is turned off on the tracker’s web page. Each tracker follows one channel:
<strong>Stable</strong> (the default), <strong>Beta</strong> or <strong>Alpha</strong>. A build reaches stable only
after running on alpha and then beta. All three channels serve exactly the same file; moving a build to the next
channel doesn’t rebuild it.</p>
<div class="grid">
  <div class="card stable"><div class="k">{icon("check-circle-fill")} Stable</div>
    <div class="v"><a href="#{esc(stable_v)}" style="color:inherit">{esc(stable_v or "none")}</a></div>
    <div class="small muted">{"since " + long_date(stable_at) if stable_at else ""}</div></div>
  <div class="card beta"><div class="k">{icon("bug")} Beta</div>
    <div class="v"><a href="#{esc(beta_v)}" style="color:inherit">{esc(beta_v or "none")}</a></div>
    <div class="small muted">{esc(beta_note)}</div></div>
  <div class="card alpha"><div class="k">{icon("bug")} Alpha</div>
    <div class="v"><a href="#{esc(alpha_v)}" style="color:inherit">{esc(alpha_v or "none")}</a></div>
    <div class="small muted">{esc(alpha_note)}</div></div>
</div>
<div class="callout small"><strong>How versions are named.</strong> <code>v3.3.2-etr.4</code> means: based on upstream
Transit Tracker <code>v3.3.2</code>, ETR build 4. The ETR number only ever goes up, even when the upstream version changes
(<code>v3.3.2-etr.7</code> could be followed by <code>v3.4.0-etr.8</code>). Builds made outside the release process report
<code>dev</code> and never update themselves.</div>
<h3 id="how-a-build-gets-here">How a build gets here</h3>
<div class="grid steps3">
  <div class="card"><div class="k">{icon("cpu")} 1. Bench</div>
    <p class="small" style="margin:6px 0">On test units at ETR, installed by cable. Never offered to anyone. To leave the
    bench, a build must pass all of these on the hardware it is for:</p>
    <ul class="small" style="margin:0;padding-left:1.1em">
      <li>Shows departures with correct colours and panel order</li>
      <li>No clipped letters and no visible flicker</li>
      <li>Settings survive a push from the configurator and a power cycle</li>
      <li>Runs 48 hours without restarting</li>
    </ul></div>
  <div class="card alpha"><div class="k">{icon("bug")} 2. Alpha</div>
    <p class="small" style="margin:6px 0">The first trackers outside the bench: a few that ETR volunteers look at every day,
    in places where a sign going dark bothers nobody. This is the first time a build installs itself over the air.
    To move on, a build needs:</p>
    <ul class="small" style="margin:0;padding-left:1.1em">
      <li>The update from the previous release installs on its own and keeps every setting</li>
      <li>At least 3 days on alpha</li>
      <li>No problem ETR can see on the sign or in the feed server’s connection log</li>
    </ul></div>
  <div class="card beta"><div class="k">{icon("bug")} 3. Beta</div>
    <p class="small" style="margin:6px 0">Installed automatically on trackers whose owners chose the
    <a href="#testing">Beta channel</a>. To move on, a build needs:</p>
    <ul class="small" style="margin:0;padding-left:1.1em">
      <li>At least 7 days on beta</li>
      <li>At least 2 to 3 trackers running it</li>
      <li>No problem reports</li>
      <li>No more reboots per tracker per day than the same trackers had on the current stable build
        (none at all, for trackers with no stable history). A tracker reboots itself after about 3–4 minutes
        without a connection to the feed; ETR counts these from the feed server’s connection log.</li>
    </ul></div>
  <div class="card stable"><div class="k">{icon("check-circle-fill")} 4. Stable</div>
    <p class="small" style="margin:6px 0">Every tracker, including signs in businesses that nobody watches day to day.
    If a problem turns up, the previous stable build goes straight back out; trackers reinstall it on their next check.</p></div>
</div>
<p class="small muted">Any exception to these steps is stated in that release’s notes. For a new hardware model with no
trackers in the field yet, ETR’s own test units stand in for alpha and beta testers. The alpha stage started with
<code>v3.3.2-etr.6</code>; earlier releases went from the bench straight to beta.</p>
<div class="links">
  <a href="{esc(SITE_URL)}/firmware/manifest.json">{icon("box-arrow-up-right")} Stable manifest</a>
  <a href="{esc(SITE_URL)}/firmware/beta/manifest.json">{icon("box-arrow-up-right")} Beta manifest</a>
  <a href="{esc(SITE_URL)}/firmware/alpha/manifest.json">{icon("box-arrow-up-right")} Alpha manifest</a>
</div>
{testing}
<h3 id="releases">Releases</h3>
{"".join(release_card(r) for r in releases)}
<h3>What ETR’s firmware adds to upstream</h3>
<ul>
<li><strong>Badge layout</strong> (optional): route numbers in coloured badges, with ETR’s route colours.</li>
<li><strong>Real-time indicators</strong>: wave, bar or dot, chosen in the configurator.</li>
<li><strong>ETR update channel</strong>: stable, beta and alpha, served by ETR, with the choice on the tracker itself.</li>
<li>ETR branding on the status screens.</li>
</ul>
"""

    # ------------------------------------------------------- configurator --
    # ---------------------------------------------------------- coverage --
    # devsite/coverage.json is refreshed by devsite/coverage.py (ETR's list
    # from ttapi/feeds_real.yaml; upstream's from tt.horner.tj/feeds plus its
    # published feed library for live status).
    cov = json.load(open(os.path.join(HERE, "coverage.json")))
    rail = json.load(open(os.path.join(HERE, "rail.json")))  # hand-checked, see its _how

    # Labels (Mike, 2026-11-15): Alberta feeds with a real-time URL are
    # "Live & Active"; elsewhere a real-time URL is configured but the page
    # says "Live Ready*" (turned on by request per transit authority).
    # Feeds TJ also serves (other than ETS) carry a dagger: subscribe via TJ.
    tj_codes = {r["code"] for r in cov["upstream"]}

    def etr_live(r):
        if r["live"] and r["region"] == "Alberta":
            return f'<td class="lv">{icon("check-circle-fill")} Live &amp; Active</td>'
        if r["live"]:
            return '<td class="rdy">Live Ready<a href="#cov-ready" class="fn">*</a></td>'
        return '<td class="muted">Schedule only</td>'

    def tj_live(r):
        if r["live"] is None:
            return '<td class="muted">Not known</td>'
        if r["live"]:
            return f'<td class="lv">{icon("check-circle-fill")} Live</td>'
        return '<td class="muted">Schedule only</td>'

    def trips(r):
        n = r.get("weekday_trips")
        return f'<td class="num">{n:,}</td>' if n is not None else '<td class="num muted">–</td>'

    def rail_line(r, server):
        out = []
        for label, ok in rail[server].get(r["code"], []):
            if ok is None:
                out.append(f'<span class="muted">{esc(label)}</span>')
            elif ok:
                out.append(f'<span class="lv">{icon("check-circle-fill")} {esc(label)}: live</span>')
            else:
                out.append(f'<span class="muted">{esc(label)}: schedule only</span>')
        return f'<div class="rail">{" · ".join(out)}</div>' if out else ""

    def cov_table(rows, label, live, mark=lambda r: "", server="etr"):
        order = ["Alberta", "British Columbia", "Saskatchewan", "Manitoba", "Ontario", "Quebec",
                 "Nova Scotia", "New Brunswick", "Prince Edward Island", "Newfoundland and Labrador"]
        groups = sorted({r["region"] for r in rows}, key=lambda g: (order.index(g) if g in order else len(order), g))
        body = []
        for g in groups:
            body.append(f'<tr class="grp"><th colspan="3" scope="colgroup">{esc(g)}</th></tr>')
            # Edmonton leads its province; the rest alphabetical.
            for r in sorted((r for r in rows if r["region"] == g), key=lambda r: (r["code"] != "ets", r["name"].lower())):
                body.append(f'<tr><td>{esc(r["name"])}{mark(r)}<div class="area">{esc(r["area"])}</div>{rail_line(r, server)}</td>'
                            f'{trips(r)}{live(r)}</tr>')
        return (f'<div class="tbl"><table class="cov"><caption>{label}</caption>'
                '<thead><tr><th scope="col">Transit system</th><th scope="col" class="num">Weekday trips</th>'
                '<th scope="col">Live times</th></tr></thead>'
                f'<tbody>{"".join(body)}</tbody></table></div>')

    def tj_mark(r):
        if r["code"] in tj_codes and r["code"] != "ets":
            return '<a href="#cov-tj" class="fn" aria-label="Also on TJ’s server">†</a>'
        return ""

    etr_rows = cov["etr"]
    tj_rows = [r for r in cov["upstream"] if r["region"] == "Canada"]
    for r in tj_rows:
        r["region"] = r.get("province") or "Canada"
    n_active = sum(1 for r in etr_rows if r["live"] and r["region"] == "Alberta")
    n_ready = sum(1 for r in etr_rows if r["live"] and r["region"] != "Alberta")
    cov_summary = (f"{len(etr_rows)} transit systems in every province, from Victoria to St. John’s. "
                   "Toronto, Ottawa, Montreal and Quebec City are on TJ’s server instead.")
    coverage_html = f"""<h2 id="coverage">Transit systems covered</h2>
<p class="lede">A tracker set up on ETR’s server (<code>realfeeds.edmontontransitriders.org</code>) can show any system in the
first table. TJ Horner’s server (<code>tt.horner.tj</code>) serves the Canadian systems in the second.
<strong>Weekday trips</strong> is how many bus, train or ferry runs the schedule has on a typical weekday
(Wednesday, {long_date(cov.get('trips_day', cov['checked']))}), as a sense of each system’s size.</p>
<p class="small" id="cov-rail"><strong>Trains, LRT and metro</strong> are listed under the system’s name, because
live data often covers buses only. Checked {long_date(rail['checked'])}, {esc(rail['checked_when'])}.
Only Calgary’s CTrain and Toronto’s streetcars had live times; Edmonton’s LRT is not in ETS’s live data.</p>
<p class="small" id="cov-ready"><strong class="rdy">* Live Ready:</strong> currently shows scheduled times. The agency publishes
live data, and live times are turned on by request, one transit authority at a time.</p>
<p class="small" id="cov-tj"><strong>† Also on TJ’s server:</strong> for real-time updates, subscribe to this system through
TJ’s server (<code>tt.horner.tj</code>) rather than ETR’s.</p>
{cov_table(etr_rows, f"ETR’s server: {len(etr_rows)} systems, {n_active} live and active, {n_ready} live ready", etr_live, tj_mark)}
<p class="small muted">Schedule-only systems with live data behind an API key: TransLink, GO Transit, Gatineau and exo.
The older <code>feeds.edmontontransitriders.org</code> server serves Edmonton only. Lists checked {long_date(cov['checked'])}.</p>
{cov_table(tj_rows, f"TJ’s server, Canada: {len(tj_rows)} systems, {sum(1 for r in tj_rows if r['live'])} with live times", tj_live, server="upstream")}
<p class="small muted">TJ’s live status comes from his published
<a href="https://github.com/tjhorner/transit-tracker-api/blob/main/docs/configuration/feed-library.md">feed library</a>.
Toronto’s count is buses and streetcars only: the subway is not in the schedule file TJ uses.</p>"""

    def changelog_page(c, intro, after=""):
        entries = "".join(entry_html(e) for e in changes[c]) or '<p class="muted">Nothing yet.</p>'
        return f"<h2>{COMPONENT_NAMES[c]}</h2>\n{intro}\n{entries}\n{after}"

    configurator = changelog_page("configurator", f"""<p class="lede">The web app for setting up a tracker: flashing,
Wi-Fi, routes and display settings, at <a href="https://configurator.edmontontransitriders.org">configurator.edmontontransitriders.org</a>.
Changes go live as soon as they’re published; there’s no beta channel for the configurator.</p>""")

    feeds = changelog_page("feeds", f"""<p class="lede">Every tracker connects to a data server for its departure times.
ETR runs its own, using TJ Horner’s <a href="https://github.com/tjhorner/transit-tracker-api">transit-tracker-api</a>.</p>
<div class="callout small"><strong>Transit systems covered:</strong> {cov_summary}
<a href="#coverage">See every transit system on ETR’s server and on TJ’s</a>.</div>""", coverage_html)

    notfound = """<h2>Page not found</h2><p>Try the <a href="/">overview</a>.</p>"""

    printpage = print_body()

    # Public venues from /live/sites.json (ttdash/collect.py: trackers ticked
    # "ETR public", name + address + coordinates only). The list works without
    # the map. Part of the overview since 2026-11-12 (/map 301s to /#where);
    # nginx gives / and /index.html a CSP that allows cdnjs + tiles.
    with open(os.path.join(HERE, "etr-basemap.js")) as f:
        basemap_js = f.read()
    where = f"""<h2 id="where">Where to see one</h2>
<p class="lede">These businesses and organizations host an Edmonton Transit Riders Transit Tracker where the public can see it.
Want one at your location? <a href="https://waitlist.edmontontransitriders.org/#business">Tell us you'd like to host one</a>.</p>
<link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/maplibre-gl/4.7.1/maplibre-gl.min.css" integrity="sha384-K282sW/zFjTkrjR/+yr1H+gCukuy4OEYrkXRybV88g7pk+kZZYpNV6SAV59NcgFg" crossorigin="anonymous">
<div id="map" role="region" aria-label="Map of public Transit Tracker locations"></div>
<ul class="sites" id="sites"><li class="muted">Loading locations…</li></ul>
<p class="muted small">Map data &copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors, tiles by <a href="https://openfreemap.org">OpenFreeMap</a>.</p>
<script src="https://cdnjs.cloudflare.com/ajax/libs/maplibre-gl/4.7.1/maplibre-gl.min.js" integrity="sha384-KKgyz2mG25bKJ1O2PyqTJPlAF8Kw2BpDmsLTNBXslICOBvhTAyF5F0XhLWF2ZovY" crossorigin="anonymous"></script>
<script>{basemap_js}</script>
<script>
(function(){{
  var PIN={json.dumps(icon("geo-alt-fill"))}, APPLE={json.dumps(icon("apple"))}, GOOGLE={json.dumps(icon("google"))};
  // Apple/Google Maps buttons: the dashboard's pasted links, or a search the
  // collector built. Only https links are ever turned into anchors.
  function dirLinks(s){{
    var d=document.createElement('div'); d.className='dir';
    [['apple_maps','Apple Maps',APPLE],['google_maps','Google Maps',GOOGLE]].forEach(function(x){{
      var u=s[x[0]]; if(!u||u.indexOf('https://')!==0) return;
      var a=document.createElement('a'); a.href=u; a.target='_blank'; a.rel='noopener noreferrer';
      a.innerHTML=x[2]; a.appendChild(document.createTextNode(x[1]));
      a.setAttribute('aria-label',x[1]+': '+s.name);
      d.appendChild(a);
    }});
    return d;
  }}
  var list=document.getElementById('sites'), map=null, markers=[];
  try{{
    // Same basemap + Day|Night control as the fleet dashboard (etr-basemap.js).
    map=new maplibregl.Map({{container:'map',style:ETRBasemap.placeholder(ETRBasemap.initialSkin('ttdev-skin','day')),
      center:[-113.4938,53.5461],zoom:11,attributionControl:{{compact:true}},cooperativeGestures:true}});
    map.addControl(new maplibregl.NavigationControl({{showCompass:false}}),'top-right');
    ETRBasemap.attach(map,{{storageKey:'ttdev-skin',initial:'day'}});
  }}catch(e){{document.getElementById('map').hidden=true;map=null;}}
  function popup(s){{
    var d=document.createElement('div'), b=document.createElement('strong'); b.textContent=s.name; d.appendChild(b);
    if(s.address){{var a=document.createElement('div'); a.className='addr'; a.textContent=s.address; d.appendChild(a);}}
    d.appendChild(dirLinks(s));
    return new maplibregl.Popup({{offset:14,closeButton:true,maxWidth:'240px'}}).setDOMContent(d);
  }}
  fetch('/live/sites.json',{{cache:'no-store'}}).then(function(r){{if(!r.ok)throw 0;return r.json();}}).then(function(d){{
    list.textContent='';
    if(!d.sites.length){{list.innerHTML='<li class="muted">No public locations yet.</li>';return;}}
    var bounds=map&&new maplibregl.LngLatBounds();
    d.sites.forEach(function(s,i){{
      var li=document.createElement('li'); li.innerHTML=PIN;
      var w=document.createElement('div'), n=document.createElement('button'); n.type='button'; n.textContent=s.name; w.appendChild(n);
      if(s.address){{var a=document.createElement('div'); a.className='addr'; a.textContent=s.address; w.appendChild(a);}}
      w.appendChild(dirLinks(s)); li.appendChild(w); list.appendChild(li);
      if(!map) return;
      var el=document.createElement('button'); el.type='button'; el.className='mk'; el.setAttribute('aria-label',s.name);
      var pop=popup(s);
      // Open popups sit above their pin: re-centre a little below the pin so
      // the whole popup is on screen, even at a phone's edge.
      pop.on('open',function(){{map.easeTo({{center:[s.lon,s.lat],offset:[0,90],duration:300}});}});
      var m=new maplibregl.Marker({{element:el}}).setLngLat([s.lon,s.lat]).setPopup(pop).addTo(map);
      markers.push(m); bounds.extend([s.lon,s.lat]);
      n.onclick=function(){{
        markers.forEach(function(o){{if(o!==m&&o.getPopup().isOpen())o.togglePopup();}});
        if(!m.getPopup().isOpen())m.togglePopup();
        map.flyTo({{center:[s.lon,s.lat],zoom:15,offset:[0,90]}});
        document.getElementById('map').scrollIntoView({{behavior:'smooth',block:'center'}});
      }};
    }});
    if(map&&d.sites.length>1) map.fitBounds(bounds,{{padding:60,maxZoom:14,duration:0}});
    else if(map) map.jumpTo({{center:[d.sites[0].lon,d.sites[0].lat],zoom:14}});
  }}).catch(function(){{list.innerHTML='<li class="muted">Locations are unavailable right now.</li>';}});
}})();
</script>"""

    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    pages = {
        "index": ("Transit Tracker development · ETR",
                  overview.replace("\n<h2>Recent changes</h2>", "\n" + where + "\n\n<h2>Recent changes</h2>", 1), True),
        "firmware": ("Firmware releases · ETR Transit Tracker", firmware, False),
        "configurator": ("Configurator changelog · ETR Transit Tracker", configurator, False),
        "feeds": ("Feeds changelog · ETR Transit Tracker", feeds, False),
        # /beta was its own page until 2026-11-13; old links land on the section.
        "beta": ("Beta program · ETR Transit Tracker",
                 '<h2>Beta program</h2><p>This page moved: <a href="/firmware#testing">Testing new builds</a>, '
                 'on the Firmware page.</p><script>location.replace("/firmware#testing")</script>', False),
        "print": ("Print a frame · ETR Transit Tracker", printpage, False),
        "404": ("Not found · ETR Transit Tracker", notfound, False),
    }
    for name, (title, body, js) in pages.items():
        with open(os.path.join(out, f"{name}.html"), "w") as f:
            f.write(page(name, title, body, counts_js=js))
    # /embed/where (2026-12-07, Mike: "an embedded option to put the 'Where to
    # see one' section ... on the WordPress editor" for
    # edmontontransitriders.org/transittracker/). The SAME section as the
    # overview, alone, for an <iframe>: light theme by default (?theme=dark),
    # ?heading=0 drops the h2, links open outside the frame, and the page posts
    # its height to the parent so the iframe can fit it. nginx gives this path
    # its own CSP: frame-ancestors edmontontransitriders.org only.
    os.makedirs(os.path.join(out, "embed"), exist_ok=True)
    with open(os.path.join(out, "embed", "where.html"), "w") as f:
        f.write(embed_page(where))
    for asset in ("etr-logo.svg", "favicon.svg"):
        shutil.copy(os.path.join(HERE, asset), out)
    shutil.copytree(os.path.join(HERE, "print"), os.path.join(out, "print"))
    # Unlisted proofs for partners (2026-11-17: /chamberdraft for the Edmonton
    # Chamber). Linked from no page and left out of every feed; each page
    # carries its own noindex. devsite/proofs/* lands at the site root.
    proofs = os.path.join(HERE, "proofs")
    if os.path.isdir(proofs):
        shutil.copytree(proofs, out, dirs_exist_ok=True)

    # ------------------------------------------------ machine-readable feeds --
    generated = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    pub = {
        "generated": generated,
        "channels": {c: {"version": v, "manifest": f"{SITE_URL}/firmware/{'' if c == 'stable' else c + '/'}manifest.json"}
                     for c, v in channels.items()},
        "firmware": [{k: r[k] for k in ("version", "upstream", "etr", "status", "withdrawn", "to_alpha", "to_beta", "to_stable",
                                         "superseded", "esphome", "firmware_commit", "component_commit", "files")}
                     | {"notes": r["notes_md"]} for r in releases],
        "changelog": {c: [{k: e[k] for k in ("date", "title")} | {"body": e["body_md"]} for e in entries]
                      for c, entries in changes.items()},
    }
    with open(os.path.join(out, "releases.json"), "w") as f:
        json.dump(pub, f, indent=2)

    base = DEV_SITE_URL or ""
    host = re.sub(r"^https?://", "", base) or "ttdev"
    items = []
    for s in stream[:40]:
        if s["component"] == "firmware":
            r = by_v.get(s["title"].split(" ")[0])
            content = markdown(r["notes_md"]) if r else ""
        else:
            e = next(e for e in changes[s["component"]] if e["date"] == s["date"] and e["title"] == s["title"])
            content = markdown(e["body_md"])
        items.append(f"""<entry>
<id>tag:{esc(host)},2026:{esc(s['href'])}:{esc(s['at'])}</id>
<title>{esc(COMPONENT_NAMES[s['component']] + ': ' + s['title'])}</title>
<updated>{esc(s['at'])}</updated>
<link href="{esc(base + s['href'])}"/>
<content type="html">{esc(content)}</content>
</entry>""")
    with open(os.path.join(out, "feed.xml"), "w") as f:
        f.write(f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<title>ETR Transit Tracker development</title>
<id>tag:{esc(host)},2026:feed</id>
<updated>{stream[0]['at'] if stream else generated}</updated>
<author><name>Edmonton Transit Riders</name></author>
<link rel="self" href="{esc(base)}/feed.xml"/>
<link href="{esc(base)}/"/>
{"".join(items)}
</feed>
""")
    print(f"  devsite built: {len(releases)} firmware releases, "
          f"{sum(len(v) for v in changes.values())} changelog entries -> {out}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    build(sys.argv[1])
