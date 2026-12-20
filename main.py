#!/usr/bin/env python3
"""World's Worst Guard Dog: The Snack Heist.

A wordless 1024x1024 cartoon drawn from scratch with the Python standard
library only: a tiny scanline rasterizer (supersampled 2x, then box
downsampled) plus a hand-rolled PNG encoder. Deterministic output.

Scene: a dopey guard dog proudly tips a huge glass cookie jar with both
front paws, pouring cookies straight into the burlap sack of a smug,
cheek-stuffed raccoon in a moonlit kitchen.
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor


# --------------------------------------------------------------------------
# Rasterizer
# --------------------------------------------------------------------------
class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)
        self.clip = None  # dict row -> list of (x0, x1) spans, in device px

    def _spans(self, pts):
        """Scanline spans (device px) for a polygon given in canvas units."""
        dev = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in dev]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(self.h - 1, int(math.ceil(max(ys))))
        edges = []
        n = len(dev)
        for i in range(n):
            x1, yy1 = dev[i]
            x2, yy2 = dev[(i + 1) % n]
            if yy1 != yy2:
                edges.append((x1, yy1, x2, yy2))
        out = {}
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for x1, yy1, x2, yy2 in edges:
                if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                    xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
            if len(xs) < 2:
                continue
            xs.sort()
            spans = []
            for i in range(0, len(xs) - 1, 2):
                a = max(0, int(math.ceil(xs[i] - 0.5)))
                b = min(self.w - 1, int(math.floor(xs[i + 1] - 0.5)))
                if b >= a:
                    spans.append((a, b))
            if spans:
                out[y] = spans
        return out

    def set_clip(self, pts):
        self.clip = self._spans(pts)

    def clear_clip(self):
        self.clip = None

    def fill(self, pts, color, alpha=1.0):
        spans_by_row = self._spans(pts)
        r, g, b = color
        solid = bytes((r, g, b))
        px, w = self.px, self.w
        for y, spans in spans_by_row.items():
            if self.clip is not None:
                clip_spans = self.clip.get(y)
                if not clip_spans:
                    continue
                merged = []
                for a, bb in spans:
                    for ca, cb in clip_spans:
                        lo, hi = max(a, ca), min(bb, cb)
                        if hi >= lo:
                            merged.append((lo, hi))
                spans = merged
            base = y * w * 3
            for a, bb in spans:
                i0 = base + a * 3
                i1 = base + (bb + 1) * 3
                if alpha >= 1.0:
                    px[i0:i1] = solid * (bb - a + 1)
                else:
                    ia = 1.0 - alpha
                    for i in range(i0, i1, 3):
                        px[i] = int(r * alpha + px[i] * ia)
                        px[i + 1] = int(g * alpha + px[i + 1] * ia)
                        px[i + 2] = int(b * alpha + px[i + 2] * ia)

    def stroke(self, pts, width, color, alpha=1.0, closed=False):
        """Thick polyline with round joints/caps."""
        seq = list(pts) + ([pts[0]] if closed else [])
        hw = width / 2.0
        for (x1, y1), (x2, y2) in zip(seq, seq[1:]):
            dx, dy = x2 - x1, y2 - y1
            ln = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / ln * hw, dx / ln * hw
            self.fill([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
                       (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
        for x, y in seq:
            self.fill(ellipse_pts(x, y, hw, hw, seg=20), color, alpha)

    def shape(self, pts, fill_color, outline=None, ow=7.0, alpha=1.0):
        self.fill(pts, fill_color, alpha)
        if outline is not None:
            self.stroke(pts, ow, outline, closed=True)


# --------------------------------------------------------------------------
# Geometry helpers (canvas units, 1024x1024)
# --------------------------------------------------------------------------
def ellipse_pts(cx, cy, rx, ry, rot=0.0, seg=64, a0=0.0, a1=2 * math.pi):
    cr, sr = math.cos(rot), math.sin(rot)
    pts = []
    for i in range(seg + 1):
        t = a0 + (a1 - a0) * i / seg
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    return pts


def arc_pts(cx, cy, rx, ry, a0, a1, rot=0.0, seg=40):
    return ellipse_pts(cx, cy, rx, ry, rot, seg, a0, a1)


def bezier(p0, p1, p2, p3, seg=28):
    pts = []
    for i in range(seg + 1):
        t = i / seg
        u = 1 - t
        pts.append((
            u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0],
            u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1],
        ))
    return pts


def blob(cx, cy, rx, ry, wobble=0.0, phase=0.0, seg=72):
    pts = []
    for i in range(seg):
        t = 2 * math.pi * i / seg
        k = 1.0 + wobble * math.sin(3 * t + phase)
        pts.append((cx + rx * k * math.cos(t), cy + ry * k * math.sin(t)))
    return pts


def star_pts(cx, cy, r_out, r_in, rot=-math.pi / 2):
    pts = []
    for i in range(10):
        r = r_out if i % 2 == 0 else r_in
        t = rot + i * math.pi / 5
        pts.append((cx + r * math.cos(t), cy + r * math.sin(t)))
    return pts


def rot_pts(pts, cx, cy, ang):
    cr, sr = math.cos(ang), math.sin(ang)
    return [(cx + (x - cx) * cr - (y - cy) * sr,
             cy + (x - cx) * sr + (y - cy) * cr) for x, y in pts]


# Palette
INK = (43, 26, 18)
WALL_TOP = (24, 84, 92)
WALL_BOT = (16, 62, 70)
FLOOR = (146, 90, 48)
FLOOR_D = (118, 70, 36)
DOG = (243, 176, 79)
DOG_D = (217, 143, 52)
CREAM = (255, 227, 174)
EAR = (185, 106, 46)
NAVY = (35, 64, 110)
NAVY_D = (25, 46, 82)
GOLD = (255, 199, 44)
RED = (205, 44, 52)
PINK = (244, 130, 160)
TONGUE = (240, 110, 130)
GRAY = (141, 151, 163)
GRAY_D = (102, 112, 125)
MASK = (51, 58, 68)
RAC_CREAM = (238, 240, 242)
BURLAP = (196, 154, 91)
BURLAP_D = (168, 127, 69)
BURLAP_DD = (138, 102, 52)
COOKIE = (222, 152, 66)
COOKIE_D = (196, 128, 58)
CHIP = (90, 52, 24)
GLASS = (191, 230, 239)
COUNTER = (240, 224, 196)
CABINET = (23, 78, 86)
CABINET_D = (17, 60, 67)


def cookie(c, cx, cy, r, seed=0):
    c.shape(ellipse_pts(cx, cy, r, r * 0.94, seg=40), COOKIE, INK, 5.5)
    # deterministic chip scatter
    chips = [(-0.42, -0.25), (0.3, -0.42), (0.05, 0.05), (-0.25, 0.38),
             (0.45, 0.3), (-0.55, 0.12), (0.18, -0.08)]
    for i, (fx, fy) in enumerate(chips):
        if (i + seed) % 7 == 6:
            continue
        c.fill(ellipse_pts(cx + fx * r, cy + fy * r, r * 0.13, r * 0.11, seg=14), CHIP)


def draw():
    c = Canvas(W * SS, H * SS)

    # ---- room ------------------------------------------------------------
    for y in range(H):  # wall gradient, one band per canvas row
        t = y / H
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t) for i in range(3))
        c.fill([(-4, y), (W + 4, y), (W + 4, y + 1.2), (-4, y + 1.2)], col)
    # soft moonlight pool behind the action
    c.fill(ellipse_pts(640, 420, 480, 400, seg=48), (255, 240, 190), alpha=0.10)
    # floor
    c.fill([(-4, 838), (W + 4, 838), (W + 4, H + 4), (-4, H + 4)], FLOOR)
    c.stroke([(-4, 838), (W + 4, 838)], 6, INK)
    for i, fx in enumerate(range(-80, 1150, 150)):
        c.stroke([(fx, H + 4), (fx + 130, 838)], 4, FLOOR_D, alpha=0.8)
    c.stroke([(-4, 928), (W + 4, 928)], 3.5, FLOOR_D, alpha=0.55)
    # rug
    c.shape(ellipse_pts(470, 945, 430, 66, seg=56), (176, 52, 58), INK, 6)
    c.stroke(ellipse_pts(470, 945, 392, 50, seg=56), 4, (214, 110, 100), closed=True)

    # window, top right, crescent moon
    wx, wy, ww, wh = 838, 42, 158, 176
    c.shape([(wx, wy), (wx + ww, wy), (wx + ww, wy + wh), (wx, wy + wh)],
            (18, 34, 66), INK, 8)
    c.fill(ellipse_pts(wx + 104, wy + 58, 30, 30, seg=36), (255, 233, 160))
    c.fill(ellipse_pts(wx + 120, wy + 50, 27, 27, seg=36), (18, 34, 66))
    for sx, sy in [(28, 34), (52, 96), (118, 128), (34, 146), (84, 30)]:
        c.fill(ellipse_pts(wx + sx, wy + sy, 4.5, 4.5, seg=12), (255, 244, 200))
    c.stroke([(wx + ww / 2, wy), (wx + ww / 2, wy + wh)], 7, INK)
    c.stroke([(wx, wy + wh / 2), (wx + ww, wy + wh / 2)], 7, INK)
    c.shape([(wx - 12, wy + wh), (wx + ww + 12, wy + wh),
             (wx + ww + 12, wy + wh + 16), (wx - 12, wy + wh + 16)], (122, 78, 44), INK, 6)

    # sparkles
    for sx, sy, sr in [(86, 128, 17), (150, 250, 12), (560, 92, 13), (66, 392, 11)]:
        c.shape(star_pts(sx, sy, sr, sr * 0.42), GOLD, INK, 4)

    # ---- kitchen counter (behind jar/raccoon, right side) ----------------
    # Mint tile backsplash: pale against the dark wall so the kitchen
    # reads even where the jar and raccoon cover most of it.
    c.fill([(496, 292), (W + 4, 292), (W + 4, 444), (496, 444)], (156, 196, 188))
    for tx in range(496, W + 64, 64):
        c.stroke([(tx, 292), (tx, 444)], 4, (110, 156, 150))
    for ty in (330, 368, 406):
        c.stroke([(496, ty), (W + 4, ty)], 4, (110, 156, 150))
    c.stroke([(496, 292), (W + 4, 292)], 5, INK)
    # Rail with two hanging mugs on the exposed tile patch, right of the jar.
    c.stroke([(872, 322), (1004, 322)], 7, INK)
    for mx, mcol in [(902, RED), (962, GOLD)]:
        c.stroke([(mx, 322), (mx, 340)], 5, INK)
        c.shape([(mx - 22, 340), (mx + 22, 340), (mx + 18, 384), (mx - 18, 384)],
                mcol, INK, 5)
        c.stroke(arc_pts(mx + 24, 362, 12, 14, -math.pi / 2, math.pi / 2, seg=16),
                 5, INK)
    # Sage cabinet block below, clearly lighter than the wall.
    c.fill([(496, 496), (W + 4, 496), (W + 4, 842), (496, 842)], (92, 130, 106))
    c.stroke([(496, 496), (496, 842)], 6, INK)
    # Drawer front under the slab, with a brass pull in the visible gap.
    c.stroke([(496, 532), (W + 4, 532)], 5, INK)
    c.stroke([(492, 514), (542, 514)], 9, GOLD)
    c.stroke([(492, 514), (542, 514)], 4, INK)
    # Cabinet doors with recessed panels and brass knobs.
    for dx in (528, 712, 896):
        c.shape([(dx, 548), (dx + 160, 548), (dx + 160, 716), (dx, 716)],
                (80, 116, 94), INK, 5)
        c.stroke([(dx + 20, 568), (dx + 140, 568), (dx + 140, 696),
                  (dx + 20, 696)], 4, (62, 96, 78), closed=True)
        c.fill(ellipse_pts(dx + 24, 632, 10, 10, seg=16), GOLD)
        c.stroke(ellipse_pts(dx + 24, 632, 10, 10, seg=16), 3.5, INK, closed=True)
    # Thick countertop slab: cream top surface over a warm wood front edge.
    # It runs behind the jar, so the visible stretch left of the jar mouth
    # plus the tiled backsplash above it sell the kitchen counter.
    c.shape([(480, 440), (W + 4, 440), (W + 4, 464), (480, 464)], COUNTER, INK, 6)
    c.shape([(480, 464), (W + 4, 464), (W + 4, 498), (480, 498)],
            (156, 104, 62), INK, 6)

    # ---- dog tail (wagging, left) -----------------------------------------
    tail = bezier((150, 800), (52, 760), (38, 640), (86, 566))
    c.stroke(tail, 64, INK)
    c.stroke(tail, 48, DOG)
    c.shape(ellipse_pts(88, 560, 40, 44, seg=36), CREAM, INK, 7)
    for r_off in (0, 34):
        c.stroke(arc_pts(96, 560, 66 + r_off, 66 + r_off,
                         math.pi * 1.02, math.pi * 1.42, seg=24), 8, CREAM)

    # ---- dog body ----------------------------------------------------------
    c.shape(ellipse_pts(302, 716, 238, 252, seg=72), DOG, INK, 8)
    c.fill(ellipse_pts(302, 762, 150, 178, seg=56), CREAM)
    # feet
    for fx in (176, 428):
        c.shape(ellipse_pts(fx, 932, 96, 44, seg=44), DOG, INK, 7)
        for tx in (-34, 0, 34):
            c.stroke([(fx + tx, 912), (fx + tx, 938)], 6, INK)

    # ears behind head
    c.shape(ellipse_pts(122, 392, 62, 148, rot=0.16, seg=48), EAR, INK, 8)
    c.shape(ellipse_pts(492, 392, 62, 148, rot=-0.16, seg=48), EAR, INK, 8)
    # head: huge and proud
    c.shape(blob(307, 336, 208, 196, wobble=0.012, phase=1.2), DOG, INK, 8)
    # muzzle
    c.shape(ellipse_pts(307, 430, 118, 86, seg=52), CREAM, INK, 6)
    # open happy mouth + tongue
    mouth = (bezier((238, 452), (262, 522), (352, 522), (376, 452))
             + bezier((376, 452), (340, 476), (274, 476), (238, 452))[1:])
    c.shape(mouth, (122, 32, 38), INK, 6)
    c.shape(ellipse_pts(307, 510, 42, 52, seg=36), TONGUE, INK, 6)
    c.stroke([(307, 482), (307, 536)], 5, (196, 76, 98))
    # nose
    c.shape(ellipse_pts(307, 402, 46, 34, seg=36), (52, 36, 34), INK, 5)
    c.fill(ellipse_pts(290, 390, 15, 9, rot=-0.5, seg=20), (255, 255, 255), alpha=0.75)
    # blissfully closed eyes + brows
    for ex in (212, 402):
        c.stroke(arc_pts(ex, 322, 44, 34, math.pi * 1.08, math.pi * 1.92, seg=28), 13, INK)
        c.stroke(arc_pts(ex, 268, 40, 26, math.pi * 1.15, math.pi * 1.85, seg=24), 9, EAR)
    # blush + freckles
    for bx in (168, 446):
        c.fill(ellipse_pts(bx, 424, 40, 23, seg=32), PINK, alpha=0.8)
    for fx, fy in [(238, 428), (258, 442), (362, 440), (380, 426)]:
        c.fill(ellipse_pts(fx, fy, 5, 5, seg=12), DOG_D)

    # guard cap, tilted at a dopey angle
    cap = [(196, 196), (222, 96), (330, 58), (428, 104), (442, 196)]
    cap = rot_pts(cap, 320, 150, -0.10)
    c.shape(cap, NAVY, INK, 8)
    band = rot_pts([(196, 196), (442, 196), (446, 228), (192, 228)], 320, 150, -0.10)
    c.shape(band, NAVY_D, INK, 7)
    brim = rot_pts(ellipse_pts(400, 232, 104, 26, seg=44), 320, 150, -0.10)
    c.shape(brim, NAVY_D, INK, 7)
    badge_c = rot_pts([(320, 138)], 320, 150, -0.10)[0]
    c.shape(star_pts(badge_c[0], badge_c[1], 34, 15), GOLD, INK, 5)
    btn = rot_pts([(326, 62)], 320, 150, -0.10)[0]
    c.shape(ellipse_pts(btn[0], btn[1], 15, 11, seg=20), GOLD, INK, 5)

    # collar with star tag (over body, under chin)
    collar = (bezier((142, 536), (236, 676), (390, 676), (476, 528))
              + bezier((472, 534), (394, 602), (230, 602), (146, 542))[1:])
    c.shape(collar, RED, INK, 7)
    c.shape(star_pts(310, 662, 38, 17), GOLD, INK, 5)

    # ---- the giant cookie jar, tipped by the dog --------------------------
    # Local frame: s runs base->mouth, t across. Mouth points down-right.
    jc = (660, 278)
    ang = math.radians(50)
    u = (math.cos(ang), math.sin(ang))
    v = (-math.sin(ang), math.cos(ang))

    def J(s, t):
        return (jc[0] + u[0] * s + v[0] * t, jc[1] + u[1] * s + v[1] * t)

    # jar silhouette: rounded base, straight walls, shoulder, wide neck
    jar = []
    jar += [J(-210, -78), J(-214, -30), J(-214, 30), J(-210, 78)]
    jar += [J(-186, 128), J(-150, 144), J(92, 146), J(138, 128), J(160, 102)]
    jar += [J(198, 102), J(198, -102), J(160, -102), J(138, -128)]
    jar += [J(92, -146), J(-150, -144), J(-186, -128)]
    # cookies packed inside, clipped to the glass
    c.set_clip(jar)
    c.fill(jar, (214, 238, 243))
    inside = [(-150, -70, 52), (-150, 40, 56), (-70, -88, 50), (-66, 16, 58),
              (-70, 96, 46), (8, -62, 54), (14, 48, 56), (86, -52, 48),
              (92, 44, 50), (150, -30, 40), (152, 42, 38), (-128, -6, 44)]
    for i, (s, t, r) in enumerate(inside):
        cx, cy = J(s, t)
        cookie(c, cx, cy, r, seed=i)
    # glass sheen over the cookies
    c.fill(jar, GLASS, alpha=0.16)
    sheen = [J(-180, -118), J(120, -122), J(150, -84), J(-150, -76)]
    c.fill(sheen, (255, 255, 255), alpha=0.45)
    sheen2 = [J(-190, 96), J(60, 118), J(96, 92), J(-160, 66)]
    c.fill(sheen2, (255, 255, 255), alpha=0.18)
    c.clear_clip()
    c.stroke(jar, 9, INK, closed=True)
    # thick glass base + neck ring so it reads as a jar, not a bag
    c.stroke([J(-186, -98), J(-186, 98)], 13, (140, 200, 214), alpha=0.85)
    c.stroke([J(158, -90), J(158, 90)], 13, (150, 205, 218), alpha=0.9)
    c.stroke([J(182, -88), J(182, 88)], 8, (175, 222, 233), alpha=0.9)
    # open mouth (dark inside, cookies at the lip)
    mouth_c = J(200, 0)
    c.shape(ellipse_pts(mouth_c[0], mouth_c[1], 34, 110, rot=ang, seg=48),
            (110, 66, 30), INK, 8)
    for s, t, r in [(186, -52, 34), (192, 6, 36), (186, 58, 32)]:
        cx, cy = J(s, t)
        cookie(c, cx, cy, r, seed=s)
    # glass rim highlight
    c.stroke(arc_pts(mouth_c[0], mouth_c[1], 34, 110, -1.2, 0.6, rot=ang, seg=28),
             6, (255, 255, 255), alpha=0.8)

    # ---- dog arms: BOTH paws gripping the jar, actively pouring ----------
    paw1 = J(-16, 150)   # upper paw gripping the jar wall edge
    paw2 = J(122, 138)   # lower paw under the shoulder
    # Bent arms at different angles: the upper arm tucks its elbow against
    # the body and reaches up diagonally; the lower arm sticks its elbow
    # out sideways and shoves up steeply under the jar shoulder. The
    # mismatched bends sell the dopey effort of tipping the heavy jar.
    for shoulder, elbow, paw in [((446, 622), (424, 498), paw1),
                                 ((470, 740), (514, 668), paw2)]:
        arm = [shoulder, elbow, paw]
        c.stroke(arm, 94, INK)
        c.stroke(arm, 74, DOG)

    for paw, prot in [(paw1, 0.85), (paw2, 0.85)]:
        c.shape(ellipse_pts(paw[0], paw[1], 56, 47, rot=prot, seg=40), CREAM, INK, 7)
        # finger bumps wrapping over the glass edge
        for off in (-30, -2, 26):
            fx = paw[0] + off * math.cos(prot) + 26
            fy = paw[1] + off * math.sin(prot) - 30
            c.shape(ellipse_pts(fx, fy, 17, 21, rot=prot, seg=24), CREAM, INK, 5.5)

    # (cookie stream is drawn later, in front of the raccoon)

    # ---- raccoon (behind the sack, right) ---------------------------------
    # striped tail curling up the right edge
    tail_r = bezier((918, 806), (1006, 760), (1008, 600), (946, 512))
    c.stroke(tail_r, 104, INK)
    c.stroke(tail_r, 86, GRAY)
    for tx, ty, ta in [(986, 716, 0.5), (994, 632, 0.15), (972, 556, -0.5)]:
        c.stroke([(tx - 42 * math.cos(ta), ty - 42 * math.sin(ta)),
                  (tx + 42 * math.cos(ta), ty + 42 * math.sin(ta))], 30, MASK)
    # body
    c.shape(ellipse_pts(856, 748, 128, 142, seg=56), GRAY, INK, 8)
    c.fill(ellipse_pts(856, 782, 78, 96, seg=44), RAC_CREAM)
    # ears
    for ex, flip in [(788, -1), (924, 1)]:
        ear = [(ex, 500), (ex + flip * 28, 420), (ex + flip * 76, 492)]
        c.shape(ear, GRAY, INK, 7)
        inner = [(ex + flip * 24, 486), (ex + flip * 34, 444), (ex + flip * 56, 482)]
        c.fill(inner, PINK)
    # head with stuffed cheeks
    c.shape(blob(856, 548, 142, 122, wobble=0.02, phase=0.4), GRAY, INK, 8)
    for chx in (746, 966):  # big bulging cheeks, crammed full of cookies
        c.shape(ellipse_pts(chx, 600, 58, 52, seg=36), GRAY, INK, 6)
        # pale inner puff + crease so the stuffing reads at a glance
        inward = 22 if chx < 856 else -22
        c.fill(ellipse_pts(chx + inward, 606, 34, 32, seg=28), (176, 186, 197))
        c.stroke(arc_pts(chx + inward, 600, 40, 38,
                         math.pi * 0.25, math.pi * 0.85, seg=20), 5, GRAY_D)
    # bandit mask
    c.shape(ellipse_pts(856, 532, 132, 52, rot=0.0, seg=52), MASK, INK, 5)
    # smug half-lidded eyes glancing up at the falling cookies
    for ex in (800, 912):
        c.shape(ellipse_pts(ex, 532, 30, 27, seg=32), (255, 255, 255), INK, 5)
        c.fill(ellipse_pts(ex - 6, 520, 13, 15, seg=20), INK)
        c.fill(ellipse_pts(ex - 10, 514, 4.5, 4.5, seg=10), (255, 255, 255))
        c.stroke(arc_pts(ex, 516, 32, 24, math.pi * 1.05, math.pi * 1.95, seg=24), 10, MASK)
    # muzzle, nose, smug smirk, crumbs
    c.shape(ellipse_pts(856, 614, 76, 50, seg=44), RAC_CREAM, INK, 6)
    c.shape(ellipse_pts(856, 590, 24, 17, seg=28), (52, 36, 34), INK, 5)
    # asymmetric smirk, kicked up higher on the right: pure smugness
    smirk = (bezier((820, 624), (844, 642), (880, 640), (898, 616)))
    c.stroke(smirk, 7, INK)
    c.stroke([(898, 616), (906, 606)], 6, INK)
    for cx, cy in [(812, 634), (902, 628), (856, 648)]:
        c.fill(ellipse_pts(cx, cy, 6, 5, seg=12), COOKIE_D)
    for bx in (762, 950):
        c.fill(ellipse_pts(bx, 584, 26, 15, seg=24), PINK, alpha=0.65)

    # ---- cookie stream: jar mouth -> sack (in front of raccoon) ----------
    # jar mouth redrawn in front of the raccoon ear so the pour reads
    mc = J(200, 0)
    c.shape(ellipse_pts(mc[0], mc[1], 34, 110, rot=ang, seg=48), (110, 66, 30), INK, 8)
    for s_, t_, r_ in [(188, -50, 34), (194, 4, 37), (188, 56, 33)]:
        cx, cy = J(s_, t_)
        cookie(c, cx, cy, r_, seed=s_)
    # Stream falls left of the raccoon's face so both eyes, the mask and
    # the stuffed cheeks stay fully visible; it lands in the sack mouth.
    stream = [(724, 484, 40), (686, 544, 44), (700, 602, 36), (680, 642, 42)]
    for i, (cx, cy, r) in enumerate(stream):
        cookie(c, cx, cy, r, seed=i + 3)
    for cx, cy in [(686, 500), (758, 532), (668, 594), (752, 644)]:
        c.fill(ellipse_pts(cx, cy, 6, 5, seg=12), COOKIE_D)
    for mx, my in [(692, 518), (744, 570), (676, 618)]:
        c.stroke([(mx, my - 16), (mx - 4, my + 14)], 6, CREAM, alpha=0.85)

    # ---- burlap sack: pinched neck, bulging belly, rolled cloth cuff -----
    sack = (bezier((626, 730), (578, 800), (562, 880), (614, 934))
            + bezier((614, 934), (652, 970), (822, 970), (860, 932))[1:]
            + bezier((860, 932), (906, 872), (892, 796), (848, 728))[1:]
            + [(626, 730)])
    c.shape(sack, BURLAP, INK, 8)
    # soft side shading (no horizontal weave lines: those read as a basket)
    shade = (bezier((798, 740), (856, 814), (854, 902), (794, 952))
             + bezier((794, 952), (836, 954), (860, 932), (860, 932))[1:]
             + bezier((860, 932), (906, 872), (892, 796), (848, 728))[1:]
             + [(798, 740)])
    c.fill(shade, BURLAP_D, alpha=0.5)
    # vertical cloth folds
    for fx0, fx1 in [(648, 636), (706, 700), (792, 806)]:
        fold = bezier((fx0, 768), (fx0 - 8, 838), (fx1 - 6, 900), (fx1, 942))
        c.stroke(fold, 5, BURLAP_DD, alpha=0.55)
    # stitched patch
    patch = rot_pts([(664, 818), (744, 812), (748, 884), (668, 890)], 706, 851, 0.04)
    c.shape(patch, (176, 120, 78), INK, 5)
    for i in range(5):
        px_ = 678 + i * 16
        c.stroke([(px_, 824), (px_ + 8, 832)], 4, (240, 224, 196))
        c.stroke([(px_, 874), (px_ + 8, 866)], 4, (240, 224, 196))
    # open mouth heaped with cookies, some spilling over the rim
    mouth_s = ellipse_pts(736, 700, 146, 46, seg=52)
    c.shape(mouth_s, (96, 64, 34), INK, 7)
    for i, (cx, cy, r) in enumerate([(648, 694, 44), (730, 676, 50),
                                     (814, 692, 46), (688, 706, 42), (776, 708, 42)]):
        cookie(c, cx, cy, r, seed=i + 1)
    # thick rolled cuff with a wavy lower edge + stitch dashes
    cuff = (bezier((596, 696), (660, 734), (812, 734), (878, 694))
            + bezier((878, 694), (890, 730), (876, 756), (842, 766))[1:]
            + bezier((842, 766), (760, 790), (664, 786), (624, 762))[1:]
            + bezier((624, 762), (600, 744), (594, 718), (596, 696))[1:])
    c.shape(cuff, BURLAP_D, INK, 7)
    for i in range(9):
        t = i / 8
        sx = 632 + t * 214
        sy = 738 - 8 * math.sin(math.pi * t)
        c.stroke([(sx, sy), (sx + 13, sy - 2)], 5, (240, 224, 196))
    # raccoon paws gripping the sack cuff
    for px_, py_, prot in [(600, 738, -0.5), (882, 732, 0.5)]:
        c.shape(ellipse_pts(px_, py_, 42, 36, rot=prot, seg=36), MASK, INK, 6)
        for off in (-16, 2, 20):
            c.stroke([(px_ + off, py_ - 16), (px_ + off + 4, py_ + 12)], 5,
                      (200, 206, 214))

    return c


# --------------------------------------------------------------------------
# PNG output (box downsample from the supersampled buffer, then encode)
# --------------------------------------------------------------------------
def downsample(c):
    rows = []
    px, w = c.px, c.w
    for y in range(H):
        row = bytearray(W * 3)
        base0 = (2 * y) * w * 3
        base1 = (2 * y + 1) * w * 3
        for x in range(W):
            i = x * 6
            o = x * 3
            row[o] = (px[base0 + i] + px[base0 + i + 3]
                      + px[base1 + i] + px[base1 + i + 3] + 2) >> 2
            row[o + 1] = (px[base0 + i + 1] + px[base0 + i + 4]
                          + px[base1 + i + 1] + px[base1 + i + 4] + 2) >> 2
            row[o + 2] = (px[base0 + i + 2] + px[base0 + i + 5]
                          + px[base1 + i + 2] + px[base1 + i + 5] + 2) >> 2
        rows.append(b"\x00" + bytes(row))
    return b"".join(rows)


def chunk(tag, data):
    return (struct.pack(">I", len(data)) + tag + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png(path, c):
    raw = downsample(c)
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    canvas = draw()
    out = "/output/entry.png" if os.path.isdir("/output") else "entry.png"
    write_png(out, canvas)


if __name__ == "__main__":
    main()
