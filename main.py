#!/usr/bin/env python3
"""One Image: a cat working the night shift at a convenience store.

Scene concepts drafted in-session (win method: pick the sharpest):
  1. Tiny cat on a stool behind the counter, one paw stretched onto a
     tuna can on the scanner, red laser + BEEP burst, name tag "MISO",
     wall clock at 3:00, snack shelves behind.   <-- CHOSEN: one clear
     comic idea (paw-on-scanner), instantly readable, charming.
  2. Cat asleep with its face pressed into the till keys, a long receipt
     draped over one ear. Rejected: reads as "sleeping cat", the job and
     the store joke land slower.
  3. Cat scanning its own tail while a sleepy customer waits. Rejected:
     two characters split focus; tail-as-barcode is muddier at a glance.

Pure-stdlib rasteriser: shapes are scanline-filled at 2x supersampling
and box-downsampled, then written as a 1024x1024 PNG with zlib/struct.
No external assets; every pixel is drawn from the code below.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2                      # supersampling factor for anti-aliasing
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)


def C(hexs):
    return bytes((int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16)))


def blend(px, col, a):
    if a >= 1.0:
        buf[px:px + 3] = col
    elif a > 0.0:
        buf[px] = int(buf[px] * (1 - a) + col[0] * a)
        buf[px + 1] = int(buf[px + 1] * (1 - a) + col[1] * a)
        buf[px + 2] = int(buf[px + 2] * (1 - a) + col[2] * a)


def span(y, x0, x1, col, a=1.0):
    """Fill one supersampled scanline span (coords already scaled)."""
    if y < 0 or y >= SH:
        return
    x0 = max(0, int(round(x0)))
    x1 = min(SW - 1, int(round(x1)))
    if x1 < x0:
        return
    base = (y * SW + x0) * 3
    n = x1 - x0 + 1
    if a >= 1.0:
        buf[base:base + n * 3] = col * n
    else:
        for i in range(n):
            blend(base + i * 3, col, a)


def rect(x, y, w, h, col, a=1.0):
    for yy in range(int(y * SS), int((y + h) * SS)):
        span(yy, x * SS, (x + w) * SS - 1, col, a)


def vgrad(x, y, w, h, top, bot):
    steps = int(h * SS)
    for i in range(steps):
        t = i / max(1, steps - 1)
        col = bytes(int(top[k] + (bot[k] - top[k]) * t) for k in range(3))
        span(int(y * SS) + i, x * SS, (x + w) * SS - 1, col)


def ellipse(cx, cy, rx, ry, col, a=1.0):
    y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
    for yy in range(y0, y1 + 1):
        t = ((yy / SS) - cy) / ry
        if abs(t) >= 1:
            continue
        dx = rx * math.sqrt(1 - t * t)
        span(yy, (cx - dx) * SS, (cx + dx) * SS - 1, col, a)


def circle(cx, cy, r, col, a=1.0):
    ellipse(cx, cy, r, r, col, a)


def ring(cx, cy, r, thick, col, a=1.0, a0=0.0, a1=2 * math.pi):
    """Arc/ring drawn as many small discs along the path."""
    steps = max(24, int(r * abs(a1 - a0) * 1.6))
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * i / steps
        circle(cx + r * math.cos(t), cy + r * math.sin(t), thick / 2, col, a)


def poly(points, col, a=1.0):
    ys = [p[1] for p in points]
    y0, y1 = int(min(ys) * SS), int(max(ys) * SS)
    n = len(points)
    for yy in range(y0, y1 + 1):
        y = yy / SS
        xs = []
        for i in range(n):
            x1, yy1 = points[i]
            x2, yy2 = points[(i + 1) % n]
            if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                xs.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(yy, xs[i] * SS, xs[i + 1] * SS - 1, col, a)


def line(x1, y1, x2, y2, thick, col, a=1.0):
    dx, dy = x2 - x1, y2 - y1
    length = math.hypot(dx, dy) or 1
    nx, ny = -dy / length * thick / 2, dx / length * thick / 2
    poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col, a)
    circle(x1, y1, thick / 2, col, a)
    circle(x2, y2, thick / 2, col, a)


def rrect(x, y, w, h, r, col, a=1.0):
    rect(x + r, y, w - 2 * r, h, col, a)
    rect(x, y + r, w, h - 2 * r, col, a)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, col, a)


def outline_rrect(x, y, w, h, r, thick, col, a=1.0):
    rrect(x, y, w, h, r, col, a)
    # caller paints the interior afterwards; helper kept simple


# ---- tiny 5x7 bitmap font (only the glyphs this scene needs) ----
FONT = {
    'A': "01110 10001 10001 11111 10001 10001 10001",
    'B': "11110 10001 10001 11110 10001 10001 11110",
    'C': "01110 10001 10000 10000 10000 10001 01110",
    'D': "11100 10010 10001 10001 10001 10010 11100",
    'E': "11111 10000 10000 11110 10000 10000 11111",
    'F': "11111 10000 10000 11110 10000 10000 10000",
    'G': "01110 10001 10000 10111 10001 10001 01111",
    'H': "10001 10001 10001 11111 10001 10001 10001",
    'I': "01110 00100 00100 00100 00100 00100 01110",
    'K': "10001 10010 10100 11000 10100 10010 10001",
    'L': "10000 10000 10000 10000 10000 10000 11111",
    'M': "10001 11011 10101 10101 10001 10001 10001",
    'N': "10001 11001 10101 10011 10001 10001 10001",
    'O': "01110 10001 10001 10001 10001 10001 01110",
    'P': "11110 10001 10001 11110 10000 10000 10000",
    'R': "11110 10001 10001 11110 10100 10010 10001",
    'S': "01111 10000 10000 01110 00001 00001 11110",
    'T': "11111 00100 00100 00100 00100 00100 00100",
    'U': "10001 10001 10001 10001 10001 10001 01110",
    'Z': "11111 00001 00010 00100 01000 10000 11111",
    'Y': "10001 10001 01010 00100 00100 00100 00100",
    '0': "01110 10001 10011 10101 11001 10001 01110",
    '1': "00100 01100 00100 00100 00100 00100 01110",
    '2': "01110 10001 00001 00010 00100 01000 11111",
    '3': "11111 00010 00100 00010 00001 10001 01110",
    '5': "11111 10000 11110 00001 00001 10001 01110",
    '.': "00000 00000 00000 00000 00000 01100 01100",
    ':': "00000 01100 01100 00000 01100 01100 00000",
    '!': "00100 00100 00100 00100 00100 00000 00100",
    ' ': "00000 00000 00000 00000 00000 00000 00000",
}


def text(s, x, y, scale, col, a=1.0, align='left'):
    width = len(s) * 6 * scale - scale
    if align == 'center':
        x -= width / 2
    elif align == 'right':
        x -= width
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[' ']).split()
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == '1':
                    rect(x + gx * scale, y + gy * scale, scale, scale, col, a)
        x += 6 * scale
    return width


# ============================ the scene ============================
def draw():
    # --- night-store wall, floor, fluorescent glow ---
    vgrad(0, 0, 1024, 760, C('#1d3a44'), C('#2e5a63'))
    vgrad(0, 760, 1024, 264, C('#17303a'), C('#0e222b'))
    for i in range(9):  # floor tile seams
        line(i * 128 - 60, 1024, i * 128 + 40, 760, 3, C('#0a1a21'), 0.55)
    line(0, 760, 1024, 760, 4, C('#0a1a21'), 0.6)
    # ceiling light tubes + glow
    for cx in (250, 774):
        ellipse(cx, 66, 300, 90, C('#bfe8dd'), 0.10)
        rrect(cx - 190, 34, 380, 26, 13, C('#274b55'))
        rrect(cx - 178, 40, 356, 14, 7, C('#eafff6'))
        ellipse(cx, 90, 210, 46, C('#d8fff0'), 0.12)

    # --- window (left): 3 a.m. outside ---
    rrect(36, 118, 252, 330, 16, C('#10262f'))
    rrect(50, 132, 224, 302, 10, C('#0b1d33'))
    circle(222, 196, 34, C('#f4ecd2'))                    # moon
    circle(208, 186, 30, C('#0b1d33'))
    for sx, sy, sr in ((86, 170, 3), (140, 150, 2), (110, 240, 2),
                       (196, 300, 3), (76, 330, 2), (240, 380, 2),
                       (150, 400, 3), (96, 290, 2)):
        circle(sx, sy, sr, C('#cfe4ff'), 0.9)
    poly([(50, 434), (120, 356), (186, 410), (238, 362), (274, 434)],
         C('#081426'))                                    # rooftops
    line(162, 132, 162, 434, 8, C('#10262f'))
    line(50, 283, 274, 283, 8, C('#10262f'))
    # OPEN sign hanging in the window
    line(96, 150, 112, 196, 3, C('#5b7d86'))
    line(228, 150, 212, 196, 3, C('#5b7d86'))
    rrect(88, 196, 148, 56, 12, C('#1a0f14'))
    rrect(94, 202, 136, 44, 9, C('#2a1220'))
    text('OPEN', 162, 212, 4.2, C('#ff7eb0'), align='center')
    ellipse(162, 224, 96, 44, C('#ff5d8f'), 0.10)

    # --- snack shelves (right background) ---
    rrect(648, 116, 344, 470, 14, C('#14333d'))
    packet_cols = ['#e4572e', '#f2a03d', '#3fa7d6', '#7bc950', '#ee6c9e',
                   '#f7d154', '#9b7ede', '#4ecdc4']
    for shelf in range(4):
        sy = 150 + shelf * 112
        for i in range(6):
            px = 668 + i * 54
            col = C(packet_cols[(i + shelf * 3) % len(packet_cols)])
            rrect(px, sy, 44, 74, 6, col)
            rect(px + 6, sy + 12, 32, 16, C('#ffffff'), 0.85)
            circle(px + 22, sy + 50, 11, C('#ffffff'), 0.55)
            rect(px, sy, 44, 7, C('#000000'), 0.18)
        rect(656, sy + 78, 328, 10, C('#0d242e'))
        rect(656, sy + 78, 328, 3, C('#7fa6ad'), 0.7)
    text('SNACKS', 820, 122, 3.4, C('#ffe9a8'), align='center')

    # --- wall clock: exactly 3:00 ---
    circle(470, 196, 74, C('#0f2a33'))
    circle(470, 196, 64, C('#f6f1df'))
    for k in range(12):
        ang = k * math.pi / 6
        r1 = 50 if k % 3 else 44
        line(470 + r1 * math.sin(ang), 196 - r1 * math.cos(ang),
             470 + 56 * math.sin(ang), 196 - 56 * math.cos(ang),
             5 if k % 3 == 0 else 3, C('#33525c'))
    line(470, 196, 470, 150, 8, C('#223f49'))             # minute hand up
    line(470, 196, 512, 196, 10, C('#223f49'))            # hour hand -> 3
    circle(470, 196, 8, C('#e4572e'))

    # --- fridge glow strip behind counter centre ---
    rrect(322, 300, 300, 300, 14, C('#173b46'))
    for i in range(4):
        bx = 342 + i * 70
        rrect(bx, 330, 52, 240, 10, C('#9fd8e8'), 0.30)
        rrect(bx + 8, 346, 36, 90, 8, C('#cdeffb'), 0.35)
        for j in range(3):
            circle(bx + 26, 480 + j * 34, 13,
                   C(packet_cols[(i + j * 2) % len(packet_cols)]), 0.8)

    # ============================ the cat ============================
    fur, fur_d, cream = C('#f2994a'), C('#d97c33'), C('#fff1dd')
    cx, cy = 452, 470          # head centre; body rises behind counter
    # tail curling up beside the body, striped tip
    # body in a teal uniform vest
    ellipse(cx, 690, 128, 150, fur)
    poly([(cx - 118, 620), (cx + 118, 620), (cx + 96, 800), (cx - 96, 800)],
         C('#1f7a8c'))
    poly([(cx - 44, 612), (cx + 44, 612), (cx, 700)], cream)   # shirt V
    line(cx, 700, cx, 800, 6, C('#14586a'))
    for by in (724, 756, 788):
        circle(cx, by, 6, C('#ffe9a8'))
    # left arm resting on the counter, paw flat
    line(cx - 104, 668, cx - 168, 756, 52, fur)
    ellipse(cx - 176, 768, 42, 26, fur)
    for tx in (-196, -176, -156):
        line(tx, 752, tx, 776, 4, fur_d, 0.8)
    # ears
    for sgn in (-1, 1):
        poly([(cx + sgn * 52, cy - 96), (cx + sgn * 128, cy - 196),
              (cx + sgn * 142, cy - 58)], fur)
        poly([(cx + sgn * 78, cy - 104), (cx + sgn * 118, cy - 168),
              (cx + sgn * 126, cy - 80)], C('#f7a8b8'))
    # head
    ellipse(cx, cy, 148, 128, fur)
    ellipse(cx, cy + 52, 96, 72, cream)                   # muzzle patch
    # tabby forehead stripes
    for dx, ln in ((-52, 34), (-18, 44), (18, 44), (52, 34)):
        line(cx + dx, cy - 118, cx + dx, cy - 118 + ln, 11, fur_d, 0.85)
    for sgn in (-1, 1):                                   # cheek stripes
        line(cx + sgn * 128, cy + 6, cx + sgn * 92, cy + 16, 9, fur_d, 0.7)
        line(cx + sgn * 124, cy + 44, cx + sgn * 92, cy + 48, 9, fur_d, 0.7)
    # tiny staff cap, tilted
    ellipse(cx - 6, cy - 112, 104, 40, C('#1f7a8c'))
    poly([(cx - 112, cy - 104), (cx + 100, cy - 104),
          (cx + 128, cy - 82), (cx - 84, cy - 82)], C('#14586a'))
    circle(cx - 6, cy - 146, 14, C('#ffe9a8'))
    text('3AM', cx - 6, cy - 128, 2.6, C('#ffffff'), align='center')
    # sleepy half-lidded eyes, glancing right toward the scanner
    for sgn in (-1, 1):
        ex = cx + sgn * 56
        ellipse(ex, cy - 6, 27, 30, C('#ffffff'))
        circle(ex + 9, cy + 8, 15, C('#2b2118'))
        circle(ex + 14, cy + 2, 5, C('#ffffff'))
        poly([(ex - 29, cy - 38), (ex + 29, cy - 38),
              (ex + 29, cy - 16), (ex - 29, cy - 16)], fur)   # heavy lid
        line(ex - 29, cy - 16, ex + 29, cy - 16, 6, fur_d)
        ring(ex, cy + 34, 22, 5, fur_d, a0=0.25, a1=2.9)      # eye bag
    # nose + small tired mouth
    poly([(cx - 13, cy + 38), (cx + 13, cy + 38), (cx, cy + 54)],
         C('#e56b7f'))
    ring(cx - 14, cy + 54, 15, 5, C('#8a4b2a'), a0=0.15, a1=2.6)
    ring(cx + 14, cy + 54, 15, 5, C('#8a4b2a'), a0=0.55, a1=3.0)
    # whiskers
    for sgn in (-1, 1):
        for dy, tilt in ((-6, -14), (12, 2), (30, 18)):
            line(cx + sgn * 58, cy + 44 + dy * 0.4,
                 cx + sgn * 168, cy + 40 + tilt, 4, C('#ffffff'), 0.85)
    # blush
    ellipse(cx - 104, cy + 52, 26, 14, C('#f49ac1'), 0.45)
    ellipse(cx + 104, cy + 52, 26, 14, C('#f49ac1'), 0.45)

    # name tag: the tiny-uniform joke, readable
    rrect(cx - 138, 648, 104, 40, 8, C('#ffffff'))
    
    text('MISO', cx - 86, 657, 3.1, C('#14586a'), align='center')
    circle(cx - 126, 668, 5, C('#e4572e'))
    # ============================ counter ============================
    poly([(0, 800), (1024, 800), (1024, 1024), (0, 1024)], C('#274b55'))
    poly([(0, 762), (1024, 762), (1024, 812), (0, 812)], C('#e8dcc4'))
    poly([(0, 762), (1024, 762), (1024, 776), (0, 776)], C('#fff6e3'))
    rect(0, 812, 1024, 10, C('#17333d'))
    for i in range(4):                                    # counter panels
        rrect(48 + i * 248, 848, 200, 128, 12, C('#1d3f4a'))
        rrect(48 + i * 248, 848, 200, 128, 12, C('#000000'), 0.0)
    text('NIGHT MART', 512, 884, 5.0, C('#ffe9a8'), align='center')
    text('OPEN ALL NIGHT', 512, 936, 3.0, C('#9fd8e8'), align='center')

    # --- till / register (left of cat) ---
    rrect(96, 640, 196, 128, 14, C('#33525c'))
    rrect(96, 640, 196, 26, 12, C('#223f49'))
    rrect(118, 560, 150, 96, 12, C('#223f49'))
    rrect(130, 572, 126, 72, 8, C('#b8f1cc'))
    text('3.00', 193, 592, 5.2, C('#14532d'), align='center')
    for r in range(3):
        for cix in range(5):
            rrect(116 + cix * 34, 682 + r * 26, 26, 18, 4,
                  C('#e8dcc4') if (r + cix) % 4 else C('#e4572e'))
    # endless receipt curling out of the till
    poly([(238, 640), (272, 640), (292, 716), (262, 792), (228, 760),
          (246, 700)], C('#ffffff'))
    for i in range(5):
        line(244, 662 + i * 24, 268, 666 + i * 24, 4, C('#b9c4c9'))

    # --- scanner + tuna can + stretched paw (the comic detail) ---
    ellipse(742, 786, 128, 20, C('#000000'), 0.25)        # contact shadow
    rrect(648, 742, 188, 34, 12, C('#223f49'))            # scanner base
    rrect(672, 724, 140, 26, 10, C('#e4572e'))
    rrect(688, 730, 108, 14, 7, C('#5b1220'))             # scanner glass
    # tuna can, almost as tall as the paw is long
    rrect(700, 636, 92, 96, 10, C('#3fa7d6'))
    ellipse(746, 638, 46, 13, C('#d7e6ec'))
    ellipse(746, 638, 34, 9, C('#aebfca'))
    rect(700, 668, 92, 34, C('#ffffff'))
    # little fish on the label
    ellipse(738, 685, 22, 11, C('#e4572e'))
    poly([(756, 685), (774, 674), (774, 696)], C('#e4572e'))
    circle(728, 682, 3, C('#ffffff'))
    text('TUNA', 746, 694, 1.7, C('#14586a'), align='center')
    # red laser fan from glass to can
    for lx in (706, 730, 754, 778):
        line(lx, 734, 746, 706, 4, C('#ff3355'), 0.75)
    ellipse(746, 690, 58, 52, C('#ff3355'), 0.13)
    # right arm stretched right across, paw pressed on the can
    line(cx + 104, 672, 688, 648, 50, fur)
    line(cx + 104, 672, 688, 648, 50, fur_d, 0.0)
    ellipse(716, 642, 46, 30, fur)                        # paw on can top
    for tx in (688, 712, 736):
        line(tx, 622, tx - 4, 650, 5, fur_d, 0.85)
    ellipse(716, 656, 30, 12, C('#f7a8b8'), 0.8)          # paw pad
    # BEEP starburst
    burst = []
    for i in range(24):
        ang = i * math.pi / 12
        rr = 74 if i % 2 == 0 else 48
        burst.append((868 + rr * math.cos(ang), 600 + rr * 0.78 * math.sin(ang)))
    poly(burst, C('#ffd23f'))
    poly([(868 + (x - 868) * 0.86, 600 + (y - 600) * 0.86) for x, y in burst],
         C('#ffe873'))
    text('BEEP!', 868, 590, 3.4, C('#8a4b00'), align='center')

    # --- small props: coffee cup + milk carton on the counter ---
    poly([(38, 700), (94, 700), (86, 768), (46, 768)], C('#ffffff'))
    rect(34, 688, 64, 16, C('#8a4b2a'))
    rect(42, 722, 48, 26, C('#e4572e'))
    text('ZZZ', 66, 652, 3.0, C('#9fd8e8'), align='center')
    poly([(884, 676), (946, 676), (946, 768), (884, 768)], C('#f7d154'))
    poly([(884, 676), (915, 640), (946, 676)], C('#e8b93e'))
    circle(915, 716, 20, C('#ffffff'), 0.85)
    text('MILK', 915, 740, 2.4, C('#8a6d00'), align='center')

    # soft vignette to keep focus centre
    for i in range(46):
        a = 0.16 * (1 - i / 46)
        rect(0, i * 2, 1024, 2, C('#04121a'), a * 0.5)
        rect(0, 1024 - i * 2 - 2, 1024, 2, C('#04121a'), a)
        rect(i * 2, 0, 2, 1024, C('#04121a'), a * 0.7)
        rect(1024 - i * 2 - 2, 0, 2, 1024, C('#04121a'), a * 0.7)


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * SW * 3
        r1 = (2 * y + 1) * SW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3]) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4]) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5]) >> 2
    return bytes(out)


def write_png(path, rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack('>I', len(data)) + tag + data
                + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff))

    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(bytes(raw), 9))
           + chunk(b'IEND', b''))
    with open(path, 'wb') as fh:
        fh.write(png)
    return len(png)


def main():
    draw()
    out_dir = os.environ.get('MAKEFUN_OUTPUT_DIR', '/output')
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, 'entry.png')
    size = write_png(path, downsample())
    print(f'wrote {path}: {W}x{H}, {size} bytes')


if __name__ == '__main__':
    main()
