"""Rebuild the Europe menu screens from the US remaster's own pictures.

Fear Effect: the US pack's menu sheets (texupload images) are the base. The Spanish and Italian
sheets differ from the US ones only where the words are, so the US words are painted out and the
European words are set in Special Elite, the face of the US letters, at the US size and colour.
The title tiles and the Cross button are cut from the US pictures. The language screen has no US
counterpart: its seal is the original picture scaled per palette index, the title tiles, Cross and
"select" come from the US sheets, and the flags are drawn from their official vector geometry.

Fear Effect 2: the US labels came from third_party/fe2_remaster/scripts/redraw_ui.py (Oswald, fitted
to the original letters); the French and German labels and the language screen use the same fit,
and its flags are vector drawings.

Each European sheet is written as a full-colour image for its own palette (the palette hash is the
XXH3 of the disc palette up to the highest index used) and as an index map for faded palettes.
Real-ESRGAN is not used anywhere.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import cv2
import numpy as np
import skia
import xxhash
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage
from scipy.ndimage import distance_transform_edt, gaussian_filter

ROOT = Path(r"F:\Fear Effect - Project Helix")
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "fe_port" / "tools" / "recomp"))
sys.path.insert(0, str(ROOT / "fe_port" / "third_party" / "fe2_remaster" / "scripts"))
from disc import Disc  # noqa: E402

S = 8
US1 = ROOT / "fe_standalone" / "discs" / "fe1" / "Fear Effect (USA) (Disc 1).cue"
FE1 = ROOT / "fe_port" / "out" / "eu" / "fe1" / "Fear Effect (Europe) (En,Es,It) (Disc 1).cue"
FE2 = ROOT / "fe_port" / "out" / "eu" / "fe2" / "Fear Effect 2 - Retro Helix (Europe) (En,Fr,De) (Disc 1).cue"
OUT1 = HERE / "data" / "fe1" / "textures" / "SLUS-00920" / "replacements"
OUT2 = HERE / "data" / "fe2" / "textures" / "SLUS-01266" / "replacements"
FACE = HERE / "src" / "fonts" / "SpecialElite-Regular.ttf"
FLAGS = HERE / "flags"
PREVIEW = HERE / "usa-compare" / "final"


# ---------------------------------------------------------------- disc pictures

def entries(data):
    folders = struct.unpack_from("<I", data, 4)[0]
    for f in range(folders):
        fo = 8 + f * 0x1C
        type_off, type_count = struct.unpack_from("<II", data, fo + 0x14)
        for t in range(type_count):
            file_off, file_count = struct.unpack_from("<II", data, type_off + t * 16)
            for i in range(file_count):
                eo = file_off + i * 0x24
                name = data[eo:eo + 0x14].split(b"\0", 1)[0].decode("ascii", "replace")
                off, _ft, size = struct.unpack_from("<III", data, eo + 0x14)
                yield name, data[off:off + size]


def decode(blob):
    if len(blob) < 20 or struct.unpack_from("<I", blob, 0)[0] != 0x10:
        return None
    flags = struct.unpack_from("<I", blob, 4)[0]
    if flags not in (8, 9):
        return None
    bpp = 4 if flags == 8 else 8
    bl, _x, _y, cw, ch = struct.unpack_from("<IHHHH", blob, 8)
    n = min(cw * max(ch, 1), 256 if bpp == 8 else 16)
    pal = np.array(struct.unpack_from("<%dH" % n, blob, 20), np.uint16)
    o = 8 + bl
    _bl, _x, _y, ww, h = struct.unpack_from("<IHHHH", blob, o)
    raw = blob[o + 12:o + 12 + ww * 2 * h]
    words = np.frombuffer(raw, dtype="<u2").reshape(h, ww)
    if bpp == 4:
        idx = np.stack([(words >> s) & 15 for s in (0, 4, 8, 12)], -1).reshape(h, ww * 4)
    else:
        idx = np.stack([words & 255, words >> 8], -1).reshape(h, ww * 2)
    return {"idx": idx.astype(np.int32), "pal": pal, "hash": xxhash.xxh3_64_intdigest(raw), "mode": 1 if bpp == 8 else 0}


def wad(disc, path):
    return {n.upper(): b for n, b in entries(disc.file(path))}


def sheet(blobs, name):
    t = decode(blobs[name.upper()])
    t["name"] = name.upper()
    return t


def pal_rgb(pal):
    rgb = np.zeros((max(len(pal), 1), 3), np.float32)
    rgb[:, 0] = (pal & 31) << 3
    rgb[:, 1] = ((pal >> 5) & 31) << 3
    rgb[:, 2] = ((pal >> 10) & 31) << 3
    return rgb


def paint(t):
    cols = pal_rgb(t["pal"])
    return cols[np.clip(t["idx"], 0, len(cols) - 1)]


def us_picture(t):
    """The US pack's full-colour image of this sheet, as float RGB at 8x."""
    files = sorted(OUT1.glob("texupload-*-%016X-*.png" % t["hash"]))
    if not files:
        raise SystemExit("no US picture for %s %016X" % (t["name"], t["hash"]))
    return np.asarray(Image.open(files[0]).convert("RGB")).astype(np.float32)


def up(mask, n=S):
    return np.kron(mask.astype(np.uint8), np.ones((n, n), np.uint8)).astype(bool)


# ---------------------------------------------------------------- writing

def quantize(rgb, pal):
    cols = pal_rgb(pal)
    q = np.clip(np.rint(rgb / 8.0), 0, 31).astype(np.int32)
    rr, gg, bb = np.mgrid[0:32, 0:32, 0:32]
    grid5 = np.stack([rr, gg, bb], -1).reshape(-1, 3).astype(np.float32)
    best = np.zeros(grid5.shape[0], np.int32)
    bestd = np.full(grid5.shape[0], 1e18)
    for i in range(0, len(cols), 16):
        sl = cols[i:i + 16] / 8.0
        d = ((grid5[:, None, :] - sl[None, :, :]) ** 2).sum(-1)
        j = d.argmin(1)
        dd = d[np.arange(len(grid5)), j]
        take = dd < bestd
        best[take] = i + j[take]
        bestd[take] = dd[take]
    key = ((q[..., 0] << 10) | (q[..., 1] << 5) | q[..., 2]).ravel()
    got = best[key].reshape(rgb.shape[:2])
    pr = cols[got]
    lum_p = np.maximum((pr * pr).sum(-1), 1.0)
    gain = np.clip((rgb * pr).sum(-1) / lum_p, 0.45, 1.7)
    return got.astype(np.uint8), np.clip(np.rint(gain * 128), 0, 255).astype(np.uint8)


def write(t, rgb, drawn, folder, alpha=None):
    """Full colour for the sheet's own palette, and the index map for a faded one.
    alpha: a cut-out label's own alpha (0 = the palette's transparent black)."""
    idx, pal, hsh, mode = t["idx"], t["pal"], t["hash"], t["mode"]
    h, w = idx.shape
    assert rgb.shape[:2] == (h * S, w * S), (t["name"], rgb.shape, idx.shape)
    rgb = np.clip(rgb, 0, 255)
    # the disc's semi-transparent texels stay half alpha, as in the US pack, unless new art covers them
    stp = up((pal[np.clip(idx, 0, len(pal) - 1)] & 0x8000) != 0) & ~drawn
    top = int(idx.max())
    palh = xxhash.xxh3_64_intdigest(pal[:top + 1].astype("<u2").tobytes())
    stp_any = bool((pal[:top + 1] & 0x8000).any())
    prefix = ("STP" if stp_any else "P") + ("8" if mode else "4")
    ww = w // 2 if mode else w // 4
    for p in folder.glob("texupload-*-%016X-*.png" % hsh):
        p.unlink()
    rgba = np.zeros((h * S, w * S, 4), np.uint8)
    rgba[..., :3] = np.rint(rgb).astype(np.uint8)
    rgba[..., 3] = np.where(stp, 128, 255) if alpha is None else alpha
    if alpha is not None:
        rgba[alpha == 0] = 0
    name = "texupload-%s-%016X-%016X-%dx%d-0-0-%dx%d-P0-%d.png" % (prefix, hsh, palh, ww, h, w, h, top)
    Image.fromarray(rgba, "RGBA").save(folder / name, optimize=True)
    got, gain = quantize(rgb, pal)
    if alpha is not None:
        clear = np.nonzero(pal[:top + 1] == 0)[0]
        if len(clear):
            got[alpha == 0] = clear[0]
            gain[alpha == 0] = 128
    out = np.zeros(got.shape + (4,), np.uint8)
    out[..., 0] = got
    out[..., 1] = gain
    out[..., 2] = got
    out[..., 3] = 254
    dest = folder / "fe2idx" / ("fe2idx-%016X-%d-%dx%d.png" % (hsh, mode, w, h))
    dest.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out, "RGBA").save(dest, optimize=True)
    WRITTEN.append((folder, hsh, folder / name, dest))
    print("  %-14s %s" % (t["name"], name))


WRITTEN = []


def mirror():
    """Every disc of a game has its own pack folder and the menus show on each; give them the same files."""
    import shutil
    n = 0
    for folder, hsh, full, idx in WRITTEN:
        for other in folder.parent.parent.iterdir():
            dst = other / "replacements"
            if dst == folder or not other.name.startswith("SLUS-") or not dst.is_dir():
                continue
            for p in dst.glob("texupload-*-%016X-*.png" % hsh):
                p.unlink()
            shutil.copy2(full, dst / full.name)
            (dst / "fe2idx").mkdir(exist_ok=True)
            shutil.copy2(idx, dst / "fe2idx" / idx.name)
            n += 1
    print("mirrored %d sheets to the other discs' folders" % n)


def preview(rgb, name):
    PREVIEW.mkdir(parents=True, exist_ok=True)
    im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    im.resize((im.width // 4, im.height // 4), Image.Resampling.LANCZOS).save(PREVIEW / name)


# ---------------------------------------------------------------- lettering

_faces = {}


def face(size):
    size = int(round(size))
    if size not in _faces:
        _faces[size] = ImageFont.truetype(str(FACE), size)
    return _faces[size]


def typeset(text, size):
    """Special Elite coverage, cropped to the ink; returns (alpha, baseline offset from the top of the ink)."""
    f = face(size)
    pad = int(size)
    l, t, r, b = f.getbbox(text, anchor="ls")
    im = Image.new("L", (r - l + 2 * pad, b - t + 2 * pad), 0)
    ImageDraw.Draw(im).text((pad - l, pad - t), text, font=f, fill=255, anchor="ls")
    a = np.asarray(im).astype(np.float32) / 255.0
    ys, xs = np.nonzero(a > 0.02)
    a = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return a, (pad - t) - ys.min()


def size_for(text, height):
    """The font size whose ink for this text is this tall (8x pixels)."""
    lo, hi = 10.0, 600.0
    for _ in range(30):
        mid = (lo + hi) / 2
        if typeset(text, mid)[0].shape[0] < height:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def squeeze(a, sx):
    if abs(sx - 1.0) < 1e-3:
        return a
    h, w = a.shape
    im = Image.fromarray(a, "F").resize((max(1, int(round(w * sx))), h), Image.Resampling.LANCZOS)
    return np.clip(np.asarray(im), 0, 1)


def stamp(canvas, a, colour, x, y, drawn=None):
    h, w = a.shape
    x, y = int(round(x)), int(round(y))
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, canvas.shape[1]), min(y + h, canvas.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    part = a[y0 - y:y1 - y, x0 - x:x1 - x][..., None]
    canvas[y0:y1, x0:x1] = canvas[y0:y1, x0:x1] * (1 - part) + np.asarray(colour, np.float32) * part
    if drawn is not None:
        drawn[y0:y1, x0:x1] |= part[..., 0] > 0.05


def paste_rgba(canvas, rgb, a, x, y, drawn=None):
    h, w = a.shape
    x, y = int(round(x)), int(round(y))
    x0, y0 = max(x, 0), max(y, 0)
    x1, y1 = min(x + w, canvas.shape[1]), min(y + h, canvas.shape[0])
    if x1 <= x0 or y1 <= y0:
        return
    part = a[y0 - y:y1 - y, x0 - x:x1 - x][..., None]
    src = rgb[y0 - y:y1 - y, x0 - x:x1 - x]
    canvas[y0:y1, x0:x1] = canvas[y0:y1, x0:x1] * (1 - part) + src * part
    if drawn is not None:
        drawn[y0:y1, x0:x1] |= part[..., 0] > 0.05


def resize_rgba(rgb, a, w, h):
    rgb = np.asarray(Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize((w, h), Image.Resampling.LANCZOS)).astype(np.float32)
    a = np.clip(np.asarray(Image.fromarray(a.astype(np.float32), "F").resize((w, h), Image.Resampling.LANCZOS)), 0, 1)
    return rgb, a


def warm(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return (r > 70) & (r > b + 20) & (r + 25 > g)


def clean(mask, min_area=3):
    lab, n = ndimage.label(mask, structure=np.ones((3, 3)))
    if n == 0:
        return mask
    area = ndimage.sum(mask, lab, range(1, n + 1))
    keep = np.zeros(n + 1, bool)
    keep[1:] = area >= min_area
    return keep[lab]


def bbox(mask):
    ys, xs = np.nonzero(mask)
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def components(mask):
    lab, _n = ndimage.label(mask, structure=np.ones((3, 3)))
    out = []
    for i, sl in enumerate(ndimage.find_objects(lab)):
        if sl is None:
            continue
        ys, xs = sl
        out.append((xs.start, ys.start, xs.stop, ys.stop, int((lab[sl] == i + 1).sum())))
    return out


def word_only(mask):
    """The letters of one line: the pieces level with the biggest one; stray dither specks dropped."""
    comps = [c for c in components(mask) if c[4] >= 6]
    if not comps:
        return mask
    big = max(comps, key=lambda c: c[4])
    lab, _n = ndimage.label(mask, structure=np.ones((3, 3)))
    out = np.zeros(mask.shape, bool)
    for i, sl in enumerate(ndimage.find_objects(lab)):
        if sl is None:
            continue
        ys, xs = sl
        area = int((lab[sl] == i + 1).sum())
        if area >= 4 and ys.start < big[3] and ys.stop > big[1]:
            out[sl] |= lab[sl] == i + 1
    return out


def inpaint(canvas, mask, radius=10):
    """Fill the masked pixels from their surroundings (the US words, before the new ones go on)."""
    if not mask.any():
        return canvas
    x0, y0, x1, y1 = bbox(mask)
    x0, y0 = max(0, x0 - 48), max(0, y0 - 48)
    x1, y1 = min(canvas.shape[1], x1 + 48), min(canvas.shape[0], y1 + 48)
    crop = np.clip(canvas[y0:y1, x0:x1], 0, 255).astype(np.uint8)
    m = mask[y0:y1, x0:x1].astype(np.uint8) * 255
    filled = cv2.inpaint(crop, m, radius, cv2.INPAINT_TELEA)
    out = canvas.copy()
    out[y0:y1, x0:x1] = np.where(mask[y0:y1, x0:x1, None], filled.astype(np.float32), canvas[y0:y1, x0:x1])
    return out


# ---------------------------------------------------------------- Fear Effect: menus

class Group:
    """Sheets that sit side by side on screen, joined so a word can cross a sheet edge."""

    def __init__(self, us_blobs, eu_blobs, names):
        self.us = [sheet(us_blobs, n) for n in names]
        self.eu = [sheet(eu_blobs, n) for n in names]
        self.us1 = np.concatenate([paint(t) for t in self.us], 1)
        self.eu1 = np.concatenate([paint(t) for t in self.eu], 1)
        self.us8 = np.concatenate([us_picture(t) for t in self.us], 1)
        self.widths = [t["idx"].shape[1] for t in self.eu]

    def ink(self, band, which):
        """Letter pixels of one side inside a band: warm, and not the same picture on both discs."""
        y0, y1, x0, x1 = band
        src = self.us1 if which == "us" else self.eu1
        diff = np.abs(self.us1 - self.eu1).sum(-1) > 60
        m = warm(src) & diff
        keep = np.zeros(m.shape, bool)
        keep[y0:y1, x0:x1] = True
        return word_only(clean(m & keep))

    def split(self, canvas, drawn, folder):
        x = 0
        for t, u, w in zip(self.eu, self.us, self.widths):
            # a sheet the US disc has too is already the US picture (and English uses it)
            if t["hash"] != u["hash"]:
                write(t, canvas[:, x * S:(x + w) * S], drawn[:, x * S:(x + w) * S], folder)
            x += w


def letter_colour(us8, mask8):
    core = ndimage.binary_erosion(mask8, iterations=6)
    if core.sum() < 50:
        core = mask8
    return np.median(us8[core], axis=0)


def embolden(a, bold):
    if bold <= 0:
        return a
    k = 2 * int(bold) + 1
    yy, xx = np.mgrid[-bold:bold + 1, -bold:bold + 1]
    disc = (xx * xx + yy * yy) <= bold * bold + 0.5
    return np.asarray(ndimage.grey_dilation(a, footprint=disc[:k, :k]))


def set_text(text, size, sx, bold=0):
    a, _ = typeset(text, size)
    if bold:
        a = np.pad(a, bold)
        a = embolden(a, bold)
    return squeeze(a, sx)


def place(a, shape, cx, cy):
    m = np.zeros(shape, np.float32)
    h, w = a.shape
    gx, gy = int(round(cx - w / 2)), int(round(cy - h / 2))
    gx0, gy0 = max(gx, 0), max(gy, 0)
    gx1, gy1 = min(gx + w, shape[1]), min(gy + h, shape[0])
    if gx1 > gx0 and gy1 > gy0:
        m[gy0:gy1, gx0:gx1] = a[gy0 - gy:gy1 - gy, gx0 - gx:gx1 - gx]
    return m


def fit_us(text, near):
    """Size and horizontal stretch of Special Elite that cover the US word best."""
    x0, y0, x1, y1 = bbox(near)
    pad = 24
    X0, Y0 = max(0, x0 - pad), max(0, y0 - pad)
    tgt = near[Y0:y1 + pad, X0:x1 + pad]
    cx, cy = (x0 + x1) / 2 - X0, (y0 + y1) / 2 - Y0
    base = size_for(text, y1 - y0)
    a0 = typeset(text, base)[0]
    sx0 = (x1 - x0) / a0.shape[1]

    def score(size, sx, bold):
        a = set_text(text, size, sx, bold)
        # the ink box is the US word's: size and stretch follow from it once the weight is chosen
        m = place(a, tgt.shape, cx, cy) > 0.5
        inter = (m & tgt).sum()
        return inter / max(1, (m | tgt).sum())

    best = (0, base, sx0, 0)
    for bold in (0, 2, 4, 6):
        size = size_for(text, y1 - y0 - 2 * bold)
        w = typeset(text, size)[0].shape[1] + 2 * bold
        sx = (x1 - x0) / w
        for ds in (0.96, 1.0, 1.04):
            for dx in (0.97, 1.0, 1.03):
                s = score(size * ds, sx * dx, bold)
                if s > best[0]:
                    best = (s, size * ds, sx * dx, bold)
    return best


def us_word(g, band, text, button=False):
    """Where the US word sits, its colour, the size and stretch that draw it, and every pixel of it.
    Where a European letter lies on a US one the two discs agree, so the pixels that differ only
    find the word; the word itself is Special Elite, so it is set again over that place to cover it."""
    m1 = g.ink(band, "us")
    ring = None
    if button:
        ring = ring_of(g.us1, band)
        m1 = m1.copy()
        m1[:, :ring[2] + 1] = False
    # the 1x letters only say roughly where the word is: the pack drew it again, larger, in its own face
    bx0, by0, bx1, by1 = bbox(m1)
    reg = np.zeros(m1.shape, bool)
    reg[max(0, by0 - 3):by1 + 3, max(0, bx0 - 4):bx1 + 4] = True
    if ring is not None:
        reg[:, :ring[2] + 1] = False
    reg8 = up(reg)
    pic = g.us8
    r, gg, b = pic[..., 0], pic[..., 1], pic[..., 2]
    bright = reg8 & (r > 140) & (r > b + 50)
    colour = np.median(pic[bright], axis=0)
    near = reg8 & (np.abs(pic - colour).sum(-1) < 90)
    near = clean(ndimage.binary_opening(near, iterations=1), 200)
    iou, size, sx, bold = fit_us(text, near)
    x0, y0, x1, y1 = bbox(near)
    print("    US %-12r box %s size %.1f stretch %.2f bold %d overlap %.2f colour %s" % (
        text, (x0 // S, y0 // S, x1 // S, y1 // S), size, sx, bold, iou, colour.astype(int).tolist()))
    return {"near": near, "colour": colour, "size": size, "sx": sx, "bold": bold, "iou": iou,
            "box": (x0, y0, x1, y1), "text": text}


def us_cover(us, style):
    """Every pixel of the US word: what matched its colour, and the word set again in the style over it."""
    x0, y0, x1, y1 = us["box"]
    a = set_text(us["text"], style["size"], style["sx"], style["bold"])
    glyphs = place(a, us["near"].shape, (x0 + x1) / 2, (y0 + y1) / 2) > 0.05
    return us["near"] | ndimage.binary_dilation(glyphs, iterations=6)


def remove_us(canvas, mask8):
    return inpaint(canvas, ndimage.binary_dilation(mask8, iterations=5), 12)


def set_word(canvas, drawn, text, size, colour, eu_box1, sx=1.0, slack=1.12, bold=0, left=False, room=None):
    """Special Elite at the US size, stretch and weight, centred on the European word; narrowed (at
    most to 0.85 of the US stretch, then smaller) only if it would run past the European word's room."""
    x0, y0, x1, y1 = [v * S for v in eu_box1]
    room = (x1 - x0) * slack if room is None else room * S
    width = set_text(text, size, 1.0, bold).shape[1] * sx
    if width > room:
        if room >= width * 0.85:
            sx = sx * room / width
        else:
            sx = sx * 0.85
            size = size * room / (width * 0.85)
            sx = min(sx, room / set_text(text, size, 1.0, bold).shape[1])
    a = set_text(text, size, sx, bold)
    print("    EU %-22r box %s width %d room %d" % (text, tuple(eu_box1), a.shape[1] // S, room // S))
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    ax = x0 if left else cx - a.shape[1] / 2
    stamp(canvas, a, colour, ax, cy - a.shape[0] / 2, drawn)


def ring_of(rgb1, band):
    """The Cross on the bottom line: the first round orange piece. Nothing else is behind that line."""
    y0, y1, x0, x1 = band
    m = np.zeros(rgb1.shape[:2], bool)
    m[y0:y1, x0:x1] = True
    r = rgb1[..., 0]
    m &= (r > 100) & (r > rgb1[..., 2] + 30)
    for c in sorted(components(clean(m, 4))):
        w, h = c[2] - c[0], c[3] - c[1]
        # an ellipse in texels: the screen's pixels are narrow, so it shows round
        if 14 <= w <= 28 and 7 <= h <= 16:
            return c
    raise SystemExit("no Cross in band %s" % (band,))


def button_cut(g, band):
    """The US Cross: its orange ring, the dark disc inside and the white cross, with a soft edge."""
    bx0, by0, bx1, by1, _a = ring_of(g.us1, band)
    pad = 3
    x0, y0, x1, y1 = (bx0 - pad) * S, (by0 - pad) * S, (bx1 + pad) * S, (by1 + pad) * S
    rgb = g.us8[y0:y1, x0:x1]
    cx, cy = (bx0 + bx1) / 2 * S - x0, (by0 + by1) / 2 * S - y0
    r = max(bx1 - bx0, by1 - by0) / 2 * S + 6
    yy, xx = np.mgrid[0:rgb.shape[0], 0:rgb.shape[1]]
    d = np.hypot(xx - cx, yy - cy)
    a = np.clip((r - d) / 6.0, 0, 1)
    return {"rgb": rgb, "a": a, "box1": (bx0, by0, bx1, by1), "ring": (bx0, by0, bx1, by1)}


def menu_group(g, lines, folder, tag, style=None):
    """lines: (band, us text, eu text, has_button). The US words of one screen share one size and
    stretch; the best-fitting one sets it (or the given style, so a highlight copy matches its menu)."""
    canvas = g.us8.copy()
    drawn = np.zeros(canvas.shape[:2], bool)
    found = [(us_word(g, band, us_text, button), band, eu_text, button) for band, us_text, eu_text, button in lines]
    if style is None:
        words = [f[0] for f in found if not f[3]] or [f[0] for f in found]
        best = max(words, key=lambda u: u["iou"])
        style = {k: best[k] for k in ("size", "sx", "bold")}
        print("    style from %r: size %.1f stretch %.2f bold %d" % (best["text"], style["size"], style["sx"], style["bold"]))
    jobs = []
    for us, band, eu_text, button in found:
        own = style
        if button and us["iou"] > 0.6:
            own = {k: us[k] for k in ("size", "sx", "bold")}
        btn = button_cut(g, band) if button else None
        remove = us_cover(us, own)
        if btn is not None:
            bx0, by0, bx1, by1 = btn["box1"]
            remove[(by0 - 1) * S:(by1 + 1) * S, (bx0 - 1) * S:(bx1 + 1) * S] = True
        canvas = remove_us(canvas, remove)
        ebtn = None
        if button:
            ebtn = ring_of(g.eu1, band)
            y0, y1, x0, x1 = band
            m = np.zeros(g.eu1.shape[:2], bool)
            m[y0:y1, ebtn[2] + 1:x1] = True
            r = g.eu1[..., 0]
            eu = clean(m & (r > 100) & (r > g.eu1[..., 2] + 30), 4)
        else:
            eu = g.ink(band, "eu")
        jobs.append((us, own, btn, ebtn, bbox(eu), eu_text))
    for us, own, btn, ebtn, ebox, eu_text in jobs:
        set_word(canvas, drawn, eu_text, own["size"], us["colour"], ebox, own["sx"], bold=own["bold"],
                 left=ebtn is not None)
        if btn is not None and ebtn is not None:
            ecx, ecy = (ebtn[0] + ebtn[2]) / 2 * S, (ebtn[1] + ebtn[3]) / 2 * S
            bx0, by0, bx1, by1 = btn["box1"]
            ucx, ucy = (bx0 + bx1) / 2 * S, (by0 + by1) / 2 * S
            ox, oy = ucx - (bx0 - 3) * S, ucy - (by0 - 3) * S
            paste_rgba(canvas, btn["rgb"], btn["a"], ecx - ox, ecy - oy, drawn)
    preview(canvas, tag + ".png")
    g.split(canvas, drawn, folder)
    return style


def fe1_menus():
    us_disc, eu_disc = Disc(str(US1)), Disc(str(FE1))
    us_blobs = wad(us_disc, "/GSHELLE.WAD")
    words = {
        "S": {"start": "Pulsa START (inicio)", "new": "partida nueva", "load": "cargar partida",
              "options": "opciones", "select": "seleccionar"},
        "I": {"start": "Premi START", "new": "Nuova partita", "load": "Carica partita",
              "options": "Opzioni", "select": "Scegli"},
    }
    for lang, w in words.items():
        eu_blobs = wad(eu_disc, "/GSHELL%s.WAD" % lang)
        print("Fear Effect", {"S": "Spanish", "I": "Italian"}[lang], "menus")
        g = Group(us_blobs, eu_blobs, ["START1.TIM", "START2.TIM", "START3.TIM"])
        menu_group(g, [((10, 45, 0, 640), "PRESS START", w["start"], False)], OUT1, lang + "_start")
        g = Group(us_blobs, eu_blobs, ["STARTSC1.TIM", "STARTSC2.TIM", "STARTSC3.TIM"])
        style = menu_group(g, [((50, 84, 0, 640), "new game", w["new"], False),
                               ((112, 150, 0, 640), "load game", w["load"], False),
                               ((156, 192, 0, 640), "options", w["options"], False),
                               ((196, 228, 0, 640), "select", w["select"], True)], OUT1, lang + "_menu")
        for names, us_text, key in ((["NEW1.TIM", "NEW2.TIM"], "new game", "new"),
                                    (["LOAD1.TIM", "LOAD2.TIM"], "load game", "load"),
                                    (["OPTIONS1.TIM", "OPTIONS2.TIM"], "options", "options")):
            g = Group(us_blobs, eu_blobs, names)
            h = g.us1.shape[0]
            menu_group(g, [((0, h, 0, g.us1.shape[1]), us_text, w[key], False)], OUT1, lang + "_" + key, style)
        MENU_STYLE[lang] = style


MENU_STYLE = {}


# ---------------------------------------------------------------- flags

def flag_svg(path, w, h):
    dom = skia.SVGDOM.MakeFromStream(skia.FILEStream.Make(str(path)))
    cs = dom.containerSize()
    surf = skia.Surface(w, h)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    c.scale(w / cs.width(), h / cs.height())
    dom.render(c)
    return surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)


def flag_draw(kind, w, h):
    """Official geometry, drawn at the size it is shown (square pixels)."""
    surf = skia.Surface(w, h)
    c = surf.getCanvas()
    c.clear(skia.ColorTRANSPARENT)
    p = skia.Paint(AntiAlias=True)

    def rect(x0, y0, x1, y1, col):
        p.setColor(col)
        c.drawRect(skia.Rect.MakeLTRB(x0, y0, x1, y1), p)

    if kind == "it":
        for i, col in enumerate((0xFF009246, 0xFFFFFFFF, 0xFFCE2B37)):
            rect(w * i / 3, 0, w * (i + 1) / 3, h, col)
    elif kind == "fr":
        for i, col in enumerate((0xFF002395, 0xFFFFFFFF, 0xFFED2939)):
            rect(w * i / 3, 0, w * (i + 1) / 3, h, col)
    elif kind == "de":
        for i, col in enumerate((0xFF000000, 0xFFDD0000, 0xFFFFCE00)):
            rect(0, h * i / 3, w, h * (i + 1) / 3, col)
    elif kind == "uk":
        # the 60 x 30 pattern: saltire 6 white with 2 red counterchanged, cross 10 white with 6 red
        u = h / 30.0
        rect(0, 0, w, h, 0xFF012169)
        c.save()
        c.clipRect(skia.Rect.MakeWH(w, h), skia.ClipOp.kIntersect, True)
        diag = np.hypot(w, h)
        ang = np.degrees(np.arctan2(h, w))
        p.setColor(0xFFFFFFFF)
        for sgn in (1, -1):
            c.save()
            c.translate(w / 2, h / 2)
            c.rotate(sgn * ang)
            c.drawRect(skia.Rect.MakeLTRB(-diag, -3 * u, diag, 3 * u), p)
            c.restore()
        # red saltire: in each quarter the red band lies on the clockwise side of the white one
        p.setColor(0xFFC8102E)
        cx, cy = w / 2, h / 2
        quarters = [((0, 0), (cx, cy), -1), ((w, 0), (cx, cy), 1), ((w, h), (cx, cy), -1), ((0, h), (cx, cy), 1)]
        for (ax, ay), (bx, by), side in quarters:
            dx, dy = bx - ax, by - ay
            n = np.hypot(dx, dy)
            nx, ny = -dy / n, dx / n
            if (ax, ay) in ((0, 0), (w, h)):
                off = 1 if (ax, ay) == (0, 0) else -1
            else:
                off = -1 if (ax, ay) == (w, 0) else 1
            ox, oy = nx * off, ny * off
            path = skia.Path()
            pts = [(ax, ay), (bx, by), (bx + ox * 2 * u, by + oy * 2 * u), (ax + ox * 2 * u, ay + oy * 2 * u)]
            path.moveTo(*pts[0])
            for q in pts[1:]:
                path.lineTo(*q)
            path.close()
            c.save()
            qx0, qx1 = sorted((ax, bx))
            qy0, qy1 = sorted((ay, by))
            c.clipRect(skia.Rect.MakeLTRB(qx0, qy0, qx1, qy1), skia.ClipOp.kIntersect, True)
            c.drawPath(path, p)
            c.restore()
        c.restore()
        rect(cx - 5 * u, 0, cx + 5 * u, h, 0xFFFFFFFF)
        rect(0, cy - 5 * u, w, cy + 5 * u, 0xFFFFFFFF)
        rect(cx - 3 * u, 0, cx + 3 * u, h, 0xFFC8102E)
        rect(0, cy - 3 * u, w, cy + 3 * u, 0xFFC8102E)
    return surf.makeImageSnapshot().toarray(colorType=skia.kRGBA_8888_ColorType)


ASPECT = {"uk": 2.0, "es": 1.5, "it": 1.5, "fr": 1.5, "de": 5 / 3}


def flag(kind, box1, par, area_box=True):
    """The flag for a box of the original (texels); par = shown width of a texel / its height.
    The flag keeps its true proportions and the original's area, centred where the original sat."""
    x0, y0, x1, y1 = box1
    bw, bh = (x1 - x0) * par, (y1 - y0)
    area = bw * bh
    asp = ASPECT[kind]
    fh = np.sqrt(area / asp)
    fw = fh * asp
    tw, th = fw / par, fh
    hi_w, hi_h = int(round(fw * S * 3)), int(round(fh * S * 3))
    if kind == "es":
        img = flag_svg(FLAGS / "es.svg", hi_w, hi_h)
    else:
        img = flag_draw(kind, hi_w, hi_h)
    W, H = int(round(tw * S)), int(round(th * S))
    rgba = np.asarray(Image.fromarray(img).resize((W, H), Image.Resampling.LANCZOS)).astype(np.float32)
    cx, cy = (x0 + x1) / 2 * S, (y0 + y1) / 2 * S
    return rgba[..., :3], rgba[..., 3] / 255.0, cx - W / 2, cy - H / 2


def put_flag(canvas, drawn, kind, box1, par):
    rgb, a, x, y = flag(kind, box1, par)
    # a soft shadow so the flag sits on the seal rather than floating
    sh = gaussian_filter(a, 10) * 0.55
    paste_rgba(canvas, np.zeros_like(rgb), sh, x + 10, y + 12)
    paste_rgba(canvas, rgb, a, x, y, drawn)


# ---------------------------------------------------------------- Fear Effect: language screen

def levels(idx, pal):
    """Per palette index a soft mask, upsampled; the strongest index wins. Crisp edges, no new shapes."""
    h, w = idx.shape
    acc = best = None
    for i in np.unique(idx):
        m = gaussian_filter((idx == i).astype(np.float32), 0.55)
        u = np.asarray(Image.fromarray(m, "F").resize((w * S, h * S), Image.Resampling.BICUBIC))
        if acc is None:
            acc, best = u, np.full(u.shape, i, np.int32)
        else:
            take = u > acc
            best = np.where(take, i, best)
            acc = np.maximum(acc, u)
    return pal_rgb(pal)[np.clip(best, 0, len(pal) - 1)]


def nearest_index(rgb, pal):
    cols = pal_rgb(pal)
    flat = rgb.reshape(-1, 3)
    out = np.zeros(len(flat), np.int32)
    for s in range(0, len(flat), 65536):
        d = ((flat[s:s + 65536, None, :] - cols[None, :, :]) ** 2).sum(-1)
        out[s:s + 65536] = d.argmin(1)
    return out.reshape(rgb.shape[:2])


def seal_background(t, holes):
    """The seal without its lettering, flags and button: holes filled from around them, the black
    margin continued from the rim, then scaled per palette index."""
    rgb = paint(t)
    filled = cv2.inpaint(np.clip(rgb, 0, 255).astype(np.uint8), holes.astype(np.uint8) * 255, 4, cv2.INPAINT_TELEA)
    idx = t["idx"].copy()
    idx[holes] = nearest_index(filled.astype(np.float32)[holes][None], t["pal"])[0]
    black = paint({"idx": idx, "pal": t["pal"]}).sum(-1) < 28
    if black.any() and not black.all():
        _, (iy, ix) = distance_transform_edt(black, return_indices=True)
        idx[black] = idx[iy[black], ix[black]]
    return levels(idx, t["pal"])


def orange_boxes(rgb, y0, y1, max_w, max_h, min_area):
    band = rgb[y0:y1]
    m = (band[..., 0] > 100) & (band[..., 0] > band[..., 2] + 30) & (band[..., 0] > band[..., 1] + 20)
    out = []
    for x0, yy0, x1, yy1, area in components(m):
        if area < min_area or x1 - x0 > max_w or yy1 - yy0 > max_h or x1 - x0 < 2:
            continue
        out.append((int(x0), int(yy0 + y0), int(x1), int(yy1 + y0)))
    return sorted(out)


def us_tiles(us_blobs):
    """The ten US title tiles, "fear effect", cut from the press-start screen with a soft edge."""
    g = [sheet(us_blobs, n) for n in ("START1.TIM", "START2.TIM", "START3.TIM")]
    rgb1 = np.concatenate([paint(t) for t in g], 1)
    rgb8 = np.concatenate([us_picture(t) for t in g], 1)
    boxes = orange_boxes(rgb1, 180, 240, 30, 30, 120)
    if len(boxes) != 10:
        raise SystemExit("US title tiles: found %d" % len(boxes))
    tiles = []
    for x0, y0, x1, y1 in boxes:
        pad = 3
        X0, Y0, X1, Y1 = (x0 - pad) * S, (y0 - pad) * S, (x1 + pad) * S, (y1 + pad) * S
        crop = rgb8[Y0:Y1, X0:X1]
        r = crop[..., 0]
        body = ndimage.binary_fill_holes((r > 90) & (r > crop[..., 2] + 30))
        body = ndimage.binary_closing(body, iterations=6)
        body = ndimage.binary_fill_holes(body)
        a = np.clip(gaussian_filter(ndimage.binary_dilation(body, iterations=6).astype(np.float32), 5), 0, 1)
        tiles.append({"rgb": crop, "a": a, "box": (x0, y0, x1, y1), "pad": pad})
    return tiles


def us_select(us_blobs):
    """The US Cross and "select" from the main menu, as one piece with a soft edge."""
    g = [sheet(us_blobs, n) for n in ("STARTSC1.TIM", "STARTSC2.TIM", "STARTSC3.TIM")]
    rgb1 = np.concatenate([paint(t) for t in g], 1)
    rgb8 = np.concatenate([us_picture(t) for t in g], 1)
    m = warm(rgb1)
    m[:196] = False
    m[228:] = False
    m = clean(m, 6)
    comps = [c for c in components(m) if c[4] >= 6]
    x0 = min(c[0] for c in comps)
    y0 = min(c[1] for c in comps)
    x1 = max(c[2] for c in comps)
    y1 = max(c[3] for c in comps)
    pad = 3
    X0, Y0, X1, Y1 = (x0 - pad) * S, (y0 - pad) * S, (x1 + pad) * S, (y1 + pad) * S
    crop = rgb8[Y0:Y1, X0:X1]
    ink = warm(crop) | (crop.min(-1) > 170)
    ring = sorted(components(m))[0]
    rcx, rcy = ((ring[0] + ring[2]) / 2 - x0 + pad) * S, ((ring[1] + ring[3]) / 2 - y0 + pad) * S
    rr = max(ring[2] - ring[0], ring[3] - ring[1]) / 2 * S + 4
    yy, xx = np.mgrid[0:crop.shape[0], 0:crop.shape[1]]
    disc = np.hypot(xx - rcx, yy - rcy) < rr
    a = np.clip(gaussian_filter((ndimage.binary_dilation(ink, iterations=2) | disc).astype(np.float32), 1.5), 0, 1)
    return {"rgb": crop, "a": a, "box": (x0, y0, x1, y1), "pad": pad, "ring": ring}


def fe1_language():
    us_disc, eu_disc = Disc(str(US1)), Disc(str(FE1))
    us_blobs = wad(us_disc, "/GSHELLE.WAD")
    blobs = wad(eu_disc, "/GSHLANG.WAD")
    halves = [sheet(blobs, n) for n in ("LANG1.TIM", "LANG2.TIM")]
    src = np.concatenate([paint(t) for t in halves], 1)
    H, W = src.shape[:2]
    par = (4 / 3) / (W / H)

    blocks = orange_boxes(src, 0, 45, 28, 28, 160)
    words = [b for b in orange_boxes(src, 48, 200, 46, 16, 12) if b[0] >= 305]
    ring = ring_of(src, (200, 238, 150, 260))
    button = tuple(int(v) for v in ring[:4])
    sel = [b for b in orange_boxes(src, 205, 236, 22, 16, 18) if b[0] > button[2]]
    flags = []
    for y0, y1 in ((46, 92), (96, 140), (146, 190)):
        m = np.zeros(src.shape[:2], bool)
        m[y0:y1, 200:305] = True
        sat = src.max(-1) - src.min(-1)
        bright = (src.max(-1) > 120) & m
        # the flag is the bright, saturated (or white) block left of the words
        bx = bbox(clean(bright & ((sat > 60) | (src.min(-1) > 150)), 20))
        flags.append(bx)
    print("  title blocks", len(blocks), "word pieces", len(words), "select pieces", len(sel), "flags", flags)
    if len(blocks) != 10:
        raise SystemExit("language screen title blocks: %d" % len(blocks))

    lines = []
    for b in words:
        for ln in lines:
            if abs(ln[1] - b[1]) < 10:
                ln[0], ln[1] = min(ln[0], b[0]), min(ln[1], b[1])
                ln[2], ln[3] = max(ln[2], b[2]), max(ln[3], b[3])
                break
        else:
            lines.append(list(b))
    lines.sort(key=lambda b: b[1])
    print("  word lines", lines)

    holes = np.zeros(src.shape[:2], bool)
    for x0, y0, x1, y1 in blocks:
        holes[y0 - 3:y1 + 3, x0 - 3:x1 + 3] = True
    for x0, y0, x1, y1 in lines:
        holes[y0 - 2:y1 + 2, x0 - 2:x1 + 2] = True
    for x0, y0, x1, y1 in flags:
        holes[y0 - 2:y1 + 2, x0 - 2:x1 + 2] = True
    sx0, sy0 = min(b[0] for b in sel), min(b[1] for b in sel)
    sx1, sy1 = max(b[2] for b in sel), max(b[3] for b in sel)
    holes[sy0 - 2:sy1 + 2, sx0 - 2:sx1 + 2] = True
    holes[button[1]:button[3], button[0]:button[2]] = True
    halves_bg = []
    for i, t in enumerate(halves):
        halves_bg.append(seal_background(t, holes[:, i * 256:(i + 1) * 256]))
    canvas = np.concatenate(halves_bg, 1)
    drawn = np.zeros(canvas.shape[:2], bool)

    for tile, (x0, y0, x1, y1) in zip(us_tiles(us_blobs), blocks):
        ux0, uy0, ux1, uy1 = tile["box"]
        sx, sy = (x1 - x0) / (ux1 - ux0), (y1 - y0) / (uy1 - uy0)
        h8, w8 = tile["a"].shape
        rgb, a = resize_rgba(tile["rgb"], tile["a"], int(round(w8 * sx)), int(round(h8 * sy)))
        paste_rgba(canvas, rgb, a, (x0 - tile["pad"] * sx) * S, (y0 - tile["pad"] * sy) * S, drawn)

    for kind, box in zip(("uk", "es", "it"), flags):
        put_flag(canvas, drawn, kind, box, par)

    # the words: the US menu words' size, stretch and orange; the highlight copies the US yellow.
    # Each starts where the original did; the highlight sheet is 128 wide with the word 15 in, so
    # every word keeps within the same room and the highlight lies exactly on it
    es = wad(eu_disc, "/GSHELLS.WAD")
    menu = us_word(Group(us_blobs, es, ["STARTSC1.TIM", "STARTSC2.TIM", "STARTSC3.TIM"]), (156, 192, 0, 640), "options")
    yellow = us_word(Group(us_blobs, es, ["OPTIONS1.TIM", "OPTIONS2.TIM"]), (0, 40, 0, 320), "options")["colour"]
    names = ["english", "español", "italiano"]
    room = 128 - 15 - 3
    for text, box in zip(names, lines):
        set_word(canvas, drawn, text, menu["size"], menu["colour"], box, menu["sx"], bold=menu["bold"],
                 left=True, room=room)

    piece = us_select(us_blobs)
    ux0, uy0, ux1, uy1 = piece["box"]
    ex0, ey0 = button[0], min(button[1], sy0)
    ex1, ey1 = sx1, max(button[3], sy1)
    sc = (ey1 - ey0) / (uy1 - uy0)
    h8, w8 = piece["a"].shape
    rgb, a = resize_rgba(piece["rgb"], piece["a"], int(round(w8 * sc)), int(round(h8 * sc)))
    cx = (ex0 + ex1) / 2 * S
    width = (ux1 - ux0) * sc * S
    paste_rgba(canvas, rgb, a, cx - width / 2 - piece["pad"] * sc * S, (ey0 - piece["pad"] * sc) * S, drawn)

    preview(canvas, "fe1_language.png")
    x = 0
    for t in halves:
        w = t["idx"].shape[1]
        write(t, canvas[:, x * S:(x + w) * S], drawn[:, x * S:(x + w) * S], OUT1)
        x += w

    # the highlight copies of the three words (64 x 20): their own patch of seal, the word in yellow
    for name, text in (("ENG.TIM", "english"), ("SPA.TIM", "español"), ("ITA.TIM", "italiano")):
        t = sheet(blobs, name)
        rgb = paint(t)
        ink = clean((rgb[..., 0] > 150) & (rgb[..., 1] > 100) & (rgb[..., 0] > rgb[..., 2] + 25), 2)
        ink = ink | clean(warm(rgb) & (rgb[..., 0] > 120), 2)
        box = bbox(ink)
        # the whole word box, a little more above for the tilde (grey, not yellow, in the original)
        holes = np.zeros(ink.shape, bool)
        holes[max(0, box[1] - 4):box[3] + 2, max(0, box[0] - 2):box[2] + 2] = True
        base = seal_background(t, holes)
        d = np.zeros(base.shape[:2], bool)
        set_word(base, d, text, menu["size"], yellow, box, menu["sx"], bold=menu["bold"], left=True, room=room)
        write(t, base, d, OUT1)


# ---------------------------------------------------------------- Fear Effect 2

FE2_WORDS = {
    ("/IFACE/TITLEF.WAD", "TITLEF"): {"NEW.BKG": "nouvelle partie", "LOAD.BKG": "charger partie",
                                      "OPTIONS.BKG": "options", "SELECT.BKG": "sélection",
                                      "LOADGAME.BKG": "charger partie", "START.BKG": "Appuyez sur la touche START"},
    ("/IFACE/TITLEG.WAD", "TITLEG"): {"NEW.BKG": "Neues Spiel", "LOAD.BKG": "Spiel laden",
                                      "OPTIONS.BKG": "Optionen", "SELECT.BKG": "Auswählen",
                                      "LOADGAME.BKG": "Spiel laden", "START.BKG": "START-Taste drücken"},
}


def disc_rgba(t):
    """The label as the emulator dumped it: palette colours, transparent where the palette is 0."""
    rgba = np.zeros(t["idx"].shape + (4,), np.uint8)
    rgba[..., :3] = np.clip(paint(t), 0, 255).astype(np.uint8)
    rgba[..., 3] = np.where(t["pal"][np.clip(t["idx"], 0, len(t["pal"]) - 1)] != 0, 255, 0)
    return rgba


def fe2_labels():
    """The French and German menu labels and the language screen's labels, by the US label fit."""
    import redraw_ui as ui
    d2 = Disc(str(FE2))
    for (path, lang), words in FE2_WORDS.items():
        blobs = wad(d2, path)
        for name, text in words.items():
            t = sheet(blobs, name)
            _n, rgba = ui.label(name, text, lang)
            write(t, rgba[..., :3].astype(np.float32), np.ones(rgba.shape[:2], bool), OUT2, alpha=rgba[..., 3])
    blobs = wad(d2, "/IFACE/LANG.WAD")
    for name, text in (("ENGLISH.BKG", "English"), ("FRENCH.BKG", "French"), ("GERMAN.BKG", "German"),
                       ("SELLANG.BKG", "Select Language")):
        t = sheet(blobs, name)
        _s, rgba = ui.label_rgba(disc_rgba(t), text, "LANG " + name)
        write(t, rgba[..., :3].astype(np.float32), np.ones(rgba.shape[:2], bool), OUT2, alpha=rgba[..., 3])


def fe2_flags():
    """The language screen's flags fill their whole texture (256 x 128, shown 2:1)."""
    blobs = wad(Disc(str(FE2)), "/IFACE/LANG.WAD")
    for name, kind in (("BRITFLAG.BKG", "uk"), ("FRANFLAG.BKG", "fr"), ("GERMFLAG.BKG", "de")):
        t = sheet(blobs, name)
        h, w = t["idx"].shape
        img = flag_draw(kind, w * S * 2, h * S * 2)
        rgb = np.asarray(Image.fromarray(img).resize((w * S, h * S), Image.Resampling.LANCZOS).convert("RGB")).astype(np.float32)
        write(t, rgb, np.zeros(rgb.shape[:2], bool), OUT2)
        preview(rgb, "fe2_" + kind + ".png")


# ---------------------------------------------------------------- entry

if __name__ == "__main__":
    which = sys.argv[1:] or ["fe1menus", "fe1lang", "fe2labels", "fe2flags"]
    if "fe1menus" in which:
        fe1_menus()
    if "fe1lang" in which:
        print("Fear Effect language screen")
        fe1_language()
    if "fe2labels" in which:
        print("Fear Effect 2 labels")
        fe2_labels()
    if "fe2flags" in which:
        print("Fear Effect 2 flags")
        fe2_flags()
    mirror()
