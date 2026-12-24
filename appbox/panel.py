"""開いた状態(トレイ)。開くたびに Panel を1つ作り、閉じたら捨てる。"""
import time
import tkinter as tk
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageTk

from .common import IS_WIN, KEY_HEX, LANCZOS, NAME_POS_KEYS, hex_rgb
from .icons import _user32, display_name, get_icon
from .widgets import _Ev, btn_image, catcher_shape
from .skins.defs import get_variant
from .skins.basic import skin_insets
from .skins.render import render_panel_bg
from .settings import anchor_offset


def fit_text(text, maxw, measure):
    """1行に収める(はみ出しは…)。measure は文字列の幅を返す関数。"""
    if measure(text) <= maxw:
        return text
    while text and measure(text + "…") > maxw:
        text = text[:-1]
    return text + "…"


def name_layout(pos, width, height, l, t, r, b, header, cpos):
    """トレイの名前を置く位置。(x, y, anchor, 使える幅) を返す。
    上の帯では隅のボタン(中心が cpos)を避け、下の帯では左右の余白の内側を使う。"""
    pos = pos if pos in NAME_POS_KEYS else "tl"
    top = pos[0] == "t"
    left, right = l + 4, width - r - 4
    if top:
        left, right = max(left, cpos + 12), min(right, width - cpos - 12)
    y = t + header // 2 if top else height - b - header // 2
    if pos[1] == "l":
        return left, y, "w", max(0, right - left)
    if pos[1] == "r":
        return right, y, "e", max(0, right - left)
    cx = width // 2
    return cx, y, "center", max(0, 2 * min(cx - left, right - cx))


class Panel:
    """全アプリが並ぶ。閉じた状態と同じ枠と背景。

    中身の出し入れや起動は box に任せ、ここは描画とマウス操作を受け持つ。"""

    def __init__(self, box):
        self.box = box
        self.items = box.d["items"]
        self.press = None           # 押している間の情報
        self.hover_index = None
        self.ghost = None           # ドラッグ中のアイコン(トレイの中)
        self.ghost_win = None       # ドラッグ中のアイコン(トレイの外)
        self.dragging = False
        self.catcher = None         # ライン用の、見えない受け皿
        self.closed = False
        self.imgs = []
        self.tile_ph = {}
        self._measure()
        self._build_window()
        self._draw()
        self._bind()
        self._place()

    # --- 大きさ
    def _measure(self):
        box, d = self.box, self.box.d
        skin, variant = d["skin"], d["theme"]
        cell = self.cell = box.app.cfg["cell"]
        self.variant = get_variant(skin, variant)
        n = len(self.items)
        sw, sh = box.win.winfo_screenwidth(), box.win.winfo_screenheight()
        l, t, r, b = skin_insets(skin, cell, extra=10)
        header = 20 if d.get("show_name") else 0
        max_rows = max(1, (sh - 120 - (t + b + header)) // cell)
        max_cols = max(1, (sw - 80 - l - r) // cell)
        self.cols, self.rows = box._cells_for(n, max_cols, max_rows)
        self.l, self.t, self.r, self.b, self.header = l, t, r, b, header
        pos = d.get("name_pos")
        self.name_pos = pos if pos in NAME_POS_KEYS else "tl"
        at_bottom = self.name_pos[0] == "b"
        self.width = self.cols * cell + l + r
        self.height = self.rows * cell + header + t + b
        self.top0 = t if at_bottom else t + header
        # 名前の帯の上端(上ならアプリの上、下ならアプリの下)
        self.band_top = self.top0 + self.rows * cell if at_bottom else t
        self.gap = max(6, int(cell * 0.10))     # 各マスの縁は「背景」として扱う(クリックで閉じる等のため)
        self.icon_size = int(cell * 0.5)

        # 隅のボタン(左上=設定、右上=閉じる)。枠の角の丸みに合わせて、できるだけ隅に寄せる
        self.corner = {"simple": max(10, int(cell * 0.2)), "line": max(10, int(cell * 0.2)), "wood": 3,
                       "tin": max(6, int(cell * 0.085)), "ice": 8,
                       "bag": int(min(min(self.width, self.height) * 0.40, cell * 0.55))}.get(skin, 10)
        cpos = self.cpos = int(max(10, self.corner - (self.corner - 8) * 0.7071))
        self.close_at = (self.width - cpos, cpos)
        self.gear_at = (cpos, cpos)

    # --- 描画
    def _build_window(self):
        box = self.box
        p = self.win = tk.Toplevel(box.app.root)
        p.overrideredirect(True)
        p.configure(bg=KEY_HEX)
        try:
            p.attributes("-transparentcolor", KEY_HEX)
        except tk.TclError:
            pass
        try:
            p.attributes("-topmost", bool(box.d.get("topmost")))   # 「常に手前に表示」のときだけ最前面
        except tk.TclError:
            pass
        self.cv = tk.Canvas(p, width=self.width, height=self.height, bg=KEY_HEX, highlightthickness=0, bd=0,
                            cursor="hand2")
        self.cv.pack()

    def _photo(self, im):
        """画像は参照を持ち続けないと消えるので、まとめて保持する。"""
        ph = ImageTk.PhotoImage(im)
        self.imgs.append(ph)
        return ph

    def _draw(self):
        box, d = self.box, self.box.d
        # 閉じた箱の位置と大きさ(開いた時点)
        bw, bh = box.size()
        self.box_rect = (d["x"], d["y"], bw, bh)
        bg = render_panel_bg(d["skin"], d["theme"], self.width, self.height, self.cell, d["seed"],
                             bool(d.get("fill")), d)
        self.cv.create_image(0, 0, anchor="nw", image=self._photo(bg))
        self._draw_highlight()
        if self.header:
            self._draw_name()
        self._draw_tiles()
        self._draw_buttons()

    def _draw_highlight(self):
        accent = hex_rgb(self.variant["accent"])
        hs = self.cell - 6
        im = Image.new("RGBA", (hs, hs), (0, 0, 0, 0))
        ImageDraw.Draw(im).rounded_rectangle((0, 0, hs - 1, hs - 1), radius=10, fill=accent + (70,),
                                             outline=accent + (170,))
        self.highlight = self.cv.create_image(0, 0, anchor="nw", image=self._photo(im), state="hidden")

    def _put_text(self, x, y, text, anchor, font):
        """縁取りつきの文字。"""
        kw = dict(anchor=anchor, font=font)
        for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            self.cv.create_text(x + dx, y + dy, text=text, fill=self.variant["tshadow"], **kw)
        self.cv.create_text(x, y, text=text, fill=self.variant["text"], **kw)

    def _draw_name(self):
        font = (self.box.app.ui_family, 9, "bold")
        measure = tkfont.Font(root=self.box.win, family=font[0], size=9, weight="bold").measure
        x, y, anchor, maxw = name_layout(self.name_pos, self.width, self.height, self.l, self.t, self.r,
                                         self.b, self.header, self.cpos)
        self._put_text(x, y, fit_text(self.box.d["name"], maxw, measure), anchor, font)

    def _draw_tiles(self):
        cell, isz, family = self.cell, self.icon_size, self.box.app.ui_family
        lab_font = tkfont.Font(root=self.box.win, family=family, size=9)

        for i, path in enumerate(self.items):
            x0, y0 = self._cell_origin(i)
            ph = self.tile_ph[i] = self._photo(get_icon(path).resize((isz, isz), LANCZOS))
            iy = y0 + int(cell * 0.10)
            self.cv.create_image(x0 + cell // 2, iy, anchor="n", image=ph)
            self._put_text(x0 + cell // 2, iy + isz + 4, fit_text(display_name(path), cell - 8, lab_font.measure), "n", (family, 9))
        if not self.items:
            self._put_text(self.l + cell // 2, self.top0 + cell // 2, "ここへドロップ", "center", (family, 9))

    def _draw_buttons(self):
        for kind, (x, y) in (("x", self.close_at), ("gear", self.gear_at)):
            im = btn_image(kind, hex_rgb(self.variant["text"]), hex_rgb(self.variant["tshadow"]))
            self.cv.create_image(x, y, image=self._photo(im))

    # --- 位置と、どこを指しているかの判定
    def _cell_origin(self, i):
        return self.l + (i % self.cols) * self.cell, self.top0 + (i // self.cols) * self.cell

    def _tile_at(self, e, full=False):
        """指している位置のアプリの番号。full=True はマスの縁も含める。"""
        cell, gap = self.cell, self.gap
        cx, cy = e.x - self.l, e.y - self.top0
        if cx < 0 or cy < 0:
            return None
        c, rr = int(cx // cell), int(cy // cell)
        if c >= self.cols or rr >= self.rows:
            return None
        if not full:
            ox, oy = cx - c * cell, cy - rr * cell
            if not (gap <= ox < cell - gap and gap <= oy < cell - gap):
                return None
        i = rr * self.cols + c
        return i if i < len(self.items) else None

    def _is_blank(self, e):
        """クリックで閉じてよい、空いた所かどうか。"""
        gx, gy = e.x - self.l, e.y - self.top0
        if 0 <= gx < self.cols * self.cell and 0 <= gy < self.rows * self.cell:   # 縁でもアプリでもない内側
            return True
        # 名前を表示するときの帯も(上下どちらでも)、左から右まで空白として扱う
        return bool(self.header and self.l <= e.x < self.width - self.r
                    and self.band_top <= e.y < self.band_top + self.header)

    @staticmethod
    def _near(e, at):
        return abs(e.x - at[0]) <= 8 and abs(e.y - at[1]) <= 8

    def _on_button(self, e):
        return self._near(e, self.close_at) or self._near(e, self.gear_at)

    def _outside(self, e):
        p = self.win
        return not (p.winfo_rootx() <= e.x_root < p.winfo_rootx() + p.winfo_width()
                    and p.winfo_rooty() <= e.y_root < p.winfo_rooty() + p.winfo_height())

    # --- マウス操作
    def _bind(self):
        cv = self.cv
        cv.bind("<Motion>", self._on_motion)
        cv.bind("<Leave>", self._on_leave)
        cv.bind("<ButtonPress-1>", self._on_press)
        cv.bind("<Double-ButtonPress-1>", self._on_dpress)
        cv.bind("<B1-Motion>", self._on_drag)
        cv.bind("<ButtonRelease-1>", self._on_release)
        cv.bind("<Button-3>", self._on_rclick)
        self.box._dnd_register(cv)

    def _show_highlight(self, i):
        x0, y0 = self._cell_origin(i)
        self.cv.coords(self.highlight, x0 + 3, y0 + 3)
        self.cv.itemconfigure(self.highlight, state="normal")

    def _hide_highlight(self):
        self.cv.itemconfigure(self.highlight, state="hidden")

    def _on_motion(self, e):
        i = None if self._on_button(e) else self._tile_at(e)
        if i == self.hover_index:
            return
        self.hover_index = i
        if i is None:
            self._hide_highlight()
        else:
            self._show_highlight(i)

    def _on_leave(self, _e):
        self.hover_index = None
        self._hide_highlight()

    def _raise(self):
        try:
            if self.catcher is not None:
                self.catcher.lift()
            self.win.lift()
        except tk.TclError:
            pass

    def _on_press(self, e):
        self._raise()
        if self._near(e, self.close_at):
            self.press = {"k": "close"}
            return
        if self._near(e, self.gear_at):
            self.press = {"k": "gear"}
            return
        i = self._tile_at(e)
        if i is None:
            self.press = {"k": "edge", "x": e.x_root, "y": e.y_root, "px": self.win.winfo_x(),
                          "py": self.win.winfo_y(), "moved": False, "blank": self._is_blank(e)}
        else:
            self.press = {"k": "tile", "i": i, "x": e.x, "y": e.y, "moved": False}

    def _on_dpress(self, e):
        self._on_press(e)
        q = self.press
        if q and q["k"] == "tile" and self.box._launch_double():
            self.press = None
            self.box._launch(self.items[q["i"]])

    def _on_drag(self, e):
        q = self.press
        if not q:
            return
        if q["k"] == "edge":
            self._drag_panel(e, q)
        elif q["k"] == "tile":
            self._drag_tile(e, q)

    def _drag_panel(self, e, q):
        dx, dy = e.x_root - q["x"], e.y_root - q["y"]
        if not q["moved"] and abs(dx) + abs(dy) < 6:
            return
        q["moved"] = True
        self.dragging = True
        p = self.win
        nx, ny = self.box._clamp_xy(q["px"] + dx, q["py"] + dy, p.winfo_width(), p.winfo_height())
        p.geometry("+%d+%d" % (nx, ny))
        self._place_catcher(nx, ny)

    def _drag_tile(self, e, q):
        cv = self.cv
        if not q["moved"] and abs(e.x - q["x"]) + abs(e.y - q["y"]) < 6:
            return
        if not q["moved"]:
            q["moved"] = True
            self.dragging = True
            self.ghost = cv.create_image(e.x, e.y, image=self.tile_ph[q["i"]])
        if self._outside(e):
            self._hide_highlight()
            cv.itemconfigure(self.ghost, state="hidden")
            self._move_ghost_window(e, self.tile_ph[q["i"]])
            return
        self._kill_ghost_window()
        cv.itemconfigure(self.ghost, state="normal")
        cv.coords(self.ghost, e.x, e.y)
        j = self._tile_at(e, True)
        if j is None:
            self._hide_highlight()
        else:
            self._show_highlight(j)

    def _move_ghost_window(self, e, image):
        if self.ghost_win is None:
            g = tk.Toplevel(self.win)
            g.overrideredirect(True)
            try:
                g.attributes("-topmost", True)
            except tk.TclError:
                pass
            lb = tk.Label(g, image=image, bd=0)
            lb.image = image
            lb.pack()
            self.ghost_win = g
        half = self.icon_size // 2
        self.ghost_win.geometry("+%d+%d" % (e.x_root - half, e.y_root - half))

    def _kill_ghost_window(self):
        if self.ghost_win is not None:
            try:
                self.ghost_win.destroy()
            except tk.TclError:
                pass
            self.ghost_win = None

    def _on_release(self, e):
        q, self.press = self.press, None
        self.dragging = False
        if not q:
            return
        if q["k"] == "close":
            if self._near(e, self.close_at):
                self.box.close_panel()
        elif q["k"] == "gear":
            if self._near(e, self.gear_at):
                self.box.open_settings()
        elif q["k"] == "edge":
            self._release_panel(q)
        elif q["k"] == "tile":
            self._release_tile(e, q)

    def _release_panel(self, q):
        box, d = self.box, self.box.d
        if not q["moved"] and q.get("blank") and d.get("close_blank"):
            box.close_panel()
            return
        if not q["moved"]:
            return
        # トレイを動かしたら、合わせ点が重なる位置へ箱も動かす
        bw, bh = self.box_rect[2], self.box_rect[3]
        cx, cy = anchor_offset(d.get("anchor_c", 0), bw, bh)
        ox, oy = anchor_offset(d.get("anchor_o", 0), self.width, self.height)
        d["x"], d["y"] = self.win.winfo_x() + ox - cx, self.win.winfo_y() + oy - cy
        try:
            box.win.geometry("+%d+%d" % (d["x"], d["y"]))
        except tk.TclError:
            pass
        self.box_rect = (d["x"], d["y"], bw, bh)
        box.app.save()

    def _release_tile(self, e, q):
        box = self.box
        if not q["moved"]:
            if not box._launch_double() and self._tile_at(e) == q["i"]:
                box._launch(self.items[q["i"]])
            return
        self._kill_ghost_window()
        if self.ghost is not None:
            self.cv.delete(self.ghost)
            self.ghost = None
        self._hide_highlight()
        if self._outside(e):
            # トレイの外で離した: 別の容器の上ならそこへ、それ以外はデスクトップへ(移動)
            target = box.app.box_at(e.x_root, e.y_root, exclude=box)
            if target is not None:
                box.app.transfer(box, q["i"], target)
            else:
                box.remove_index(q["i"])
            return
        j = self._tile_at(e, True)
        if j is not None and j != q["i"]:
            box.reorder(q["i"], j)

    def _on_rclick(self, e):
        i = None if self._on_button(e) else self._tile_at(e)
        if i is not None:
            self.box._tile_menu(e, i)
        else:
            self.box._menu(e)

    # --- 表示する位置
    def _place(self):
        d = self.box.d
        vx, vy, vw, vh = self.box._screen_box()
        # 閉じた箱の合わせ点(anchor_c)が、開いたトレイの合わせ点(anchor_o)に重なる位置。画面外に出るときだけずらす
        bx, by, bw, bh = self.box_rect
        cx, cy = anchor_offset(d.get("anchor_c", 0), bw, bh)
        ox, oy = anchor_offset(d.get("anchor_o", 0), self.width, self.height)
        self.x = max(vx + 8, min(bx + cx - ox, vx + vw - self.width - 8))
        self.y = max(vy + 8, min(by + cy - oy, vy + vh - self.height - 56))
        self.win.geometry("+%d+%d" % (self.x, self.y))
        self.win.bind("<Escape>", lambda _e: self.box.close_panel())

    def show(self):
        """箱を隠してトレイを前面にし、閉じる条件の監視を始める。"""
        box = self.box
        if box.d["skin"] == "line" and not box.d.get("fill"):
            self._make_catcher()
        self.out_since = None
        self.entered = False
        self.opened_at = time.time()
        self.had_focus = False
        try:
            box.win.withdraw()        # 開いている間は閉じた状態の箱を隠す(はみ出し防止)
            if box._catcher is not None:
                box._catcher.withdraw()
            self.win.focus_force()
            self.cv.focus_set()
        except tk.TclError:
            pass
        box.win.after(250, self._poll)

    # --- ラインで内側を塗らないときは、見えない受け皿を下に敷いて、内側もクリック・ドラッグ・ドロップに反応させる
    def _make_catcher(self):
        box = self.box
        pc = tk.Toplevel(box.app.root)
        pc.overrideredirect(True)
        pc.configure(bg=KEY_HEX, cursor="hand2")
        try:
            pc.attributes("-transparentcolor", KEY_HEX)
            pc.attributes("-alpha", 0.01)
            pc.attributes("-topmost", bool(box.d.get("topmost")))
        except tk.TclError:
            pass
        for seq, fn in (("<ButtonPress-1>", self._on_press), ("<Double-ButtonPress-1>", self._on_dpress),
                        ("<B1-Motion>", self._on_drag), ("<ButtonRelease-1>", self._on_release),
                        ("<Button-3>", self._on_rclick), ("<Motion>", self._on_motion)):
            pc.bind(seq, lambda e, fn=fn: fn(_Ev(e, 0, 0)))
        pc.bind("<Leave>", self._on_leave)
        catcher_shape(pc, self.width, self.height, self.corner)
        box._dnd_register(pc)
        box._dnd_register(pc._cv)
        self.catcher = pc
        self._place_catcher(self.x, self.y)
        self.win.lift()

    def _place_catcher(self, x, y):
        if self.catcher is not None:
            try:
                self.catcher.geometry("%dx%d+%d+%d" % (max(1, self.width), max(1, self.height), x, y))
            except tk.TclError:
                pass

    # --- 外側クリックや、マウスが離れたことの監視
    def _poll(self):
        # 閉じたトレイの監視はここで終わる(開き直すたびに、監視が増えないように)
        if self.closed or not self.box.panel:
            return
        try:
            d = self.box.d
            busy = self.box._menu_open or self.dragging
            outside = bool(d.get("close_outside") and not busy and self._left_by_click_or_focus())
            if d.get("close_leave") and not busy and self._left_by_pointer():
                outside = True
            if outside:
                self.box.close_panel()
                return
            self.box.win.after(40, self._poll)
        except tk.TclError:
            self.box.panel = None

    def _left_by_click_or_focus(self):
        p = self.win
        outside = False
        if IS_WIN:
            down = (_user32.GetAsyncKeyState(0x01) & 0x8000) or (_user32.GetAsyncKeyState(0x02) & 0x8000)
            if down:
                px, py = p.winfo_pointerxy()
                x0, y0 = p.winfo_rootx(), p.winfo_rooty()
                if not (x0 <= px < x0 + p.winfo_width() and y0 <= py < y0 + p.winfo_height()):
                    outside = True
        f = p.focus_displayof()
        inside = f is not None and f.winfo_toplevel() is p
        if inside:
            self.had_focus = True
        elif self.had_focus and f is None:
            outside = True
        return outside

    def _left_by_pointer(self):
        p = self.win
        px, py = p.winfo_pointerxy()
        in_p = (p.winfo_rootx() <= px < p.winfo_rootx() + p.winfo_width()
                and p.winfo_rooty() <= py < p.winfo_rooty() + p.winfo_height())
        bx, by, bw, bh = self.box_rect
        in_b = bx <= px < bx + bw and by <= py < by + bh
        if in_p:
            self.entered = True
        grace = (not self.entered) and in_b and time.time() - self.opened_at < 1.5
        if in_p or grace:
            self.out_since = None
        elif self.out_since is None:
            self.out_since = time.time()
        elif time.time() - self.out_since > 0.35:
            return True
        return False

    # --- 閉じる
    def close_catcher(self):
        if self.catcher is not None:
            try:
                self.catcher.destroy()
            except tk.TclError:
                pass
            self.catcher = None

    def close(self):
        self.closed = True
        self.dragging = False
        try:
            self.win.destroy()
        except tk.TclError:
            pass
        self.imgs = []
        self.tile_ph = {}
