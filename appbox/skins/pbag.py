"""紙袋。"""
import math

from PIL import Image, ImageChops

from ..common import LANCZOS, hex_rgb, log_exc_once
from .paint import PK, PK_D, PK_L, _Cv, _l3, _skin_dict, _thr


# ---------------- 紙袋 ----------------
def _pb_wave(xa, xb, y, amp, ph=0.0):
    per = max(5, int((xb - xa) / 14.0))
    n = per * 4
    return [(xa + (xb - xa) * i / n, y + amp * math.sin(2 * math.pi * per * i / n + ph)) for i in range(n + 1)]


def _pb_cols(v):
    d = dict(pk=PK, pk_l=PK_L, pk_d=PK_D, in0=(146, 104, 60), in1=(178, 134, 84), fr0=(232, 196, 146), fr1=(204, 158, 102))
    for k_ in list(d):
        try:
            if v and v.get(k_):
                d[k_] = hex_rgb(v[k_])
        except Exception:
            log_exc_once("pbag color " + k_)
    return d


def _pbag_mouth_layers(W, H, x0, x1, yt, yf, yb, dep, amp, crease, c=None):
    c = c or _pb_cols(None)
    PK, PK_D, PK_L = c["pk"], c["pk_d"], c["pk_l"]
    B, F = _Cv(W, H), _Cv(W, H)
    wtop = _pb_wave(x0, x1, yt + amp, amp)
    ym = (yt + yf) / 2.0
    B.gpoly(wtop + [(x1, yb), (x0, yb)], PK_L, PK)                      # 外形(縁そのものが波状に切れている)
    TL, TR = (x0, yt + amp), (x1, yt + amp)
    BL, BR = (x0 + 0.8, yf), (x1 - 0.8, yf)
    AL, AR = (x0 + dep, ym), (x1 - dep, ym)
    hexa = wtop + [AR, BR, BL, AL]
    mouth = B.mask_poly(hexa)
    B.gmask(mouth, c["in0"], c["in1"], (x0, yt, x1, yf))
    for sgn, TC, A, Bp in ((1, TL, AL, BL), (-1, TR, AR, BR)):         # 側面のマチ(くの字)
        B.poly([TC, A, Bp, (TC[0], Bp[1])], PK_D + (110,))
        B.poly([A, Bp, (Bp[0] + sgn * dep * 0.28, Bp[1])], PK_D + (150,))
        B.line([TC, A, Bp], PK_D + (255,), 2)
        B.line([A, (Bp[0] + sgn * dep * 0.28, Bp[1])], PK_D + (255,), 1)
    wf = _pb_wave(x0, x1, yf, amp, math.pi)
    F.gpoly(wf + [(x1, yb), (x0, yb)], c["fr0"], c["fr1"])   # 手前の壁
    edge = _l3(PK_D, (255, 240, 210), 0.25) + (200,)
    F.line(wf, edge, 1)
    F.line(wtop, edge, 1)
    for xx in (x0, x1):
        F.line([(xx, yt + amp), (xx, yb)], PK_D + (255,), 2)
    F.line([(x0, yb), (x1, yb)], PK_D + (255,), 2)
    if crease:
        F.line([(x0, yb - 10), (x1, yb - 10)], PK_D + (110,), 1)
    return B, F, mouth


def _skin_pbag(W, H, ref, v, seed, fill, kind, opt=None):
    acc = hex_rgb(v["accent"])
    c = _pb_cols(v)
    PK, PK_D, PK_L = c["pk"], c["pk_d"], c["pk_l"]
    amp = max(1.6, min(3.0, ref * 0.012))
    if kind == "panel":
        x0, x1 = ref * 0.05, W - ref * 0.05
        yt, yb = ref * 0.03, H - ref * 0.04
        yf = yb - ref * 0.12
        B, F, mouth = _pbag_mouth_layers(W, H, x0, x1, yt, yf, yb, ref * 0.09, amp, False, c)
        back, front = B.done(), F.done()
        d = _skin_dict(back, front, None, None, acc, c['in1'])
        d["mask"] = _thr(ImageChops.lighter(back.getchannel("A"), front.getchannel("A")))
        return d
    visible = True
    if opt is not None:
        visible = bool(opt.get("pbag_visible", True))
    if visible:
        x0, x1 = W * 0.10, W * 0.90
        yt, yb = H * 0.05, H - 5
        yf = yt + (yb - yt) * 0.51
        B, F, mouth = _pbag_mouth_layers(W, H, x0, x1, yt, yf, yb, W * 0.085, amp, True, c)
        back, front = B.done(), F.done()
        clip = _thr(mouth.resize((W, H), LANCZOS))
        # アイコンは袋の下まで続く大きな範囲に並べ、口(clip)からは一部だけが見える
        return _skin_dict(back, front, clip, (x0 + W * 0.08, yt + 4, x1 - W * 0.08, yb - 10), acc, c['in1'])
    # 口を折り返して閉じた、中の見えない袋
    B, F = _Cv(W, H), _Cv(W, H)
    x0, x1 = W * 0.12, W * 0.88
    yb, yt = H - 5, H * 0.24
    B.gpoly([(x0 + 3, yt), (x1 - 3, yt), (x1 + 2, yb), (x0 - 2, yb)], PK_L, PK)
    B.poly([(x1 - 3, yt), (x1 + 2, yb), (x1 - W * 0.12, yb - 4), (x1 - W * 0.10, yt + 6)], PK_D + (90,))
    B.line([(x0 + W * 0.10, yt + 6), (x0 + W * 0.12, yb - 4)], PK_D + (110,), 1)
    B.line([(x0 - 1, yb - 10), (x1 + 1, yb - 10)], PK_D + (120,), 1)
    f1 = [(x0 + 3, yt + 4), (x1 - 3, yt + 4), (x1 - 1, H * 0.10), (x0 + 1, H * 0.10)]
    B.gpoly(f1, c["fr0"], c["fr1"])
    B.line([(x0 + 3, yt + 4), (x1 - 3, yt + 4)], PK_D + (255,), 2)
    B.line([(x0 + 2, H * 0.17), (x1 - 2, H * 0.17)], PK_D + (150,), 1)
    B.line([(x0 + 1, H * 0.10), (x1 - 1, H * 0.10)], PK_D + (255,), 1)
    B.line([(x0 + 3, yt + 4), (x0 + 1, H * 0.10)], PK_D + (255,), 1)
    B.line([(x1 - 3, yt + 4), (x1 - 1, H * 0.10)], PK_D + (255,), 1)
    B.line([(x0, yt), (x0 - 2, yb)], PK_D + (255,), 1)
    B.line([(x1, yt), (x1 + 2, yb)], PK_D + (255,), 1)
    B.line([(x0 - 2, yb), (x1 + 2, yb)], PK_D + (255,), 1)
    back = B.done()
    none = Image.new("L", (W, H), 0)
    return _skin_dict(back, None, none, (x0 + 4, H * 0.30, x1 - 4, yb - 6), acc, c['in1'], nobadge=True)
