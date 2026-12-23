"""宝箱。"""
import math
import random

from PIL import ImageChops

from ..common import LANCZOS, hex_rgb
from .paint import _Cv, _l3, _skin_dict, _thr


# ---------------- 宝箱 ----------------
def _chest_colors(v):
    T = {n: hex_rgb(v[n]) for n in ("p0", "p1", "b0", "b1", "bd", "inner", "side")}
    T["wood"] = bool(v.get("wood"))
    return T


def _skin_chest(W, H, ref, v, seed, fill, kind, opt=None):
    T = _chest_colors(v)
    acc = hex_rgb(v["accent"])
    if kind == "panel":
        B = _Cv(W, H)
        mg, t = 3, max(5, int(ref * 0.10))
        rad = 8
        B.gmask(B.mask_rrect((mg, mg, W - mg, H - mg), rad), T["p0"], T["p1"], (mg, mg, W - mg, H - mg))
        ib = (mg + t, mg + t, W - mg - t, H - mg - t)
        B.gmask(B.mask_rrect(ib, 4), _l3(T["inner"], (255, 255, 255), 0.08), _l3(T["inner"], (255, 255, 255), 0.22), ib)
        B.rrect(ib, 4, outline=_l3(T["inner"], (0, 0, 0), 0.5) + (255,), width=2)
        if T["wood"]:
            for kk in (1, 2):
                yy = ib[1] + (ib[3] - ib[1]) * kk / 3.0
                B.line([(ib[0], yy), (ib[2], yy)], _l3(T["inner"], (0, 0, 0), 0.4) + (160,), 1)
        hw = max(8, int(t * 1.1))
        for fx in (0.0, 0.31, 0.69, 1.0):
            x = mg + (W - 2 * mg) * fx
            x0 = min(max(x - hw / 2.0, mg), W - mg - hw)
            for y0 in (mg, H - mg - t):
                B.rect((x0, y0, x0 + hw, y0 + t), T["b1"] + (255,), T["bd"] + (255,), 1)
                B.ellipse((x0 + hw / 2.0 - 1.5, y0 + t / 2.0 - 1.5, x0 + hw / 2.0 + 1.5, y0 + t / 2.0 + 1.5),
                          _l3(T["bd"], (255, 255, 255), 0.3) + (255,))
        for fy in (0.0, 1.0):
            y = mg + (H - 2 * mg) * fy
            y0 = min(max(y - hw / 2.0, mg), H - mg - hw)
            for x0 in (mg, W - mg - t):
                B.rect((x0, y0, x0 + t, y0 + hw), T["b1"] + (255,), T["bd"] + (255,), 1)
        back = B.done()
        d = _skin_dict(back, None, None, None, acc, T["inner"])
        d["mask"] = _thr(back.getchannel("A"))
        return d
    # 閉じた状態: 蓋は奥の辺で箱につながり、手前だけが少し持ち上がる。横から少し見た立体
    mg = 5
    dx, dy = int(W * 0.12), int(H * 0.05)
    fx0, fx1 = mg, W - mg - dx
    fy1 = H - mg
    fy0 = mg + dy // 2 + 1
    fh = fy1 - fy0
    hl = int(fh * 0.34)
    g = max(10, int(fh * 0.14))
    yp = fy0
    yl = yp + hl
    ys = yl + g
    B, F = _Cv(W, H), _Cv(W, H)
    # 隙間の奥(前面と側面)
    B.rect((fx0 + 2, yl - 2, fx1 - 2, ys + 2), T["inner"] + (255,))
    B.poly([(fx1, yl), (fx1 + dx, yl - dy), (fx1 + dx, ys - dy), (fx1, ys)], _l3(T["inner"], (0, 0, 0), 0.4) + (255,))
    clip = _thr(B.mask_rect((fx0 + 2, yl, fx1 - 2, ys)).resize((W, H), LANCZOS))
    F.rect((fx0 + 2, yl, fx1 - 2, yl + 3), (0, 0, 0, 120))
    # 胴: 側面 → 前面
    F.gpoly([(fx1, ys), (fx1 + dx, ys - dy), (fx1 + dx, fy1 - dy), (fx1, fy1)],
            _l3(T["side"], (255, 255, 255), 0.1), _l3(T["side"], (0, 0, 0), 0.25))
    bodyf = F.mask_rrect((fx0, ys, fx1, fy1), 5)
    F.gmask(bodyf, T["p0"], T["p1"], (fx0, ys, fx1, fy1))
    bands = [(0.0, 0.07), (0.27, 0.34), (0.66, 0.73), (0.93, 1.0)]
    if T["wood"]:
        for kk in (1, 2, 3):
            yy = ys + (fy1 - ys) * kk / 4.0
            F.line([(fx0, yy), (fx1, yy)], _l3(T["p1"], (0, 0, 0), 0.45) + (200,), 1)
            F.line([(fx1, yy), (fx1 + dx, yy - dy)], _l3(T["side"], (0, 0, 0), 0.45) + (200,), 1)
        rnd = random.Random(3)
        for _ in range(26):
            xx, yy = rnd.uniform(fx0, fx1), rnd.uniform(ys, max(ys + 1, fy1 - 6))
            F.line([(xx, yy), (xx + rnd.uniform(8, 26), yy + rnd.uniform(-0.6, 0.6))],
                   _l3(T["p1"], (0, 0, 0), 0.35) + (90,), 1)

    def panel_col(u):
        vv = math.sin(math.pi * u) ** 0.7
        return _l3(T["p1"], T["p0"], min(1, 0.15 + 0.85 * vv))

    def band_col(u):
        sn = math.sin(math.pi * u)
        return _l3(T["b1"], T["b0"], min(1, 0.2 + 0.9 * sn)) if u < 0.55 else _l3(T["bd"], T["b1"], 0.6)

    def ybase(u):
        return yl + g * u - u * dy

    N = 40
    for kk in range(N, -1, -1):          # 蓋の面(奥→手前)
        u = kk / float(N)
        yc = ybase(u) - hl * math.sin(math.pi * u)
        yb_ = min(ybase(u), yl)
        if yc >= yb_:
            continue
        F.poly([(fx0 + u * dx, yc), (fx1 + u * dx, yc), (fx1 + u * dx, yb_), (fx0 + u * dx, yb_)],
               panel_col(u) + (255,))

    def Y(u):
        return min(yl, ybase(u) - hl * math.sin(math.pi * u))
    for a, b in bands:                    # 金具のリボン(蓋の頂上までの手前側だけが見える)
        xa, xb = fx0 + (fx1 - fx0) * a, fx0 + (fx1 - fx0) * b
        M = 24
        for kk in range(M, 0, -1):
            u0, u1 = (kk - 1) / float(N), kk / float(N)
            F.poly([(xa + u0 * dx, Y(u0)), (xb + u0 * dx, Y(u0)), (xb + u1 * dx, Y(u1)), (xa + u1 * dx, Y(u1))],
                   band_col((u0 + u1) / 2) + (255,))
    pts = [(fx1 + u * dx, ybase(u) - hl * math.sin(math.pi * u)) for u in [kk / 40.0 for kk in range(41)]]
    F.poly(pts + [(fx1 + dx, ys - dy), (fx1, yl)], T["side"] + (255,))     # 蓋の右側面(半円)
    F.line(pts, T["b1"] + (255,), 3.0)
    F.line([(fx1, yl), (fx1 + dx, ys - dy)], T["bd"] + (255,), 2)
    for a, b in bands:                    # 胴の帯
        x0, x1 = fx0 + (fx1 - fx0) * a, fx0 + (fx1 - fx0) * b
        F.gmask(ImageChops.multiply(F.mask_rect((x0, ys, x1, fy1)), bodyf), T["b0"], T["b1"], (x0, ys, x1, fy1))
    F.rect((fx0, yl - 3, fx1, yl), T["bd"] + (255,))
    F.rect((fx0, ys, fx1, ys + 3), T["b1"] + (255,))
    for yy in (ys, fy1):
        F.line([(fx1, yy), (fx1 + dx, yy - dy)], T["bd"] + (255,), 2)
    F.line([(fx1 + dx, ys - dy), (fx1 + dx, fy1 - dy)], T["b1"] + (255,), 3)
    for a, b in bands:                    # 鋲
        xc = fx0 + (fx1 - fx0) * (a + b) / 2
        for yy in (ys + 8, fy1 - 8, yp + hl * 0.5):
            F.ellipse((xc - 1.6, yy - 1.6, xc + 1.6, yy + 1.6), _l3(T["bd"], (255, 255, 255), 0.3) + (255,))
    cx = (fx0 + fx1) / 2.0
    ly = ys + 5
    F.rrect((cx - 7, ly, cx + 7, ly + 17), 3, fill=(236, 236, 230, 255), outline=(130, 130, 140, 255))
    F.ellipse((cx - 2.5, ly + 4, cx + 2.5, ly + 9), (60, 40, 30, 255))
    F.poly([(cx - 1.5, ly + 8), (cx + 1.5, ly + 8), (cx + 2.5, ly + 14), (cx - 2.5, ly + 14)], (60, 40, 30, 255))
    F.rrect((fx0, ys, fx1, fy1), 5, outline=T["bd"] + (255,), width=1)
    if not T["wood"]:                     # 金属のつや
        w = fx1 - fx0
        for poly_, al in (([(fx0 + w * .10, fy1), (fx0 + w * .24, fy1), (fx0 + w * .52, ys), (fx0 + w * .38, ys)], 38),
                          ([(fx0 + w * .28, fy1), (fx0 + w * .32, fy1), (fx0 + w * .60, ys), (fx0 + w * .56, ys)], 19)):
            F.tint(ImageChops.multiply(F.mask_poly(poly_), bodyf), (255, 255, 255, al))
    back, front = B.done(), F.done()
    box = (fx0 + 4, yp + 4, fx1 - 4, fy1 - 4)
    return _skin_dict(back, front, clip, box, acc, T["inner"])
