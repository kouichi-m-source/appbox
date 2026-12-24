"""閉じた状態と開いた状態の画像を組み立てる。"""
import random

from PIL import Image, ImageChops, ImageDraw

from ..common import BICUBIC, KEY_RGB, LANCZOS, MIN_S, get_font
from ..icons import get_icon
from .defs import USER_SKINS, _SKIN_BUILDERS, get_variant
from .layout import layout_fan, layout_grid, layout_pile
from .paint import _blit, _premul_down, _ring, _shadow_of
from .basic import _skin_line, _skin_simple, _skin_tin, _skin_wood, skin_insets
from .crystal import _skin_ice
from .chest import _skin_chest
from .carton import _skin_carton
from .pbag import _skin_pbag
from .bag import _skin_bag
from .user import _apply_addons


_SKIN_BUILDERS.update({"simple": _skin_simple, "line": _skin_line, "wood": _skin_wood,
                  "tin": _skin_tin, "ice": _skin_ice, "bag": _skin_bag,
                  "chest": _skin_chest, "carton": _skin_carton, "pbag": _skin_pbag})


_OPT_SKINS = ("carton", "pbag")      # 閉じた状態に、スキン別の設定(蓋の枚数・口の見え方)が効く


_SKIN_CACHE = {}


def build_skin(skin, variant, W, H, ref, seed, fill, kind, opt=None):
    o = opt or {}
    okey = (tuple(sorted((o.get("opts") or {}).items())), int(o.get("carton_flaps", 2)), bool(o.get("pbag_visible", True)))
    key = (skin, variant, W, H, ref, seed, bool(fill), kind, okey)
    sk = _SKIN_CACHE.get(key)
    if sk is None:
        if len(_SKIN_CACHE) > 24:
            _SKIN_CACHE.clear()
        bld = _SKIN_BUILDERS.get(skin, _skin_simple)
        if skin in ("simple", "line", "chest", "carton", "pbag", "bag") or skin in USER_SKINS:
            sk = bld(W, H, ref, get_variant(skin, variant), seed, fill, kind, opt)
        else:
            sk = bld(W, H, ref, get_variant(skin, variant), seed, fill, kind)
        sk = _apply_addons(skin, sk, kind, W, H, opt)
        _SKIN_CACHE[key] = sk
    return sk


def _compose(layer, sk, hover):
    """RGBA画像を、角を透明化用のKEY色で囲んだRGB画像にする。"""
    W, H = layer.size
    a = layer.getchannel("A").point(lambda x: 255 if x >= 128 else 0)
    out = Image.new("RGB", (W, H), KEY_RGB)
    out.paste(layer.convert("RGB"), (0, 0), ImageChops.multiply(sk["mask"], a))
    if hover or sk["ring"] is not None:
        col = sk["accent"] if hover else sk["ring"]
        out.paste(Image.new("RGB", (W, H), col), (0, 0), _ring(sk["mask"], sk["ring_k"] + (2 if hover else 0)))
    return out


def _glass_overlay(W, H, box, ref):
    """木箱・缶箱のガラス蓋。中身(アイコン)の上に、反射と薄い曇りを重ねる。クリックには影響しない。"""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w < 8 or h < 8:
        return None
    ss = 2
    Wd, Hd = W * ss, H * ss
    X0, Y0, X1, Y1 = x0 * ss, y0 * ss, x1 * ss, y1 * ss
    ov = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    ImageDraw.Draw(ov).rectangle((X0, Y0, X1, Y1), fill=(255, 255, 255, 20))
    g = Image.linear_gradient("L").resize((X1 - X0, Y1 - Y0), BICUBIC).point(lambda v: int(max(0, 70 * (1 - v / 115.0))))
    top = Image.new("RGBA", (X1 - X0, Y1 - Y0), (255, 255, 255, 255))
    top.putalpha(g)
    ov.alpha_composite(top, (X0, Y0))
    bands = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bands)
    bd.polygon([(X0 + .10 * (X1 - X0), Y1), (X0 + .30 * (X1 - X0), Y1), (X0 + .64 * (X1 - X0), Y0),
                (X0 + .44 * (X1 - X0), Y0)], fill=(255, 255, 255, 46))
    bd.polygon([(X0 + .35 * (X1 - X0), Y1), (X0 + .41 * (X1 - X0), Y1), (X0 + .75 * (X1 - X0), Y0),
                (X0 + .69 * (X1 - X0), Y0)], fill=(255, 255, 255, 30))
    ov = Image.alpha_composite(ov, bands)
    ld = ImageDraw.Draw(ov)
    lw = max(1, ss)
    ld.line([(X0, Y0), (X1, Y0)], fill=(255, 255, 255, 130), width=lw * 2)
    ld.line([(X0, Y0), (X0, Y1)], fill=(255, 255, 255, 90), width=lw * 2)
    ld.line([(X0, Y1), (X1, Y1)], fill=(0, 0, 0, 70), width=lw * 2)
    ld.line([(X1, Y0), (X1, Y1)], fill=(0, 0, 0, 50), width=lw * 2)
    mask = Image.new("L", (Wd, Hd), 0)
    ImageDraw.Draw(mask).rounded_rectangle((X0, Y0, X1, Y1), radius=int(max(2, ref * 0.03) * ss), fill=255)
    ov.putalpha(ImageChops.multiply(ov.getchannel("A"), mask))
    return _premul_down(ov, (W, H))


def render_closed(paths, W, H, style, skin, variant, seed, fill=False, icon_fn=get_icon, glass=False, opts=None):
    """閉じた状態の画像を作る。(通常, ホバー)のRGB画像を返す。蓋はなく、中身は見えたまま。"""
    ref = min(W, H)
    sk = build_skin(skin, variant, W, H, ref, seed, fill, "closed", opts)
    l, t, r, b = skin_insets(skin, ref)
    if sk.get("box"):
        l, t = int(sk["box"][0]), int(sk["box"][1])
        r, b = W - int(sk["box"][2]), H - int(sk["box"][3])
    iw, ih = max(MIN_S, W - l - r), max(MIN_S, H - t - b)
    layer = sk["back"].copy()
    content = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    n = len(paths)
    hidden = 0
    if n == 0:
        d = ImageDraw.Draw(content)
        cx, cy, L = l + iw // 2, t + ih // 2, max(4, int(min(iw, ih) * 0.22))
        col = sk["accent"] + (255,)
        d.line([(cx - L, cy), (cx + L, cy)], fill=col, width=3)
        d.line([(cx, cy - L), (cx, cy + L)], fill=col, width=3)
    else:
        if style == "fan":
            places, hidden = layout_fan(n, iw, ih)
        elif style == "pile":
            places, hidden = layout_pile(n, iw, ih, random.Random(seed))
        else:
            places, hidden = layout_grid(n, iw, ih)
        shadow = style in ("fan", "pile")
        for (k, cx, cy, s, rot) in places:
            ic = icon_fn(paths[k]).resize((s, s), LANCZOS)
            if rot:
                ic = ic.rotate(rot, resample=BICUBIC, expand=True)
            px = int(round(l + cx - ic.width / 2.0))
            py = int(round(t + cy - ic.height / 2.0))
            if shadow:
                sh, sp_ = _shadow_of(ic)
                _blit(content, sh, px - sp_, py - sp_ + max(1, int(s * 0.04)))
            _blit(content, ic, px, py)
    if sk["clip"] is not None:
        content.putalpha(ImageChops.multiply(content.getchannel("A"), sk["clip"]))
    layer = Image.alpha_composite(layer, content)
    if sk["fx"] is not None:
        layer = Image.alpha_composite(layer, sk["fx"])
    if sk["front"] is not None:
        layer = Image.alpha_composite(layer, sk["front"])
    if glass and skin in ("wood", "tin"):
        gl = _glass_overlay(W, H, (l, t, W - r, H - b), ref)
        if gl is not None:
            layer = Image.alpha_composite(layer, gl)
    if hidden > 0 and not sk.get("nobadge"):
        d = ImageDraw.Draw(layer)
        f = get_font(11)
        txt = "+%d" % hidden
        bb = d.textbbox((0, 0), txt, font=f)
        tw, thh = bb[2] - bb[0], bb[3] - bb[1]
        bw_, bh_ = tw + 10, thh + 8
        x1, y1 = W - r - 1, H - b - 1
        if sk.get("badge_bottom"):
            x1, y1 = (W + bw_) // 2, H - sk["badge_bottom"]
        d.rounded_rectangle((x1 - bw_, y1 - bh_, x1, y1), radius=bh_ // 2, fill=sk["badge"][0] + (255,))
        d.text((x1 - bw_ + 5 - bb[0], y1 - bh_ + 4 - bb[1]), txt, font=f, fill=sk["badge"][1] + (255,))
    return _compose(layer, sk, False), _compose(layer, sk, True)


def render_panel_bg(skin, variant, W, H, ref, seed, fill, opts=None):
    """開いた一覧の背景(枠つき)。ラインは、内側を塗る設定のときだけ塗る(塗らなくても下の受け皿でクリックできる)。"""
    sk = build_skin(skin, variant, W, H, ref, seed, fill, "panel", opts)
    layer = sk["back"].copy()
    if sk["front"] is not None:
        layer = Image.alpha_composite(layer, sk["front"])
    return _compose(layer, sk, False)


def plus_tile_image(size, accent, fill):
    ss = 4
    big = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    m = int(size * 0.1) * ss
    d.rounded_rectangle((m, m, size * ss - m, size * ss - m), radius=int(size * 0.2) * ss,
                        outline=accent + (255,), width=2 * ss)
    c = size * ss // 2
    L = int(size * 0.2) * ss
    d.line([(c - L, c), (c + L, c)], fill=accent + (255,), width=3 * ss)
    d.line([(c, c - L), (c, c + L)], fill=accent + (255,), width=3 * ss)
    return big.resize((size, size), LANCZOS)
