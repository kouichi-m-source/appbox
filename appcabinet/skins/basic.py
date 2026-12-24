"""シンプル・ライン・木箱・缶箱。"""
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from ..common import LANCZOS, hex_rgb, shade
from .defs import USER_SKINS
from .paint import _bag_dims, _grad_v, _plate, _round_mask, _solid, _tex
from .carton import _carton_p


def _bag_geom(ref):
    rh = max(5, min(14, int(ref * 0.08)))
    m = max(6, min(16, int(ref * 0.09)))
    rt = max(3, min(6, int(ref * 0.055)))
    rope_cy = rh + max(5, int(ref * 0.09))
    return dict(rh=rh, m=m, rt=rt, rope_cy=rope_cy, in_top=rope_cy + rt // 2 + 3,
                R=max(10, min(44, int(ref * 0.26))))


def skin_insets(skin, ref, extra=0):
    """中身を置く範囲の余白(左, 上, 右, 下)。refは閉じた状態なら短辺、一覧なら1マスの大きさ。"""
    if skin in USER_SKINS:
        a = USER_SKINS[skin]["panel_inset"]
        return tuple(int(ref * x) + extra for x in a)
    if skin in ("simple", "line"):
        p = max(4, int(ref * 0.05)) + extra
        return p, p, p, p
    if skin == "wood":
        p = max(6, int(ref * 0.085)) + 2 + extra
        return p, p, p, p
    if skin == "tin":
        p = max(5, int(ref * 0.075)) + 2 + extra
        return p, p, p, p
    if skin == "ice":
        p = max(10, int(ref * 0.16)) + extra
        return p, p, p, p
    if skin == "chest":
        p = max(8, int(ref * 0.10)) + extra
        return p, p, p, p
    if skin == "carton":
        p = _carton_p(ref) - 10 + extra
        return p, p, p, p
    if skin == "pbag":
        p = max(8, int(ref * 0.14)) + extra
        return p, max(6, int(ref * 0.08)) + extra, p, p
    m, gb, wall, rt = _bag_dims(ref)
    q = m + gb + 3 + extra
    return q, q, q, m + wall + gb + 3 + extra


def _shape_mask(W, H, ref, shape):
    """形(丸み・丸・四角)のマスク。丸は箱いっぱいの楕円。"""
    if shape == "四角":
        return Image.new("L", (W, H), 255)
    if shape == "丸":
        ss = 4
        m = Image.new("L", (W * ss, H * ss), 0)
        ImageDraw.Draw(m).ellipse((0, 0, W * ss - 1, H * ss - 1), fill=255)
        return m.resize((W, H), LANCZOS).point(lambda x: 255 if x >= 128 else 0)
    return _round_mask(W, H, max(10, int(ref * 0.2)))


def _shaped(sk, W, H, ref, kind, opt):
    """閉じた状態の形を反映する。丸は、縁より外にはみ出すアイコンを表示しない。開いた状態は変えない。"""
    shape = ((opt or {}).get("opts") or {}).get("形")
    if kind != "closed" or shape not in ("丸", "四角"):
        return sk
    sk["mask"] = _shape_mask(W, H, ref, shape)
    if shape == "丸":
        p = max(4, int(ref * 0.05))
        clip = Image.new("L", (W, H), 0)
        clip.paste(_shape_mask(W - 2 * p, H - 2 * p, ref, shape), (p, p))
        sk["clip"] = clip
        sk["badge_bottom"] = p + 1      # 隠れた件数「+N」は、角ではなく下の中央に出す
    return sk


def _skin_simple(W, H, ref, v, seed, fill, kind, opt=None):
    plate = hex_rgb(v["plate"])
    return _shaped(dict(mask=_shape_mask(W, H, ref, "丸み"), back=_plate(W, H, plate),
                        fx=None, front=None, clip=None, ring=hex_rgb(v["edge"]), ring_k=3,
                        accent=hex_rgb(v["accent"]), badge=(hex_rgb(v["accent"]), plate)),
                   W, H, ref, kind, opt)


def _skin_line(W, H, ref, v, seed, fill, kind, opt=None):
    plate = hex_rgb(v["plate"])
    back = _plate(W, H, plate) if fill else Image.new("RGBA", (W, H), (0, 0, 0, 0))
    acc = hex_rgb(v["accent"])
    return _shaped(dict(mask=_shape_mask(W, H, ref, "丸み"), back=back, fx=None, front=None,
                        clip=None, ring=acc, ring_k=5, accent=acc, badge=(acc, plate)),
                   W, H, ref, kind, opt)


def _skin_wood(W, H, ref, v, seed, fill, kind):
    t = max(6, int(ref * 0.085))
    r = max(3, int(ref * 0.04))
    rd, rl = hex_rgb(v["rim"][0]), hex_rgb(v["rim"][1])
    fd, fl = hex_rgb(v["floor"][0]), hex_rgb(v["floor"][1])
    mask = _round_mask(W, H, r)
    back = _solid(W, H, rd)
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    d.polygon([(0, 0), (W, 0), (W - t, t), (t, t)], fill=255)
    d.polygon([(0, H), (W, H), (W - t, H - t), (t, H - t)], fill=255)
    back.paste(_tex(W, H, rd, rl, seed, True), (0, 0), m)
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    d.polygon([(0, 0), (t, t), (t, H - t), (0, H)], fill=255)
    d.polygon([(W, 0), (W - t, t), (W - t, H - t), (W, H)], fill=255)
    back.paste(_tex(W, H, rd, rl, seed + 5, False), (0, 0), m)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    seam = shade(rd, 0.55) + (255,)
    for (x0, y0, x1, y1) in ((0, 0, t, t), (W - 1, 0, W - 1 - t, t), (0, H - 1, t, H - 1 - t),
                             (W - 1, H - 1, W - 1 - t, H - 1 - t)):
        d.line([(x0, y0), (x1, y1)], fill=seam, width=1)
    d.line([(0, 0), (W, 0)], fill=(255, 255, 255, 80))
    d.line([(0, 0), (0, H)], fill=(255, 255, 255, 60))
    d.line([(0, H - 1), (W, H - 1)], fill=(0, 0, 0, 90))
    d.line([(W - 1, 0), (W - 1, H)], fill=(0, 0, 0, 80))
    back = Image.alpha_composite(back, ov)
    fw, fh = W - 2 * t, H - 2 * t
    clip = Image.new("L", (W, H), 0)
    if fw >= 4 and fh >= 4:
        fimg = _tex(fw, fh, fd, fl, seed + 9, True)
        fov = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        fd_ = ImageDraw.Draw(fov)
        rng = random.Random(seed + 3)
        step = max(14, int(ref * 0.40))
        yy = 0
        while yy < fh:
            a = rng.randint(-16, 16)
            fd_.rectangle((0, yy, fw, min(fh, yy + step)), fill=(255, 255, 255, a) if a > 0 else (0, 0, 0, -a))
            yy += step
        y = step
        while y < fh:
            fd_.line([(0, y), (fw, y)], fill=shade(fd, 0.45) + (255,), width=1)
            fd_.line([(0, y + 1), (fw, y + 1)], fill=(255, 255, 255, 40), width=1)
            y += step
        back.paste(Image.alpha_composite(fimg, fov), (t, t))
        ImageDraw.Draw(clip).rectangle((t, t, W - t - 1, H - t - 1), fill=255)
    front = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(front, "RGBA")
    if fw >= 4 and fh >= 4:
        sh_n = max(4, int(t * 0.8))
        for i in range(sh_n):
            a = int(140 * (1 - i / sh_n) ** 2)
            d.line([(t, t + i), (W - t - 1, t + i)], fill=(0, 0, 0, a))
            d.line([(t + i, t), (t + i, H - t - 1)], fill=(0, 0, 0, int(a * 0.8)))
        for i in range(2):
            d.line([(t, H - t - 1 - i), (W - t - 1, H - t - 1 - i)], fill=(255, 255, 255, 30 - i * 12))
        d.rectangle((t - 1, t - 1, W - t, H - t), outline=shade(rd, 0.35) + (255,))
    nr = max(2, int(t * 0.16))
    for (cx, cy) in ((t / 2, t / 2), (W - t / 2, t / 2), (t / 2, H - t / 2), (W - t / 2, H - t / 2)):
        d.ellipse((cx - nr, cy - nr, cx + nr, cy + nr), fill=(70, 62, 58, 255), outline=(30, 26, 24, 255))
        d.point((cx - nr // 2, cy - nr // 2), fill=(210, 210, 210, 255))
    acc = hex_rgb(v["accent"])
    return dict(mask=mask, back=back, fx=None, front=front, clip=clip, ring=None, ring_k=3,
                accent=acc, badge=(acc, shade(fd, 0.4)))


def _skin_tin(W, H, ref, v, seed, fill, kind):
    t = max(5, int(ref * 0.075))
    r = max(6, int(ref * 0.085))
    base = hex_rgb(v["base"])
    mask = _round_mask(W, H, r)
    metal = _tex(W, H, shade(base, 0.80), shade(base, 1.18), seed, True, coarse=70, fine=5)
    g = _grad_v(W, H)
    hi = _solid(W, H, (255, 255, 255), 0)
    hi.putalpha(g.point(lambda x: int((255 - x) * 0.30)))
    lo = _solid(W, H, (0, 0, 0), 0)
    lo.putalpha(g.point(lambda x: int(x * 0.28)))
    back = Image.alpha_composite(Image.alpha_composite(metal, hi), lo)
    fw, fh = W - 2 * t, H - 2 * t
    fr = max(3, r - t + 2)
    clip = Image.new("L", (W, H), 0)
    floormask = Image.new("L", (W, H), 0)
    if fw >= 6 and fh >= 6:
        floor = _tex(fw, fh, shade(base, 0.28), shade(base, 0.50), seed + 3, True, coarse=90, fine=7)
        fm = _round_mask(fw, fh, fr)
        back.paste(floor, (t, t), fm)
        floormask.paste(fm, (t, t))
        if fw > 10 and fh > 10:
            clip.paste(_round_mask(fw - 4, fh - 4, max(2, fr - 2)), (t + 2, t + 2))
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    b0 = max(2, int(t * 0.4))
    d.rounded_rectangle((b0, b0, W - 1 - b0, H - 1 - b0), radius=max(2, r - b0), outline=(255, 255, 255, 140))
    d.rounded_rectangle((b0 + 1, b0 + 1, W - 2 - b0, H - 2 - b0), radius=max(2, r - b0 - 1), outline=(0, 0, 0, 110))
    back = Image.alpha_composite(back, ov)
    core = Image.new("L", (W, H), 0)
    ImageDraw.Draw(core).rounded_rectangle((t + 4, t + 4, W - t - 5, H - t - 5), radius=fr, fill=255)
    core = core.filter(ImageFilter.GaussianBlur(max(2, t * 0.45)))
    sh = ImageChops.multiply(ImageChops.invert(core).point(lambda x: int(x * 0.55)), floormask)
    front = _solid(W, H, (0, 0, 0), 255)
    front.putalpha(sh)
    d = ImageDraw.Draw(front, "RGBA")
    d.line([(r, 2), (W - r, 2)], fill=(255, 255, 255, 120))
    d.line([(r, H - 3), (W - r, H - 3)], fill=(0, 0, 0, 90))
    acc = hex_rgb(v["accent"])
    return dict(mask=mask, back=back, fx=None, front=front, clip=clip, ring=None, ring_k=3,
                accent=acc, badge=(acc, shade(base, 0.3)))
