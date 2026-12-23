#!/usr/bin/env python3
"""The Cat Clearly Did Not Knock Over That Mug.

A pure-stdlib procedural illustration.  Everything is drawn on a
2048x2048 supersampled canvas with hand-written raster primitives
(scanline polygons, span-filled ellipses, stamped capsules/beziers),
then box-downsampled to a clean 1024x1024 PNG.  No third-party code.
"""

import math
import os
import struct
import zlib

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor
W = SIZE * SS
H = SIZE * SS


def mix(c1, c2, t):
    return tuple(round(a + (b - a) * t) for a, b in zip(c1, c2))


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self):
        self.buf = bytearray(W * H * 3)

    def _span(self, y, x0, x1, color, alpha):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 255:
            self.buf[base:base + n * 3] = bytes(color) * n
        else:
            inv = 255 - alpha
            r, g, b = color
            buf = self.buf
            i = base
            for _ in range(n):
                buf[i] = (r * alpha + buf[i] * inv) // 255
                buf[i + 1] = (g * alpha + buf[i + 1] * inv) // 255
                buf[i + 2] = (b * alpha + buf[i + 2] * inv) // 255
                i += 3

    def rect(self, x, y, w, h, color, alpha=255):
        x0, y0 = round(x * SS), round(y * SS)
        x1, y1 = round((x + w) * SS) - 1, round((y + h) * SS) - 1
        for yy in range(y0, y1 + 1):
            self._span(yy, x0, x1, color, alpha)

    def vgradient(self, x, y, w, h, top, bottom):
        y0, y1 = round(y * SS), round((y + h) * SS)
        for yy in range(y0, y1):
            t = (yy - y0) / max(1, y1 - y0 - 1)
            self._span(yy, round(x * SS), round((x + w) * SS) - 1,
                       mix(top, bottom, t), 255)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255, rot=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        if rot == 0.0:
            for yy in range(int(cy - ry), int(cy + ry) + 1):
                dy = (yy - cy) / ry
                if abs(dy) > 1:
                    continue
                dx = rx * math.sqrt(1 - dy * dy)
                self._span(yy, round(cx - dx), round(cx + dx), color, alpha)
            return
        ca, sa = math.cos(rot), math.sin(rot)
        ext = math.hypot(rx, ry)
        for yy in range(int(cy - ext), int(cy + ext) + 1):
            # solve the rotated-ellipse row interval analytically
            # point: u=(x-cx)*ca+(y-cy)*sa, v=-(x-cx)*sa+(y-cy)*ca
            dyy = yy - cy
            a = (ca / rx) ** 2 + (sa / ry) ** 2
            bq = 2 * dyy * sa * ca * (1 / rx ** 2 - 1 / ry ** 2)
            cq = (dyy * sa / rx) ** 2 + (dyy * ca / ry) ** 2 - 1
            disc = bq * bq - 4 * a * cq
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = cx + (-bq - root) / (2 * a)
            x1 = cx + (-bq + root) / (2 * a)
            self._span(yy, round(x0), round(x1), color, alpha)

    def polygon(self, pts, color, alpha=255):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= yy < y1) or (y1 <= yy < y0):
                    nodes.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, round(nodes[i]), round(nodes[i + 1]),
                           color, alpha)

    def disc(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def capsule(self, p0, p1, width, color, alpha=255):
        dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
        steps = max(2, int(dist / max(1.0, width * 0.22)))
        for i in range(steps + 1):
            t = i / steps
            self.disc(p0[0] + (p1[0] - p0[0]) * t,
                      p0[1] + (p1[1] - p0[1]) * t,
                      width / 2, color, alpha)

    def polyline(self, pts, width, color, alpha=255):
        for a, b in zip(pts, pts[1:]):
            self.capsule(a, b, width, color, alpha)

    def bezier(self, p0, p1, p2, p3, width, color, alpha=255):
        pts = []
        for i in range(41):
            t = i / 40
            u = 1 - t
            pts.append((
                u ** 3 * p0[0] + 3 * u * u * t * p1[0]
                + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                u ** 3 * p0[1] + 3 * u * u * t * p1[1]
                + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
        self.polyline(pts, width, color, alpha)

    def arc(self, cx, cy, rx, ry, a0, a1, width, color, alpha=255,
            rot=0.0):
        pts = []
        steps = 48
        ca, sa = math.cos(rot), math.sin(rot)
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.polyline(pts, width, color, alpha)

    def ellipse_outline(self, cx, cy, rx, ry, width, color, alpha=255,
                        rot=0.0):
        self.arc(cx, cy, rx, ry, 0, 2 * math.pi, width, color, alpha, rot)


# ---------------------------------------------------------------- palette
WALL_TOP = (250, 238, 210)
WALL_BOT = (243, 214, 168)
SAGE = (126, 168, 152)
SAGE_D = (94, 138, 122)
WOOD = (176, 116, 66)
WOOD_D = (140, 86, 45)
WOOD_L = (205, 148, 92)
INK = (74, 44, 32)
FUR = (238, 150, 66)
FUR_L = (250, 178, 96)
FUR_D = (205, 108, 40)
CREAM = (255, 240, 216)
PINK = (244, 150, 148)
NOSE = (226, 106, 116)
EYE_GREEN = (64, 150, 96)
RED = (204, 58, 52)
RED_D = (160, 38, 38)
RED_L = (232, 96, 84)
COFFEE = (92, 52, 30)
COFFEE_D = (64, 34, 20)
COFFEE_L = (140, 88, 52)
GOLD = (246, 196, 76)
WHITE = (255, 252, 246)


def draw_room(c):
    c.vgradient(0, 0, 1024, 1024, WALL_TOP, WALL_BOT)
    # sage wainscot band behind the table line
    c.rect(0, 560, 1024, 150, SAGE)
    c.rect(0, 560, 1024, 10, SAGE_D)
    for x in range(40, 1024, 128):
        c.rect(x, 584, 84, 102, SAGE_D, 70)
        c.rect(x + 6, 590, 72, 90, SAGE, 160)
    # morning window, upper right: frame, panes, sun disc
    c.rect(742, 62, 218, 262, (255, 250, 232))
    c.rect(758, 78, 186, 230, (186, 222, 228))
    c.ellipse(884, 140, 40, 40, (255, 224, 130))
    c.ellipse(884, 140, 58, 58, (255, 232, 160), 70)
    c.ellipse(812, 150, 44, 18, WHITE, 200)
    c.ellipse(848, 138, 34, 15, WHITE, 200)
    c.rect(843, 78, 14, 230, (255, 250, 232))
    c.rect(758, 182, 186, 14, (255, 250, 232))
    c.rect(730, 318, 242, 18, (255, 250, 232))
    # little framed fish picture, upper left
    c.rect(66, 84, 168, 132, WOOD_D)
    c.rect(80, 98, 140, 104, (214, 236, 230))
    c.ellipse(146, 150, 44, 24, (96, 164, 196))
    c.polygon([(186, 150), (214, 128), (214, 172)], (96, 164, 196))
    c.disc(128, 144, 5, INK)
    c.arc(104, 150, 12, 12, -1.1, 1.1, 4, (70, 130, 166))
    # diagonal sunlight wash
    c.polygon([(742, 324), (960, 324), (1024, 760), (560, 760)],
              (255, 236, 170), 46)
    # tabletop with plank seams and a front edge
    c.vgradient(0, 700, 1024, 260, WOOD_L, WOOD)
    for y in (762, 836, 910):
        c.rect(0, y, 1024, 5, WOOD_D, 120)
    for x, y, ln in ((90, 730, 260), (620, 796, 320), (140, 878, 300),
                     (700, 884, 240), (420, 730, 180)):
        c.capsule((x, y), (x + ln, y + 4), 4, WOOD_D, 70)
    c.rect(0, 700, 1024, 8, (226, 172, 112))
    c.rect(0, 954, 1024, 70, WOOD_D)
    c.rect(0, 954, 1024, 8, (116, 68, 36))


def draw_spill(c):
    # glossy irregular puddle, spreading toward the viewer
    blobs = [(700, 884, 300, 66), (560, 862, 150, 44), (850, 858, 150, 42),
             (700, 922, 230, 46), (452, 884, 80, 30), (928, 900, 84, 30)]
    for cx, cy, rx, ry in blobs:
        c.ellipse(cx, cy + 6, rx, ry, COFFEE_D, 90)
    for cx, cy, rx, ry in blobs:
        c.ellipse(cx, cy, rx, ry, COFFEE)
    c.ellipse(680, 884, 210, 44, COFFEE_L, 120)
    c.ellipse(610, 868, 110, 22, COFFEE_L, 110)
    # shine streaks
    c.arc(640, 892, 150, 30, 0.25, 1.15, 6, WHITE, 55)
    c.arc(820, 862, 90, 18, 0.3, 1.2, 5, WHITE, 50)
    c.arc(520, 900, 70, 16, 0.2, 1.1, 5, WHITE, 70)
    # splash droplets flung clear of the puddle
    for cx, cy, r in ((392, 838, 10), (430, 806, 7), (964, 812, 9),
                      (990, 858, 6), (352, 884, 7), (900, 776, 6),
                      (618, 800, 6), (540, 780, 5)):
        c.ellipse(cx, cy, r * 1.5, r * 0.72, COFFEE)
    # coffee paw prints marching from the spill to the cat: the evidence
    for cx, cy, s, rot in ((606, 914, 1.0, -0.4), (796, 902, 0.95, 0.3),
                           (714, 862, 0.9, -0.2)):
        c.ellipse(cx, cy, 15 * s, 12 * s, (198, 142, 94), 215, rot)
        for dx, dy in ((-16, -14), (-6, -20), (6, -20), (16, -13)):
            c.ellipse(cx + dx * s, cy + dy * s, 6 * s, 7.5 * s,
                      (198, 142, 94), 215, rot)


def draw_mug(c):
    # tipped on its side, mouth toward the cat, handle kicked up
    cx, cy = 792, 756
    # contact shadow
    c.ellipse(cx + 10, cy + 92, 150, 26, (90, 50, 26), 110)
    # handle: a fat arc behind the body, tilted skyward
    c.bezier((cx + 78, cy - 56), (cx + 168, cy - 108),
             (cx + 188, cy + 6), (cx + 98, cy + 44), 30, RED_D)
    c.bezier((cx + 78, cy - 56), (cx + 168, cy - 108),
             (cx + 188, cy + 6), (cx + 98, cy + 44), 18, RED)
    # body: tapered barrel lying sideways (mouth left, base right)
    body = [(cx - 108, cy - 74), (cx + 84, cy - 62), (cx + 104, cy - 30),
            (cx + 104, cy + 52), (cx + 78, cy + 78), (cx - 108, cy + 76)]
    c.polygon(body, RED)
    c.polygon([(cx - 108, cy + 34), (cx + 104, cy + 30), (cx + 104, cy + 52),
               (cx + 78, cy + 78), (cx - 108, cy + 76)], RED_D, 150)
    c.polygon([(cx - 108, cy - 74), (cx + 84, cy - 62), (cx + 96, cy - 44),
               (cx - 108, cy - 50)], RED_L, 200)
    # a cream stripe and a little white heart on the barrel
    c.polygon([(cx - 40, cy - 70), (cx - 6, cy - 68), (cx - 6, cy + 77),
               (cx - 40, cy + 76)], CREAM, 235)
    hx, hy = cx + 44, cy + 2
    c.disc(hx - 13, hy - 8, 14, WHITE)
    c.disc(hx + 13, hy - 8, 14, WHITE)
    c.polygon([(hx - 26, hy - 2), (hx + 26, hy - 2), (hx, hy + 34)], WHITE)
    # base disc (right end)
    c.ellipse(cx + 102, cy + 4, 20, 66, RED_D)
    c.ellipse(cx + 100, cy + 4, 13, 54, RED)
    # mouth rim + dark coffee still inside (left end)
    c.ellipse(cx - 108, cy + 1, 30, 76, CREAM)
    c.ellipse(cx - 110, cy + 1, 22, 64, (232, 214, 188))
    c.ellipse(cx - 112, cy + 8, 17, 52, COFFEE_D)
    c.ellipse(cx - 114, cy - 6, 9, 26, COFFEE_L, 160)
    c.ellipse_outline(cx - 108, cy + 1, 30, 76, 5, RED_D, 160)
    # the last of the coffee dribbling from the lip into the puddle
    c.bezier((cx - 118, cy + 52), (cx - 140, cy + 86), (cx - 128, cy + 104),
             (cx - 150, cy + 122), 13, COFFEE)
    c.ellipse(cx - 152, cy + 128, 26, 9, COFFEE)


def draw_tail(c):
    # tail curled primly around the front, tip pointing at the evidence
    c.bezier((238, 806), (210, 896), (330, 944), (486, 930), 64, FUR_D)
    c.bezier((238, 800), (214, 886), (332, 932), (486, 918), 50, FUR)
    for t in (0.55, 0.72, 0.88):
        x = 238 + (486 - 238) * t
        y = 918 - 26 * math.sin(t * math.pi) + 8 * t
        c.capsule((x, y - 24), (x + 8, y + 24), 13, FUR_D, 200)
    c.disc(490, 916, 21, CREAM)


def draw_cat(c):
    cx = 392
    # soft shadow under the sitter
    c.ellipse(cx + 16, 916, 238, 40, (90, 50, 26), 110)

    # ---- body: a prim pear, haunches either side
    c.ellipse(cx - 138, 792, 104, 128, FUR_D)          # haunch L shade
    c.ellipse(cx + 138, 792, 104, 128, FUR_D)
    c.ellipse(cx - 132, 786, 96, 120, FUR)
    c.ellipse(cx + 132, 786, 96, 120, FUR)
    c.ellipse(cx, 700, 176, 218, FUR)                  # torso
    c.ellipse(cx - 66, 650, 104, 150, FUR_L, 80)     # lit side
    c.ellipse(cx, 736, 104, 160, CREAM)                # chest bib
    c.ellipse(cx, 690, 78, 104, WHITE, 120)
    # tabby stripes on the haunches
    for sx, flip in ((cx - 198, 1), (cx + 198, -1)):
        for dy in (-46, 2, 50):
            c.capsule((sx - flip * 16, 772 + dy), (sx + flip * 20, 788 + dy),
                      11, FUR_D, 180)
    # chest fluff zigzag
    for i in range(5):
        fx = cx - 56 + i * 28
        c.ellipse(fx + 14, 588, 20, 26, CREAM)

    # ---- planted left foreleg + paw (neatly together, your honour)
    c.capsule((cx - 62, 760), (cx - 62, 884), 58, FUR)
    c.capsule((cx - 74, 770), (cx - 74, 880), 20, FUR_L, 160)
    c.ellipse(cx - 62, 898, 44, 26, CREAM)
    for dx in (-18, 0, 18):
        c.capsule((cx - 62 + dx, 884), (cx - 62 + dx, 902), 4, FUR_D, 160)

    # ---- right foreleg raised mid-pose, paw still wet with coffee
    c.capsule((cx + 66, 756), (cx + 150, 812), 56, FUR)
    c.capsule((cx + 58, 744), (cx + 138, 796), 18, FUR_L, 150)
    c.ellipse(cx + 174, 818, 42, 40, FUR)
    c.ellipse(cx + 174, 824, 36, 34, CREAM)
    c.ellipse(cx + 174, 840, 19, 14, COFFEE, 235)        # stained main pad
    for dx, dy in ((-26, -6), (-9, -16), (9, -16), (26, -6)):
        c.ellipse(cx + 174 + dx, 824 + dy, 8, 10, COFFEE_D, 225)
    # a drip falling from the innocent paw
    c.polygon([(cx + 180, 862), (cx + 192, 862), (cx + 186, 886)], COFFEE)
    c.disc(cx + 186, 894, 7, COFFEE)

    draw_tail(c)
    c.ellipse(cx - 62, 896, 42, 24, CREAM)
    for dx in (-18, 0, 18):
        c.capsule((cx - 62 + dx, 884), (cx - 62 + dx, 900), 4, FUR_D, 160)
    c.ellipse(cx, 540, 110, 30, FUR_D, 60)

    # ---- ears
    for ex, flip in ((cx - 128, -1), (cx + 128, 1)):
        tip = (ex + flip * 26, 128)
        c.polygon([(ex - 72, 268), (ex + 66, 252), tip], FUR_D)
        c.polygon([(ex - 60, 262), (ex + 54, 248),
                   (ex + flip * 20, 146)], FUR)
        c.polygon([(ex - 34, 250), (ex + 30, 242),
                   (ex + flip * 14, 178)], PINK)
        c.polygon([(ex - 18, 244), (ex + 16, 240),
                   (ex + flip * 10, 196)], (250, 182, 176))

    # ---- head: wide cheeks, cheek tufts
    c.ellipse(cx, 356, 196, 172, FUR_D)
    c.ellipse(cx, 348, 190, 166, FUR)
    c.ellipse(cx - 62, 300, 120, 104, FUR_L, 120)
    for flip in (-1, 1):
        bx = cx + flip * 178
        c.polygon([(bx, 380), (bx + flip * 44, 404), (bx, 424)], FUR)
        c.polygon([(bx, 428), (bx + flip * 36, 450), (bx - flip * 6, 466)],
                  FUR)
    # forehead tabby M stripes
    for dx, ln in ((-64, 44), (-22, 58), (22, 58), (64, 44)):
        c.capsule((cx + dx, 196), (cx + dx * 1.12, 196 + ln), 13, FUR_D, 200)
    # cheek stripes
    for flip in (-1, 1):
        for dy in (0, 30):
            c.capsule((cx + flip * 150, 396 + dy),
                      (cx + flip * 196, 386 + dy), 10, FUR_D, 170)

    # ---- muzzle
    c.ellipse(cx - 44, 448, 58, 44, CREAM)
    c.ellipse(cx + 44, 448, 58, 44, CREAM)
    c.ellipse(cx, 486, 40, 26, CREAM)
    c.polygon([(cx - 20, 428), (cx + 20, 428), (cx, 452)], NOSE)
    c.capsule((cx - 14, 434), (cx + 8, 434), 6, (248, 170, 172))
    # tiny prim mouth: a flat, unbothered line with the faintest smile
    c.arc(cx - 22, 452, 24, 16, 0.25, 2.5, 6, INK)
    c.arc(cx + 22, 452, 24, 16, 0.65, 2.9, 6, INK)
    # whiskers, swept serenely back
    for flip in (-1, 1):
        for i, dy in enumerate((-16, 4, 24)):
            c.bezier((cx + flip * 70, 442 + dy),
                     (cx + flip * 150, 434 + dy * 1.4),
                     (cx + flip * 210, 430 + dy * 1.9),
                     (cx + flip * 252, 438 + dy * 2.3),
                     4, WHITE, 215)

    # ---- eyes: enormous, wide, and looking anywhere but at the mug
    for flip in (-1, 1):
        ex = cx + flip * 84
        ey = 344
        c.ellipse(ex, ey, 52, 62, WHITE)               # sclera
        c.ellipse_outline(ex, ey, 52, 62, 6, INK, 200)
        # iris + pupil shoved hard to the viewer's left, away from the mug
        c.ellipse(ex - 22, ey - 8, 30, 38, EYE_GREEN)
        c.ellipse(ex - 22, ey - 8, 30, 38, (30, 110, 66), 90)
        c.ellipse(ex - 26, ey - 10, 15, 27, (26, 22, 24))
        c.disc(ex - 34, ey - 26, 9, WHITE)
        c.disc(ex - 14, ey + 8, 5, WHITE, 220)
        # raised upper lid line = brows up, who, me?
        c.arc(ex, ey - 6, 56, 64, math.pi * 1.08, math.pi * 1.92, 9, INK)
        c.arc(ex - 4, ey - 78, 40, 18, math.pi * 1.15, math.pi * 1.85,
              8, FUR_D, 220)
    # blush of pure innocence
    c.ellipse(cx - 138, 436, 34, 18, PINK, 110)
    c.ellipse(cx + 138, 436, 34, 18, PINK, 110)

    # ---- a slightly crooked halo, because of course
    c.ellipse_outline(cx + 6, 104, 104, 26, 15, (214, 156, 44), 255,
                      rot=-0.10)
    c.ellipse_outline(cx + 6, 100, 104, 26, 10, GOLD, 255, rot=-0.10)
    c.arc(cx + 6, 100, 104, 26, math.pi * 1.05, math.pi * 1.7, 5,
          (255, 236, 160), 255, rot=-0.10)
    for sx, sy, r in ((cx - 128, 84, 7), (cx + 140, 70, 6), (cx + 118, 132, 5)):
        c.polygon([(sx, sy - r * 2), (sx + r * 0.6, sy - r * 0.6),
                   (sx + r * 2, sy), (sx + r * 0.6, sy + r * 0.6),
                   (sx, sy + r * 2), (sx - r * 0.6, sy + r * 0.6),
                   (sx - r * 2, sy), (sx - r * 0.6, sy - r * 0.6)], GOLD)


def downsample(buf):
    out = bytearray(SIZE * SIZE * 3)
    row = W * 3
    for y in range(SIZE):
        top = (2 * y) * row
        bot = top + row
        dst = y * SIZE * 3
        for x in range(SIZE):
            i = top + x * 6
            j = bot + x * 6
            out[dst] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3]) >> 2
            out[dst + 1] = (buf[i + 1] + buf[i + 4]
                            + buf[j + 1] + buf[j + 4]) >> 2
            out[dst + 2] = (buf[i + 2] + buf[i + 5]
                            + buf[j + 2] + buf[j + 5]) >> 2
            dst += 3
    return out


def write_png(path, pixels):
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2,
                                         0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    c = Canvas()
    draw_room(c)
    draw_spill(c)
    draw_mug(c)
    draw_cat(c)
    pixels = downsample(c.buf)
    for folder in ("/output", os.path.join(os.getcwd(), "output")):
        try:
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, "entry.png")
            size = write_png(path, pixels)
            print(f"wrote {path} ({size} bytes, {SIZE}x{SIZE})")
            return
        except OSError:
            continue
    raise SystemExit("could not write entry.png anywhere")


if __name__ == "__main__":
    main()
