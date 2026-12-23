"""布袋。"""
import math

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from ..common import BICUBIC, LANCZOS, hex_rgb, shade
from .paint import _Cv, _K, _bag_dims, _cloth, _erode, _l3, _premul_down, _thr


# ---------------- 布袋(巾着。口の周りが波打つフリルで、ひもは布に通した破線) ----------------
def _rr_pn(x0, y0, x1, y1, r, step=1.5):
    """角丸四角の外周の点と外向きの法線: [(x, y, nx, ny), ...]"""
    r = max(1.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    pts = []

    def arc(cx, cy, a0, a1):
        n = max(4, int(r * abs(a1 - a0) / step))
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a), math.cos(a), math.sin(a)))

    def line(ax, ay, bx, by, nx, ny):
        n = max(1, int(math.hypot(bx - ax, by - ay) / step))
        for i in range(1, n):
            t = i / float(n)
            pts.append((ax + (bx - ax) * t, ay + (by - ay) * t, nx, ny))
    arc(x1 - r, y0 + r, -math.pi / 2, 0)
    line(x1, y0 + r, x1, y1 - r, 1, 0)
    arc(x1 - r, y1 - r, 0, math.pi / 2)
    line(x1 - r, y1, x0 + r, y1, 0, 1)
    arc(x0 + r, y1 - r, math.pi / 2, math.pi)
    line(x0, y1 - r, x0, y0 + r, -1, 0)
    arc(x0 + r, y0 + r, math.pi, 1.5 * math.pi)
    line(x0 + r, y0, x1 - r, y0, 0, -1)
    return pts


def _skin_bag(W, H, ref, v, seed, fill, kind, opt=None):
    k = _K
    cloth, cord = hex_rgb(v["cloth"]), hex_rgb(v["rope"])
    lining = hex_rgb(v["lining"]) if v.get("lining") else shade(cloth, 0.30)
    m, gb, wall, rt = _bag_dims(ref)
    Wd, Hd = W * k, H * k
    sil = Image.new("L", (Wd, Hd), 0)
    rad = int(min(min(Wd, Hd) * 0.40, ref * k * 0.55))
    ImageDraw.Draw(sil).rounded_rectangle((0, 0, Wd - 1, Hd - 1), radius=rad, fill=255)
    RO = (m, m, W - m, H - m - wall)
    ro = min(min(RO[2] - RO[0], RO[3] - RO[1]) * 0.46, ref * 0.5)
    # 本体(布の織り目+丸みの陰影+ひだ)
    canvas = _cloth(W, H, cloth, seed).resize((Wd, Hd), BICUBIC)
    gsh = Image.linear_gradient("L").resize((Wd, Hd), BICUBIC).point(lambda x: int(max(0, x - 110) * 0.8))
    sh = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 255))
    sh.putalpha(gsh)
    canvas = Image.alpha_composite(canvas, sh)
    ov = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for i in range(1, 12):
        fx = RO[0] + (RO[2] - RO[0]) * i / 12.0
        xb = fx + (fx - W / 2.0) * 0.10
        od.line([(fx * k, (RO[3] - 4) * k), (xb * k, (H - 1) * k)], fill=shade(cloth, 0.62) + (110,), width=int(1.6 * k))
        od.line([((fx + 2) * k, (RO[3] - 4) * k), ((xb + 2) * k, (H - 1) * k)], fill=shade(cloth, 1.25) + (90,), width=k)
    canvas = Image.alpha_composite(canvas, ov)
    # フリル(口のまわりの波打つ布)
    base = _rr_pn(*RO, ro)
    Lb = len(base)
    lob = max(10, int(Lb / (gb * 1.55)))
    outer = [(x + nx * gb * 0.16 * math.sin(2 * math.pi * lob * i / Lb), y + ny * gb * 0.16 * math.sin(2 * math.pi * lob * i / Lb))
             for i, (x, y, nx, ny) in enumerate(base)]
    opoly = [(x * k, y * k) for x, y in outer]
    op = Image.new("L", (Wd, Hd), 0)
    ImageDraw.Draw(op).polygon(opoly, fill=255)
    shd = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    ImageDraw.Draw(shd).polygon([(x, y + 2.2 * k) for x, y in opoly], fill=shade(cloth, 0.35) + (120,))
    canvas = Image.alpha_composite(canvas, shd.filter(ImageFilter.GaussianBlur(2 * k)))
    band_tex = _cloth(W, H, shade(cloth, 1.12), seed + 2).resize((Wd, Hd), BICUBIC)
    canvas.paste(band_tex, (0, 0), op)
    gl = Image.linear_gradient("L").resize((Wd, Hd), BICUBIC)
    hl_ = Image.new("RGBA", (Wd, Hd), (255, 250, 235, 255))
    hl_.putalpha(ImageChops.multiply(gl.point(lambda x: int(max(0, 150 - x) * 0.45)), op))
    canvas = Image.alpha_composite(canvas, hl_)
    ov = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    ip = _rr_pn(RO[0] + gb, RO[1] + gb, RO[2] - gb, RO[3] - gb, max(3, ro - gb))
    nn = min(len(ip), Lb)
    for i in range(0, nn, 7):                  # 口へ向かうひだ
        xa, ya = ip[int(i * len(ip) / nn)][:2]
        xb_, yb_ = outer[i]
        dark = (i // 7) % 2
        od.line([(xa * k, ya * k), (xb_ * k, yb_ * k)],
                fill=(shade(cloth, 0.62) + (80,)) if dark else (shade(cloth, 1.3) + (110,)), width=k)
    od.line(opoly + [opoly[0]], fill=shade(cloth, 0.45) + (255,), width=int(1.2 * k))
    canvas = Image.alpha_composite(canvas, ov)
    # 開口(濃い裏地)
    omask = Image.new("L", (Wd, Hd), 0)
    ImageDraw.Draw(omask).polygon([(x * k, y * k) for x, y, _, _ in ip], fill=255)
    lin = _cloth(W, H, lining, seed + 4).resize((Wd, Hd), BICUBIC)
    canvas.paste(lin, (0, 0), omask)
    vg = Image.linear_gradient("L").resize((Wd, Hd), BICUBIC).point(lambda x: int(max(0, 120 - x * 0.9)))
    vl = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 255))
    vl.putalpha(ImageChops.multiply(vg, omask))
    canvas = Image.alpha_composite(canvas, vl)
    edge = ImageChops.invert(omask.filter(ImageFilter.GaussianBlur(3 * k))).point(lambda x: int(x * 0.5))
    el = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 255))
    el.putalpha(ImageChops.multiply(edge, omask))
    canvas = Image.alpha_composite(canvas, el)
    ImageDraw.Draw(canvas).line([(x * k, y * k) for x, y, _, _ in ip + [ip[0]]], fill=shade(cloth, 0.5) + (255,), width=k)
    ol = Image.new("L", (Wd, Hd), 0)
    ImageDraw.Draw(ol).rounded_rectangle((0, 0, Wd - 1, Hd - 1), radius=rad, outline=255, width=int(2.0 * k))
    dark_edge = Image.new("RGBA", (Wd, Hd), shade(cloth, 0.45) + (140,))
    canvas.paste(dark_edge, (0, 0), ol)
    canvas.putalpha(sil)
    back = _premul_down(canvas, (W, H))
    clip = _erode(_thr(omask.resize((W, H), LANCZOS)), 5)
    # 前面: ひも(口を一周する破線)と、結び目・2本の房
    F = _Cv(W, H)
    cp = _rr_pn(RO[0] + gb * 0.55, RO[1] + gb * 0.55, RO[2] - gb * 0.55, RO[3] - gb * 0.55, max(3, ro - gb * 0.55), step=1.2)
    w0 = max(2.4, rt * 1.05)
    per, vis = w0 * 9.0, w0 * 6.0
    runs, cur, cum = [], [], 0.0
    for i in range(len(cp)):
        if i:
            cum += math.hypot(cp[i][0] - cp[i - 1][0], cp[i][1] - cp[i - 1][1])
        if (cum % per) < vis:
            cur.append(i)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    for run in runs:
        pts = [(cp[i][0], cp[i][1]) for i in run]
        if len(pts) < 2:
            continue
        F.line([(x, y + 1.4) for x, y in pts], (0, 0, 0, 80), w0 + 1.6)
        F.line(pts, cord + (255,), w0)
        F.line([(x - 0.5, y - 0.7) for x, y in pts], _l3(cord, (255, 255, 255), 0.3) + (150,), 1)
    kx, ky = RO[0] + (RO[2] - RO[0]) * 0.70, RO[3] - gb * 0.45
    for ex, ey, cx_ in ((-0.07, 0.115, -0.02), (0.05, 0.13, 0.04)):
        pts = []
        for kk in range(21):
            t = kk / 20.0
            pts.append((kx + ref * (cx_ * t + ex * t * t), ky + ref * ey * t * (0.7 + 0.3 * t)))
        F.line(pts, (0, 0, 0, 70), w0 + 1.4)
        F.line(pts, cord + (255,), w0)
        px, py = pts[-1]
        for kk in range(-3, 4):
            F.line([(px, py), (px + kk * 1.4, py + 7)], cord + (255,), 1.6)
        F.ellipse((px - 2.6, py - 2.6, px + 2.6, py + 2.6), _l3(cord, (255, 255, 255), 0.1) + (255,),
                  _l3(cord, (0, 0, 0), 0.4) + (255,), 1)
    F.ellipse((kx - w0 * 1.2, ky - w0, kx + w0 * 1.2, ky + w0), _l3(cord, (255, 255, 255), 0.05) + (255,),
              _l3(cord, (0, 0, 0), 0.45) + (255,), 1)
    front = F.done()
    mask = _thr(sil.resize((W, H), LANCZOS))
    acc = hex_rgb(v["accent"])
    ipx = [q[0] for q in ip]
    box = (min(ipx) + 4, RO[1] + gb + 4, max(ipx) - 4, H - m - 8)      # 口から本体の下まで広い範囲に並べ、口からは一部だけが見える
    return dict(mask=mask, back=back, fx=None, front=front, clip=clip, ring=None, ring_k=3, accent=acc,
                badge=(acc, shade(cloth, 0.4)), box=box)
