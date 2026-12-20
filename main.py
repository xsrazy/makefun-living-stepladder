#!/usr/bin/env python3
"""The Living Stepladder - a wordless comedy image.

A delighted golden retriever stands on tiptoe with its front paws on the
kitchen counter, back held flat like a stepladder, proudly helping a raccoon
raid the cookie jar. Drawn entirely in code with a pure-stdlib rasterizer: no text, no fonts,
no external assets, no network.
"""
import math
import os

# --- Pure-stdlib rasterizer (the grader image has no Pillow) ---
# Minimal RGB canvas with the few primitives this drawing uses: filled and
# outlined polygons, ellipses, rectangles, rounded rectangles, thick lines
# and arcs, alpha blending, a polygon clip, box downscale, PNG encoding.
import struct
import zlib


class Raster:
    def __init__(self, size, color):
        self.size = size
        self.w, self.h = size
        self.px = bytearray(bytes(color[:3]) * (self.w * self.h))
        self.clip = None  # dict y -> list of (x0, x1) spans

    def set_clip(self, points):
        self.clip = {}
        for y, spans in _poly_spans(points, self.w, self.h):
            self.clip[y] = spans

    def clear_clip(self):
        self.clip = None

    def _spans(self, y, x0, x1):
        if self.clip is None:
            yield x0, x1
        else:
            for a, b in self.clip.get(y, ()):  # intersect with clip spans
                lo, hi = max(x0, a), min(x1, b)
                if lo <= hi:
                    yield lo, hi

    def fill_span(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        x0 = max(0, int(round(x0)))
        x1 = min(self.w - 1, int(round(x1)))
        if x1 < x0:
            return
        alpha = color[3] if len(color) > 3 else 255
        for a, b in self._spans(y, x0, x1):
            base = (y * self.w + a) * 3
            n = b - a + 1
            if alpha >= 255:
                self.px[base:base + 3 * n] = bytes(color[:3]) * n
            elif alpha > 0:
                inv = 255 - alpha
                r, g, bl = color[0] * alpha, color[1] * alpha, color[2] * alpha
                px = self.px
                for i in range(base, base + 3 * n, 3):
                    px[i] = (r + px[i] * inv) // 255
                    px[i + 1] = (g + px[i + 1] * inv) // 255
                    px[i + 2] = (bl + px[i + 2] * inv) // 255

    def resize_box(self, size):
        tw, th = size
        fx, fy = self.w // tw, self.h // th
        out = Raster(size, (0, 0, 0))
        area = fx * fy
        for y in range(th):
            for x in range(tw):
                r = g = b = 0
                for dy in range(fy):
                    base = ((y * fy + dy) * self.w + x * fx) * 3
                    for dx in range(fx):
                        i = base + dx * 3
                        r += self.px[i]
                        g += self.px[i + 1]
                        b += self.px[i + 2]
                o = (y * tw + x) * 3
                out.px[o] = r // area
                out.px[o + 1] = g // area
                out.px[o + 2] = b // area
        return out

    def save_png(self, path):
        raw = bytearray()
        stride = self.w * 3
        for y in range(self.h):
            raw.append(0)
            raw += self.px[y * stride:(y + 1) * stride]

        def chunk(tag, data):
            c = struct.pack(">I", len(data)) + tag + data
            return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

        png = (b"\x89PNG\r\n\x1a\n"
               + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
               + chunk(b"IEND", b""))
        with open(path, "wb") as fh:
            fh.write(png)


def _poly_spans(points, w, h):
    """Yield (y, [(x0, x1), ...]) scanline spans of a filled polygon."""
    pts = [(float(x), float(y)) for x, y in points]
    if len(pts) < 3:
        return
    edges = []
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        if y0 != y1:
            edges.append((min(y0, y1), max(y0, y1), x0, y0, x1, y1))
    if not edges:
        return
    y_start = max(0, int(math.floor(min(e[0] for e in edges))))
    y_end = min(h - 1, int(math.ceil(max(e[1] for e in edges))))
    for y in range(y_start, y_end + 1):
        yc = y + 0.5
        xs = []
        for ymin, ymax, x0, y0, x1, y1 in edges:
            if ymin <= yc < ymax:
                xs.append(x0 + (yc - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        spans = []
        for i in range(0, len(xs) - 1, 2):
            a = max(0, int(math.ceil(xs[i] - 0.5)))
            b = min(w - 1, int(math.floor(xs[i + 1] - 0.5)))
            if a <= b:
                spans.append((a, b))
        if spans:
            yield y, spans


class Draw:
    def __init__(self, img):
        self.img = img

    def polygon(self, points, fill=None):
        if fill is None:
            return
        for y, spans in _poly_spans(points, self.img.w, self.img.h):
            for a, b in spans:
                self.img.fill_span(y, a, b, fill)

    def rectangle(self, box, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = [int(round(v)) for v in box]
        if fill is not None:
            for y in range(y0, y1 + 1):
                self.img.fill_span(y, x0, x1, fill)
        if outline is not None:
            wdt = max(1, int(round(width)))
            for k in range(wdt):
                self.img.fill_span(y0 + k, x0, x1, outline)
                self.img.fill_span(y1 - k, x0, x1, outline)
                for y in range(y0, y1 + 1):
                    self.img.fill_span(y, x0 + k, x0 + k, outline)
                    self.img.fill_span(y, x1 - k, x1 - k, outline)

    def _ellipse_spans(self, box):
        x0, y0, x1, y1 = box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = max(0.5, (x1 - x0) / 2), max(0.5, (y1 - y0) / 2)
        for y in range(int(math.floor(cy - ry)), int(math.ceil(cy + ry)) + 1):
            t = (y + 0.5 - cy) / ry
            if abs(t) >= 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            yield y, cx - dx, cx + dx

    def ellipse(self, box, fill=None, outline=None, width=1):
        if fill is not None:
            for y, a, b in self._ellipse_spans(box):
                self.img.fill_span(y, a, b, fill)
        if outline is not None:
            wdt = max(1.0, float(width))
            inner = [box[0] + wdt, box[1] + wdt, box[2] - wdt, box[3] - wdt]
            inner_spans = dict()
            if inner[2] > inner[0] and inner[3] > inner[1]:
                for y, a, b in self._ellipse_spans(inner):
                    inner_spans[y] = (a, b)
            for y, a, b in self._ellipse_spans(box):
                if y in inner_spans:
                    ia, ib = inner_spans[y]
                    self.img.fill_span(y, a, ia - 1, outline)
                    self.img.fill_span(y, ib + 1, b, outline)
                else:
                    self.img.fill_span(y, a, b, outline)

    def rounded_rectangle(self, box, radius=0, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = box
        r = min(float(radius), (x1 - x0) / 2, (y1 - y0) / 2)

        def spans(bx0, by0, bx1, by1, br):
            for y in range(int(math.floor(by0)), int(math.ceil(by1)) + 1):
                yc = y + 0.5
                if yc < by0 or yc > by1:
                    continue
                inset = 0.0
                if yc < by0 + br:
                    dy = by0 + br - yc
                    inset = br - math.sqrt(max(0.0, br * br - dy * dy))
                elif yc > by1 - br:
                    dy = yc - (by1 - br)
                    inset = br - math.sqrt(max(0.0, br * br - dy * dy))
                yield y, bx0 + inset, bx1 - inset

        if fill is not None:
            for y, a, b in spans(x0, y0, x1, y1, r):
                self.img.fill_span(y, a, b, fill)
        if outline is not None:
            wdt = max(1.0, float(width))
            inner = {}
            for y, a, b in spans(x0 + wdt, y0 + wdt, x1 - wdt, y1 - wdt,
                                 max(0.0, r - wdt)):
                inner[y] = (a, b)
            for y, a, b in spans(x0, y0, x1, y1, r):
                if y in inner:
                    ia, ib = inner[y]
                    self.img.fill_span(y, a, ia - 1, outline)
                    self.img.fill_span(y, ib + 1, b, outline)
                else:
                    self.img.fill_span(y, a, b, outline)

    def line(self, points, fill=None, width=1, joint=None):
        if fill is None or len(points) < 2:
            return
        half = max(0.5, float(width) / 2)
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            dx, dy = bx - ax, by - ay
            length = math.hypot(dx, dy)
            if length == 0:
                continue
            nx, ny = -dy / length * half, dx / length * half
            self.polygon([(ax + nx, ay + ny), (bx + nx, by + ny),
                          (bx - nx, by - ny), (ax - nx, ay - ny)], fill=fill)
            for cx, cy in ((ax, ay), (bx, by)):
                self.ellipse([cx - half, cy - half, cx + half, cy + half],
                             fill=fill)

    def arc(self, box, start, end, fill=None, width=1):
        if fill is None:
            return
        x0, y0, x1, y1 = box
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
        half = max(0.5, float(width) / 2)
        sweep = end - start
        steps = max(8, int(abs(sweep) / 2))
        for i in range(steps + 1):
            ang = math.radians(start + sweep * i / steps)
            px, py = cx + rx * math.cos(ang), cy + ry * math.sin(ang)
            self.ellipse([px - half, py - half, px + half, py + half],
                         fill=fill)


SS = 2            # supersample factor, downscaled at the end for smooth edges
W = H = 1024
OUT = os.path.join(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"), "entry.png")

INK = (58, 38, 26)          # warm dark-brown outline
WALL_TOP = (250, 222, 178)
WALL_BOT = (243, 190, 130)
TEAL = (46, 127, 122)
TEAL_D = (36, 102, 98)
TEAL_L = (74, 154, 147)
WOOD = (146, 94, 52)
WOOD_L = (196, 141, 84)
CABINET = (95, 143, 106)
CABINET_D = (74, 117, 86)
GOLD = (232, 169, 78)       # retriever coat
GOLD_L = (247, 208, 138)
GOLD_D = (201, 127, 46)
EAR = (185, 111, 36)
CREAM = (252, 238, 205)
TONGUE = (242, 139, 168)
NOSE = (52, 38, 34)
GRAY = (141, 153, 166)      # raccoon coat
GRAY_D = (96, 108, 122)
MASK = (54, 64, 76)
MUZZLE = (232, 237, 240)
COOKIE = (217, 154, 85)
COOKIE_D = (176, 113, 54)
CHIP = (92, 54, 30)
RED = (205, 64, 56)
PINK = (244, 160, 175)
NAVY = (29, 43, 82)
MOON = (252, 240, 190)


def P(points):
    return [(x * SS, y * SS) for x, y in points]


def cubic(p0, p1, p2, p3, n=24):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        x = u**3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t**3 * p3[0]
        y = u**3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t**3 * p3[1]
        pts.append((x, y))
    return pts


def quad(p0, p1, p2, n=20):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return pts


def join(*segs):
    pts = []
    for seg in segs:
        pts.extend(seg[1:] if pts else seg)
    return pts


class Canvas:
    def __init__(self):
        self.img = Raster((W * SS, H * SS), WALL_TOP)
        self.d = Draw(self.img)

    def poly(self, points, fill, outline=INK, w=6):
        self.d.polygon(P(points), fill=fill)
        if outline:
            self.d.line(P(points + [points[0]]), fill=outline, width=w * SS, joint="curve")
            for x, y in points:
                r = w * SS / 2
                self.d.ellipse([x * SS - r, y * SS - r, x * SS + r, y * SS + r], fill=outline)

    def ell(self, box, fill, outline=INK, w=6):
        b = [v * SS for v in box]
        self.d.ellipse(b, fill=fill, outline=outline, width=w * SS if outline else 1)

    def circle(self, c, r, fill, outline=INK, w=6):
        self.ell([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill, outline, w)

    def rrect(self, box, rad, fill, outline=INK, w=6):
        b = [v * SS for v in box]
        self.d.rounded_rectangle(b, radius=rad * SS, fill=fill,
                                 outline=outline, width=w * SS if outline else 1)

    def line(self, points, fill, w=6):
        self.d.line(P(points), fill=fill, width=w * SS, joint="curve")
        for x, y in (points[0], points[-1]):
            r = w * SS / 2
            self.d.ellipse([x * SS - r, y * SS - r, x * SS + r, y * SS + r], fill=fill)

    def limb(self, points, fill, w, outline=INK):
        """A thick rounded limb: outline pass underneath, coat pass on top."""
        self.line(points, outline, w + 11)
        self.line(points, fill, w)

    def arc(self, box, start, end, fill, w=6):
        self.d.arc([v * SS for v in box], start, end, fill=fill, width=w * SS)

    def clipped(self, shape_points, painter):
        """Run painter(draw) masked to shape_points (alpha blends in place)."""
        self.img.set_clip(P(shape_points))
        try:
            painter(self.d)
        finally:
            self.img.clear_clip()


def cookie(c, cx, cy, r, seed=0):
    c.circle((cx, cy), r, COOKIE, INK, 5)
    spots = [(-0.45, -0.3), (0.1, -0.55), (0.5, -0.1), (-0.15, 0.15),
             (0.35, 0.45), (-0.55, 0.4), (0.05, 0.65)]
    for i, (dx, dy) in enumerate(spots):
        rr = r * (0.13 + 0.04 * ((i + seed) % 3))
        c.circle((cx + dx * r, cy + dy * r), rr, CHIP, None)


def heart(c, cx, cy, s, fill=PINK):
    pts = join(
        cubic((cx, cy + s * 0.9), (cx - s * 1.5, cy - s * 0.1),
              (cx - s * 0.8, cy - s * 1.1), (cx, cy - s * 0.35)),
        cubic((cx, cy - s * 0.35), (cx + s * 0.8, cy - s * 1.1),
              (cx + s * 1.5, cy - s * 0.1), (cx, cy + s * 0.9)))
    c.poly(pts, fill, INK, 4)


def sparkle(c, cx, cy, s, fill=(255, 214, 90)):
    pts = [(cx, cy - s), (cx + s * 0.22, cy - s * 0.22), (cx + s, cy),
           (cx + s * 0.22, cy + s * 0.22), (cx, cy + s),
           (cx - s * 0.22, cy + s * 0.22), (cx - s, cy),
           (cx - s * 0.22, cy - s * 0.22)]
    c.poly(pts, fill, INK, 3)


def draw_background(c):
    # wall gradient
    for y in range(H):
        t = y / H
        col = tuple(int(WALL_TOP[i] + (WALL_BOT[i] - WALL_TOP[i]) * t) for i in range(3))
        c.d.line([(0, y * SS), (W * SS, y * SS)], fill=col, width=SS)

    # floor planks
    c.d.rectangle([0, 884 * SS, W * SS, H * SS], fill=(166, 110, 64))
    for i, y in enumerate((884, 922, 962, 1002)):
        c.line([(0, y), (W, y)], (128, 80, 42), 4)
        for x in range(120 + (i % 2) * 180, W, 360):
            c.line([(x, y), (x, y + 38)], (128, 80, 42), 4)
    c.line([(0, 884), (W, 884)], INK, 6)

    # braided rug under the dog
    for i, col in enumerate([(205, 96, 80), (240, 200, 150), (95, 143, 106), (240, 200, 150)]):
        rx, ry = 330 - i * 42, 62 - i * 13
        c.ell([330 - rx, 948 - ry, 330 + rx, 948 + ry], col, INK if i == 0 else None, 5)

    # ---- window with night sky (top left) ----
    c.rrect([64, 58, 372, 352], 18, CREAM, INK, 7)
    c.rrect([86, 80, 350, 330], 10, NAVY, None)
    for sx, sy, sr in [(130, 130, 4), (180, 100, 3), (250, 150, 4), (315, 110, 3),
                       (150, 210, 3), (300, 220, 4), (215, 180, 3), (110, 270, 3)]:
        c.circle((sx, sy), sr, (255, 246, 200), None)
    c.circle((292, 138), 34, MOON, None)
    c.circle((276, 126), 30, NAVY, None)  # crescent bite
    hills = join(quad((86, 330), (170, 262), (252, 318)),
                 quad((252, 318), (310, 282), (350, 312)),
                 [(350, 330), (86, 330)])
    c.poly(hills, (38, 58, 96), None)
    c.line([(218, 80), (218, 330)], CREAM, 12)
    c.line([(86, 205), (350, 205)], CREAM, 12)
    c.rrect([64, 58, 372, 352], 18, None, INK, 7)
    # curtains
    for x0, flip in ((64, 1), (372, -1)):
        pts = join(
            quad((x0, 52), (x0 + flip * 58, 60), (x0 + flip * 52, 150)),
            quad((x0 + flip * 52, 150), (x0 + flip * 66, 250), (x0 + flip * 40, 330)),
            quad((x0 + flip * 40, 330), (x0 + flip * 8, 300), (x0, 240)),
            [(x0, 52)])
        c.poly(pts, (196, 84, 70), INK, 6)
        c.line(quad((x0 + flip * 26, 70), (x0 + flip * 34, 200), (x0 + flip * 20, 315)),
               (158, 60, 50), 5)
    c.line([(44, 48), (392, 48)], WOOD, 10)
    c.circle((44, 48), 11, WOOD_L, INK, 5)
    c.circle((392, 48), 11, WOOD_L, INK, 5)
    # plant pot sitting on the sill
    for dx, dy in [(-26, -34), (0, -48), (26, -34), (-12, -22), (14, -24)]:
        c.ell([173 + dx - 13, 318 + dy - 20, 173 + dx + 13, 318 + dy + 8],
              (84, 160, 92), INK, 4)
    c.poly([(148, 314), (198, 314), (190, 356), (156, 356)], (196, 106, 66), INK, 5)
    c.rrect([144, 306, 202, 322], 5, (214, 128, 82), INK, 4)

    # ---- wall shelf with jars (top centre) ----
    c.rrect([428, 196, 668, 214], 6, WOOD, INK, 5)
    c.poly([(452, 214), (452, 240), (478, 214)], WOOD, INK, 4)
    c.poly([(618, 214), (618, 240), (644, 214)], WOOD, INK, 4)
    for jx, jh, col in [(452, 74, (222, 170, 96)), (522, 92, (196, 120, 80)),
                        (598, 66, (150, 190, 170))]:
        c.rrect([jx, 196 - jh, jx + 52, 196], 12, col, INK, 5)
        c.rrect([jx - 3, 196 - jh - 14, jx + 55, 196 - jh + 4], 6, WOOD_L, INK, 5)

    # ---- pendant lamp (top right) with warm glow ----
    for r, a in [(300, 26), (220, 34), (150, 44)]:
        c.d.ellipse([(884 - r) * SS, (196 - r) * SS, (884 + r) * SS, (196 + r) * SS],
                    fill=(255, 214, 130, a))
    c.line([(884, 0), (884, 96)], INK, 6)
    c.poly([(884, 84), (806, 176), (962, 176)], RED, INK, 6)
    c.ell([806, 162, 962, 192], (168, 46, 40), INK, 5)
    c.circle((884, 196), 22, (255, 232, 160), INK, 5)


def draw_counter(c):
    # teal tile backsplash
    c.d.rectangle([500 * SS, 330 * SS, W * SS, 472 * SS], fill=TEAL)
    for row, y in enumerate(range(330, 472, 36)):
        for x in range(500 - (row % 2) * 36, W, 72):
            c.d.rectangle([x * SS, y * SS, (x + 72) * SS, (y + 36) * SS],
                          outline=TEAL_D, width=3 * SS)
            if (x // 72 + row) % 3 == 0:
                c.d.rectangle([(x + 4) * SS, (y + 4) * SS, (x + 68) * SS, (y + 32) * SS],
                              fill=TEAL_L)
    c.line([(500, 330), (W, 330)], INK, 6)
    c.line([(500, 330), (500, 472)], INK, 6)

    # cabinet block
    c.d.rectangle([500 * SS, 492 * SS, W * SS, 884 * SS], fill=CABINET)
    c.d.rectangle([500 * SS, 492 * SS, W * SS, 884 * SS], outline=INK, width=7 * SS)
    c.d.rectangle([500 * SS, 848 * SS, W * SS, 884 * SS], fill=CABINET_D)  # toe kick
    # drawer line + handles
    c.line([(500, 578), (W, 578)], INK, 6)
    for hx in (620, 800, 940):
        c.rrect([hx - 42, 528, hx + 42, 544], 8, WOOD_L, INK, 5)
    for x in (676, 852):
        c.line([(x, 578), (x, 848)], INK, 6)
    for hx in (646, 822, 882):
        c.circle((hx, 640), 11, WOOD_L, INK, 5)
    # one cabinet door swung open, snack boxes inside (right)
    c.d.rectangle([862 * SS, 592 * SS, 1010 * SS, 838 * SS], fill=(52, 74, 58))
    c.d.rectangle([862 * SS, 592 * SS, 1010 * SS, 838 * SS], outline=INK, width=5 * SS)
    for bx, by, bw, bh, col in [(878, 660, 56, 84, (232, 160, 60)),
                                (942, 676, 52, 68, (205, 84, 84)),
                                (886, 762, 100, 62, (110, 170, 200))]:
        c.rrect([bx, by, bx + bw, by + bh], 6, col, INK, 5)
        c.circle((bx + bw // 2, by + bh // 2), 15, CREAM, INK, 4)
    door = [(852, 592), (770, 636), (770, 884), (852, 838)]
    c.poly(door, CABINET_D, INK, 6)
    c.poly([(838, 626), (792, 652), (792, 836), (838, 806)], CABINET, INK, 4)
    c.circle((800, 720), 10, WOOD_L, INK, 5)

    # countertop slab
    c.rrect([484, 456, 1030, 496], 12, WOOD_L, INK, 7)
    c.line([(500, 476), (1016, 476)], WOOD, 4)

    # paw-print trail across the countertop (evidence!)
    for px, py in [(548, 470), (612, 462), (676, 470)]:
        c.ell([px - 11, py - 6, px + 11, py + 8], (150, 98, 56), None)
        for tx in (-12, 0, 12):
            c.circle((px + tx, py - 13), 5, (150, 98, 56), None)


def draw_counter_snacks(c):
    # crinkly chips bag with a zigzag seal, spilling on the right
    bag = [(892, 342), (908, 332), (924, 342), (940, 332), (956, 342),
           (972, 334), (984, 356), (996, 430), (978, 462), (884, 462),
           (870, 424), (880, 360)]
    c.poly(bag, (232, 120, 44), INK, 6)
    c.poly([(880, 360), (984, 356), (988, 392), (876, 396)], (196, 84, 32), INK, 5)
    c.circle((930, 416), 30, (250, 214, 120), INK, 5)
    c.poly([(918, 428), (930, 402), (944, 428)], (232, 160, 60), INK, 4)
    for cx, cy, ang in [(856, 466, 0), (896, 474, 1), (824, 474, 2), (936, 478, 3)]:
        pts = [(cx - 20, cy + 8), (cx - 6, cy - 12), (cx + 14, cy - 8), (cx + 20, cy + 8)]
        c.poly(pts, (246, 196, 96), INK, 4)

    # cookie jar, lid knocked off, cookies visible through the glass
    c.ell([648, 450, 792, 476], (0, 0, 0, 45), None)  # soft shadow
    jar = join(quad((654, 344), (646, 420), (662, 462)),
               [(776, 462)],
               quad((776, 462), (792, 420), (784, 344)),
               quad((784, 344), (719, 328), (654, 344)))
    c.poly(jar, (214, 240, 245), None)
    for cx, cy, r in [(694, 434, 27), (746, 438, 28), (720, 398, 26),
                      (680, 394, 21)]:
        cookie(c, cx, cy, r, seed=cx)

    def glass(d):
        d.rectangle([640 * SS, 320 * SS, 800 * SS, 470 * SS],
                    fill=(170, 220, 235, 52))
    c.clipped(jar, glass)
    c.poly(jar, None, INK, 7)
    c.line(quad((674, 360), (666, 410), (676, 448)), (255, 255, 255, 190), 10)
    # rim + two cookies heaped at the mouth
    c.ell([646, 318, 792, 352], (214, 240, 245), INK, 6)
    cookie(c, 692, 324, 25, seed=1)
    cookie(c, 748, 320, 26, seed=2)
    # lid leaning against the chips bag beside the jar
    c.ell([798, 388, 850, 466], RED, INK, 6)
    c.ell([810, 402, 838, 452], (224, 92, 82), INK, 4)
    c.circle((824, 427), 8, (168, 46, 40), INK, 4)


def draw_dog_tail_and_legs(c):
    # big fluffy tail sweeping crumbs, left side
    tail = join(
        cubic((300, 640), (190, 600), (96, 648), (84, 742)),
        cubic((84, 742), (76, 812), (150, 856), (232, 838)),
        cubic((232, 838), (300, 822), (330, 760), (322, 700)),
        cubic((322, 700), (318, 668), (312, 652), (300, 640)))
    c.poly(tail, GOLD, INK, 7)
    inner = join(
        cubic((292, 672), (200, 644), (128, 684), (124, 752)),
        cubic((124, 752), (122, 806), (176, 832), (238, 816)),
        cubic((238, 816), (292, 800), (308, 740), (292, 672)))
    c.poly(inner, GOLD_L, None)
    # fur strokes so the plume reads as a wagging tail, not a balloon
    for pts in [quad((150, 700), (210, 676), (272, 692)),
                quad((140, 756), (206, 736), (278, 748)),
                quad((168, 806), (226, 792), (284, 796))]:
        c.line(pts, GOLD_D, 5)
    # sweep motion arcs + flying crumbs
    for r, a0, a1 in [(150, 118, 196), (196, 122, 192)]:
        c.arc([238 - r, 748 - r, 238 + r, 748 + r], a0, a1, (150, 98, 56), 6)
    for cx, cy, r in [(70, 884, 7), (112, 906, 6), (158, 892, 8), (52, 842, 5),
                      (196, 912, 6), (96, 856, 5)]:
        c.circle((cx, cy), r, COOKIE_D, None)
    # crumb pile the tail is sweeping together
    for cx, cy, r in [(150, 928, 12), (182, 936, 10), (122, 938, 9), (166, 918, 8)]:
        c.circle((cx, cy), r, COOKIE, INK, 4)

    # far hind leg (darker), tiptoe
    c.limb([(300, 730), (262, 828), (292, 900)], GOLD_D, 54)
    c.ell([268, 888, 348, 924], GOLD_D, INK, 6)
    # near hind leg, tiptoe with heel kicked up
    thigh = join(
        cubic((356, 700), (300, 770), (306, 842), (356, 884)),
        cubic((356, 884), (392, 884), (404, 838), (398, 782)),
        cubic((398, 782), (394, 724), (380, 700), (356, 700)))
    c.poly(thigh, GOLD, INK, 7)
    c.limb([(368, 856), (392, 902)], GOLD, 46)
    c.ell([362, 892, 452, 928], GOLD, INK, 6)
    for tx in (404, 426):
        c.line([(tx, 900), (tx, 920)], INK, 4)


def draw_dog_body(c):
    # body sloped up like a ramp: rump low-left, shoulders high-right,
    # back held flat so the raccoon can stand on it
    body = join(
        cubic((268, 648), (380, 566), (492, 522), (566, 524)),   # flat back
        cubic((566, 524), (622, 528), (640, 590), (624, 656)),   # chest
        cubic((624, 656), (600, 736), (500, 786), (408, 788)),   # belly
        cubic((408, 788), (312, 790), (248, 736), (246, 686)),   # rump
        cubic((246, 686), (248, 664), (256, 654), (268, 648)))
    c.poly(body, GOLD, INK, 7)
    belly = join(
        cubic((330, 752), (430, 716), (540, 690), (596, 648)),
        cubic((596, 648), (590, 716), (500, 766), (414, 768)),
        cubic((414, 768), (362, 768), (330, 762), (330, 752)))
    c.poly(belly, GOLD_L, None)
    # chest fluff zigzag
    fluff = [(600, 600), (632, 626), (602, 640), (630, 668), (596, 676),
             (616, 706), (580, 700), (578, 640)]
    c.poly(fluff, GOLD_L, None)


def draw_dog_front_legs(c):
    # front legs reaching up to the counter edge (paws drawn later, on top)
    c.limb([(522, 648), (514, 556), (518, 476)], GOLD_D, 46)
    c.limb([(572, 660), (606, 562), (628, 478)], GOLD, 50)


def draw_dog_paws(c):
    # near paw planted flat and proud on the countertop edge, beside the jar
    # (the far paw is hidden behind the raccoon, as it should be)
    c.ell([574, 436, 670, 480], GOLD, INK, 6)
    for tx in (604, 632):
        c.line([(tx, 444), (tx, 474)], INK, 4)


def draw_dog_head(c):
    # floppy ears behind the head
    for ex, flip in [(516, -1), (738, 1)]:
        ear = join(
            cubic((ex, 540), (ex + flip * 44, 580), (ex + flip * 40, 676),
                  (ex + flip * 8, 724)),
            cubic((ex + flip * 8, 724), (ex - flip * 26, 700),
                  (ex - flip * 30, 600), (ex, 540)))
        c.poly(ear, EAR, INK, 7)
    # head
    c.circle((627, 622), 118, GOLD, INK, 7)
    # forehead tuft
    c.poly([(578, 522), (590, 492), (608, 518), (626, 494), (634, 526),
            (606, 510)], GOLD, INK, 5)
    # red guard collar with round tag (no lettering)
    collar = join(
        cubic((536, 690), (590, 748), (672, 748), (722, 686)),
        cubic((722, 686), (700, 724), (664, 776), (627, 776)),
        cubic((627, 776), (588, 776), (552, 726), (536, 690)))
    c.poly(collar, RED, INK, 6)
    c.circle((562, 744), 20, (246, 196, 84), INK, 5)
    sparkle(c, 562, 744, 10, (255, 232, 160))

    # muzzle
    c.ell([552, 624, 702, 726], CREAM, INK, 6)
    # open dopey grin: dark mouth, white teeth, tongue lolling out
    mouth = join(
        cubic((574, 682), (600, 736), (656, 736), (682, 682)),
        cubic((682, 682), (650, 700), (606, 700), (574, 682)))
    c.poly(mouth, (122, 52, 48), INK, 5)
    c.poly([(588, 688), (668, 688), (660, 706), (596, 706)], (255, 255, 255), INK, 4)
    tongue = join(
        cubic((606, 712), (600, 772), (614, 806), (640, 806)),
        cubic((640, 806), (664, 806), (670, 756), (658, 714)),
        cubic((658, 714), (640, 726), (622, 726), (606, 712)))
    c.poly(tongue, TONGUE, INK, 5)
    c.line(quad((634, 730), (636, 766), (636, 792)), (214, 110, 140), 5)
    # nose
    c.ell([596, 624, 660, 668], NOSE, INK, 5)
    c.ell([610, 632, 634, 646], (255, 255, 255, 200), None)
    # proud eyes looking up at the raccoon
    for ex in (572, 682):
        c.ell([ex - 27, 552, ex + 27, 612], (255, 255, 255), INK, 6)
        c.circle((ex - 7, 570), 13, NOSE, None)
        c.circle((ex - 11, 564), 5, (255, 255, 255), None)
    # raised proud eyebrows
    c.line(quad((540, 540), (572, 520), (604, 538)), INK, 8)
    c.line(quad((652, 538), (684, 520), (714, 540)), INK, 8)
    # blush
    c.ell([522, 640, 566, 672], PINK + (140,), None)
    c.ell([690, 640, 734, 672], PINK + (140,), None)
    # hearts of pure pride, floating by the dog's head
    heart(c, 792, 584, 17)
    heart(c, 756, 508, 12)
    heart(c, 478, 616, 14)


def draw_raccoon(c):
    # big striped tail curling out behind, stripes clipped to its shape
    tail = join(
        cubic((438, 500), (340, 500), (262, 448), (258, 372)),
        cubic((258, 372), (256, 312), (306, 278), (350, 300)),
        cubic((350, 300), (392, 322), (386, 386), (404, 436)),
        cubic((404, 436), (416, 472), (430, 490), (438, 500)))
    c.poly(tail, (154, 166, 178), INK, 7)

    def stripes(d):
        for i, (x, y, ang) in enumerate([(316, 316, -0.5), (292, 372, -0.25),
                                         (304, 428, 0.15), (344, 472, 0.45)]):
            dx, dy = math.cos(ang) * 62, math.sin(ang) * 62
            d.line(P([(x - dx, y - dy), (x + dx, y + dy)]),
                   fill=(84, 96, 110, 255), width=24 * SS)
    c.clipped(tail, stripes)
    c.poly(tail, None, INK, 7)

    # standing leg on the dog's back + bracing leg against the jar
    c.limb([(452, 512), (428, 552), (420, 578)], GRAY, 42)
    c.ell([382, 562, 462, 596], MASK, INK, 6)          # foot flat on the back
    for tx in (406, 428):
        c.line([(tx, 570), (tx, 590)], (200, 208, 216), 4)
    c.limb([(486, 508), (574, 478), (656, 430)], GRAY, 40)
    c.ell([638, 400, 708, 442], MASK, INK, 6)          # foot braced on the jar
    for tx in (664, 686):
        c.line([(tx, 408), (tx, 432)], (200, 208, 216), 4)

    # body leaning into the heist
    body = join(
        cubic((420, 528), (404, 452), (440, 388), (500, 368)),
        cubic((500, 368), (556, 352), (592, 398), (586, 456)),
        cubic((586, 456), (580, 516), (528, 552), (476, 550)),
        cubic((476, 550), (446, 548), (426, 542), (420, 528)))
    c.poly(body, GRAY, INK, 7)
    belly = join(
        cubic((462, 528), (452, 466), (480, 416), (522, 408)),
        cubic((522, 408), (556, 404), (572, 446), (560, 492)),
        cubic((560, 492), (548, 532), (500, 544), (462, 528)))
    c.poly(belly, MUZZLE, None)

    # arm raised high, holding a cookie aloft in triumph
    c.limb([(512, 404), (578, 340), (642, 290)], GRAY, 38)
    cookie(c, 674, 256, 46, seed=7)
    c.circle((646, 284), 21, MASK, INK, 5)             # paw gripping it
    for fx in (634, 648, 662):
        c.line([(fx, 270), (fx - 4, 292)], (200, 208, 216), 4)
    sparkle(c, 748, 206, 20)
    sparkle(c, 606, 196, 14)

    # other arm plunged deep into the cookie jar
    c.limb([(548, 428), (622, 404), (682, 368)], GRAY, 38)
    c.circle((690, 360), 20, MASK, INK, 5)
    cookie(c, 716, 338, 24, seed=8)                    # one popping out

    # head
    for ex, flip in [(478, -1), (586, 1)]:
        ear = [(ex, 322), (ex + flip * 34, 258), (ex + flip * 58, 330)]
        c.poly(ear, GRAY, INK, 6)
        inner = [(ex + flip * 12, 316), (ex + flip * 34, 282), (ex + flip * 44, 320)]
        c.poly(inner, PINK, INK, 4)
    c.circle((534, 346), 80, GRAY, INK, 7)
    # cheek fluff
    c.poly([(466, 380), (442, 400), (472, 410), (492, 424), (486, 384)], GRAY, INK, 5)
    c.poly([(602, 380), (626, 400), (596, 410), (576, 424), (582, 384)], GRAY, INK, 5)
    # bandit mask
    mask = join(
        cubic((458, 330), (500, 306), (570, 306), (612, 332)),
        cubic((612, 332), (596, 372), (566, 388), (534, 388)),
        cubic((534, 388), (500, 388), (470, 368), (458, 330)))
    c.poly(mask, MASK, INK, 5)
    # sly half-lidded eyes, glancing at the jar
    for ex in (500, 568):
        c.ell([ex - 20, 330, ex + 20, 366], (255, 255, 255), INK, 5)
        c.circle((ex + 7, 350), 9, NOSE, None)
        c.circle((ex + 4, 346), 3, (255, 255, 255), None)
        c.line(quad((ex - 20, 340), (ex, 328), (ex + 20, 340)), MASK, 9)
    # pointed snout, nose, sly grin with one tooth
    snout = join(
        cubic((496, 384), (520, 368), (552, 368), (574, 386)),
        cubic((574, 386), (566, 420), (548, 434), (534, 434)),
        cubic((534, 434), (514, 434), (500, 414), (496, 384)))
    c.poly(snout, MUZZLE, INK, 5)
    c.ell([518, 378, 552, 402], NOSE, INK, 4)
    c.line(quad((506, 414), (534, 430), (566, 410)), INK, 6)
    c.poly([(544, 420), (558, 416), (554, 434)], (255, 255, 255), INK, 3)


def draw_scatter(c):
    # cookies + crumbs spilled across the floor
    cookie(c, 560, 940, 30, seed=9)
    cookie(c, 668, 962, 26, seed=10)
    cookie(c, 470, 976, 24, seed=11)
    cookie(c, 790, 928, 22, seed=12)
    for cx, cy, r in [(612, 922, 6), (724, 946, 7), (516, 918, 5), (852, 958, 6),
                      (420, 940, 6), (908, 922, 5), (640, 992, 6), (760, 986, 5)]:
        c.circle((cx, cy), r, COOKIE_D, None)
    # crumb trail from the counter edge down to the floor
    for cx, cy, r in [(522, 540, 5), (512, 620, 6), (528, 706, 5), (514, 792, 6),
                      (532, 862, 5)]:
        c.circle((cx, cy), r, COOKIE_D, None)
    # one cookie bouncing off the rug, motion arcs
    cookie(c, 356, 884, 24, seed=13)
    c.arc([316, 836, 396, 916], 200, 320, (150, 98, 56), 5)


def main():
    c = Canvas()
    draw_background(c)
    draw_counter(c)
    draw_counter_snacks(c)
    draw_dog_tail_and_legs(c)
    draw_dog_body(c)
    draw_dog_front_legs(c)
    draw_raccoon(c)          # stands on the back, before the head overlaps
    draw_dog_paws(c)
    draw_dog_head(c)
    draw_scatter(c)

    img = c.img.resize_box((W, H))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img.save_png(OUT)
    os.chmod(OUT, 0o644)
    print(f"wrote {OUT} {img.size[0]}x{img.size[1]} {os.path.getsize(OUT)} bytes")


if __name__ == "__main__":
    main()
