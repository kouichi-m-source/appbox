"""トレイを実際に開き、部品の配置と、マウス操作の結果をJSONで出す。
使い方: python tests/panel_snapshot.py <リポジトリのフォルダ> <出力ファイル>
    python tests/panel_snapshot.py --compare before.json after.json
動きを変えないはずの変更で、変更前後を同じPCで比べるためのもの(画面が必要)。
クラスの中の名前には触れず、ウィンドウと Box の操作だけを見る。"""
import hashlib
import json
import os
import sys
import tempfile
import tkinter as tk

# (名前, 箱の設定, アプリの数, 起動の設定)
CASES = [
    ("empty", {}, 0, "single"),
    ("one", {}, 1, "single"),
    ("seven", {}, 7, "single"),
    ("seven-name", {"show_name": True, "close_blank": True}, 7, "single"),
    ("double", {}, 7, "double"),
    ("many", {"show_name": True}, 40, "single"),
    ("rows", {"pl_mode": "rows", "pl_n": 2, "anchor_c": 8, "anchor_o": 0}, 7, "single"),
    ("line", {"skin": "line", "topmost": True, "close_blank": True}, 5, "single"),
    ("wood", {"skin": "wood", "show_name": True}, 5, "single"),
    ("bag", {"skin": "bag"}, 5, "single"),
]


def image_digest(root, name):
    return hashlib.sha256(str(root.tk.call(name, "data")).encode()).hexdigest()[:16]


def canvas_items(root, cv):
    out = []
    for i in cv.find_all():
        kind = cv.type(i)
        item = {"type": kind, "coords": [round(v, 1) for v in cv.coords(i)]}
        for opt in ("text", "fill", "outline", "font", "anchor", "state"):
            try:
                item[opt] = str(cv.itemcget(i, opt))
            except tk.TclError:
                pass
        if kind == "image":
            item["image"] = image_digest(root, cv.itemcget(i, "image"))
        out.append(item)
    return out


def windows(root):
    root.update()
    out = []
    for w in root.winfo_children():
        if not isinstance(w, tk.Toplevel) or not w.winfo_exists():
            continue
        info = {"state": w.state(), "children": []}
        if info["state"] != "withdrawn":
            info["geometry"] = w.geometry()
            info["topmost"] = str(w.attributes("-topmost"))
        for c in w.winfo_children():
            if isinstance(c, tk.Canvas):
                info["children"].append({"items": canvas_items(root, c), "binds": sorted(c.bind()),
                                         "cursor": str(c.cget("cursor"))})
            else:
                info["children"].append({"class": c.winfo_class()})
        out.append(info)
    return out


def scenarios(app, root, stub, overrides, count, launch_mode):
    """開いた直後の配置と、操作を1つずつ試した結果を返す。"""
    stub.cfg["launch"] = launch_mode
    result = {}

    def run(name, steps):
        data = app.new_container(0)
        data.update(overrides)
        data.update(x=300, y=200, seed=1234, items=["item%d" % i for i in range(count)])
        if count > 2:
            data["items"][2] = "とても長い名前のアプリケーション"
        box = app.Box(stub, data)
        log = []
        box._launch = lambda path: log.append(["launch", path])
        box.open_settings = lambda: log.append(["settings"])
        box.remove_index = lambda i: log.append(["remove", i])
        box.reorder = lambda i, j: log.append(["reorder", i, j])
        box._menu = lambda e: log.append(["menu"])
        box._tile_menu = lambda e, i: log.append(["tile_menu", i])
        box.open_panel()
        root.update()
        panel = box.panel
        cv = next(c for c in panel.winfo_children() if isinstance(c, tk.Canvas))
        opened = windows(root)

        def event(seq, x, y, **kw):
            if not box.panel:
                return
            cv.event_generate(seq, x=x, y=y, rootx=panel.winfo_rootx() + x, rooty=panel.winfo_rooty() + y, **kw)
            root.update()

        steps(event, cv, panel)
        state = {"log": log, "open": box.panel is not None, "pos": [data["x"], data["y"]], "after": windows(root)}
        box.destroy()
        root.update()
        return opened, state

    def click(x, y, button=1):
        def steps(event, cv, panel):
            event("<Motion>", x, y)
            event("<ButtonPress-%d>" % button, x, y, time=1000)
            if button == 1:
                event("<ButtonRelease-1>", x, y, time=1010)
        return steps

    def double(x, y):
        def steps(event, cv, panel):
            for t in (5000, 5100):
                event("<ButtonPress-1>", x, y, time=t)
                event("<ButtonRelease-1>", x, y, time=t + 10)
        return steps

    def drag(x, y, x2, y2):
        def steps(event, cv, panel):
            event("<ButtonPress-1>", x, y, time=9000)
            event("<B1-Motion>", (x + x2) // 2, (y + y2) // 2, state=256)
            event("<B1-Motion>", x2, y2, state=256)
            result.setdefault("dragging", []).append(windows(root))
            event("<ButtonRelease-1>", x2, y2)
        return steps

    def nothing(event, cv, panel):
        pass

    opened, _ = run("open", nothing)
    result["opened"] = opened
    # 画像の位置(アプリのアイコンと、隅のボタン)から、押す場所を決める
    items = next(w for w in opened if w["state"] != "withdrawn" and w["children"]
                 and len(w["children"][0].get("items", [])) > 1)["children"][0]["items"]
    images = [i for i in items if i["type"] == "image"]
    w, h = [int(v) for v in images[0]["coords"]]    # (0, 0): 背景
    buttons = [[int(v) for v in i["coords"]] for i in images[-2:]]
    tiles = [[int(v) for v in i["coords"]] for i in images[2:-2]]
    (close_x, close_y), (gear_x, gear_y) = buttons
    width = close_x + gear_x
    cases = {"close": click(close_x, close_y), "gear": click(gear_x, gear_y),
             "edge": click(3, close_y + 30),
             "move": drag(width // 2, close_y, width // 2 + 40, close_y + 30)}
    if tiles:
        cases["blank"] = click(tiles[0][0] - 34, tiles[0][1])   # マスの縁(アプリではない所)
        x, y = tiles[0][0], tiles[0][1] + 10
        cases.update({"tile": click(x, y), "tile_double": double(x, y), "tile_menu": click(x, y, 3),
                      "take_out": drag(x, y, -200, -150)})

        def probe(event, cv, panel):    # 1マスを横切ってなぞり、どこからアプリとして反応するかを見る
            highlight = [i for i in cv.find_all() if cv.type(i) == "image"][1]
            for dx in range(-38, 39):
                event("<Motion>", x + dx, y)
                result.setdefault("probe_log", []).append([dx, cv.itemcget(highlight, "state"), cv.coords(highlight)])

        cases["probe"] = probe
        if len(tiles) > 1:
            cases["swap"] = drag(x, y, tiles[1][0], tiles[1][1] + 10)
    for name, steps in cases.items():
        result[name] = run(name, steps)[1]
    return result


def snapshot(root_dir):
    os.environ["APPCABINET_DATA"] = tempfile.mkdtemp(prefix="appcabinet-panel-")
    os.environ["APPBOX_DATA"] = os.environ["APPCABINET_DATA"]    # 比較相手が改名前の場合
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from load_app import load_app
    app = load_app(os.path.abspath(root_dir))
    root = tk.Tk()
    root.withdraw()

    class Stub:
        def __init__(self):
            self.root = root
            self.cfg = {"cell": 72, "launch": "single", "containers": []}
            self.ui_family = "TkDefaultFont"
            self.boxes = []

        def save(self):
            pass

        def box_at(self, x, y, exclude=None):
            return None

    result = {}
    for name, overrides, count, launch_mode in CASES:
        for key, value in scenarios(app, root, Stub(), overrides, count, launch_mode).items():
            result[name + "/" + key] = value
    root.destroy()
    return result


def compare(before, after):
    with open(before, encoding="utf-8") as f:
        a = json.load(f)
    with open(after, encoding="utf-8") as f:
        b = json.load(f)
    diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
    print("比べたトレイの場面: %d / 違うもの: %d" % (len(set(a) | set(b)), len(diff)))
    for k in diff[:20]:
        print("  " + k)
    if diff:
        print("::warning::トレイの配置か操作の結果が、変更前と %d 件違います" % len(diff))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1] == "--compare":
        compare(sys.argv[2], sys.argv[3])
    else:
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            json.dump(snapshot(sys.argv[1]), f, ensure_ascii=False, sort_keys=True)
