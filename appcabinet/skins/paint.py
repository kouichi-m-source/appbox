"""描画の部品。"""
import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from ..common import BICUBIC, LANCZOS, mix, shade


# ---------------------------------------------------------------- 描画
def _blit(layer, im, x, y):
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(layer.width, x + im.width), min(layer.height, y + im.height)
    if x1 <= x0 or y1 <= y0:
        return
    crop = im.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    region = layer.crop((x0, y0, x1, y1))
    layer.paste(Image.alpha_composite(region, crop), (x0, y0))


def _shadow_of(icon):
    s = icon.width
    blur = max(1, int(s * 0.05))
    a = icon.getchannel("A").point(lambda v: int(v * 0.45))
    sh = Image.new("RGBA", icon.size, (0, 0, 0, 0))
    sh.putalpha(a)
    pad = blur * 3
    canvas = Image.new("RGBA", (icon.width + pad * 2, icon.height + pad * 2), (0, 0, 0, 0))
    canvas.paste(sh, (pad, pad))
    return canvas.filter(ImageFilter.GaussianBlur(blur)), pad


def _plate(W, H, fill_rgb):
    top = shade(fill_rgb, 1.10)
    bot = shade(fill_rgb, 0.92)
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        c = mix(top, bot, y / max(1, H - 1))
        d.line([(0, y), (W, y)], fill=c + (255,))
    return img


def _round_mask(W, H, radius):
    W, H = max(2, W), max(2, H)
    ss = 4
    m = Image.new("L", (W * ss, H * ss), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, W * ss - 1, H * ss - 1), radius=radius * ss, fill=255)
    m = m.resize((W, H), LANCZOS)
    return m.point(lambda v: 255 if v >= 128 else 0)


def _erode(mask, k):
    """マスクを縮める。画像の端に接している辺も縮むよう、外側に余白を足してから処理する。"""
    p = k // 2 + 1
    W, H = mask.size
    big = Image.new("L", (W + 2 * p, H + 2 * p), 0)
    big.paste(mask, (p, p))
    return big.filter(ImageFilter.MinFilter(k)).crop((p, p, p + W, p + H))


def _ring(mask, k):
    """マスクの外周だけ(縁取り用)。kは3で1px、5で2px、7で3px。"""
    return Image.composite(Image.new("L", mask.size, 0), mask, _erode(mask, k))


def _rnoise(w, h, seed):
    r = random.Random(seed)
    n = w * h
    try:
        data = r.randbytes(n)
    except AttributeError:
        data = bytes(r.randrange(256) for _ in range(n))
    return Image.frombytes("L", (w, h), data)


def _streaks(W, H, sx, sy, seed):
    n = _rnoise(max(2, W // sx), max(2, H // sy), seed)
    return n.resize((W, H), BICUBIC)


def _tex(W, H, dark, light, seed, horizontal=True, coarse=40, fine=10):
    """木目や金属の筋模様。seed固定なので毎回同じ模様になる。"""
    W, H = max(2, W), max(2, H)
    if horizontal:
        a, b = _streaks(W, H, coarse, 1, seed), _streaks(W, H, fine, 1, seed + 1)
    else:
        a, b = _streaks(W, H, 1, coarse, seed), _streaks(W, H, 1, fine, seed + 1)
    g = ImageOps.autocontrast(Image.blend(a, b, 0.4), cutoff=1)
    return ImageOps.colorize(g, black=tuple(dark), white=tuple(light)).convert("RGBA")


def _cloth(W, H, base, seed):
    W, H = max(2, W), max(2, H)
    a, b = _streaks(W, H, 3, 1, seed), _streaks(W, H, 1, 3, seed + 1)
    g = ImageOps.autocontrast(Image.blend(a, b, 0.5), cutoff=2)
    img = ImageOps.colorize(g, black=shade(base, 0.86), white=shade(base, 1.10)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for x in range(0, W, 3):
        d.line([(x, 0), (x, H)], fill=(0, 0, 0, 18))
    for y in range(0, H, 3):
        d.line([(0, y), (W, y)], fill=(255, 255, 255, 12))
    return Image.alpha_composite(img, ov)


def _grad_v(W, H):
    return Image.linear_gradient("L").resize((max(2, W), max(2, H)), BICUBIC)


def _grad_diag(W, H):
    gv = _grad_v(W, H)
    gh = Image.linear_gradient("L").rotate(90, expand=True).resize((max(2, W), max(2, H)), BICUBIC)
    return ImageChops.add(gv, gh, scale=2)


def _solid(W, H, rgb, a=255):
    return Image.new("RGBA", (W, H), tuple(rgb) + (a,))


# ---- 布袋(斜め上から。ひもは布に通した破線) ------------------------------------
_BAG_SS = 3


def _bag_dims(ref):
    m = max(2, int(ref * 0.03))
    gb = max(8, int(ref * 0.10))      # 口まわりの布の帯の太さ
    wall = max(8, int(ref * 0.12))    # 手前に見える袋の側面
    rt = max(2, int(ref * 0.032))     # ひもの太さ
    return m, gb, wall, rt


def _rr_path(x0, y0, x1, y1, r, step):
    pts = []
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)

    def line(ax, ay, bx, by):
        n = max(1, int(math.hypot(bx - ax, by - ay) / step))
        for i in range(n):
            pts.append((ax + (bx - ax) * i / n, ay + (by - ay) * i / n))

    def arc(cx, cy, a0, a1):
        n = max(3, int(abs(a1 - a0) * r / step))
        for i in range(n):
            a = a0 + (a1 - a0) * i / n
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    line(x0 + r, y0, x1 - r, y0)
    arc(x1 - r, y0 + r, -math.pi / 2, 0)
    line(x1, y0 + r, x1, y1 - r)
    arc(x1 - r, y1 - r, 0, math.pi / 2)
    line(x1 - r, y1, x0 + r, y1)
    arc(x0 + r, y1 - r, math.pi / 2, math.pi)
    line(x0, y1 - r, x0, y0 + r)
    arc(x0 + r, y0 + r, math.pi, 1.5 * math.pi)
    return pts


def _rr_mask(Wd, Hd, box, r):
    m = Image.new("L", (Wd, Hd), 0)
    ImageDraw.Draw(m).rounded_rectangle(tuple(int(v) for v in box), radius=int(r), fill=255)
    return m


def _premul_down(im, size):
    return im.convert("RGBa").resize(size, LANCZOS).convert("RGBA")


# ---- 追加スキン(宝箱・段ボール箱・紙袋)と、口のひだを作り直した布袋 ----------------------
_K = 3   # 作画の拡大率(縮小して滑らかにする)


KR, KR_D, KR_L = (204, 158, 102), (160, 116, 66), (224, 186, 134)      # 段ボール


PK, PK_D, PK_L = (206, 160, 104), (150, 108, 62), (228, 192, 142)      # 紙袋


def _l3(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _vgrad(w, h, c0, c1):
    g = Image.linear_gradient("L").resize((max(2, w), max(2, h)), BICUBIC)
    return Image.composite(_solid(max(2, w), max(2, h), c1), _solid(max(2, w), max(2, h), c0), g)


def _thr(mask):
    return mask.point(lambda x: 255 if x >= 128 else 0)


def _union_mask(*layers):
    out = None
    for ly in layers:
        if ly is None:
            continue
        a = _thr(ly.getchannel("A"))
        out = a if out is None else ImageChops.lighter(out, a)
    return out


class _Cv:
    """拡大して描くための小さな道具。座標は縮小後のピクセル単位で渡す。"""

    def __init__(self, W, H):
        self.W, self.H, self.k = W, H, _K
        self.im = Image.new("RGBA", (W * _K, H * _K), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def _p(self, pts):
        return [(x * self.k, y * self.k) for x, y in pts]

    def _draw(self, fn, *cols):
        """半透明の色は、下の絵とまぜて描く(ImageDrawは上書きしてしまうため)。"""
        if any(c is not None and len(c) == 4 and c[3] < 255 for c in cols):
            lay = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
            fn(ImageDraw.Draw(lay))
            self.im.alpha_composite(lay)
        else:
            fn(self.d)

    def poly(self, pts, fill, outline=None, width=1):
        P = self._p(pts)

        def go(dr):
            dr.polygon(P, fill=fill)
            if outline:
                dr.line(P + [P[0]], fill=outline, width=max(1, int(width * self.k)), joint="curve")
        self._draw(go, fill, outline)

    def line(self, pts, fill, width=1):
        P = self._p(pts)
        self._draw(lambda dr: dr.line(P, fill=fill, width=max(1, int(width * self.k)), joint="curve"), fill)

    def rect(self, box, fill=None, outline=None, width=1):
        bx = [v * self.k for v in box]
        self._draw(lambda dr: dr.rectangle(bx, fill=fill, outline=outline, width=max(1, int(width * self.k))), fill, outline)

    def rrect(self, box, r, fill=None, outline=None, width=1):
        bx = [v * self.k for v in box]
        self._draw(lambda dr: dr.rounded_rectangle(bx, radius=r * self.k, fill=fill, outline=outline,
                                                   width=max(1, int(width * self.k))), fill, outline)

    def ellipse(self, box, fill=None, outline=None, width=1):
        bx = [v * self.k for v in box]
        self._draw(lambda dr: dr.ellipse(bx, fill=fill, outline=outline, width=max(1, int(width * self.k))), fill, outline)

    def mask_poly(self, pts):
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).polygon(self._p(pts), fill=255)
        return m

    def mask_rrect(self, box, r):
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([v * self.k for v in box], radius=r * self.k, fill=255)
        return m

    def mask_rect(self, box):
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).rectangle([v * self.k for v in box], fill=255)
        return m

    def gmask(self, mask, c0, c1, box):
        """maskの形に、boxの高さで上から下へ c0→c1 の濃淡を塗る。"""
        k = self.k
        x0, y0, x1, y1 = [int(v * k) for v in box]
        lay = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        lay.paste(_vgrad(x1 - x0, y1 - y0, c0, c1), (x0, y0))
        lay.putalpha(ImageChops.multiply(lay.getchannel("A"), mask))
        self.im.alpha_composite(lay)

    def gpoly(self, pts, c0, c1):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        self.gmask(self.mask_poly(pts), c0, c1, (min(xs), min(ys), max(xs), max(ys) + 1))

    def tint(self, mask, rgba):
        lay = Image.new("RGBA", self.im.size, tuple(rgba[:3]) + (0,))
        lay.putalpha(mask.point(lambda x: int(x * rgba[3] / 255.0)))
        self.im.alpha_composite(lay)

    def shadow(self, pts, alpha, blur):
        lay = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).polygon(self._p(pts), fill=(0, 0, 0, alpha))
        self.im.alpha_composite(lay.filter(ImageFilter.GaussianBlur(blur * self.k)))

    def done(self):
        return _premul_down(self.im, (self.W, self.H))


def _skin_dict(back, front, clip, box, acc, badge_bg, nobadge=False):
    return dict(mask=_union_mask(back, front), back=back, fx=None, front=front, clip=clip, ring=None, ring_k=3,
                accent=acc, badge=(acc, badge_bg), box=box, nobadge=nobadge)
