"""8x palette-index pictures for the Europe language screen and main menu.

The USA pack stores those screens as fe2idx images: palette index in red, a brightness
gain in green, alpha 254. Europe uploads different pixels, so the pack never matches
and the screen stays the original bitmap. This writes the same kind of image for the
Europe sheets, next to the USA ones (the port looks the pack up by the USA serial).

    python eu_menu_upscale.py
"""
import os
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
import xxhash
from PIL import Image

sys.path.insert(0, r"F:\Fear Effect - Project Helix\fe_port\tools\recomp")
from disc import Disc  # noqa: E402

ROOT = Path(r"F:\Fear Effect - Project Helix")
EU = ROOT / "fe_port" / "out" / "eu"
DATA = ROOT / "fe_eu_build" / "data"
ESRGAN = ROOT / "tools" / "realesrgan" / "realesrgan-ncnn-vulkan.exe"
TMP = ROOT / "fe_eu_build" / "usa-compare" / "upscale-tmp"
S = 8

FE1_CUE = EU / "fe1" / "Fear Effect (Europe) (En,Es,It) (Disc 1).cue"
FE2_CUE = EU / "fe2" / "Fear Effect 2 - Retro Helix (Europe) (En,Fr,De) (Disc 1).cue"

# language screen and main menu, both Europe languages of each game
WANTED = {
    "GSHELLS": {"START1.TIM", "START2.TIM", "START3.TIM", "STARTSC1.TIM", "STARTSC2.TIM", "STARTSC3.TIM",
                "NEW1.TIM", "NEW2.TIM", "LOAD1.TIM", "LOAD2.TIM", "OPTIONS1.TIM", "OPTIONS2.TIM"},
    "GSHELLI": {"START1.TIM", "START2.TIM", "START3.TIM", "STARTSC1.TIM", "STARTSC2.TIM", "STARTSC3.TIM",
                "NEW1.TIM", "NEW2.TIM", "LOAD1.TIM", "LOAD2.TIM", "OPTIONS1.TIM", "OPTIONS2.TIM"},
    "GSHLANG": {"LANG1.TIM", "LANG2.TIM", "ENG.TIM", "ITA.TIM", "SPA.TIM"},
    "LANG": {"BRITFLAG.BKG", "FRANFLAG.BKG", "GERMFLAG.BKG", "ENGLISH.BKG", "FRENCH.BKG", "GERMAN.BKG", "SELLANG.BKG"},
    "TITLEF": {"NEW.BKG", "LOAD.BKG", "OPTIONS.BKG", "SELECT.BKG", "START.BKG", "LOADGAME.BKG",
               "X.BKG", "TRIANGLE.BKG", "CIRCLE.BKG", "SQUARE.BKG", "BG0.BKG", "BG1.BKG", "BG2.BKG",
               "GEAR0.BKG", "GEAR1.BKG", "GEAR2.BKG", "GEAR3.BKG", "BIGHELIX.BKG", "SMHELIX.BKG",
               "REDTECH1.BKG", "REDTECH2.BKG", "RETROHLX.BKG", "BEACON.BKG",
               "F_1.BKG", "E_1.BKG", "A_1.BKG", "R_1.BKG", "C_1.BKG", "T_1.BKG", "TWO.BKG"},
    "TITLEG": {"NEW.BKG", "LOAD.BKG", "OPTIONS.BKG", "SELECT.BKG", "START.BKG", "LOADGAME.BKG",
               "X.BKG", "TRIANGLE.BKG", "CIRCLE.BKG", "SQUARE.BKG", "BG0.BKG", "BG1.BKG", "BG2.BKG",
               "GEAR0.BKG", "GEAR1.BKG", "GEAR2.BKG", "GEAR3.BKG", "BIGHELIX.BKG", "SMHELIX.BKG",
               "REDTECH1.BKG", "REDTECH2.BKG", "RETROHLX.BKG", "BEACON.BKG",
               "F_1.BKG", "E_1.BKG", "A_1.BKG", "R_1.BKG", "C_1.BKG", "T_1.BKG", "TWO.BKG"},
}

JOBS = [
    (FE1_CUE, "/GSHELLS.WAD", "GSHELLS", DATA / "fe1" / "textures" / "SLUS-00920" / "replacements"),
    (FE1_CUE, "/GSHELLI.WAD", "GSHELLI", DATA / "fe1" / "textures" / "SLUS-00920" / "replacements"),
    (FE1_CUE, "/GSHLANG.WAD", "GSHLANG", DATA / "fe1" / "textures" / "SLUS-00920" / "replacements"),
    (FE2_CUE, "/IFACE/LANG.WAD", "LANG", DATA / "fe2" / "textures" / "SLUS-01266" / "replacements"),
    (FE2_CUE, "/IFACE/TITLEF.WAD", "TITLEF", DATA / "fe2" / "textures" / "SLUS-01266" / "replacements"),
    (FE2_CUE, "/IFACE/TITLEG.WAD", "TITLEG", DATA / "fe2" / "textures" / "SLUS-01266" / "replacements"),
]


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
                off, _ftype, size = struct.unpack_from("<III", data, eo + 0x14)
                yield name, data[off:off + size]


def parse(blob):
    if len(blob) < 20 or struct.unpack_from("<I", blob, 0)[0] != 0x10:
        return None
    flags = struct.unpack_from("<I", blob, 4)[0]
    if flags not in (8, 9):
        return None
    bpp = 4 if flags == 8 else 8
    bl, _x, _y, cw, ch = struct.unpack_from("<IHHHH", blob, 8)
    n = min(cw * max(ch, 1), 256 if bpp == 8 else 16)
    pal = np.array(struct.unpack_from("<%dH" % n, blob, 20), dtype=np.uint16)
    o = 8 + bl
    _bl, _x, _y, ww, h = struct.unpack_from("<IHHHH", blob, o)
    raw = blob[o + 12:o + 12 + ww * 2 * h]
    if len(raw) < ww * 2 * h:
        return None
    words = np.frombuffer(raw, dtype="<u2").reshape(h, ww)
    if bpp == 4:
        idx = np.stack([(words >> s) & 15 for s in (0, 4, 8, 12)], axis=-1).reshape(h, ww * 4)
    else:
        idx = np.stack([words & 255, words >> 8], axis=-1).reshape(h, ww * 2)
    return xxhash.xxh3_64_intdigest(raw), 1 if bpp == 8 else 0, idx, pal


def known_hashes(folder):
    found = set()
    if not folder.is_dir():
        return found
    for p in folder.rglob("*.png"):
        parts = p.stem.split("-")
        for part in parts:
            if len(part) == 16:
                try:
                    found.add(int(part, 16))
                except ValueError:
                    pass
    return found


def lut_for(pal):
    rgb = np.stack([(pal & 31), (pal >> 5) & 31, (pal >> 10) & 31], -1).astype(np.int16)
    use = pal != 0
    if not use.any():
        use = np.ones(len(pal), dtype=bool)
    lut = np.zeros(32 * 32 * 32, dtype=np.uint8)
    cols = rgb[use]
    ids = np.nonzero(use)[0].astype(np.uint8)
    rr, gg, bb = np.mgrid[0:32, 0:32, 0:32]
    grid = np.stack([rr, gg, bb], -1).reshape(-1, 3).astype(np.int16)
    dist = ((grid[:, None, :] - cols[None, :, :]) ** 2).sum(-1)
    lut[:] = ids[dist.argmin(1)]
    return lut, rgb


def upscale_rgb(im, dst_w, dst_h):
    TMP.mkdir(parents=True, exist_ok=True)
    src = TMP / "in.png"
    mid = TMP / "x4.png"
    im.save(src)
    r = subprocess.run([str(ESRGAN), "-i", str(src), "-o", str(mid), "-n", "realesrgan-x4plus-anime", "-s", "4"],
                       capture_output=True)
    if r.returncode != 0 or not mid.exists():
        print("  esrgan failed, lanczos only", r.returncode)
        return im.resize((dst_w, dst_h), Image.Resampling.LANCZOS)
    up = Image.open(mid).convert("RGB")
    return up.resize((dst_w, dst_h), Image.Resampling.LANCZOS)


def build_one(name, parsed, out_dir):
    hsh, mode, idx, pal = parsed
    H, W = idx.shape
    lut, rgb = lut_for(pal)
    native = np.zeros((H, W, 3), dtype=np.uint8)
    ok = idx < len(pal)
    native[ok] = (rgb[idx[ok]] << 3).astype(np.uint8)
    up = upscale_rgb(Image.fromarray(native, "RGB"), W * S, H * S)
    pix = np.asarray(up)
    key = ((pix[:, :, 2].astype(np.uint32) >> 3) << 10) | ((pix[:, :, 1].astype(np.uint32) >> 3) << 5) | (pix[:, :, 0].astype(np.uint32) >> 3)
    got = lut[key]
    trans = np.repeat(np.repeat(pal[np.clip(idx, 0, len(pal) - 1)] == 0, S, 0), S, 1)
    pr = (rgb[got][:, :, 0].astype(np.int32) << 3)
    pg = (rgb[got][:, :, 1].astype(np.int32) << 3)
    pb = (rgb[got][:, :, 2].astype(np.int32) << 3)
    lum_p = np.maximum(pr + pg + pb, 1)
    lum_u = pix.astype(np.int32).sum(-1)
    gain = np.clip(np.rint(lum_u / lum_p * 128), 64, 192).astype(np.uint8)
    got = got.copy()
    got[trans] = 0
    gain[trans] = 128
    out = np.zeros((H * S, W * S, 4), dtype=np.uint8)
    out[:, :, 0] = got
    out[:, :, 1] = gain
    out[:, :, 2] = got
    out[:, :, 3] = 254
    dest = out_dir / "fe2idx" / ("fe2idx-%016X-%d-%dx%d.png" % (hsh, mode, W, H))
    dest.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(out, "RGBA").save(dest, optimize=True)
    print("  wrote", dest.name, dest.stat().st_size)


def main():
    only = sys.argv[1:] if len(sys.argv) > 1 else None
    seen = {}
    for cue, wad, tag, folder in JOBS:
        disc = Disc(str(cue))
        have = seen.setdefault(str(folder), known_hashes(folder))
        for name, blob in entries(disc.file(wad)):
            if name.upper() not in WANTED[tag]:
                continue
            if only and not any(a.lower() in name.lower() for a in only):
                continue
            parsed = parse(blob)
            if not parsed:
                print("skip", tag, name)
                continue
            hsh = parsed[0]
            label = "%s/%s" % (tag, name)
            if hsh in have:
                print("already", label, "%016X" % hsh)
                continue
            print("upscale", label, "%016X" % hsh, parsed[2].shape)
            build_one(label, parsed, folder)
            have.add(hsh)


if __name__ == "__main__":
    main()
