"""段ボール箱。"""
from ..common import LANCZOS, hex_rgb
from .paint import KR, _Cv, _skin_dict, _thr


# ---------------- 段ボール箱 ----------------
# 閉じた状態で開いている右・下の蓋の角度: (外側の辺の両端が、箱に接する辺からずれる量。出幅を1とした割合。+は下/右)
CARTON_RB = {"R": (1.5, 0.9, 1.6), "B": (1.5, 0.9, 1.6)}


KR_OL = (96, 58, 28)      # 段ボールの輪郭線(参考画像の濃い茶)


def _carton_p(ref):
    return max(10, int(ref * 0.22)) + 10


def _carton_walls(B, ox0, oy0, ox1, oy1, wl, oblique=False):
    """開口の内側: 壁(台形)と底。上の壁がいちばん暗く、手前の壁がいちばん明るい。
    oblique=True は少し斜めから見た形: 奥の2枚(上・左)の内側だけが見え、手前の2枚(右・下)は底の一部を隠す。"""
    if oblique:
        fl = (ox0 + wl, oy0 + wl, ox1, oy1)
        polys = {"T": [(ox0, oy0), (ox1, oy0), (ox1, fl[1]), (fl[0], fl[1])],
                 "L": [(ox0, oy0), (fl[0], fl[1]), (fl[0], oy1), (ox0, oy1)]}
    else:
        fl = (ox0 + wl, oy0 + wl, ox1 - wl, oy1 - wl)
        polys = {"T": [(ox0, oy0), (ox1, oy0), (fl[2], fl[1]), (fl[0], fl[1])],
                 "L": [(ox0, oy0), (fl[0], fl[1]), (fl[0], fl[3]), (ox0, oy1)],
                 "R": [(ox1, oy0), (ox1, oy1), (fl[2], fl[3]), (fl[2], fl[1])],
                 "B": [(ox0, oy1), (fl[0], fl[3]), (fl[2], fl[3]), (ox1, oy1)]}
    cols = {"T": (150, 104, 58), "L": (166, 118, 68), "R": (160, 112, 64), "B": (190, 142, 88)}
    for k_, pl in polys.items():
        B.poly(pl, cols[k_] + (255,), KR_OL + (255,), 1)
    # 底: 日陰の濃さの一色。参考画像のように中央で上下に分かれ、継ぎ目の真ん中に小さな留め具がある
    FLOOR = (146, 102, 58, 255)
    h_ = fl[3] - fl[1]
    g_ = max(1.5, min(h_ * 0.03, 5.0))
    ym = (fl[1] + fl[3]) / 2.0
    B.rect(fl, (120, 84, 48, 255), KR_OL + (255,), 1)
    B.rect((fl[0], fl[1], fl[2], ym - g_), FLOOR, KR_OL + (255,), 1)
    B.rect((fl[0], ym + g_, fl[2], fl[3]), FLOOR, KR_OL + (255,), 1)
    cx_, tw_ = (fl[0] + fl[2]) / 2.0, max(5.0, (fl[2] - fl[0]) * 0.10)
    B.rect((cx_ - tw_ / 2, ym - g_, cx_ + tw_ / 2, ym + g_), FLOOR, KR_OL + (255,), 1)
    return fl


def _skin_carton(W, H, ref, v, seed, fill, kind, opt=None):
    acc = hex_rgb(v["accent"])
    if kind == "panel":
        # 参考: 4枚の蓋が外へ倒れ、内側の壁が台形に見える。蓋は先端がやや広がる
        B = _Cv(W, H)
        p = _carton_p(ref)
        mg, lip = max(5, int(p * 0.58)), max(4, int(p * 0.42))
        X0, Y0, X1, Y1 = mg, mg, W - mg, H - mg
        fa = max(2.0, mg * 0.50)             # 外側の辺は、箱に接する辺より短い(先が細い台形)
        # 光は左上から。上・左の蓋は明るく、右・下の蓋は直接は当たらず暗い
        flaps = [("L", [(X0, Y0), (X0, Y1), (2, Y1 - fa), (2, Y0 + fa)], (238, 198, 140)),
                 ("R", [(X1, Y0), (X1, Y1), (W - 2, Y1 - fa), (W - 2, Y0 + fa)], (178, 130, 80)),
                 ("T", [(X0, Y0), (X1, Y0), (X1 - fa, 2), (X0 + fa, 2)], (246, 208, 152)),
                 ("B", [(X0, Y1), (X1, Y1), (X1 - fa, H - 2), (X0 + fa, H - 2)], (166, 120, 72))]
        for nm, pl, col in flaps:
            B.poly(pl, col + (255,), KR_OL + (255,), 1)
            (xa, ya), (xb, yb) = pl[3], pl[2]
            if nm in ("R", "B"):
                continue
            if nm in ("T", "B"):
                B.line([(xa + 2, ya + (2 if nm == "T" else -2)), (xb - 2, yb + (2 if nm == "T" else -2))], (255, 236, 196, 150), 1)
            else:
                B.line([(xa + (2 if nm == "L" else -2), ya + 2), (xb + (2 if nm == "L" else -2), yb - 2)], (255, 236, 196, 150), 1)
        _carton_walls(B, X0, Y0, X1, Y1, lip)
        back = B.done()
        d = _skin_dict(back, None, None, None, acc, (128, 90, 50))
        d["mask"] = _thr(back.getchannel("A"))
        return d
    n = 2
    if opt:
        n = max(0, min(4, int(opt.get("carton_flaps", 2))))
    dx, dy, mg = int(W * 0.09), int(H * 0.09), 7
    ex_r, ex_b = CARTON_RB["R"][2], CARTON_RB["B"][2]      # 開いた蓋の出幅(面の奥行きを1とした割合)
    X0, Y0 = mg, mg                                        # 上・左の開いた蓋の出幅は同じ(細い)
    X1, Y1 = W - mg - int(dx * max(1.0, ex_r)), H - mg - int(dy * max(1.0, ex_b))
    wall = 0                              # 閉じた状態では、箱の縁(開口の枠)は描かない
    ox0, oy0, ox1, oy1 = X0 + wall, Y0 + wall, X1 - wall, Y1 - wall
    horiz = (ox1 - ox0) >= (oy1 - oy0)
    Sd = min(ox1 - ox0, oy1 - oy0)
    fd = Sd / 2.0 + 6
    order = ["L", "T", "R", "B"]
    closed = order[:n]
    if n == 3:
        closed = ["L", "T", "R"]
    B, F = _Cv(W, H), _Cv(W, H)
    # 右と下の壁(斜めから見えている外側の面)
    B.poly([(X1, Y0), (X1 + dx, Y0 + dy), (X1 + dx, Y1 + dy), (X1, Y1)], (140, 98, 56, 255), KR_OL + (255,), 1)
    B.poly([(X0, Y1), (X1, Y1), (X1 + dx, Y1 + dy), (X0 + dx, Y1 + dy)], (132, 92, 52, 255), KR_OL + (255,), 1)
    # 開いている蓋は、外側の辺が箱に接する辺より短い台形。光は左上から: 上・左は明るく、右・下は暗い
    ofa = max(5, int(mg * 1.1))
    wl_ = X0 - 1                         # 左の蓋の出幅
    k2_, sh_ = dx * 0.30, dx * 0.40
    outer = {"T": ([(X0, Y0), (X1, Y0), (X1 - ofa, 1), (X0 + ofa, 1)], (246, 208, 152)),
             # 左右の蓋は、指示画像の角度に合わせる: 外へ向かって下がり、上の辺はやや急、下の辺はやや緩い
             "L": ([(X0, Y0), (X0, Y1), (1, min(H - 1, Y1 + wl_ * 0.86)), (1, Y0 + wl_ * 1.1)], (238, 198, 140)),
             "R": ([(X1, Y0), (X1, Y1), (X1 + dx * ex_r, min(H - 1, Y1 + dx * CARTON_RB["R"][1])),
                    (X1 + dx * ex_r, max(1, Y0 + dx * CARTON_RB["R"][0]))], (190, 142, 88)),
             "B": ([(X0, Y1), (X1, Y1), (min(W - 1, X1 + dy * CARTON_RB["B"][1]), Y1 + dy * ex_b),
                    (max(1, X0 + dy * CARTON_RB["B"][0]), Y1 + dy * ex_b)], (176, 130, 80))}
    for s_ in order:
        if s_ not in closed:
            B.poly(outer[s_][0], outer[s_][1] + (255,), KR_OL + (255,), 1)
    B.rrect((X0, Y0, X1, Y1), 2, fill=KR + (255,), outline=KR_OL + (255,), width=1)
    wl = max(5, int(Sd * 0.13))
    fl = _carton_walls(B, ox0, oy0, ox1, oy1, wl, oblique=True)
    clip = _thr(B.mask_rect((ox0, oy0, ox1, oy1)).resize((W, H), LANCZOS))
    F.rect((ox0, oy0, ox1, oy0 + 3), (0, 0, 0, 70))
    F.rect((ox0, oy0, ox0 + 3, oy1), (0, 0, 0, 50))
    half = n in (1, 2, 3)                 # 1〜3枚のとき、左右の蓋は半分の大きさ(内側が見える)
    fw = fd * 0.85 if half else fd
    boxes = {"L": (X0, Y0, X0 + fw, Y1), "R": (X1 - fw, Y0, X1, Y1), "T": (X0, Y0, X1, Y0 + fd), "B": (X0, Y1 - fd, X1, Y1)}
    minor = ("L", "R") if horiz else ("T", "B")

    def flap(nm):
        x0, y0, x1, y1 = boxes[nm]
        # 影は、左上からの光で上・左の蓋の内側(右・下)にだけ落とす。右と下の側面には落とさない
        if nm == "T":
            F.shadow([(x0 + 3, y1), (x1 - 4, y1), (x1 - 4, y1 + 3), (x0 + 3, y1 + 3)], 80, 2)
        elif nm == "L":
            F.shadow([(x1, y0 + 3), (x1 + 3, y0 + 3), (x1 + 3, y1 - 4), (x1, y1 - 4)], 80, 2)
        col = (196, 152, 98) if nm in minor else (214, 170, 114)
        F.rect((x0, y0, x1, y1), col + (255,), KR_OL + (255,), 1)
        if nm == "T" and (x1 - x0) > 60 and (y1 - y0) > 22:      # 送り状のシール
            sx, sy = x0 + (x1 - x0) * 0.12, y0 + (y1 - y0) * 0.22
            sw, sh = min(34, (x1 - x0) * 0.2), min(16, (y1 - y0) * 0.38)
            F.rrect((sx, sy, sx + sw, sy + sh), 2, fill=(250, 248, 240, 255), outline=KR_OL + (255,), width=1)
            for kk in (0.3, 0.62):
                F.line([(sx + 3, sy + sh * kk), (sx + sw - 3, sy + sh * kk)], (90, 70, 50, 255), 1)
    for nm in closed:
        if nm in minor:
            flap(nm)
    for nm in closed:
        if nm not in minor:
            flap(nm)
    if n == 4:
        if horiz:
            F.rect((X0 - 2, (Y0 + Y1) / 2 - 4, X1 + 2, (Y0 + Y1) / 2 + 4), (236, 214, 150, 235), (190, 160, 90, 255), 1)
        else:
            F.rect(((X0 + X1) / 2 - 4, Y0 - 2, (X0 + X1) / 2 + 4, Y1 + 2), (236, 214, 150, 235), (190, 160, 90, 255), 1)
    F.rrect((X0, Y0, X1, Y1), 2, outline=KR_OL + (255,), width=1)
    back, front = B.done(), F.done()
    # アイコンは底(奥の壁の分だけ右下へずれる)に並ぶので、右と下は手前の壁に少し隠れる
    return _skin_dict(back, front, clip, (fl[0] + 2, fl[1] + 2, fl[2] + wl * 0.8, fl[3] + wl * 0.8), acc, (128, 90, 50))
