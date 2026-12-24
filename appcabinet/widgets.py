"""小さな画面部品と、アプリのアイコン画像。"""
import math
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFilter, ImageTk

from .common import APP_NAME, KEY_HEX, LANCZOS
from .skins.paint import _rr_path


def ask_exe_mode(root, n):
    """.exeを入れるときの選択。'lnk'(ショートカット作成) / 'move'(本体を移動) / None(キャンセル)。"""
    res = {"v": None}
    w = tk.Toplevel(root)
    w.title(APP_NAME)
    w.resizable(False, False)
    try:
        w.attributes("-topmost", True)
    except tk.TclError:
        pass
    ttk.Label(w, justify="left", padding=14, text=(
        "アプリ本体(.exe)が%d個あります。\n\n"
        "ショートカット作成: ショートカットだけを箱に入れます(おすすめ。アプリは壊れません)\n"
        "本体を移動: .exe本体のファイルを、箱の専用フォルダへ移します" % n)).pack()
    bf = ttk.Frame(w, padding=(14, 0, 14, 14))
    bf.pack()

    def done(v):
        res["v"] = v
        w.destroy()
    ttk.Button(bf, text="ショートカット作成", command=lambda: done("lnk")).pack(side="left", padx=4)
    ttk.Button(bf, text="本体を移動", command=lambda: done("move")).pack(side="left", padx=4)
    ttk.Button(bf, text="キャンセル", command=lambda: done(None)).pack(side="left", padx=4)
    w.protocol("WM_DELETE_WINDOW", lambda: done(None))
    w.update_idletasks()
    sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
    w.geometry("+%d+%d" % ((sw - w.winfo_reqwidth()) // 2, (sh - w.winfo_reqheight()) // 3))
    try:
        w.grab_set()
    except tk.TclError:
        pass
    w.wait_window(w)
    return res["v"]


def app_icon_image(size=256):
    S = 4
    N = 512 * S
    k = N / 512.0
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    P = lambda pts: [(x * k, y * k) for x, y in pts]
    T, R, B, L = (256, 120), (448, 215), (256, 310), (64, 215)
    D = 160
    Rb, Bb, Lb = (R[0], R[1] + D), (B[0], B[1] + D), (L[0], L[1] + D)
    # 外側の影
    sh = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon(P([L, B, R, Rb, Bb, Lb]), fill=(0, 0, 0, 90))
    sh = sh.filter(ImageFilter.GaussianBlur(10 * k)).transform((N, N), Image.AFFINE, (1, 0, 0, 0, 1, -14 * k))
    im.alpha_composite(sh)
    d = ImageDraw.Draw(im)
    # 内側(奥の壁と底)
    d.polygon(P([L, T, R, B]), fill=(92, 58, 34, 255))
    d.polygon(P([L, T, (256, 215), (64, 330 - 115 + 0)]), fill=(92, 58, 34, 0))
    # 奥の壁の陰影
    d.polygon(P([L, T, (256, 215)]), fill=(104, 67, 40, 255))
    d.polygon(P([T, R, (256, 215)]), fill=(80, 49, 28, 255))
    d.line(P([L, T, R]), fill=(120, 76, 42, 255), width=int(6 * k), joint="curve")
    # 中のアプリ(タイル)
    def tile(x0, y0, x1, y1, col):
        t = Image.new("RGBA", (N, N), (0, 0, 0, 0))
        td = ImageDraw.Draw(t)
        td.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], radius=22 * k, fill=col + (255,))
        lt = tuple(int(c + (255 - c) * 0.28) for c in col) + (255,)
        td.rounded_rectangle([x0 * k, y0 * k, x1 * k, (y0 + (y1 - y0) * 0.5) * k], radius=22 * k, fill=lt)
        td.rectangle([x0 * k, (y0 + (y1 - y0) * 0.35) * k, x1 * k, (y0 + (y1 - y0) * 0.5) * k], fill=lt)
        td.rounded_rectangle([x0 * k, (y0 + (y1 - y0) * 0.5) * k, x1 * k, y1 * k], radius=22 * k, fill=col + (255,))
        td.rectangle([x0 * k, (y0 + (y1 - y0) * 0.5) * k, x1 * k, (y0 + (y1 - y0) * 0.65) * k], fill=col + (255,))
        td.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], radius=22 * k, outline=tuple(int(c * 0.7) for c in col) + (255,), width=int(3 * k))
        im.alpha_composite(t)
    tile(104, 92, 206, 196, (120, 160, 238))
    tile(300, 98, 402, 202, (120, 200, 150))
    tile(200, 52, 306, 160, (244, 186, 80))
    d = ImageDraw.Draw(im)
    # 手前の面
    d.polygon(P([L, B, Bb, Lb]), fill=(196, 138, 80, 255))
    d.polygon(P([B, R, Rb, Bb]), fill=(160, 106, 58, 255))
    # 木目の線
    for i in (1, 2):
        y = D * i / 3.0
        d.line(P([(L[0], L[1] + y), (B[0], B[1] + y)]), fill=(168, 112, 62, 255), width=int(3 * k))
        d.line(P([(B[0], B[1] + y), (R[0], R[1] + y)]), fill=(130, 84, 44, 255), width=int(3 * k))
    # 縁(手前のふち)
    d.line(P([L, B, R]), fill=(236, 186, 124, 255), width=int(9 * k), joint="curve")
    d.line(P([B, Bb]), fill=(118, 76, 40, 255), width=int(4 * k))
    d.line(P([L, Lb, Bb, Rb, R]), fill=(104, 66, 34, 255), width=int(5 * k), joint="curve")
    return im.resize((size, size), Image.LANCZOS)


def btn_image(kind, fg, bg, size=14):
    """隅の小さな丸ボタン(閉じる / 設定)。拡大して描いてから縮めるので、中心がずれない。"""
    S = 8
    N = size * S
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = N / 2.0
    d.ellipse((S * 0.6, S * 0.6, N - S * 0.6, N - S * 0.6), fill=bg + (255,), outline=fg + (255,), width=int(S * 0.9))
    if kind == "x":
        L = N * 0.18
        w = int(S * 1.5)
        d.line((c - L, c - L, c + L, c + L), fill=fg + (255,), width=w)
        d.line((c - L, c + L, c + L, c - L), fill=fg + (255,), width=w)
    else:
        for k in range(8):
            a = k * math.pi / 4
            d.line((c + N * 0.24 * math.cos(a), c + N * 0.24 * math.sin(a),
                    c + N * 0.35 * math.cos(a), c + N * 0.35 * math.sin(a)), fill=fg + (255,), width=int(S * 1.5))
        r = N * 0.16
        d.ellipse((c - r, c - r, c + r, c + r), outline=fg + (255,), width=int(S * 1.4))
    return im.resize((size, size), LANCZOS)


def catcher_shape(cw, w, h, R, shape="丸み"):
    """透明な受け皿の形を、箱の形に合わせる(形の外側は色抜きでクリックが素通りする)。"""
    cv = getattr(cw, "_cv", None)
    if cv is None:
        cv = tk.Canvas(cw, bg=KEY_HEX, highlightthickness=0, bd=0, cursor="hand2")
        cv.pack(fill="both", expand=True)
        cw._cv = cv
    cv.delete("all")
    x1, y1 = max(2, w - 1), max(2, h - 1)
    if shape == "丸":
        cv.create_oval(0, 0, x1, y1, fill="#808080", outline="#808080")
    elif shape == "四角":
        cv.create_rectangle(0, 0, x1, y1, fill="#808080", outline="#808080")
    else:
        pts = _rr_path(0, 0, x1, y1, R, 3)
        cv.create_polygon(pts, fill="#808080", outline="#808080")
    return cv


class RoundButton(tk.Canvas):
    """角の丸い、少し大きめのボタン(上が明るい光沢つき)。"""
    def __init__(self, parent, text, command, width=320, height=38, base=(96, 140, 214), family=None):
        super().__init__(parent, width=width, height=height, highlightthickness=0, bd=0, cursor="hand2")
        self._cmd, self._bw, self._bh = command, width, height
        self._imgs = {}
        for st, k in (("n", 1.0), ("h", 1.12), ("p", 0.86)):
            c = tuple(min(255, int(v * k)) for v in base)
            self._imgs[st] = ImageTk.PhotoImage(self._render(c))
        try:
            bg = ttk.Style().lookup("TFrame", "background") or "#f0f0f0"
            self.configure(bg=bg)
        except tk.TclError:
            pass
        self._img = self.create_image(0, 0, anchor="nw", image=self._imgs["n"])
        self.create_text(width // 2, height // 2, text=text, fill="white", font=(family or "TkDefaultFont", 10, "bold"))
        self.bind("<Enter>", lambda _e: self.itemconfigure(self._img, image=self._imgs["h"]))
        self.bind("<Leave>", lambda _e: self.itemconfigure(self._img, image=self._imgs["n"]))
        self.bind("<ButtonPress-1>", lambda _e: self.itemconfigure(self._img, image=self._imgs["p"]))
        self.bind("<ButtonRelease-1>", self._up)

    def _render(self, c):
        S = 3
        W, H = self._bw * S, self._bh * S
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        g = Image.new("RGBA", (W, H))
        gd = ImageDraw.Draw(g)
        for y in range(H):
            t = y / float(H - 1)
            f = 1.18 - 0.36 * t
            gd.line([(0, y), (W, y)], fill=tuple(min(255, int(v * f)) for v in c) + (255,))
        m = Image.new("L", (W, H), 0)
        ImageDraw.Draw(m).rounded_rectangle((S, S, W - S - 1, H - S - 1), radius=int(H * 0.46), fill=255)
        im.paste(g, (0, 0), m)
        hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(hl).rounded_rectangle((S * 4, S * 2, W - S * 4, int(H * 0.46)), radius=int(H * 0.3), fill=(255, 255, 255, 46))
        im.alpha_composite(hl)
        ImageDraw.Draw(im).rounded_rectangle((S, S, W - S - 1, H - S - 1), radius=int(H * 0.46),
                                             outline=tuple(int(v * 0.7) for v in c) + (255,), width=S)
        return im.resize((self._bw, self._bh), LANCZOS)

    def _up(self, e):
        self.itemconfigure(self._img, image=self._imgs["n"])
        if 0 <= e.x < self._bw and 0 <= e.y < self._bh:
            self._cmd()


class _Ev:
    """受け皿ウィンドウのイベントを、キャンバス上の座標に直したもの。"""
    def __init__(self, e, ox, oy):
        self.x, self.y = e.x + ox, e.y + oy
        self.x_root, self.y_root = e.x_root, e.y_root
