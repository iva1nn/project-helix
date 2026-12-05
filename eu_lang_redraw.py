"""Redraw the Europe language screens the way the US menu letters were drawn.

The US labels are Oswald (and the title letters Courier New), fitted to the original
letter positions and rendered at 8x (third_party/fe2_remaster/scripts/redraw_ui.py).
Real-ESRGAN is not used: it smeared the strokes and invented the yellow marks.
The seal is the original picture, the black margin filled with the rim so the
frame has no side bars, then the same 8x index-map form as the pack.
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

import numpy as np
import xxhash
from PIL import Image
from scipy import ndimage
from scipy.ndimage import distance_transform_edt, gaussian_filter

ROOT = Path(r"F:\Fear Effect - Project Helix")
sys.path.insert(0, str(ROOT / "fe_port" / "tools" / "recomp"))
sys.path.insert(0, str(ROOT / "fe_port" / "third_party" / "fe2_remaster" / "scripts"))
from disc import Disc  # noqa: E402
import redraw_ui as ui  # noqa: E402

S = 8
FE1 = ROOT / "fe_port" / "out" / "eu" / "fe1" / "Fear Effect (Europe) (En,Es,It) (Disc 1).cue"
FE2 = ROOT / "fe_port" / "out" / "eu" / "fe2" / "Fear Effect 2 - Retro Helix (Europe) (En,Fr,De) (Disc 1).cue"
OUT1 = ROOT / "fe_eu_build" / "data" / "fe1" / "textures" / "SLUS-00920" / "replacements"
OUT2 = ROOT / "fe_eu_build" / "data" / "fe2" / "textures" / "SLUS-01266" / "replacements"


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
    return idx.astype(np.int32), pal, xxhash.xxh3_64_intdigest(raw), 1 if bpp == 8 else 0


def pal_rgb(pal):
    rgb = np.zeros((max(len(pal), 1), 3), np.float32)
    rgb[:, 0] = (pal & 31) << 3
    rgb[:, 1] = ((pal >> 5) & 31) << 3
    rgb[:, 2] = ((pal >> 10) & 31) << 3
    return rgb


def paint(idx, pal):
    cols = pal_rgb(pal)
    idx = np.clip(idx, 0, len(cols) - 1)
    return cols[idx]


def fill_margin(idx, pal):
    """The seal stops short of the frame and the rest is black. Continue the rim colour to the edge."""
    rgb = paint(idx, pal)
    black = rgb.sum(-1) < 28
    if not black.any() or black.all():
        return idx
    _, (iy, ix) = distance_transform_edt(black, return_indices=True)
    out = idx.copy()
    out[black] = idx[iy[black], ix[black]]
    return out


def levels(idx, pal):
    """Per palette index a soft mask, upsampled; the strongest index wins. Crisp edges, no new shapes."""
    h, w = idx.shape
    acc = None
    best = None
    for i in np.unique(idx):
        m = gaussian_filter((idx == i).astype(np.float32), 0.55)
        up = np.asarray(Image.fromarray(m, "F").resize((w * S, h * S), Image.Resampling.BICUBIC))
        if acc is None:
            acc, best = up, np.full(up.shape, i, np.int32)
        else:
            take = up > acc
            best = np.where(take, i, best)
            acc = np.maximum(acc, up)
    return pal_rgb(pal)[np.clip(best, 0, len(pal) - 1)]


def letter_mask(rgb):
    """The menu ink: warm and brighter than the blue seal behind it."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return (r > 70) & (r > b + 20) & (r + 15 > g) & (np.maximum(r, g) > 80)


def typeset(rgb, text, colour, font=None):
    """The US label fit: one face, one size, the original letter positions, rendered at 8x."""
    rgba = np.zeros(rgb.shape[:2] + (4,), np.uint8)
    m = letter_mask(rgb)
    rgba[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
    rgba[..., 3] = np.where(m, 255, 0)
    if int(m.sum()) < 8:
        return None
    saved = ui.LABEL_FONT
    if font is not None:
        ui.LABEL_FONT = font
    try:
        _summary, grey = ui.label_rgba(rgba, text, text)
    finally:
        ui.LABEL_FONT = saved
    cov = grey[..., 0].astype(np.float32) / 255.0
    # a fit that collapses the line (the stretch ran away) is not usable
    drawn = cov > 0.2
    if drawn.sum() < 0.25 * m.sum():
        print("  reject", text, "drawn", int(drawn.sum()), "source", int(m.sum()))
        return None
    out = np.zeros(grey.shape, np.float32)
    out[..., :3] = colour
    out[..., 3] = np.where(drawn, 255, 0)
    return out


def courier_title(rgb, text, colour):
    """The US title letters are Courier New, fitted the same way as the Oswald labels."""
    return typeset(rgb, text, colour, Path(r"C:\Windows\Fonts\cour.ttf"))


def paste(dst, src, x, y):
    if src is None:
        return
    h, w = src.shape[:2]
    x, y = int(x), int(y)
    x1, y1 = min(x + w, dst.shape[1]), min(y + h, dst.shape[0])
    if x1 <= x or y1 <= y:
        return
    part = src[:y1 - y, :x1 - x]
    a = part[..., 3:4] / 255.0
    dst[y:y1, x:x1, :3] = dst[y:y1, x:x1, :3] * (1 - a) + part[..., :3] * a


def quantize(rgb, pal):
    cols = pal_rgb(pal)
    q = np.clip(np.rint(rgb / 8.0), 0, 31).astype(np.int32)
    ids = np.arange(len(cols))
    cc = cols
    rr, gg, bb = np.mgrid[0:32, 0:32, 0:32]
    grid5 = np.stack([rr, gg, bb], -1).reshape(-1, 3).astype(np.float32)
    best = np.full(grid5.shape[0], 0, np.int32)
    bestd = np.full(grid5.shape[0], 1e18)
    for i in range(0, len(ids), 16):
        sl = cc[i:i + 16] / 8.0
        d = ((grid5[:, None, :] - sl[None, :, :]) ** 2).sum(-1)
        j = d.argmin(1)
        dd = d[np.arange(len(grid5)), j]
        take = dd < bestd
        best[take] = i + j[take]
        bestd[take] = dd[take]
    lut = best.astype(np.uint8)
    key = ((q[..., 0] << 10) | (q[..., 1] << 5) | q[..., 2]).ravel()
    got = lut[key].reshape(rgb.shape[:2])
    pr = cols[got]
    lum_p = np.maximum((pr * pr).sum(-1), 1.0)
    gain = np.clip((rgb * pr).sum(-1) / lum_p, 0.45, 1.7)
    return got.astype(np.uint8), np.clip(np.rint(gain * 128), 0, 255).astype(np.uint8)


def save_idx(idx, gain, mode, hsh, folder):
    out = np.zeros(idx.shape + (4,), np.uint8)
    out[..., 0] = idx
    out[..., 1] = gain
    out[..., 2] = idx
    out[..., 3] = 254
    dest = folder / "fe2idx" / ("fe2idx-%016X-%d-%dx%d.png" % (hsh, mode, idx.shape[1] // S, idx.shape[0] // S))
    dest.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out, "RGBA").save(dest, optimize=True)
    # a full-colour file with this hash would hide the index map whenever its palette matches
    for p in folder.glob("texupload-*-%016X-*.png" % hsh):
        p.unlink()
        print("  removed", p.name)
    print("  wrote", dest.name, dest.stat().st_size)


def ink_colour(rgb, mask):
    if mask is None or not np.any(mask):
        return np.array([200, 80, 40], np.float32)
    return np.median(rgb[mask], axis=0).astype(np.float32)


def erase(idx, mask):
    """Lift the old strokes out, so the new letters are not drawn on top of them."""
    if not np.any(mask):
        return idx
    _, (iy, ix) = distance_transform_edt(mask, return_indices=True)
    out = idx.copy()
    out[mask] = idx[iy[mask], ix[mask]]
    return out


def orange_boxes(rgb, y0, y1, max_w, max_h, min_area):
    """Orange pieces in a band: each title block, or one letter of a word. Flags are wider and are left out."""
    band = rgb[y0:y1]
    m = (band[..., 0] > 100) & (band[..., 0] > band[..., 2] + 30) & (band[..., 0] > band[..., 1] + 20)
    lab, _n = ndimage.label(m, structure=np.ones((3, 3)))
    boxes = []
    for i, sl in enumerate(ndimage.find_objects(lab)):
        if sl is None:
            continue
        ys, xs = sl
        h, w = ys.stop - ys.start, xs.stop - xs.start
        area = int((lab[ys, xs] == i + 1).sum())
        if area < min_area or w > max_w or h > max_h or w < 2:
            continue
        boxes.append((int(xs.start), int(ys.start + y0), int(xs.stop), int(ys.stop + y0)))
    boxes.sort()
    return boxes


def lines_of(boxes, gap=10):
    rows = []
    for b in sorted(boxes, key=lambda q: q[1]):
        cy = (b[1] + b[3]) / 2
        if rows and abs(cy - rows[-1][0]) < gap:
            rows[-1][1].append(b)
        else:
            rows.append([cy, [b]])
    return [sorted(bs) for _cy, bs in rows]


def erase_boxes(raw, rgb, boxes, whole):
    drop = np.zeros(raw.shape, bool)
    for x0, y0, x1, y1 in boxes:
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(raw.shape[1], x1), min(raw.shape[0], y1)
        if whole:
            drop[y0:y1, x0:x1] = True
        else:
            sl = rgb[y0:y1, x0:x1]
            drop[y0:y1, x0:x1] = (sl[..., 0] > 100) & (sl[..., 0] > sl[..., 2] + 30)
    return erase(raw, drop)


def fit_word(rgb, boxes, text, font=None):
    """Oswald (or Courier) fitted to just these letter pieces, at 8x, in the ink colour."""
    x0 = max(0, min(b[0] for b in boxes) - 1)
    y0 = max(0, min(b[1] for b in boxes) - 1)
    x1 = min(rgb.shape[1], max(b[2] for b in boxes) + 1)
    y1 = min(rgb.shape[0], max(b[3] for b in boxes) + 1)
    crop = rgb[y0:y1, x0:x1]
    ink = np.zeros(crop.shape[:2], bool)
    for a, b, c, d in boxes:
        ink[b - y0:d - y0, a - x0:c - x0] = True
    ink &= (crop[..., 0] > 100) & (crop[..., 0] > crop[..., 2] + 30)
    if int(ink.sum()) < 8:
        print("  no ink", text)
        return None
    rgba = np.zeros(crop.shape[:2] + (4,), np.uint8)
    rgba[..., :3] = np.where(ink[..., None], np.clip(crop, 0, 255).astype(np.uint8), 0)
    rgba[..., 3] = np.where(ink, 255, 0)
    saved = ui.LABEL_FONT
    if font is not None:
        ui.LABEL_FONT = font
    try:
        _summary, grey = ui.label_rgba(rgba, text, text)
    finally:
        ui.LABEL_FONT = saved
    colour = np.median(crop[ink], axis=0)
    layer = np.zeros(grey.shape, np.float32)
    layer[..., :3] = colour
    layer[..., 3] = grey[..., 3]
    return layer, x0, y0


def title_letter(rgb, box, ch):
    """One Courier letter, fitted to the dark stroke inside its orange block, the way the US title letters are."""
    x0, y0, x1, y1 = box
    crop = rgb[y0:y1, x0:x1]
    v = crop.max(-1)
    letter = np.zeros(v.shape, bool)
    # the stroke is the dark ink; the two-pixel rim is the seal around the block, not the letter
    letter[2:-2, 2:-2] = v[2:-2, 2:-2] < 55
    if int(letter.sum()) < 6:
        print("  title", ch, "no stroke")
        return None
    rgba = np.zeros(crop.shape[:2] + (4,), np.uint8)
    # the fitter reads brightness as coverage, so the stroke is drawn white and the orange block is not
    rgba[..., :3] = np.where(letter[..., None], 255, 0)
    rgba[..., 3] = np.where(letter, 255, 0)
    saved = ui.LABEL_FONT
    ui.LABEL_FONT = Path(r"C:\Windows\Fonts\cour.ttf")
    try:
        try:
            _summary, grey = ui.label_rgba(rgba, ch, ch)
        except ValueError as exc:
            print("  title", ch, exc)
            return None
    finally:
        ui.LABEL_FONT = saved
    layer = np.zeros(grey.shape, np.float32)
    layer[..., :3] = (16, 8, 8)
    layer[..., 3] = grey[..., 3]
    return layer, x0, y0


def paint_block(dst, box, colour):
    x0, y0, x1, y1 = [v * S for v in box]
    dst[y0:y1, x0:x1] = colour


def redraw_label(idx, pal, text, courier=False, floor=120):
    rgb = paint(idx, pal)
    ink = rgb.max(-1) > floor
    if int(ink.sum()) < 8:
        ink = letter_mask(rgb)
    rgba = np.zeros(rgb.shape[:2] + (4,), np.uint8)
    rgba[..., :3] = np.where(ink[..., None], np.clip(rgb, 0, 255).astype(np.uint8), 0)
    rgba[..., 3] = np.where(ink, 255, 0)
    saved = ui.LABEL_FONT
    if courier:
        ui.LABEL_FONT = Path(r"C:\Windows\Fonts\cour.ttf")
    try:
        _summary, grey = ui.label_rgba(rgba, text, text)
    finally:
        ui.LABEL_FONT = saved
    colour = np.median(rgb[ink], axis=0) if np.any(ink) else np.array([200, 80, 40], np.float32)
    base = levels(erase(idx, ink), pal)
    a = grey[..., 3:4].astype(np.float32) / 255.0
    return base * (1 - a) + colour * a


def fe1_language():
    disc = Disc(str(FE1))
    blobs = {n.upper(): b for n, b in entries(disc.file("/GSHLANG.WAD"))}
    halves = []
    for name in ("LANG1.TIM", "LANG2.TIM"):
        raw, pal, hsh, mode = decode(blobs[name])
        halves.append({"name": name, "raw": raw, "pal": pal, "hash": hsh, "mode": mode, "src": paint(raw, pal)})
    src = np.concatenate([h["src"] for h in halves], axis=1)
    # title blocks are the orange rectangles; the words are the small orange letters beside the flags
    blocks = orange_boxes(src, 0, 45, max_w=28, max_h=28, min_area=160)
    # the flags sit left of x 300; only the words to their right are lettering
    words = [b for b in orange_boxes(src, 48, 200, max_w=46, max_h=16, min_area=12) if b[0] >= 305]
    select = [b for b in orange_boxes(src, 205, 236, max_w=22, max_h=16, min_area=18) if b[0] >= 226]
    button = [(186, 196, 242, 240)]
    print("  title blocks", len(blocks), "word pieces", len(words), "select pieces", len(select))
    word_lines = lines_of(words)
    names = ["english", "español", "italiano"]
    # lift the old title blocks and the old letter strokes out before the seal is scaled up
    grown = [(x0 - 2, y0 - 2, x1 + 2, y1 + 2) for x0, y0, x1, y1 in blocks]
    for i, h in enumerate(halves):
        xa = i * 256
        local = lambda bs: [(max(0, x0 - xa), y0, min(256, x1 - xa), y1) for x0, y0, x1, y1 in bs if x1 > xa and x0 < xa + 256]
        pad = lambda bs, n=2: [(a - n, b - n, c + n, d + n) for a, b, c, d in bs]
        raw = erase_boxes(h["raw"], h["src"], local(grown + pad(words) + pad(select) + button), whole=True)
        h["base"] = levels(fill_margin(raw, h["pal"]), h["pal"])
    base = np.concatenate([h["base"] for h in halves], axis=1)
    chars = "feareffect"
    if len(blocks) != len(chars):
        print("  title block count", len(blocks), "expected", len(chars))
    block_colour = None
    for box, ch in zip(blocks, chars):
        sl = src[box[1]:box[3], box[0]:box[2]]
        vv = sl.max(-1)
        cols = sl[vv > 100]
        colour = np.median(cols, axis=0) if len(cols) else np.array([160, 48, 16], np.float32)
        block_colour = colour
        paint_block(base, box, colour)
        drawn = title_letter(src, box, ch)
        if drawn is not None:
            layer, x, y = drawn
            paste(base, layer, x * S, y * S)
    for boxes, text in zip(word_lines, names):
        drawn = fit_word(src, boxes, text)
        if drawn is None:
            continue
        layer, x, y = drawn
        paste(base, layer, x * S, y * S)
    if select:
        drawn = fit_word(src, select, "select")
        if drawn is not None:
            layer, x, y = drawn
            paste(base, layer, x * S, y * S)
    # the Cross: the same true circle and cross as the US menu, in this screen's orange with a light cross
    cv = ui.Canvas(22, 22)
    ui.draw_pad(cv, 11, 11, "x", rc=7.2)
    glyph = cv.array().astype(np.float32)
    purple = glyph[..., 2] > glyph[..., 0] + 8
    orange = block_colour if block_colour is not None else np.array([200, 72, 40], np.float32)
    glyph[..., :3] = orange
    glyph[purple, :3] = (236, 232, 228)
    glyph[..., 3] = np.where(glyph[..., 3] > 40, glyph[..., 3], 0)
    paste(base, glyph, (213 - 11) * S, (221 - 11) * S)
    for i, h in enumerate(halves):
        part = base[:, i * 256 * S:(i + 1) * 256 * S]
        got, gain = quantize(part, h["pal"])
        save_idx(got, gain, h["mode"], h["hash"], OUT1)
    for name, text in (("ENG.TIM", "english"), ("ITA.TIM", "italiano"), ("SPA.TIM", "español")):
        idx, pal, hsh, mode = decode(blobs[name])
        out = redraw_label(idx, pal, text, courier=False)
        got, gain = quantize(out, pal)
        save_idx(got, gain, mode, hsh, OUT1)


def mask_yellow(rgb):
    """The menu words are yellow; the eyes and the seal are not."""
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return (r > 150) & (g > 100) & (g + 20 > r) & (g > b + 25) & (r > b + 25)


def redraw_masked(idx, pal, text, ink):
    """Oswald over just these pixels; everything else keeps the original picture, scaled crisply."""
    if int(ink.sum()) < 8:
        print("  no ink", text)
        return levels(idx, pal)
    rgb = paint(idx, pal)
    rgba = np.zeros(rgb.shape[:2] + (4,), np.uint8)
    rgba[..., :3] = np.where(ink[..., None], np.clip(rgb, 0, 255).astype(np.uint8), 0)
    rgba[..., 3] = np.where(ink, 255, 0)
    _summary, grey = ui.label_rgba(rgba, text, text)
    cover = int((grey[..., 3] > 0).sum())
    if cover < 0.2 * int(ink.sum()) * S * S:
        print("  reject", text, "cover", cover)
        return levels(idx, pal)
    colour = np.median(rgb[ink], axis=0)
    base = levels(erase(idx, ink), pal)
    a = grey[..., 3:4].astype(np.float32) / 255.0
    return base * (1 - a) + colour * a


def save_rgb(rgb, pal, mode, hsh, folder):
    got, gain = quantize(rgb, pal)
    save_idx(got, gain, mode, hsh, folder)


def do_label(disc, wad, name, text, folder):
    blobs = {n.upper(): b for n, b in entries(disc.file(wad))}
    idx, pal, hsh, mode = decode(blobs[name.upper()])
    print(wad, name, text)
    # black-backed labels: take every non-black pixel, or the old grey edge stays behind the new letters
    out = redraw_label(idx, pal, text, floor=24) if text else levels(idx, pal)
    save_rgb(out, pal, mode, hsh, folder)


def do_yellow(disc, wad, name, text, folder):
    blobs = {n.upper(): b for n, b in entries(disc.file(wad))}
    idx, pal, hsh, mode = decode(blobs[name.upper()])
    print(wad, name, text)
    save_rgb(redraw_masked(idx, pal, text, mask_yellow(paint(idx, pal))), pal, mode, hsh, folder)


def do_tile(disc, wad, name, title, lines, folder):
    """A menu tile: Courier on the title blocks, Oswald on the word lines, the picture itself not upscaled by ESRGAN."""
    blobs = {n.upper(): b for n, b in entries(disc.file(wad))}
    idx, pal, hsh, mode = decode(blobs[name.upper()])
    rgb = paint(idx, pal)
    print(wad, name)
    blocks = [b for b in orange_boxes(rgb, 0, rgb.shape[0], 30, 28, 140) if 16 <= (b[2] - b[0]) <= 28 and 16 <= (b[3] - b[1]) <= 26]
    drop = np.zeros(idx.shape, bool)
    stamps = []
    if title and len(blocks) == len(title):
        for box, ch in zip(blocks, title):
            x0, y0, x1, y1 = box
            drop[max(0, y0 - 1):y1 + 1, max(0, x0 - 1):x1 + 1] = True
            sl = rgb[y0:y1, x0:x1]
            vv = sl.max(-1)
            cols = sl[vv > 100]
            colour = np.median(cols, axis=0) if len(cols) else np.array([160, 48, 16], np.float32)
            drawn = title_letter(rgb, box, ch)
            stamps.append((box, colour, drawn))
    else:
        print("  title blocks", len(blocks), "string", title)
    for y0, y1, text in lines:
        ink = mask_yellow(rgb)
        ink[:y0] = False
        ink[y1:] = False
        red = (rgb[..., 0] > 110) & (rgb[..., 0] > rgb[..., 1] + 20) & (rgb[..., 0] > rgb[..., 2] + 25)
        red[:y0] = False
        red[y1:] = False
        use = ink | red
        lab, _n = ndimage.label(use, structure=np.ones((3, 3)))
        keep = np.zeros(use.shape, bool)
        for i, sl in enumerate(ndimage.find_objects(lab)):
            if sl is None:
                continue
            ys, xs = sl
            h, w = ys.stop - ys.start, xs.stop - xs.start
            area = int((lab[ys, xs] == i + 1).sum())
            if area < 10 or h > 16 or w > 36:
                continue
            keep[ys, xs] = lab[ys, xs] == i + 1
        if int(keep.sum()) < 8:
            print("  no line", text)
            continue
        rgba = np.zeros(rgb.shape[:2] + (4,), np.uint8)
        rgba[..., :3] = np.where(keep[..., None], np.clip(rgb, 0, 255).astype(np.uint8), 0)
        rgba[..., 3] = np.where(keep, 255, 0)
        _summary, grey = ui.label_rgba(rgba, text, text)
        if int((grey[..., 3] > 0).sum()) < 0.2 * int(keep.sum()) * S * S:
            print("  reject", text)
            continue
        drop |= keep
        colour = np.median(rgb[keep], axis=0)
        layer = np.zeros(grey.shape, np.float32)
        layer[..., :3] = colour
        layer[..., 3] = grey[..., 3]
        stamps.append((None, None, (layer, 0, 0)))
    base = levels(erase(idx, drop), pal)
    for box, colour, drawn in stamps:
        if box is not None:
            paint_block(base, box, colour)
            if drawn is not None:
                layer, x, y = drawn
                paste(base, layer, x * S, y * S)
        elif drawn is not None:
            layer, x, y = drawn
            paste(base, layer, x * S, y * S)
    save_rgb(base, pal, mode, hsh, folder)


def rest():
    d1, d2 = Disc(str(FE1)), Disc(str(FE2))
    print("Fear Effect menu words")
    yellow = {
        "/GSHELLS.WAD": {"NEW1.TIM": "partida", "NEW2.TIM": "nueva", "LOAD1.TIM": "cargar partida", "OPTIONS1.TIM": "opciones"},
        "/GSHELLI.WAD": {"NEW1.TIM": "Nuova", "NEW2.TIM": "partita", "LOAD1.TIM": "Carica partita", "OPTIONS1.TIM": "Opzioni"},
    }
    for wad, names in yellow.items():
        for name, text in names.items():
            do_yellow(d1, wad, name, text, OUT1)
    print("Fear Effect menu tiles")
    tiles = {
        ("/GSHELLS.WAD", "START2.TIM"): ("reffect", [(18, 40, "Pulsa START (inicio)")]),
        ("/GSHELLS.WAD", "STARTSC1.TIM"): ("fea", [(115, 145, "cargar partida")]),
        ("/GSHELLS.WAD", "STARTSC2.TIM"): ("effect", [(50, 80, "partida nueva"), (155, 185, "opciones"), (200, 230, "seleccionar")]),
        ("/GSHELLI.WAD", "START2.TIM"): ("reffect", [(18, 40, "Premi START")]),
        ("/GSHELLI.WAD", "STARTSC1.TIM"): ("fea", [(115, 145, "Carica partita")]),
        ("/GSHELLI.WAD", "STARTSC2.TIM"): ("effect", [(50, 80, "Nuova partita"), (155, 185, "Opzioni"), (200, 230, "Scegli")]),
    }
    for (wad, name), (title, lines) in tiles.items():
        do_tile(d1, wad, name, title, lines, OUT1)
    print("Fear Effect 2 language screen")
    for name, text in (("ENGLISH.BKG", "English"), ("FRENCH.BKG", "French"), ("GERMAN.BKG", "German"),
                       ("SELLANG.BKG", "Select Language")):
        do_label(d2, "/IFACE/LANG.WAD", name, text, OUT2)
    for name in ("BRITFLAG.BKG", "FRANFLAG.BKG", "GERMFLAG.BKG"):
        do_label(d2, "/IFACE/LANG.WAD", name, None, OUT2)
    print("Fear Effect 2 menus")
    fr = {"NEW.BKG": "nouvelle partie", "LOAD.BKG": "charger partie", "OPTIONS.BKG": "options",
          "SELECT.BKG": "sélection", "LOADGAME.BKG": "charger partie", "START.BKG": "Appuyez sur la touche START"}
    de = {"NEW.BKG": "Neues Spiel", "LOAD.BKG": "Spiel laden", "OPTIONS.BKG": "Optionen",
          "SELECT.BKG": "Auswählen", "LOADGAME.BKG": "Spiel laden", "START.BKG": "START-Taste drücken"}
    for wad, words in (("/IFACE/TITLEF.WAD", fr), ("/IFACE/TITLEG.WAD", de)):
        for name, text in words.items():
            do_label(d2, wad, name, text, OUT2)


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which in ("all", "fe1lang"):
        print("Fear Effect language screen")
        fe1_language()
    if which in ("all", "rest"):
        rest()
    if which == "labels":
        d2 = Disc(str(FE2))
        for name, text in (("ENGLISH.BKG", "English"), ("FRENCH.BKG", "French"), ("GERMAN.BKG", "German"),
                           ("SELLANG.BKG", "Select Language")):
            do_label(d2, "/IFACE/LANG.WAD", name, text, OUT2)
        fr = {"NEW.BKG": "nouvelle partie", "LOAD.BKG": "charger partie", "OPTIONS.BKG": "options",
              "SELECT.BKG": "sélection", "LOADGAME.BKG": "charger partie", "START.BKG": "Appuyez sur la touche START"}
        de = {"NEW.BKG": "Neues Spiel", "LOAD.BKG": "Spiel laden", "OPTIONS.BKG": "Optionen",
              "SELECT.BKG": "Auswählen", "LOADGAME.BKG": "Spiel laden", "START.BKG": "START-Taste drücken"}
        for wad, words in (("/IFACE/TITLEF.WAD", fr), ("/IFACE/TITLEG.WAD", de)):
            for name, text in words.items():
                do_label(d2, wad, name, text, OUT2)
