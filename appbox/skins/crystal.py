"""クリスタル(氷・琥珀・翡翠)。"""
import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from ..common import BICUBIC, LANCZOS, hex_rgb
from .paint import _grad_diag, _solid


# ---- クリスタル(氷・琥珀・翡翠)と布袋(斜め上)用の幾何の補助 ---------------------
def _crystal_shape(W, H, ref):
    """縁の形(時計回り・画面座標)。八角形ではなく、角ごとに大きさの違う9角形。"""
    w, h, r = W - 1, H - 1, ref
    return [(0.24 * r, 0), (w - 0.08 * r, 0), (w, 0.12 * r), (w, h - 0.22 * r), (w - 0.08 * r, h - 0.08 * r),
            (w - 0.26 * r, h), (0.10 * r, h), (0, h - 0.12 * r), (0, 0.26 * r)]


def _inset_poly(pts, b):
    n = len(pts)
    lines = []
    for i in range(n):
        p, q = pts[i], pts[(i + 1) % n]
        dx, dy = q[0] - p[0], q[1] - p[1]
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L, dx / L
        lines.append(((p[0] + nx * b, p[1] + ny * b), (dx, dy)))
    out = []
    for i in range(n):
        (p1, d1), (p2, d2) = lines[i - 1], lines[i]
        det = d1[0] * (-d2[1]) - d1[1] * (-d2[0])
        if abs(det) < 1e-6:
            out.append(p2)
            continue
        t = ((p2[0] - p1[0]) * (-d2[1]) - (p2[1] - p1[1]) * (-d2[0])) / det
        out.append((p1[0] + t * d1[0], p1[1] + t * d1[1]))
    return out


def _inside_poly(poly, x, y):
    s = 0
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        cr = (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])
        if cr != 0:
            if s == 0:
                s = 1 if cr > 0 else -1
            elif (cr > 0) != (s > 0):
                return False
    return True


def _fit_rect(poly, margin=2):
    """多角形に収まる、面積が最大の長方形(x0, y0, x1, y1)。"""
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    BW, BH = (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2
    best = (0, BW * 0.5, BH * 0.5)
    f = 1.0
    while f > 0.25:
        hw = BW * f
        lo, hi = 0.0, 1.0
        for _ in range(12):
            mid = (lo + hi) / 2
            hh = BH * mid
            if all(_inside_poly(poly, cx + sx * (hw - margin), cy + sy * (hh - margin))
                   for sx in (-1, 1) for sy in (-1, 1)):
                lo = mid
            else:
                hi = mid
        area = hw * BH * lo
        if area > best[0]:
            best = (area, hw, BH * lo)
        f -= 0.02
    _, hw, hh = best
    return int(cx - hw) + 1, int(cy - hh) + 1, int(cx + hw) - 1, int(cy + hh) - 1


def _poly_mask(W, H, pts):
    ss = 4
    m = Image.new("L", (W * ss, H * ss), 0)
    ImageDraw.Draw(m).polygon([(x * ss, y * ss) for x, y in pts], fill=255)
    return m.resize((W, H), LANCZOS).point(lambda v: 255 if v >= 128 else 0)


def _star(d, cx, cy, r, col):
    k = 0.16
    d.polygon([(cx, cy - r), (cx + r * k, cy - r * k), (cx + r, cy), (cx + r * k, cy + r * k), (cx, cy + r),
               (cx - r * k, cy + r * k), (cx - r, cy), (cx - r * k, cy - r * k)], fill=col)


def _tri_overlay(W, H, inner, fog, deep, seed):
    """内側の頂点を2点につないだ、大きな三角面(明るい面・暗い面)。"""
    n = len(inner)
    cx = sum(p[0] for p in inner) / n
    cy = sum(p[1] for p in inner) / n
    r_ = min(W, H)
    P1 = (cx - 0.18 * r_, cy - 0.16 * r_)
    P2 = (cx + 0.18 * r_, cy + 0.16 * r_)
    s = min(range(n), key=lambda i: inner[i][0] - inner[i][1])
    e = max(range(n), key=lambda i: inner[i][0] - inner[i][1])
    A = [s]
    while A[-1] != e:
        A.append((A[-1] + 1) % n)
    B = [e]
    while B[-1] != s:
        B.append((B[-1] + 1) % n)
    tris = [(P1, inner[A[k]], inner[A[k + 1]]) for k in range(len(A) - 1)]
    tris += [(P2, inner[B[k]], inner[B[k + 1]]) for k in range(len(B) - 1)]
    tris += [(P1, inner[e], P2), (P1, P2, inner[s])]
    rng = random.Random(seed + 7)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for t_ in tris:
        gx, gy = sum(p[0] for p in t_) / 3, sum(p[1] for p in t_) / 3
        br = math.cos(math.atan2(gy - cy, gx - cx) + 3 * math.pi / 4) + rng.uniform(-0.28, 0.28)
        col = fog + (int(40 + min(1, br) * 135),) if br >= 0 else deep + (int(min(1, -br) * 150),)
        d.polygon(list(t_), fill=col)
    for t_ in tris:
        d.line(list(t_) + [t_[0]], fill=(255, 255, 255, 135))
    return ov


def _skin_ice(W, H, ref, v, seed, fill, kind):
    """氷・琥珀・翡翠: 大きな面で割れた多角形のクリスタル。縁の斜面にアイコンが少しかぶる。"""
    light, deep, fog = hex_rgb(v["light"]), hex_rgb(v["deep"]), hex_rgb(v["fog"])
    b = max(6, int(ref * 0.095))
    outer = _crystal_shape(W, H, ref)
    inner = _inset_poly(outer, b)
    n = len(outer)
    mask = _poly_mask(W, H, outer)
    body = Image.composite(_solid(W, H, deep), _solid(W, H, light), _grad_diag(W, H))
    # 縁の斜面: 各辺の向きと光(左上)の関係で明暗を決める
    facets = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fd = ImageDraw.Draw(facets)
    lines = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lines)
    Lv = (-math.sqrt(0.5), -math.sqrt(0.5))
    for i in range(n):
        j = (i + 1) % n
        dx, dy = outer[j][0] - outer[i][0], outer[j][1] - outer[i][1]
        L = math.hypot(dx, dy) or 1
        br = (dy / L) * Lv[0] + (-dx / L) * Lv[1]
        col = fog + (int(70 + br * 150),) if br > 0 else deep + (int(90 + -br * 60),)
        fd.polygon([outer[i], outer[j], inner[j], inner[i]], fill=col)
        bright = br > 0.2
        ld.line([outer[i], outer[j]], fill=(255, 255, 255, 240) if bright else deep + (190,), width=1)
        ld.line([inner[i], inner[j]], fill=(255, 255, 255, 170) if bright else deep + (150,), width=1)
        ld.line([outer[i], inner[i]], fill=(255, 255, 255, 110), width=1)
    sheen = _tri_overlay(W, H, inner, fog, deep, seed)
    sheen.putalpha(ImageChops.multiply(sheen.getchannel("A"), mask))
    glint = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glint)
    a = min(range(n), key=lambda i: outer[i][0] + outer[i][1])
    z = max(range(n), key=lambda i: outer[i][0] + outer[i][1])
    cx0, cy0 = W / 2.0, H / 2.0

    def toward(p, f):
        return p[0] + (cx0 - p[0]) * f, p[1] + (cy0 - p[1]) * f
    _star(gd, *toward(outer[a], 0.18), max(6, ref * 0.13), (255, 255, 255, 245))
    _star(gd, *toward(outer[z], 0.18), max(4, ref * 0.07), (255, 255, 255, 190))
    back = Image.alpha_composite(Image.alpha_composite(body, facets), sheen)
    f2 = facets.copy()   # アイコンの上にも斜面を薄く重ねる(ガラス越しに見える感じ)
    f2.putalpha(f2.getchannel("A").point(lambda x: int(x * 0.35)))
    front = Image.alpha_composite(Image.alpha_composite(f2, lines), glint)
    box, clip = None, None
    if kind == "closed":
        icpoly = _inset_poly(outer, b * 0.25)
        box = _fit_rect(icpoly, 5)
        clip = _poly_mask(W, H, icpoly)
        # アイコンの上に、ガラスのような淡い幕と、白いハイライトの面を重ねる(面は全体の1割ほど、透けるので中身は隠れない)
        bx0, by0, bx1, by1 = box
        bw, bh = bx1 - bx0, by1 - by0
        veil = Image.new("RGBA", (W, H), (255, 255, 255, 0))
        vd = ImageDraw.Draw(veil)
        vd.polygon(icpoly, fill=fog + (46,))
        vg = Image.linear_gradient("L").resize((W, H), BICUBIC).point(lambda x: int(60 * (1 - x / 255.0)))
        veil.putalpha(ImageChops.add(veil.getchannel("A"), ImageChops.multiply(vg, clip)))
        veil = veil.filter(ImageFilter.GaussianBlur(max(1, ref * 0.012)))
        hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        hd = ImageDraw.Draw(hl)
        P = [(.06, .08), (.62, .04), (.36, .46), (.06, .52)]
        hd.polygon([(bx0 + x * bw, by0 + y * bh) for x, y in P], fill=(255, 255, 255, 92))
        P2 = [(.68, .03), (.82, .02), (.58, .33), (.46, .35)]
        hd.polygon([(bx0 + x * bw, by0 + y * bh) for x, y in P2], fill=(255, 255, 255, 56))
        hl.putalpha(ImageChops.multiply(hl.getchannel("A"), clip))
        front = Image.alpha_composite(Image.alpha_composite(front, veil), hl)
    acc = hex_rgb(v["accent"])
    return dict(mask=mask, back=back, fx=None, front=front, clip=clip, ring=None, ring_k=3,
                accent=acc, badge=(acc, hex_rgb(v["fog"])), box=box)
