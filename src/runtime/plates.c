/* Europe menu labels and the Spanish/Italian menu screens (plate_table.h, tools/plate_table.py).
 * A label is drawn with the port's menu face into the upload's own palette indices, so the live CLUT
 * still recolours it and the original bitmap letters are gone. A screen the USA pack does not have is
 * a smooth upscale of those same indices. Both are index maps, like the font rebuilds. */
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "hw.h"
#include "addrs.h"
#include "third_party/stb_truetype.h"
#include "plate_table.h"

stbtt_fontinfo *fonts_face(int k);

#define NPLATE (int)(sizeof plates / sizeof *plates)
static unsigned plate_tex[NPLATE];
static int plate_scale[NPLATE];

const void *plates_find(uint64_t hash) {
    if (!hash) return 0;
    int fe1 = fe_is_fe1();
    for (int i = 0; i < NPLATE; i++)
        if (plates[i].hash == hash && plates[i].fe1 == (uint8_t)fe1) return &plates[i];
    return 0;
}

static int utf8(const char **s) {
    const unsigned char *p = (const unsigned char *)*s;
    if (!*p) return 0;
    if (*p < 0x80) { *s += 1; return *p; }
    if ((*p & 0xE0) == 0xC0 && p[1]) { int c = (*p & 31) << 6 | (p[1] & 63); *s += 2; return c; }
    if ((*p & 0xF0) == 0xE0 && p[1] && p[2]) {
        int c = (*p & 15) << 12 | (p[1] & 63) << 6 | (p[2] & 63); *s += 3; return c;
    }
    *s += 1;
    return *p;
}

static uint8_t *read_idx(const Plate *p, int x, int y, int *W) {
    *W = p->bpp == 4 ? p->ww * 4 : p->ww * 2;
    int H = p->h;
    uint8_t *idx = malloc((size_t)(*W) * (size_t)H);
    if (!idx) return 0;
    for (int r = 0; r < H; r++)
        for (int c = 0; c < p->ww; c++) {
            uint16_t v = vram[((y + r) & 511) * 1024 + ((x + c) & 1023)];
            if (p->bpp == 4)
                for (int k = 0; k < 4; k++) idx[r * *W + c * 4 + k] = (uint8_t)((v >> (4 * k)) & 15);
            else {
                idx[r * *W + c * 2] = (uint8_t)(v & 255);
                idx[r * *W + c * 2 + 1] = (uint8_t)(v >> 8);
            }
        }
    return idx;
}

static int lum(uint16_t c) { return (c & 31) + ((c >> 5) & 31) + ((c >> 10) & 31); }

static void rgb5(uint16_t c, int *R, int *G, int *B) {
    *R = (c & 31) << 3; *G = ((c >> 5) & 31) << 3; *B = ((c >> 10) & 31) << 3;
}

/* nearest file-palette index for every 5-bit colour, so the upscale quantises in constant time */
static uint8_t *palette_lut(const Plate *p) {
    uint8_t *lut = malloc(32 * 32 * 32);
    if (!lut) return 0;
    int n = p->npal < 1 ? 1 : p->npal;
    for (int B = 0; B < 32; B++)
        for (int G = 0; G < 32; G++)
            for (int R = 0; R < 32; R++) {
                int best = 0, bd = 1 << 30;
                for (int i = 0; i < n; i++) {
                    int r, g, b; rgb5(p->pal[i], &r, &g, &b);
                    int d = (r - (R << 3)) * (r - (R << 3)) + (g - (G << 3)) * (g - (G << 3)) + (b - (B << 3)) * (b - (B << 3));
                    if (d < bd) { bd = d; best = i; }
                }
                lut[(B << 10) | (G << 5) | R] = (uint8_t)best;
            }
    return lut;
}

static unsigned char *upscale(const Plate *p, const uint8_t *idx, int W, int H, int S) {
    int n = p->npal;
    uint8_t *lut = palette_lut(p);
    if (!lut) return 0;
    int OW = W * S, OH = H * S;
    unsigned char *out = malloc((size_t)OW * (size_t)OH * 4);
    if (!out) { free(lut); return 0; }
    for (int y = 0; y < OH; y++) {
        float sy = ((y + 0.5f) / (float)S) - 0.5f;
        int y0 = (int)floorf(sy); float fy = sy - y0;
        if (y0 < 0) { y0 = 0; fy = 0; }
        int y1 = y0 + 1; if (y1 > H - 1) y1 = H - 1;
        for (int x = 0; x < OW; x++) {
            float sx = ((x + 0.5f) / (float)S) - 0.5f;
            int x0 = (int)floorf(sx); float fx = sx - x0;
            if (x0 < 0) { x0 = 0; fx = 0; }
            int x1 = x0 + 1; if (x1 > W - 1) x1 = W - 1;
            int R = 0, G = 0, B = 0;
            int ii[4] = {idx[y0 * W + x0], idx[y0 * W + x1], idx[y1 * W + x0], idx[y1 * W + x1]};
            float wgt[4] = {(1 - fx) * (1 - fy), fx * (1 - fy), (1 - fx) * fy, fx * fy};
            for (int k = 0; k < 4; k++) {
                int r, g, b, e = ii[k] < n ? ii[k] : 0;
                rgb5(p->pal[e], &r, &g, &b);
                R += (int)(r * wgt[k]); G += (int)(g * wgt[k]); B += (int)(b * wgt[k]);
            }
            int e = lut[((B >> 3) << 10) | ((G >> 3) << 5) | (R >> 3)];
            unsigned char *px = out + ((size_t)y * OW + x) * 4;
            px[0] = (unsigned char)e; px[1] = 0; px[2] = 0; px[3] = 255;
        }
    }
    free(lut);
    return out;
}

static unsigned char *typeset(const Plate *p, const uint8_t *idx, int W, int H, int S) {
    stbtt_fontinfo *font = fonts_face(p->face);
    if (!font || !p->text || !p->text[0]) return 0;
    int n = p->npal < 1 ? 1 : p->npal;
    int count[256];
    memset(count, 0, sizeof count);
    for (int i = 0; i < W * H; i++) if (idx[i] < 256) count[idx[i]]++;
    int bg = 0, best = -1;
    for (int i = 0; i < n && i < 256; i++) if (count[i] > best) { best = count[i]; bg = i; }
    int ix0 = W, iy0 = H, ix1 = 0, iy1 = 0;
    for (int y = 0; y < H; y++)
        for (int x = 0; x < W; x++)
            if (idx[y * W + x] != bg) {
                if (x < ix0) ix0 = x; if (y < iy0) iy0 = y;
                if (x + 1 > ix1) ix1 = x + 1; if (y + 1 > iy1) iy1 = y + 1;
            }
    if (ix1 <= ix0) { ix0 = 0; iy0 = 0; ix1 = W; iy1 = H; }
    int cps[96], nc = 0;
    for (const char *s = p->text; nc < 96;) {
        int c = utf8(&s);
        if (!c) break;
        cps[nc++] = c;
    }
    if (!nc) return 0;
    float ph = (float)(iy1 - iy0) * (float)S * 0.92f;
    if (ph < 4) ph = 4;
    float sc = stbtt_ScaleForPixelHeight(font, ph);
    float adv = 0;
    int prev = 0;
    for (int i = 0; i < nc; i++) {
        int aw, lsb;
        stbtt_GetCodepointHMetrics(font, cps[i], &aw, &lsb);
        if (prev) adv += (float)stbtt_GetCodepointKernAdvance(font, prev, cps[i]);
        adv += (float)aw;
        prev = cps[i];
    }
    float maxw = (float)(ix1 - ix0) * (float)S * 0.98f;
    if (adv * sc > maxw && adv > 1) sc *= maxw / (adv * sc);
    int OW = W * S, OH = H * S;
    float *scratch = calloc((size_t)OW * (size_t)OH, sizeof(float));
    if (!scratch) return 0;
    int baseline = OH / 2; /* anywhere clear of the edges; the ink box is placed afterwards */
    float pen = 0;
    prev = 0;
    for (int i = 0; i < nc; i++) {
        int aw, lsb, gw, gh, xo, yo;
        if (prev) pen += (float)stbtt_GetCodepointKernAdvance(font, prev, cps[i]) * sc;
        unsigned char *bm = stbtt_GetCodepointBitmap(font, sc, sc, cps[i], &gw, &gh, &xo, &yo);
        stbtt_GetCodepointHMetrics(font, cps[i], &aw, &lsb);
        if (bm) {
            int gx = (int)lroundf(pen) + xo, gy = baseline + yo;
            for (int y = 0; y < gh; y++)
                for (int x = 0; x < gw; x++) {
                    int X = gx + x, Y = gy + y;
                    if (X < 0 || Y < 0 || X >= OW || Y >= OH) continue;
                    float v = bm[y * gw + x] / 255.0f;
                    if (v > scratch[Y * OW + X]) scratch[Y * OW + X] = v;
                }
            stbtt_FreeBitmap(bm, 0);
        }
        pen += (float)aw * sc;
        prev = cps[i];
    }
    int bx0 = OW, by0 = OH, bx1 = 0, by1 = 0;
    for (int y = 0; y < OH; y++)
        for (int x = 0; x < OW; x++)
            if (scratch[y * OW + x] > 0.05f) {
                if (x < bx0) bx0 = x; if (y < by0) by0 = y;
                if (x + 1 > bx1) bx1 = x + 1; if (y + 1 > by1) by1 = y + 1;
            }
    int ramp[256], nr = 0;
    for (int i = 0; i < n && i < 256; i++) if (i != bg && count[i]) ramp[nr++] = i;
    for (int a = 1; a < nr; a++) {
        int v = ramp[a], j = a;
        while (j && lum(p->pal[ramp[j - 1]]) > lum(p->pal[v])) { ramp[j] = ramp[j - 1]; j--; }
        ramp[j] = v;
    }
    unsigned char *out = malloc((size_t)OW * (size_t)OH * 4);
    if (!out) { free(scratch); return 0; }
    int dx = 0, dy = 0;
    if (bx1 > bx0) {
        dx = ix0 * S + ((ix1 - ix0) * S - (bx1 - bx0)) / 2 - bx0;
        dy = iy0 * S + ((iy1 - iy0) * S - (by1 - by0)) / 2 - by0;
    }
    for (int y = 0; y < OH; y++)
        for (int x = 0; x < OW; x++) {
            int sx = x - dx, sy = y - dy;
            float c = (sx >= 0 && sy >= 0 && sx < OW && sy < OH) ? scratch[sy * OW + sx] : 0;
            int e = bg;
            if (c > 0.08f && nr) {
                int k = (int)lroundf(c * (float)(nr - 1));
                if (k < 0) k = 0; if (k > nr - 1) k = nr - 1;
                e = ramp[k];
            }
            unsigned char *px = out + ((size_t)y * OW + x) * 4;
            px[0] = (unsigned char)e; px[1] = 0; px[2] = 0; px[3] = 255;
        }
    free(scratch);
    return out;
}

unsigned plates_texture(const void *pv, int x, int y) {
    const Plate *p = pv;
    int i = (int)(p - plates);
    if (i < 0 || i >= NPLATE || !p->hash) return 0;
    int S = hw_scale < 2 ? 2 : hw_scale > 8 ? 8 : hw_scale;
    if (plate_tex[i] && plate_scale[i] == S) return plate_tex[i];
    int W;
    uint8_t *idx = read_idx(p, x, y, &W);
    if (!idx) return 0;
    int H = p->h;
    unsigned char *px = p->kind ? upscale(p, idx, W, H, S) : typeset(p, idx, W, H, S);
    free(idx);
    if (!px) return 0;
    plate_tex[i] = hw_tex_rgba(W * S, H * S, px, 0);
    plate_scale[i] = S;
    free(px);
    LOG("plates: %016llX %s\n", (unsigned long long)p->hash, p->text ? p->text : "upscale");
    return plate_tex[i];
}
