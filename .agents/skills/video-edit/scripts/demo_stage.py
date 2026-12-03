#!/usr/bin/env python3
"""demo_stage.py - screen-recording -> polished product demo (virtual camera on a styled stage).

Replicates what Screen Studio-style tools do, in plain Python (numpy + Pillow + ffmpeg pipes):
  * crops the browser/OS chrome, floats the app window (rounded corners, shadow, rim light) on a dark gradient stage
  * a virtual camera: keyframes (focus point + zoom) -> cubic-bezier eased -> Gaussian-smoothed path (no velocity kinks)
  * synthetic motion blur: sub-frame accumulation over a 180-degree shutter, only on frames where the camera really moves
  * ACTION-DRIVEN ZOOM: stay wide, punch in only on cursor moves / clicks (beats), follow the cursor, zoom back out
    (cursor + click track from scripts/cursor_events.py; `beats: "auto"` or explicit source times)
  * subtle subtitles (small text, soft pill, fades) per shot
  * transitions: dissolve (default, <= 0.3 s), push (whip with directional blur), dip-to-black
  * speed ramps per shot (typing / spinners at 3-6x), fade in / out, vignette, dither (no banding)
  * silent output, 24 fps by default (source fps), 4K by default; --q 0.5 gives a 1080p draft

usage: demo_stage.py <plan.json> [--q 1.0] [--only 0,3] [--out file.mp4] [--crf 14]
plan: see references/screen-demo-playbook.md ("Plan file"). `demo_stage.py --example` prints a skeleton.
Needs: numpy, pillow, ffmpeg. Run with the repo venv: .venv/bin/python
"""
import argparse, json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

WW, WH = 3840, 2160  # world = 4K stage; output = world * q

EXAMPLE = {
    "source": "recording.mp4", "out": "Product_Demo.mp4", "fps": 24,
    "crop": {"x": 0, "y": 128, "w": 1920, "h": 908},          # removes the browser tabs + URL bar
    "stage": {"win_frac": 0.927, "radius": 16, "glow": [[0.18, 0.1, 6, 38, 44], [0.88, 0.95, 16, 24, 52]]},
    "defaults": {"ease": "inout", "smooth": 0.12, "blur": 0.5, "trans": {"type": "dissolve", "d": 0.25}},
    "shots": [
        {"n": "hero", "src": 5.0, "sp": 1.0, "d": 6.0, "fadein": 0.6,
         "keys": [[0, 960, 454, 1.0], [1.9, 430, 540, 2.05, "out"], [4.7, 1370, 560, 1.6]]},
        {"n": "typing", "src": 520.0, "sp": 5.0, "d": 7.0, "trans": {"type": "push", "d": 0.4},
         "keys": [[0, 1280, 300, 1.25], [1.1, 1280, 330, 1.55], [7, 1290, 500, 1.62]]},
        {"n": "end", "src": 3.5, "sp": 1.0, "d": 5.0, "fadeout": 1.3, "keys": [[0, 430, 545, 2.05], [3.4, 960, 454, 1.0]]},
    ],
}

# ------------------------------------------------------------------ easing
def bezier(x1, y1, x2, y2):
    """CSS-style cubic-bezier(x1,y1,x2,y2) -> f(t) (Newton + bisection)."""
    def sx(t): return 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t * t * x2 + t ** 3
    def sy(t): return 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3
    def dx(t): return 3 * (1 - t) ** 2 * x1 + 6 * (1 - t) * t * (x2 - x1) + 3 * t * t * (1 - x2)
    def f(x):
        if x <= 0: return 0.0
        if x >= 1: return 1.0
        t = x
        for _ in range(8):
            e = sx(t) - x
            d = dx(t)
            if abs(e) < 1e-6 or abs(d) < 1e-6: break
            t -= e / d
        lo, hi = 0.0, 1.0
        if not (0 <= t <= 1):
            for _ in range(40):
                t = (lo + hi) / 2
                if sx(t) < x: lo = t
                else: hi = t
        return sy(t)
    return f

EASES = {
    "inout": bezier(0.65, 0.0, 0.35, 1.0),     # easeInOutCubic: balanced, the default for camera moves
    "soft":  bezier(0.45, 0.0, 0.15, 1.0),     # slow start, long settle (cinematic 500-800 ms moves)
    "out":   bezier(0.16, 1.0, 0.30, 1.0),     # expo-out: fast launch, very long settle (zoom-in on a target)
    "in":    bezier(0.55, 0.0, 1.0, 0.45),
    "linear": lambda x: min(max(x, 0.0), 1.0),
}

def ease_fn(name):
    if isinstance(name, (list, tuple)): return bezier(*name)
    return EASES[name or "inout"]

# ------------------------------------------------------------------ camera path
def camera_path(keys, nsub, default_ease, smooth_s, fps, sub):
    """Per-subframe (fx, fy, z) path for a shot. keys: [t, fx, fy, z, ease?]. Eased per segment, then Gaussian smoothed."""
    n = nsub
    ts = np.arange(n) / (fps * sub)
    out = np.zeros((n, 3), np.float64)
    for i, t in enumerate(ts):
        if t <= keys[0][0]:
            fx, fy, z = keys[0][1:4]
        elif t >= keys[-1][0]:
            fx, fy, z = keys[-1][1:4]
        else:
            for a, b in zip(keys, keys[1:]):
                if t <= b[0]:
                    e = ease_fn(b[4] if len(b) > 4 else default_ease)
                    u = e((t - a[0]) / (b[0] - a[0]))
                    fx = a[1] + (b[1] - a[1]) * u
                    fy = a[2] + (b[2] - a[2]) * u
                    z = math.exp(math.log(a[3]) + (math.log(b[3]) - math.log(a[3])) * u)  # zoom in log space
                    break
        out[i] = (fx, fy, math.log(z))
    sigma = smooth_s * fps * sub
    if sigma > 0.5:
        r = int(sigma * 3)
        k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2); k /= k.sum()
        pad = np.pad(out, ((r, r), (0, 0)), mode='edge')
        out = np.stack([np.convolve(pad[:, c], k, mode='valid') for c in range(3)], 1)
    out[:, 2] = np.exp(out[:, 2])
    return out


# ------------------------------------------------------------------ cursor track + click effects
APP_W, APP_H = 1920, 908
VIEW_W, VIEW_H = 2071.0, 1165.0       # app px visible at zoom 1 (stage scale); divide by zoom

class Cursor:
    """Cursor path, clicks and what each click DOES, from cursor_events.py output (8 fps frame differences, app pixels).
    stop   = cursor arrives and rests >= 0.3 s after a real move (a click is about to happen)
    effect = union of UI-change bursts in the next 0.9 s (small = button/menu/dialog, huge = page navigation)."""
    def __init__(self, path):
        rows = json.load(open(path))
        self.rows = rows
        pts = [(r['t'], r['cx'], r['cy']) for r in rows if r['n'] and r['n'] <= 60 and r['cx'] is not None]
        self.t = np.array([p[0] for p in pts]); self.x = np.array([p[1] for p in pts], float); self.y = np.array([p[2] for p in pts], float)
        self.bursts = [r for r in rows if r['n'] >= 100]
        self.stops = []
        for i in range(len(self.t) - 1):
            if self.t[i + 1] - self.t[i] < 0.3: continue
            j = np.searchsorted(self.t, self.t[i] - 1.0)
            if np.hypot(self.x[i] - self.x[j], self.y[i] - self.y[j]) >= 60:
                self.stops.append((float(self.t[i]) + 0.1, float(self.x[i]), float(self.y[i])))

    def at(self, t):
        if len(self.t) == 0: return 960.0, 454.0
        return float(np.interp(t, self.t, self.x)), float(np.interp(t, self.t, self.y))

    def moved_before(self, t, win=1.2, px=30):
        m = (self.t >= t - win) & (self.t <= t)
        if m.sum() < 2: return False
        return float(np.hypot(self.x[m].max() - self.x[m].min(), self.y[m].max() - self.y[m].min())) >= px

    def effect(self, t):
        """(bbox or None, nav?) of the UI change caused by a click at source time t."""
        rs = [r for r in self.bursts if t - 0.15 <= r['t'] <= t + 0.9 and r['bb']]
        if not rs: return None, False
        x0 = min(r['bb'][0] for r in rs); y0 = min(r['bb'][1] for r in rs)
        x1 = max(r['bb'][2] for r in rs); y1 = max(r['bb'][3] for r in rs)
        frac = (x1 - x0) * (y1 - y0) / float(APP_W * APP_H)
        nav = frac > 0.5 or any(r['n'] >= 30000 for r in rs)
        return [x0, y0, x1, y1], nav

    def clicks(self, src, span):
        """Click list in [src, src+span]: dicts t, x, y, box (effect bbox or None), nav."""
        cand = [(t, x, y) for t, x, y in self.stops]
        for r in self.bursts:                                  # clicks that followed motion but had no clean stop
            if self.moved_before(r['t']) and r['n'] <= 30000 and all(abs(r['t'] - c[0]) > 1.0 for c in cand):
                x, y = self.at(r['t']); cand.append((r['t'], x, y))
        out = []
        for t, x, y in sorted(cand):
            if not (src <= t <= src + span): continue
            if out and t - out[-1]['t'] < 0.7: continue
            box, nav = self.effect(t)
            out.append(dict(t=t, x=x, y=y, box=box, nav=nav))
        return out

HOME = (960.0, 454.0)

def fit_target(c, zmin, zmax):
    """Decide the framing from the click and its effect: small effect -> tight on both; dialog/panel -> frame the whole panel;
    page navigation -> stay loose (the page change is the story)."""
    x, y = c['x'], c['y']
    px0, py0, px1, py1 = x - 110, y - 80, x + 110, y + 80
    if c['box'] and not c['nav']:
        bx0, by0, bx1, by1 = c['box']
        px0, py0, px1, py1 = min(px0, bx0), min(py0, by0), max(px1, bx1), max(py1, by1)
    elif not c['box']:
        px0, py0, px1, py1 = x - 250, y - 150, x + 250, y + 150
    w, h = px1 - px0, py1 - py0
    z = min(VIEW_W / (w * 1.12 + 120), VIEW_H / (h * 1.12 + 100))
    z = max(zmin, min(zmax, z))
    if c['nav']: z = min(z, 1.35)
    cx, cy = (px0 + px1) / 2, (py0 + py1) / 2
    vw, vh = VIEW_W / z, VIEW_H / z
    cx = min(max(cx, x - 0.33 * vw), x + 0.33 * vw)       # cursor always stays inside the middle of the frame
    cy = min(max(cy, y - 0.33 * vh), y + 0.33 * vh)
    return cx, cy, z

def build_keys(shot, cur, fps, dfl):
    """Wide by default. EVERY click gets a zoom: ease in (finishing at the click), watch the effect, follow the cursor only when it
    leaves a dead zone, glide to the next click if close, then ease back out wide. Navigation clicks zoom out slowly (journey)."""
    d = shot['d']; sp = shot.get('sp', 1.0); src = shot['src']
    lead = shot.get('lead', dfl.get('beat_lead', 1.0))      # zoom-in duration, finishes at the click
    hold = shot.get('hold', dfl.get('beat_hold', 1.3))      # seconds kept zoomed after the click (read the effect)
    outd = shot.get('zout', dfl.get('beat_out', 1.4))       # zoom-out duration
    zmin = shot.get('zmin', dfl.get('beat_zmin', 1.35)); zmax = shot.get('zmax', dfl.get('beat_zmax', 1.9))
    dead = shot.get('dead', dfl.get('beat_dead', 0.18))     # cursor dead zone (fraction of the view) before the camera follows
    z_home = shot.get('z0', 1.0)
    beats = shot.get('beats', [])
    clicks = []
    if beats == 'auto' or shot.get('auto', False):
        clicks = cur.clicks(src, d * sp)
    manual = [b for b in (beats if isinstance(beats, list) else [])]
    for b in manual:
        t = b['at'] if isinstance(b, dict) else b
        if isinstance(b, dict) and b.get('pos'):
            clicks.append(dict(t=t, x=b['pos'][0], y=b['pos'][1], box=b.get('box'), nav=b.get('nav', False), pinned=True))
        else:
            x, y = cur.at(t); box, nav = cur.effect(t); clicks.append(dict(t=t, x=x, y=y, box=box, nav=nav))
    clicks.sort(key=lambda c: c['t'])
    cl = []
    for c in clicks:
        c['tb'] = (c['t'] - src) / sp
        if c['tb'] < lead * 0.5 or c['tb'] > d - 0.3: continue
        if cl and c['tb'] - cl[-1]['tb'] < 0.6: continue
        c['cx'], c['cy'], c['z'] = fit_target(c, zmin, zmax)
        c['h'] = 0.5 if c['nav'] else hold
        cl.append(c)
    shot['_beats_out'] = [(round(c['tb'], 2), round(c['z'], 2), 'nav' if c['nav'] else ('fx' if c['box'] else 'pt')) for c in cl]
    keys = [[0.0, HOME[0], HOME[1], z_home]]
    if not cl: return keys
    groups = []
    for c in cl:
        if groups and (c['tb'] - lead * 0.6) - (groups[-1][-1]['tb'] + groups[-1][-1]['h']) < outd * 0.7 and not groups[-1][-1]['nav']:
            groups[-1].append(c)
        else:
            groups.append([c])
    def cursor_pos(t_out, c):
        return (c['x'], c['y']) if c.get('pinned') else cur.at(src + t_out * sp)
    for g in groups:
        c0 = g[0]; ts = max(0.0, c0['tb'] - lead)
        if keys[-1][0] < ts - 0.05: keys.append([ts, HOME[0], HOME[1], z_home])
        keys.append([c0['tb'] - 0.1, c0['cx'], c0['cy'], c0['z'], 'soft'])
        fx, fy, z = c0['cx'], c0['cy'], c0['z']
        for i, c in enumerate(g):
            if i > 0:
                fx, fy, z = c['cx'], c['cy'], c['z']
                keys.append([max(keys[-1][0] + 0.1, c['tb'] - 0.35), fx, fy, z, 'soft'])
            end = c['tb'] + c['h']
            if i + 1 < len(g): end = min(end, g[i + 1]['tb'] - 0.4)
            t = max(keys[-1][0], c['tb']) + 0.35
            while t < end:                                       # follow only when the cursor leaves the dead zone
                x, y = cursor_pos(t, c); vw, vh = VIEW_W / z, VIEW_H / z
                if abs(x - fx) > dead * vw: fx += (x - fx) - math.copysign(dead * vw, x - fx)
                if abs(y - fy) > dead * vh: fy += (y - fy) - math.copysign(dead * vh, y - fy)
                keys.append([t, fx, fy, z, 'linear']); t += 0.35
        last = g[-1]; te = last['tb'] + last['h']
        od = outd * (1.3 if last['nav'] else 1.0)
        keys.append([max(keys[-1][0] + 0.1, te), fx, fy, z, 'linear'])
        keys.append([te + od, HOME[0], HOME[1], z_home, 'soft'])
    keys.sort(key=lambda k: k[0])
    return keys

# ------------------------------------------------------------------ subtitles
FONT_CANDIDATES = ['/System/Library/Fonts/Helvetica.ttc', '/System/Library/Fonts/SFNS.ttf', '/Library/Fonts/Arial.ttf',
                   '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf']

class Subs:
    """Small, soft-pill subtitles at the bottom centre; fade in/out 0.25 s. Screen-fixed (do not move with the camera)."""
    def __init__(self, plan, ow, oh):
        st = plan.get('subtitles', {})
        from PIL import ImageFont
        path = st.get('font') or next((f for f in FONT_CANDIDATES if os.path.exists(f)), None)
        self.size = int(oh * st.get('size', 0.024))
        self.font = ImageFont.truetype(path, self.size) if path else ImageFont.load_default()
        self.ow, self.oh = ow, oh
        self.y = int(oh * st.get('y', 0.945))
        self.pill = st.get('pill', 105); self.fade = st.get('fade', 0.25); self.cache = {}

    def layer(self, text):
        if text in self.cache: return self.cache[text]
        tmp = ImageDraw.Draw(Image.new('RGBA', (8, 8)))
        l, t, r, b = tmp.textbbox((0, 0), text, font=self.font)
        tw, th = r - l, b - t
        padx, pady = int(self.size * 0.9), int(self.size * 0.5)
        w, h = tw + 2 * padx, th + 2 * pady
        lay = Image.new('RGBA', (w, h), (0, 0, 0, 0)); d = ImageDraw.Draw(lay)
        d.rounded_rectangle([0, 0, w - 1, h - 1], radius=h // 2, fill=(6, 10, 16, self.pill))
        d.text((padx - l, pady - t), text, font=self.font, fill=(236, 242, 247, 235))
        self.cache[text] = lay
        return lay

    def apply(self, img, text, a):
        """a = 0..1 opacity."""
        if a <= 0.01: return img
        lay = self.layer(text)
        if a < 0.999:
            lay = lay.copy(); alpha = lay.getchannel('A').point(lambda v: int(v * a)); lay.putalpha(alpha)
        x = (self.ow - lay.width) // 2; y = self.y - lay.height // 2
        out = img.convert('RGBA'); out.alpha_composite(lay, (x, y))
        return out.convert('RGB')

def sub_alpha(t, t0, t1, fade):
    if t < t0 or t > t1: return 0.0
    return min(1.0, (t - t0) / fade, (t1 - t) / fade)

# ------------------------------------------------------------------ stage
class Stage:
    def __init__(self, plan, q):
        c = plan["crop"]; st = plan.get("stage", {})
        self.sw, self.sh = c["w"], c["h"]
        self.q = q; self.ow, self.oh = round(WW * q), round(WH * q)
        frac = st.get("win_frac", 0.927)
        win_w = WW * frac
        win_h = win_w * self.sh / self.sw
        if win_h > WH * 0.88:                       # tall sources: fit by height instead
            win_h = WH * 0.88; win_w = win_h * self.sw / self.sh
        self.win_w, self.win_h = int(win_w), int(win_h)
        self.k = self.win_w / self.sw
        self.x0 = (WW - self.win_w) // 2
        self.y0 = (WH - self.win_h) // 2 - 10
        self.radius = st.get("radius", 16)
        self.stage = self._stage(st)
        self.mask = self._mask()
        self.vig = self._vignette()

    def _stage(self, st):
        glow = st.get("glow", [[0.18, 0.1, 6, 38, 44], [0.88, 0.95, 16, 24, 52]])
        yy, xx = np.mgrid[0:WH // 2, 0:WW // 2].astype(np.float32)
        xx /= WW // 2; yy /= WH // 2
        img = np.zeros((WH // 2, WW // 2, 3), np.float32) + np.array(st.get("base", [4, 7, 11]), np.float32)
        for gx, gy, r, g, b in glow:
            w = np.exp(-(((xx - gx) / 0.5) ** 2 + ((yy - gy) / 0.55) ** 2))
            img += w[..., None] * np.array([r, g, b], np.float32)
        bg = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).resize((WW, WH), Image.BICUBIC)
        rad = int(self.radius * self.k)
        sh = Image.new('L', (WW, WH), 0)
        ImageDraw.Draw(sh).rounded_rectangle([self.x0, self.y0 + 40, self.x0 + self.win_w, self.y0 + self.win_h + 40], radius=rad, fill=190)
        bg = Image.composite(Image.new('RGB', (WW, WH)), bg, sh.filter(ImageFilter.GaussianBlur(70)))
        rim = Image.new('L', (WW, WH), 0); d = ImageDraw.Draw(rim)
        d.rounded_rectangle([self.x0 - 3, self.y0 - 3, self.x0 + self.win_w + 3, self.y0 + self.win_h + 3], radius=rad + 3, fill=255)
        d.rounded_rectangle([self.x0, self.y0, self.x0 + self.win_w, self.y0 + self.win_h], radius=rad, fill=0)
        rim = rim.filter(ImageFilter.GaussianBlur(1.2)).point(lambda v: int(v * 0.35))
        bg = Image.composite(Image.new('RGB', (WW, WH), tuple(st.get("rim", [60, 190, 200]))), bg, rim)
        rng = np.random.default_rng(7)  # dither: no banding in the gradient
        arr = np.asarray(bg).astype(np.int16) + rng.integers(-2, 3, (WH, WW, 1), dtype=np.int16)
        return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))

    def _mask(self):
        ss = 4
        m = Image.new('L', (self.sw * ss // 2, self.sh * ss // 2), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, m.width - 1, m.height - 1], radius=self.radius * ss // 2, fill=255)
        return m.resize((self.sw, self.sh), Image.LANCZOS)

    def _vignette(self):
        yy, xx = np.mgrid[0:self.oh, 0:self.ow].astype(np.float32)
        r = np.sqrt(((xx / self.ow - 0.5) / 0.75) ** 2 + ((yy / self.oh - 0.5) / 0.75) ** 2)
        v = 1.0 - 0.38 * np.clip(r - 0.35, 0, 1) ** 1.6
        return Image.fromarray((np.clip(v, 0, 1)[..., None] * np.ones((1, 1, 3)) * 255).astype(np.uint8))

    def frame(self, src_img, fx, fy, z):
        cx = self.x0 + fx * self.k; cy = self.y0 + fy * self.k
        hw, hh = WW / 2 / z, WH / 2 / z
        cx = min(max(cx, hw), WW - hw); cy = min(max(cy, hh), WH - hh)
        box = (cx - hw, cy - hh, cx + hw, cy + hh)
        out = self.stage.resize((self.ow, self.oh), Image.BICUBIC, box=box)
        s = z * self.q
        l = (self.x0 - box[0]) * s; t = (self.y0 - box[1]) * s
        r = l + self.win_w * s; b = t + self.win_h * s
        il, it = max(0, math.floor(l)), max(0, math.floor(t))
        ir, ib = min(self.ow, math.ceil(r)), min(self.oh, math.ceil(b))
        if ir > il and ib > it:
            sx = lambda x: (x - l) / (r - l) * self.sw
            sy = lambda y: (y - t) / (b - t) * self.sh
            sbox = (max(0.0, sx(il)), max(0.0, sy(it)), min(float(self.sw), sx(ir)), min(float(self.sh), sy(ib)))
            win = src_img.resize((ir - il, ib - it), Image.LANCZOS, box=sbox)
            msk = self.mask.resize((ir - il, ib - it), Image.BILINEAR, box=sbox)
            out.paste(win, (il, it), msk)
        return ImageChops.multiply(out, self.vig)

    def blurred(self, src_img, path, i, sub, shutter, strength):
        """Frame i with camera motion blur: average sub-frames across the shutter window (180 deg = 0.5 frame, centred)."""
        c = i * sub + sub // 2
        half = max(1, int(round(sub * shutter / 2)))
        a, b = path[max(0, c - half)], path[min(len(path) - 1, c + half)]
        shift = math.hypot((b[0] - a[0]) * self.k * b[2] * self.q, (b[1] - a[1]) * self.k * b[2] * self.q)
        zoomd = abs(math.log(b[2] / a[2])) * self.ow * 0.5
        mag = (shift + zoomd) * strength
        if mag < 2.5:
            return self.frame(src_img, *path[c])
        n = int(min(9, max(3, 2 + mag / 5)))
        idx = np.linspace(max(0, c - half), min(len(path) - 1, c + half), n)
        acc = None
        for j in idx:
            p = path[int(round(j))]
            arr = np.asarray(self.frame(src_img, p[0], p[1], p[2]), dtype=np.uint16)
            acc = arr.astype(np.uint32) if acc is None else acc + arr
        return Image.fromarray((acc // n).astype(np.uint8))

# ------------------------------------------------------------------ transitions
def dir_blur(img, px, vertical=False):
    """Directional (motion) blur by averaging shifted copies."""
    if px < 1.5: return img
    n = int(min(15, 3 + px / 6))
    acc = None
    a = np.asarray(img, dtype=np.uint16)
    w = a.shape[0 if vertical else 1]
    for k in range(n):
        off = int(round((k / (n - 1) - 0.5) * px))
        sh = np.roll(a, off, axis=0 if vertical else 1)
        acc = sh.astype(np.uint32) if acc is None else acc + sh
    return Image.fromarray((acc // n).astype(np.uint8))

def push_frame(a_img, b_img, u, ow, strength=0.30):
    """Whip: A slides out left, B slides in from the right, crossfade at the middle, directional blur peaks at the middle."""
    e = EASES["inout"](u)
    off = int(ow * strength)
    sa = Image.new('RGB', a_img.size); sa.paste(a_img, (-int(e * off), 0))
    sb = Image.new('RGB', b_img.size); sb.paste(b_img, (int((1 - e) * off), 0))
    v = math.sin(math.pi * u)                      # blur envelope
    px = v * ow * 0.05
    sa, sb = dir_blur(sa, px), dir_blur(sb, px)
    return Image.blend(sa, sb, min(max((e - 0.25) / 0.5, 0.0), 1.0))

def dip_frame(a_img, b_img, u):
    black = Image.new('RGB', a_img.size)
    return Image.blend(a_img, black, min(u * 2, 1.0)) if u < 0.5 else Image.blend(black, b_img, (u - 0.5) * 2)

def transition(kind, a_img, b_img, u, ow):
    if kind == "push": return push_frame(a_img, b_img, u, ow)
    if kind == "dip": return dip_frame(a_img, b_img, u)
    return Image.blend(a_img, b_img, EASES["inout"](u))      # dissolve

# ------------------------------------------------------------------ io
def open_src(plan, src_t, sp, nframes, fps):
    c = plan["crop"]
    dur = nframes / fps * sp + 0.5
    vf = f"crop={c['w']}:{c['h']}:{c['x']}:{c['y']},scale=in_color_matrix=bt709:in_range=tv,setpts=PTS/{sp},fps={fps}"
    cmd = ['ffmpeg', '-v', 'error', '-ss', f'{src_t}', '-t', f'{dur}', '-i', plan['_src'], '-vf', vf,
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-frames:v', str(nframes), '-']
    return subprocess.Popen(cmd, stdout=subprocess.PIPE)

def read_frames(plan, shot, n, fps):
    sw, sh = plan["crop"]["w"], plan["crop"]["h"]
    p = open_src(plan, shot["src"], shot.get("sp", 1.0), n, fps)
    size = sw * sh * 3; last = None
    for i in range(n):
        buf = p.stdout.read(size)
        if len(buf) == size:
            last = Image.frombuffer('RGB', (sw, sh), buf, 'raw', 'RGB', 0, 1)
        elif last is None:
            raise RuntimeError('no frames for ' + shot.get('n', '?'))
        yield i, last
    p.stdout.close(); p.wait()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('plan', nargs='?')
    ap.add_argument('--q', type=float, default=1.0)
    ap.add_argument('--only', default='')
    ap.add_argument('--out', default='')
    ap.add_argument('--crf', default='14')
    ap.add_argument('--example', action='store_true')
    ap.add_argument('--no-blur', action='store_true')
    ap.add_argument('--suggest', action='store_true', help='print the zoom beats the planner picked per shot, then exit')
    a = ap.parse_args()
    if a.example:
        print(json.dumps(EXAMPLE, indent=1)); return
    if not a.plan: ap.error('plan.json required')
    base = os.path.dirname(os.path.abspath(a.plan))
    plan = json.load(open(a.plan))
    plan['_src'] = plan['source'] if os.path.isabs(plan['source']) else os.path.normpath(os.path.join(base, plan['source']))
    fps = plan.get('fps', 24)
    dfl = plan.get('defaults', {})
    sub = 4                                               # path samples per frame (for blur)
    shutter = 0.5                                         # 180 degrees
    shots = plan['shots']
    if a.only:
        shots = [shots[int(i)] for i in a.only.split(',')]
    st = Stage(plan, a.q)
    cur = None
    if plan.get('cursor'):
        cp = plan['cursor'] if os.path.isabs(plan['cursor']) else os.path.normpath(os.path.join(base, plan['cursor']))
        cur = Cursor(cp)
    if a.suggest:
        for si, shot in enumerate(shots):
            if cur and 'keys' not in shot:
                build_keys(shot, cur, fps, dfl)
                print(si, shot.get('n', ''), 'clicks(out s, zoom, kind)=', shot['_beats_out'])
        return
    subs = Subs(plan, st.ow, st.oh) if any(('sub' in s_ or 'subs' in s_) for s_ in shots) else None
    out_path = a.out or (plan['out'] if os.path.isabs(plan['out']) else os.path.normpath(os.path.join(base, plan['out'])))
    enc = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{st.ow}x{st.oh}', '-r', str(fps), '-i', '-',
           '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p', '-c:v', 'libx264', '-preset', 'medium', '-crf', a.crf,
           '-bsf:v', 'h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0',
           '-movflags', '+faststart', '-an', out_path]
    e = subprocess.Popen(enc, stdin=subprocess.PIPE)
    pending = []; pend_kind = 'dissolve'; total = 0
    for si, shot in enumerate(shots):
        trans = shot.get('trans') or dfl.get('trans') or {'type': 'dissolve', 'd': 0.25}
        # the transition INTO this shot is defined on this shot; the tail of the previous shot was rendered with its own overlap
        ov_next = 0
        if si + 1 < len(shots):
            nt = shots[si + 1].get('trans') or dfl.get('trans') or {'type': 'dissolve', 'd': 0.25}
            ov_next = round(nt['d'] * fps)
        nvis = round(shot['d'] * fps)
        n = nvis + ov_next
        fin = round(shot.get('fadein', 0) * fps); fout = round(shot.get('fadeout', 0) * fps)
        ease = shot.get('ease', dfl.get('ease', 'inout'))
        smooth = shot.get('smooth', dfl.get('smooth', 0.30 if 'beats' in shot else 0.12))
        blur = 0.0 if a.no_blur else shot.get('blur', dfl.get('blur', 0.5))
        if 'keys' not in shot:
            if cur is None: raise SystemExit('shot without keys needs plan["cursor"] (run cursor_events.py)')
            shot['keys'] = build_keys(shot, cur, fps, dfl)
        path = camera_path(shot['keys'], n * sub + sub, ease, smooth, fps, sub)
        stexts = shot.get('subs') or ([[0.35, shot['d'] - 0.2, shot['sub']]] if shot.get('sub') else [])
        tail = []
        for i, img in read_frames(plan, shot, n, fps):
            c = i * sub + sub // 2
            f = st.blurred(img, path, i, sub, shutter, blur) if blur > 0 else st.frame(img, *path[c])
            if pending and i < len(pending):
                f = transition(pend_kind, pending[i], f, (i + 1) / (len(pending) + 1), st.ow)
            if subs and stexts:
                for s0, s1, txt in stexts:
                    al = sub_alpha(i / fps, s0, s1, subs.fade)
                    if al > 0: f = subs.apply(f, txt, al)
            if fin and i < fin:
                f = Image.blend(Image.new('RGB', f.size), f, EASES['inout']((i + 1) / fin))
            if i >= nvis:
                tail.append(f); continue
            if fout and i >= nvis - fout:
                f = Image.blend(f, Image.new('RGB', f.size), EASES['inout']((i - (nvis - fout) + 1) / fout))
            e.stdin.write(f.tobytes()); total += 1
        pending = tail
        pend_kind = (shots[si + 1].get('trans') or dfl.get('trans') or {'type': 'dissolve'}).get('type', 'dissolve') if si + 1 < len(shots) else 'dissolve'
        print(f"[{si}] {shot.get('n', '')} done frames={total}", file=sys.stderr, flush=True)
    e.stdin.close(); e.wait()
    print(json.dumps({'frames': total, 'seconds': round(total / fps, 2), 'out': out_path}))

if __name__ == '__main__':
    main()
