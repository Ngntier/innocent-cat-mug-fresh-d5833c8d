#!/usr/bin/env python3
"""The cat clearly did not knock over that mug.

A pure-stdlib raster illustration: a very innocent cat sits primly beside
a toppled coffee mug, glancing hard in the opposite direction while a
trail of coffee pawprints leads straight to its paws.
"""
import math
import os
import struct
import zlib

W = H = 1024
S = 2                      # supersampling factor for anti-aliasing
SW, SH = W * S, H * S


def hx(code):
    return (int(code[1:3], 16), int(code[3:5], 16), int(code[5:7], 16))


# ---- palette -------------------------------------------------------------
INK      = hx("#4A2C1A")   # warm outline brown
WALL_TOP = hx("#F7E3C2")
WALL_BOT = hx("#F2C894")
ARCH     = hx("#B7C9A8")   # sage backdrop arch
ARCH_RIM = hx("#9DB48C")
FLOOR    = hx("#C98A54")
FLOOR_D  = hx("#B5763F")
RUG      = hx("#E8E0C8")
RUG_RING = hx("#D96F4E")
FUR      = hx("#F2A24B")   # ginger cat
FUR_D    = hx("#D97E2B")
FUR_DD   = hx("#B95F1C")
CREAM    = hx("#FFF3DC")
PINK     = hx("#F2A0A0")
NOSE     = hx("#E56B7A")
EYE_W    = hx("#FFFFFF")
PUPIL    = hx("#2B1A10")
IRIS     = hx("#3E7C4F")
MUG      = hx("#2E8C8C")   # teal mug
MUG_D    = hx("#1F6B6B")
MUG_L    = hx("#5FB5B0")
COFFEE   = hx("#5A3418")
COFFEE_D = hx("#3E2210")
COFFEE_L = hx("#8A5A2E")
STEAM    = hx("#FFFFFF")


class Canvas:
    def __init__(self):
        self.px = bytearray(SW * SH * 3)

    # -- low level span fill (supersampled coords) --
    def _span(self, y, x0, x1, col, alpha):
        if y < 0 or y >= SH:
            return
        x0 = max(0, int(x0))
        x1 = min(SW - 1, int(x1))
        if x1 < x0:
            return
        base = y * SW * 3
        if alpha >= 255:
            self.px[base + x0 * 3: base + (x1 + 1) * 3] = bytes(col) * (x1 - x0 + 1)
        else:
            inv = 255 - alpha
            r, g, b = col
            for x in range(x0, x1 + 1):
                i = base + x * 3
                self.px[i]     = (r * alpha + self.px[i] * inv) // 255
                self.px[i + 1] = (g * alpha + self.px[i + 1] * inv) // 255
                self.px[i + 2] = (b * alpha + self.px[i + 2] * inv) // 255

    # -- shapes (coords in 1024 space) --
    def vgrad(self, y0, y1, top, bot):
        for yy in range(int(y0 * S), int(y1 * S)):
            t = (yy / S - y0) / max(1.0, y1 - y0)
            col = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
            self._span(yy, 0, SW - 1, col, 255)

    def ellipse(self, cx, cy, rx, ry, col, alpha=255):
        for yy in range(int((cy - ry) * S), int((cy + ry) * S) + 1):
            dy = (yy / S - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self._span(yy, (cx - dx) * S, (cx + dx) * S, col, alpha)

    def ring(self, cx, cy, rx, ry, width, col, alpha=255, a0=0.0, a1=360.0):
        steps = max(24, int(abs(a1 - a0) * 1.2))
        for i in range(steps + 1):
            a = math.radians(a0 + (a1 - a0) * i / steps)
            self.ellipse(cx + rx * math.cos(a), cy + ry * math.sin(a),
                         width / 2, width / 2, col, alpha)

    def poly(self, pts, col, alpha=255):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * S), int(max(ys) * S) + 1):
            y = yy / S
            nodes = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    nodes.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, nodes[i] * S, nodes[i + 1] * S, col, alpha)

    def line(self, pts, width, col, alpha=255):
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dist = math.hypot(x2 - x1, y2 - y1)
            steps = max(1, int(dist / 2))
            for j in range(steps + 1):
                t = j / steps
                self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                             width / 2, width / 2, col, alpha)

    def bezier(self, p0, p1, p2, p3, width, col, alpha=255):
        pts = []
        for i in range(41):
            t = i / 40
            u = 1 - t
            pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                        3 * u * t * t * p2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u * u * t * p1[1] +
                        3 * u * t * t * p2[1] + t**3 * p3[1]))
        self.line(pts, width, col, alpha)

    def blob(self, cx, cy, rx, ry, wobbles, col, alpha=255):
        pts = []
        for i in range(72):
            a = 2 * math.pi * i / 72
            w = 1.0
            for freq, amp, phase in wobbles:
                w += amp * math.sin(freq * a + phase)
            pts.append((cx + rx * w * math.cos(a), cy + ry * w * math.sin(a)))
        self.poly(pts, col, alpha)

    def out_ellipse(self, cx, cy, rx, ry, col, ow=7):
        self.ellipse(cx, cy, rx + ow, ry + ow, INK)
        self.ellipse(cx, cy, rx, ry, col)

    def out_poly(self, pts, col, ow=7):
        self.line(pts + [pts[0]], ow * 2, INK)
        self.poly(pts, col)


def rounded_rect_pts(cx, cy, w, h, r, rot_deg):
    pts = []
    a = math.radians(rot_deg)
    ca, sa = math.cos(a), math.sin(a)
    corners = [(w/2 - r, h/2 - r, 0), (-w/2 + r, h/2 - r, 90),
               (-w/2 + r, -h/2 + r, 180), (w/2 - r, -h/2 + r, 270)]
    for ccx, ccy, start in corners:
        for i in range(9):
            t = math.radians(start + i * 90 / 8)
            lx, ly = ccx + r * math.cos(t), ccy + r * math.sin(t)
            pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
    return pts


def draw_scene(c):
    # ---- room ----
    c.vgrad(0, 770, WALL_TOP, WALL_BOT)
    c.vgrad(770, 1024, FLOOR, FLOOR_D)
    for y in (838, 912, 978):                       # floor boards
        c.line([(0, y), (1024, y)], 5, FLOOR_D, 160)
    for x, y in ((180, 838), (640, 838), (420, 912), (880, 912), (240, 978)):
        c.line([(x, y), (x, y + 62)], 5, FLOOR_D, 120)
    # sage arch behind the cat
    c.ellipse(388, 372, 292, 292, ARCH_RIM)
    c.poly([(96, 372), (680, 372), (680, 776), (96, 776)], ARCH_RIM)
    c.ellipse(388, 372, 272, 272, ARCH)
    c.poly([(116, 372), (660, 372), (660, 776), (116, 776)], ARCH)
    c.ellipse(388, 300, 205, 205, hx("#C9D8B8"), 120)   # soft light pool
    # little framed fish picture, top right
    c.poly([(768, 128), (946, 128), (946, 292), (768, 292)], INK)
    c.poly([(780, 140), (934, 140), (934, 280), (780, 280)], CREAM)
    c.ellipse(845, 212, 52, 30, MUG)
    c.poly([(892, 212), (922, 188), (922, 236)], MUG)
    c.ellipse(822, 204, 6, 6, INK)
    c.ring(806, 176, 9, 9, 4, MUG_L)
    c.ring(830, 162, 6, 6, 4, MUG_L)
    # rug
    c.ellipse(512, 898, 478, 108, RUG_RING)
    c.ellipse(512, 898, 448, 94, RUG)
    c.ellipse(512, 898, 392, 74, hx("#F2EAD2"))
    # soft shadows
    c.ellipse(392, 884, 252, 46, hx("#8A5A30"), 90)
    c.ellipse(812, 838, 185, 36, hx("#8A5A30"), 90)

    # ---- coffee spill (the evidence) ----
    c.blob(772, 888, 238, 60, [(3, .10, .6), (5, .07, 2.1), (8, .04, 4.0)],
           COFFEE_D)
    c.blob(766, 884, 224, 52, [(3, .10, .6), (5, .07, 2.1), (8, .04, 4.0)],
           COFFEE)
    c.blob(730, 876, 150, 34, [(4, .08, 1.2), (7, .05, 3.3)], COFFEE_L, 150)
    c.ellipse(688, 866, 62, 12, hx("#C98F52"), 170)     # glossy sheen
    c.ellipse(852, 900, 44, 9, hx("#C98F52"), 130)
    for x, y, r in ((548, 842, 13), (578, 922, 16), (958, 838, 12),
                    (988, 902, 9), (640, 950, 10), (905, 952, 13),
                    (520, 888, 8)):
        c.ellipse(x, y, r, r * 0.72, COFFEE)
        c.ellipse(x - r * .3, y - r * .25, r * .32, r * .2, COFFEE_L, 200)
    # coffee pawprint trail: from the spill straight to the cat
    for x, y, s, flip in ((592, 962, 1.0, 1), (508, 982, 0.92, -1)):
        c.ellipse(x, y, 17 * s, 14 * s, COFFEE, 215)
        for dx, dy in ((-19, -15), (0, -21), (19, -15)):
            c.ellipse(x + dx * s * flip, y + dy * s, 7.5 * s, 9.5 * s,
                      COFFEE, 215)

    # ---- tail, curled neatly round the front ----
    tail = [(575, 800), (640, 852), (600, 905), (478, 922), (392, 914)]
    c.line(tail, 66, INK)
    c.line(tail, 50, FUR)
    for x, y in ((618, 842), (560, 892), (478, 912)):
        c.line([(x - 8, y - 20), (x + 10, y + 18)], 13, FUR_D)
    c.ellipse(392, 914, 30, 24, CREAM)                  # pale tail tip

    # ---- body: sitting upright, prim as you like ----
    c.out_ellipse(388, 692, 218, 208, FUR)
    c.ellipse(210, 792, 78, 96, FUR)                    # haunches
    c.ellipse(566, 792, 78, 96, FUR)
    c.ring(212, 792, 78, 96, 7, INK, 255, 90, 265)
    c.ring(566, 792, 78, 96, 7, INK, 255, -85, 90)
    c.ellipse(388, 738, 128, 148, CREAM)                # belly
    for x, y, a0, a1 in ((232, 648, 118, 168), (226, 710, 118, 168),
                         (545, 648, 12, 62), (551, 710, 12, 62)):
        c.ring(x, y, 46, 30, 14, FUR_D, 255, a0, a1)    # flank stripes
    # front legs pressed together, paws side by side
    for x in (334, 442):
        c.line([(x, 690), (x, 852)], 80, INK)
        c.line([(x, 690), (x, 852)], 64, FUR)
    c.out_ellipse(334, 874, 54, 32, FUR)
    c.out_ellipse(442, 874, 54, 32, FUR)
    for x in (334, 442):
        for dx in (-18, 18):
            c.line([(x + dx, 856), (x + dx, 878)], 6, FUR_DD)
    # one paw is, regrettably, dipped in coffee
    c.blob(462, 884, 30, 18, [(3, .18, 1.0), (6, .1, 2.0)], COFFEE, 225)
    c.ellipse(452, 878, 10, 5, COFFEE_L, 220)

    # ---- head ----
    c.out_poly([(222, 318), (248, 104), (398, 198)], FUR)   # ears
    c.out_poly([(554, 318), (528, 104), (378, 198)], FUR)
    c.poly([(258, 282), (272, 158), (356, 212)], PINK)
    c.poly([(518, 282), (504, 158), (420, 212)], PINK)
    c.out_ellipse(388, 378, 228, 198, FUR)
    c.ellipse(388, 300, 190, 120, hx("#F7B266"), 110)       # forehead light
    for x in (330, 388, 446):                               # tabby stripes
        c.line([(x, 196), (x, 244)], 15, FUR_D)
    c.ellipse(212, 470, 34, 20, PINK, 110)                  # blush
    c.ellipse(564, 470, 34, 20, PINK, 110)

    # enormous innocent eyes, glancing hard AWAY from the mug
    for cx in (298, 478):
        c.out_ellipse(cx, 382, 60, 74, EYE_W, ow=6)
        c.ellipse(cx - 27, 390, 33, 40, IRIS)
        c.ellipse(cx - 31, 392, 18, 26, PUPIL)
        c.ellipse(cx - 40, 372, 10, 13, EYE_W)
        c.ellipse(cx - 18, 408, 5, 6, EYE_W, 220)
        c.ring(cx, 382, 60, 74, 9, INK, 255, 195, 345)      # upper lid
    for cx in (298, 478):                                   # raised brows
        c.ring(cx - 6, 300, 52, 30, 10, FUR_DD, 255, 200, 340)

    # muzzle: tiny nose, tiny mouth, total denial
    c.ellipse(388, 486, 108, 64, CREAM)
    c.poly([(366, 458), (410, 458), (388, 482)], NOSE)
    c.ring(388, 468, 20, 12, 5, INK, 255, 20, 160)
    c.bezier((388, 482), (388, 500), (366, 506), (352, 496), 7, INK)
    c.bezier((388, 482), (388, 500), (410, 506), (424, 496), 7, INK)
    for sx, sy, ex, ey in ((300, 472, 176, 448), (298, 496, 182, 500),
                           (306, 518, 200, 548), (476, 472, 600, 448),
                           (478, 496, 594, 500), (470, 518, 576, 548)):
        c.line([(sx, sy), (ex, ey)], 5, hx("#FFF8EA"), 235)  # whiskers

    # ---- the mug, on its side, still pouring ----
    c.ring(928, 728, 58, 74, 34, INK, 255, -82, 82)         # handle
    c.ring(928, 728, 58, 74, 20, MUG_D, 255, -82, 82)
    body = rounded_rect_pts(802, 732, 252, 168, 38, -6)
    c.out_poly(body, MUG)
    c.poly([(776, 652), (820, 656), (812, 812), (768, 808)], CREAM)
    c.ellipse(872, 730, 30, 30, CREAM)                      # dot motif
    c.ellipse(872, 730, 17, 17, RUG_RING)
    c.ellipse(736, 678, 34, 11, MUG_L, 130)                 # glaze shine
    c.ellipse(690, 732, 40, 86, INK)                        # rim
    c.ellipse(690, 732, 33, 79, MUG_L)
    c.ellipse(690, 732, 25, 68, COFFEE_D)                   # coffee inside
    c.ellipse(684, 700, 12, 30, COFFEE_L, 190)
    # last of the coffee escaping onto the rug
    c.poly([(672, 794), (700, 804), (726, 862), (656, 858)], COFFEE)
    c.line([(684, 802), (696, 850)], 8, COFFEE_L, 200)
    # spoon, flung aside
    c.line([(668, 960), (728, 930)], 13, hx("#9AA3A8"))
    c.ellipse(656, 966, 24, 15, hx("#C3CAD0"))
    c.ellipse(656, 966, 15, 8, hx("#9AA3A8"))
    # (no steam: the spill is quite damning enough on its own)


def save_png(c, path):
    raw = bytearray()
    px = c.px
    for y in range(H):                       # box-downsample 2x -> 1024
        raw.append(0)
        r0 = (2 * y) * SW * 3
        r1 = r0 + SW * 3
        for x in range(W):
            i = r0 + x * 6
            j = r1 + x * 6
            raw += bytes(((px[i] + px[i + 3] + px[j] + px[j + 3]) >> 2,
                          (px[i + 1] + px[i + 4] + px[j + 1] + px[j + 4]) >> 2,
                          (px[i + 2] + px[i + 5] + px[j + 2] + px[j + 5]) >> 2))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 6)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    canvas = Canvas()
    draw_scene(canvas)
    save_png(canvas, os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
