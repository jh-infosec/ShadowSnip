"""Turn the renders into the pictures ShadowSnip ships. bake.py RENDERS SHADOWFAX OUT"""
import os, sys, math
import numpy as np
from scipy.ndimage import gaussian_filter
from PIL import Image, ImageFilter
R, SF, OUT = sys.argv[1:4]
os.makedirs(OUT, exist_ok=True)
SCENE = SF + "/frontend/src/scene/"
LIGHT = {"s": (63, 226, 184), "f": (63, 226, 184), "c": (255, 150, 72)}
NAME = {"s": "shadowfax", "f": "faceplate", "c": "copper"}
def save(im, name, q=88):
    p = f"{OUT}/{name}.webp"; im.save(p, quality=q, method=6, alpha_quality=94); print(name, im.size, os.path.getsize(p) // 1024, "KB")
def arr(im): return np.asarray(im).astype(float)
def img(a): return Image.fromarray(np.clip(a, 0, 255).astype("uint8"))
def blur(a, r): return arr(img(a).filter(ImageFilter.GaussianBlur(r)))

def key(path, gain=1.0, line=None, glow=0.0, lift=0.0, y=96, flat=0.0, grey=0.0):
    im = Image.open(path).convert("RGBA"); a = arr(im)
    a[..., :3] = a[..., :3] * gain + lift * (a[..., 3:] / 255)
    if flat:        # a paler steel with less grain, for dark words to be read on
        on = a[..., :3].max(2, keepdims=True) > 46; mid = a[40:100, 80:400, :3].mean((0, 1)); a[..., :3] = np.where(on, a[..., :3] * (1 - flat) + mid * 1.12 * flat, a[..., :3])
        if grey: l = a[..., :3].mean(2, keepdims=True); a[..., :3] = a[..., :3] * (1 - grey) + l * grey
    if line:
        h, w = a.shape[:2]; m = np.zeros((h, w)); m[y:y + 4, 66:w - 66] = 255
        halo = blur(m, 9) * 1.5 + blur(m, 3) * .9
        for c in range(3): a[..., c] += halo / 255 * line[c] * .8 * glow
        core = m[..., None] / 255 * glow; a[..., :3] = a[..., :3] * (1 - core) + (np.array(line) * .5 + 127) * core
    return img(a).crop(BOX)
BOX = (36, 20, 448, 128)

def orb(size, rad, col):
    """The live core: a globe of lines that wander, with points of light along them."""
    k = 2; n = size * k; c = n / 2; r = rad * k; rng = np.random.default_rng(11)
    fine = np.zeros((n, n)); dots = np.zeros((n, n)); warm = np.zeros((n, n))
    def put(layer, x, y, v, w=1):
        xi, yi = np.floor(x).astype(int), np.floor(y).astype(int); fx, fy = x - xi, y - yi
        for dx in (0, 1):
            for dy in (0, 1): np.add.at(layer, (np.clip(yi + dy, 0, n - 1), np.clip(xi + dx, 0, n - 1)), v * np.abs(1 - dx - fx) * np.abs(1 - dy - fy))
    ph = rng.uniform(0, 7, 8)
    def surf(lat, lon):
        d = 1 + .018 * np.sin(3 * lon + ph[0] + 2 * lat) + .016 * np.sin(5 * lat - 2 * lon + ph[1]) + .012 * np.sin(7 * lon + ph[2])
        la = lat + .09 * np.sin(2.3 * lon + ph[3] + lat * 3) + .05 * np.sin(5.1 * lon + ph[4])
        x, y, z = np.cos(la) * np.sin(lon) * d, np.sin(la) * d, np.cos(la) * np.cos(lon) * d
        t = -.42; return x * .97, y * math.cos(t) - z * math.sin(t), y * math.sin(t) + z * math.cos(t)
    for lat in np.linspace(-1.48, 1.48, 30):
        m = int(5200 * max(.15, math.cos(lat))); lon = np.linspace(-math.pi, math.pi, m); x, y, z = surf(np.full(m, lat), lon)
        face = np.clip(.5 + .5 * z, 0, 1); edge = np.hypot(x, y); v = (.10 + .55 * face ** 2) * (.55 + .75 * edge ** 3); v *= .45 + .75 * np.clip(.5 + .5 * np.sin(lon * 2.1 + lat * 5 + ph[5]), 0, 1)
        put(fine, c + x * r, c - y * r, v)
        q = max(10, int(120 * math.cos(lat))); lon = rng.uniform(-math.pi, math.pi, q); x, y, z = surf(np.full(q, lat), lon); f = np.clip(.5 + .5 * z, 0, 1); s = rng.random(q) ** 2.2 * (.25 + .9 * f)
        hot = rng.random(q) < .09
        put(dots, c + x[~hot] * r, c - y[~hot] * r, s[~hot]); put(warm, c + x[hot] * r, c - y[hot] * r, s[hot])
    for lon in np.linspace(-math.pi, math.pi, 22, endpoint=False):
        la = np.linspace(-1.5, 1.5, 2600); x, y, z = surf(la, np.full_like(la, lon) + .12 * np.sin(la * 3 + lon)); put(fine, c + x * r, c - y * r, .16 * np.clip(.3 + z, 0, 1))
    def soft(a, s): return gaussian_filter(a.astype("float32"), s)
    f = soft(fine, .9) * 190 + soft(fine, 4) * 120 + soft(fine, 16) * 60; d = soft(dots, 1.7) * 6500 + soft(dots, 6) * 7000; w = soft(warm, 1.7) * 6500 + soft(warm, 6) * 7000
    col = np.array(col, float); white = col * .35 + 255 * .65; amber = np.array((255, 176, 92) if col[1] > col[0] else (255, 236, 205), float)
    a = f[..., None] / 255 * col + d[..., None] / 255 * white + w[..., None] / 255 * amber
    a = 255 * (1 - np.exp(-a / 170)); return arr(img(a).resize((size, size), Image.LANCZOS))

def eye(k):
    """The whole machine: cables, the light in them, the ring, its core and the glass."""
    U = 200; n = 1100; col = np.array(LIGHT[k], float); cab = arr(Image.open(f"{R}/{k}_cables.png").convert("RGBA").resize((n, n)))
    yy, xx = np.mgrid[0:n, 0:n]; rr = np.hypot(xx - n / 2 + .5, yy - n / 2 + .5) / U
    ins = arr(Image.open(f"{R}/{k}_inside.png").convert("L").resize((n, n))); ins = np.clip(ins - 6, 0, 255) * 1.05 * np.clip((rr - 1.0) / .03, 0, 1)
    light = ins + blur(ins, 7) * .9 + blur(ins, 26) * 1.0
    halo = np.exp(-np.clip(rr - 1.0, 0, 9) / .16) * (rr > .95) * 105 + np.exp(-np.clip(rr - 1.0, 0, 9) / .5) * 26 * (rr > .95)
    # Not all at once: some cables are carrying, most are only warm.
    an = np.arctan2(yy - n / 2, xx - n / 2); some = np.clip(.5 + .5 * np.sin(an * 3 + 1.1) + .35 * np.sin(an * 7 + .4), 0, 1) ** 1.6
    light = light * (.13 + .42 * some) * (.45 + .55 * np.clip((2.4 - rr) / 1.2, 0, 1)) + halo * (.42 + .3 * some)
    al = cab[..., 3:] / 255; base = cab[..., :3] * al; add = light[..., None] / 255 * col; white = np.clip(light - 190, 0, 255)[..., None] * .8
    rgb = base + add * (1 - .25 * al) + white; a = np.maximum(al[..., 0], np.clip(add.max(2) / 255, 0, 1))
    ring = arr(Image.open(f"{R}/{k}_ring.png").convert("RGBA").resize((448, 448), Image.LANCZOS)); o = (n - 448) // 2
    core = orb(448, 117, LIGHT[k]); dome = arr(Image.open(f"{R}/{k}_dome.png").convert("RGB").resize((320, 320), Image.LANCZOS)); g = np.zeros((448, 448, 3)); g[64:384, 64:384] = np.clip(dome - 4, 0, 255)
    y2, x2 = np.mgrid[0:448, 0:448]; r2 = np.hypot(x2 - 223.5, y2 - 223.5) / 160; g *= (.18 + .62 * np.clip((r2 - .22) / .36, 0, 1) ** 1.2)[..., None]
    ra = ring[..., 3:] / 255; inside = (np.hypot(x2 - 223.5, y2 - 223.5) < 150)[..., None]
    face = ring[..., :3] + inside * (core + blur(core, 20) * .5) + g
    s = np.s_[o:o + 448, o:o + 448]; rgb[s] = rgb[s] * (1 - ra) + face * ra; a[s] = np.maximum(a[s], ra[..., 0])
    fade = np.clip((2.72 - rr) / .95, 0, 1) ** 1.1; a *= fade
    un = np.where(a[..., None] > .004, np.clip(rgb, 0, 255) * fade[..., None] / np.maximum(a[..., None], .004), 0)
    save(img(np.dstack([un, a * 255])), NAME[k] + "-eye", 86)

def case(src, name):
    im = Image.open(src).convert("RGBA"); a = arr(im); h, w = a.shape[:2]; yy, xx = np.mgrid[0:h, 0:w]
    k = np.clip(np.minimum(np.minimum(xx, w - 1 - xx), np.minimum(yy, h - 1 - yy)) / 26, 0, 1) ** 1.3
    a[..., 3] = np.where(a[..., :3].max(2) < 9, a[..., 3] * k, a[..., 3]); save(img(a), name, 88)

def main(only=None):
    for k in "sfc":
        n = NAME[k]; col = LIGHT[k]; pale = k == "f"
        P = lambda w: f"{R}/{k}_{w}.png"
        if os.path.exists(P("keyld")):
            g = 1.95 if pale else 1.0; fl = .55 if pale else 0; gr = .45 if pale else 0
            save(key(P("keyn"), g, flat=fl, grey=gr), n + "-key", 92); save(key(P("keyn"), g * 1.18, col, .55, 6, flat=fl, grey=gr), n + "-key-hover", 92); save(key(P("keyd"), g * .95, flat=fl, grey=gr), n + "-key-down", 92)
            save(key(P("keyd"), g, col, 1.0, 0, 104, flat=fl, grey=gr), n + "-key-on", 92)
            g = 2.1 if k == "s" else 1.85 if k == "c" else 1.5; fl = .5 if k != "f" else .2; gr = .45 if k == "s" else 0
            save(key(P("keyl"), g, flat=fl, grey=gr), n + "-main", 92); save(key(P("keyl"), g * 1.14, None, 0, 6, flat=fl, grey=gr), n + "-main-hover", 92); save(key(P("keyld"), g, flat=fl, grey=gr), n + "-main-down", 92)
        for c, to in (("casew", "wide"), ("caseb", "box"), ("caseo", "strip")):
            if os.path.exists(P(c)): case(P(c), f"{n}-{to}")
        if os.path.exists(P("sheet")):
            a = arr(Image.open(P("sheet")).convert("RGB")); a *= a.mean((0, 2))[a.shape[1] // 2] / a.mean((0, 2), keepdims=True); save(img(a).crop((200, 0, 700, 80)), n + "-sheet", 82)
        if os.path.exists(f"{R}/{k}_inside.png"): eye(k)
    for c, to in (("m", "amber"), ("t", "teal")):
        p = f"{R}/lamp{c}.png"
        if os.path.exists(p): im = Image.open(p).convert("RGBA"); save(im.crop((9, 9, im.width - 9, im.height - 9)), "lamp-" + to, 92)
    if os.path.exists(R + "/face.png"): save(Image.open(R + "/face.png").convert("RGB"), "faceplate-room", 84)
    if os.path.exists(R + "/inner.png"): save(Image.open(R + "/inner.png").convert("RGB"), "faceplate-inner", 84)
    if os.path.exists(R + "/c_room.png"): save(Image.open(R + "/c_room.png").convert("RGB"), "copper-room", 80)
    Image.open(SCENE + "room.webp"); 
    for a, b in (("room", "shadowfax-room"), ("con-weave", "weave")):
        open(f"{OUT}/{b}.webp", "wb").write(open(SCENE + a + ".webp", "rb").read())
    from fontTools.ttLib import TTFont
    for w in (400, 600, 700): f = TTFont(f"{SF}/frontend/src/fonts/sora-latin-{w}-normal.woff2"); f.flavor = None; f.save(f"{OUT}/sora-{w}.ttf"); print("sora", w, os.path.getsize(f"{OUT}/sora-{w}.ttf"), f["name"].getDebugName(1), f["name"].getDebugName(2), f["name"].getDebugName(16))
main()
