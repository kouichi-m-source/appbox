"""中のアイコンの並べ方。"""
import math

from ..common import MIN_S


def layout_grid(n, iw, ih):
    """整列: 全部が入る最大のアイコンサイズを探す。戻り値は([(index, cx, cy, s, rot)], 隠れる数)"""
    s, gap, cols, rows = MIN_S, 2, 1, 1
    for s in range(max(MIN_S, int(min(iw, ih))), MIN_S - 1, -1):
        gap = max(2, int(round(s * 0.10)))
        cols = max(1, (iw + gap) // (s + gap))
        rows = max(1, (ih + gap) // (s + gap))
        if cols * rows >= n:
            break
    cap = cols * rows
    m = min(n, cap)
    cu = max(1, min(cols, m))
    ru = int(math.ceil(m / cu))
    bw = cu * s + (cu - 1) * gap
    bh = ru * s + (ru - 1) * gap
    x0 = (iw - bw) / 2.0
    y0 = (ih - bh) / 2.0
    out = []
    for k in range(m):
        r, c = divmod(k, cu)
        out.append((k, x0 + c * (s + gap) + s / 2.0, y0 + r * (s + gap) + s / 2.0, s, 0.0))
    return out, n - m


def layout_fan(n, iw, ih):
    """重ね並べ: 横は半分ずつ重ね、足りなければ縦も重ねて、できるだけ大きく・多く見せる。"""
    found = None
    for s in range(max(MIN_S, int(min(iw, ih))), MIN_S - 1, -1):
        sx = max(1, int(s * 0.5))
        for ovy in (1.0, 0.8, 0.65):
            sy = max(1, int(s * ovy))
            cols = (iw - s) // sx + 1 if iw >= s else 1
            rows = (ih - s) // sy + 1 if ih >= s else 1
            found = (s, sx, sy, cols, rows)
            if cols * rows >= n:
                break
        else:
            continue
        break
    s, sx, sy, cols, rows = found
    cap = cols * rows
    m = min(n, cap)
    cu = max(1, min(cols, m))
    ru = int(math.ceil(m / cu))
    bw = (cu - 1) * sx + s
    bh = (ru - 1) * sy + s
    x0 = (iw - bw) / 2.0
    y0 = (ih - bh) / 2.0
    out = []
    for k in range(m):
        r, c = divmod(k, cu)
        out.append((k, x0 + c * sx + s / 2.0, y0 + r * sy + s / 2.0, s, 0.0))
    return out, n - m


def layout_pile(n, iw, ih, rng):
    """放り込み: 格子の上にばらして置く。位置・向き・重なり順は乱数(seed固定で毎回同じ)。"""
    s, sp, cols, rows = MIN_S, MIN_S * 0.58, 1, 1
    for s in range(max(MIN_S, int(min(iw, ih))), MIN_S - 1, -1):
        sp = s * 0.58
        cols = int((iw - s) // sp) + 1 if iw >= s else 1
        rows = int((ih - s) // sp) + 1 if ih >= s else 1
        if cols * rows >= n:
            break
    if n <= 3:
        s = max(MIN_S, int(s * 0.85))
        sp = s * 0.58
    slots = [(i, j) for j in range(rows) for i in range(cols)]
    rng.shuffle(slots)
    m = min(n, len(slots))
    bw = (cols - 1) * sp + s
    bh = (rows - 1) * sp + s
    x0 = (iw - bw) / 2.0 + s / 2.0
    y0 = (ih - bh) / 2.0 + s / 2.0
    out = []
    for k in range(m):
        i, j = slots[k]
        cx = x0 + i * sp + rng.uniform(-0.2, 0.2) * sp
        cy = y0 + j * sp + rng.uniform(-0.2, 0.2) * sp
        cx = min(max(cx, s * 0.5), iw - s * 0.5)
        cy = min(max(cy, s * 0.5), ih - s * 0.5)
        out.append((k, cx, cy, s, rng.uniform(-35, 35)))
    rng.shuffle(out)  # 重なり順
    return out, n - m
