"""スキンの一覧・色違い・選べるオプションと、登録表。"""
from ..common import THEMES, _clamp


# ---- 枠と背景(スキン) --------------------------------------------------
SKIN_LIST = [
    ("simple", "シンプル", "無地の板に角丸"),
    ("line", "ライン", "線で囲むだけ"),
    ("wood", "木箱", "木目の板と釘"),
    ("tin", "缶箱", "ブリキの缶"),
    ("ice", "クリスタル", "氷・琥珀・翡翠の角ばった結晶"),
    ("bag", "布袋", "波打つ口の巾着袋"),
    ("chest", "宝箱", "蓋が少し開いた金属・木の箱"),
    ("carton", "段ボール箱", "蓋を0〜4枚閉じた段ボール"),
    ("pbag", "紙袋", "口が波状に切れた紙袋"),
]


OPEN_ON = [("hover", "マウスオーバー", "乗せるだけで開く"), ("click", "ワンクリック", "1回クリックで開く"),
           ("dclick", "ダブルクリック", "素早く2回クリックで開く")]


OPEN_KEYS = [k for k, _, _ in OPEN_ON]


PL_MODES = [("square", "正方形"), ("rows", "縦だけ固定"), ("cols", "横だけ固定")]


PL_KEYS = [k for k, _ in PL_MODES]


CLOSE_ON = [("button", "×ボタン・右クリックメニューからだけ"), ("outside", "外をクリックしたとき"),
            ("leave", "マウスが外れたとき")]      # 旧設定(読み込みの引き継ぎ用)


CLOSE_KEYS = [k for k, _ in CLOSE_ON]


CLOSE_OPTS = [("close_leave", "トレイ外にマウスが移動した時"), ("close_outside", "トレイ外をクリックしたとき"),
              ("close_blank", "トレイ内の空白をクリックしたとき")]


HOVER_DELAY = 220   # ms。通りすがりで開かないための待ち時間


SKIN_KEYS = [k for k, _, _ in SKIN_LIST]


SKIN_LABEL = {k: l for k, l, _ in SKIN_LIST}


SKIN_BY_LABEL = {l: k for k, l, _ in SKIN_LIST}


VARIANTS = {
    "simple": {k: dict(v, tshadow=v["plate"]) for k, v in THEMES.items()},
    "line": {k: dict(v, tshadow=v["plate"]) for k, v in THEMES.items()},
    "wood": {
        "白木": dict(rim=("#caa66f", "#ead6aa"), floor=("#a98652", "#cfae78"),
                    text="#3a2a14", tshadow="#f1e3c2", accent="#8a5a1e"),
        "あめ色": dict(rim=("#8e5726", "#c98a45"), floor=("#4d2e12", "#7a4a22"),
                     text="#fff1dc", tshadow="#2e1a0a", accent="#ffc47a"),
        "黒檀": dict(rim=("#241a16", "#4a3a32"), floor=("#120c0a", "#2a201c"),
                    text="#f1e6dc", tshadow="#000000", accent="#d8a86a"),
    },
    "tin": {
        "銀": dict(base="#b8bec8", text="#f4f6f8", tshadow="#10141a", accent="#ffffff"),
        "金": dict(base="#cfa94f", text="#fff6dc", tshadow="#1c1406", accent="#fff0b0"),
        "青缶": dict(base="#4673ad", text="#f2f7ff", tshadow="#0a1424", accent="#bcd8ff"),
        "赤缶": dict(base="#b8473d", text="#fff2ef", tshadow="#240a08", accent="#ffc9c0"),
    },
    "ice": {
        "氷": dict(light="#e3f6ff", deep="#6fb0dc", tint="#9fd4f2", fog="#f2fbff",
                  text="#12334d", tshadow="#e9f8ff", accent="#2a7fb8"),
        "琥珀": dict(light="#ffe3a0", deep="#c97d12", tint="#e8a62e", fog="#fff4d6",
                   text="#3d2406", tshadow="#ffeec2", accent="#a65f00"),
        "翡翠": dict(light="#c9f2dc", deep="#3fa57a", tint="#52bb8b", fog="#e4fbef",
                   text="#0d3a28", tshadow="#dcf7e9", accent="#1f7a55"),
    },
    "chest": {
        "赤金": dict(p0="#d83e36", p1="#961620", b0="#f4c650", b1="#e0ac32", bd="#a0701a", inner="#381014",
                   side="#78121a", wood=False, text="#fff3dc", tshadow="#240808", accent="#f4c650"),
        "白銀": dict(p0="#f0f3f8", p1="#9ea6b6", b0="#a8b0be", b1="#6a7282", bd="#424856", inner="#282c38",
                   side="#828a9a", wood=False, text="#f4f6fa", tshadow="#10141c", accent="#d8e0f0"),
        "黒灰": dict(p0="#64666f", p1="#24262e", b0="#babec8", b1="#7a7e8a", bd="#424652", inner="#121218",
                   side="#2c2e36", wood=False, text="#eef0f4", tshadow="#000000", accent="#c0c6d2"),
        "木(茶)": dict(p0="#b07846", p1="#704626", b0="#b0b0b8", b1="#70707c", bd="#464654", inner="#2c1a0e",
                     side="#623e22", wood=True, text="#fbf0e0", tshadow="#1c1008", accent="#e8c488"),
    },
    "carton": {"ふつう": dict(text="#fff4e2", tshadow="#2a1a08", accent="#ffd890")},
    "pbag": {"ふつう": dict(text="#fff4e2", tshadow="#2a1a08", accent="#ffd890"),
             "白": dict(pk="#ece9e0", pk_l="#faf8f2", pk_d="#8a8478", in0="#cfcabd", in1="#e6e2d6", fr0="#f6f3ea",
                       fr1="#dcd7ca", text="#3a342a", tshadow="#fffaf0", accent="#b8a888"),
             "濃い茶": dict(pk="#6e4a2c", pk_l="#8c6240", pk_d="#33200f", in0="#472c18", in1="#5e3e24", fr0="#7e5634",
                         fr1="#684526", text="#fff0dc", tshadow="#180c04", accent="#e0b070")},
    "bag": {
        "生成り紺": dict(cloth="#d6bf94", rope="#36426c", lining="#2e385c", text="#fbf5e6", tshadow="#0a1020",
                      accent="#f0d9a0"),
        "生成り": dict(cloth="#d8c8a2", rope="#8a6a3c", text="#fbf5e6", tshadow="#1b1410", accent="#f0d9a0"),
        "藍": dict(cloth="#2e4a7a", rope="#e8dcc0", text="#f3ecd8", tshadow="#0a1020", accent="#b9cdf0"),
        "えんじ": dict(cloth="#8a2f3a", rope="#e8dcc0", text="#fbeee6", tshadow="#240a0e", accent="#f3b8b0"),
        "若草": dict(cloth="#6f9a52", rope="#efe6c8", text="#f7fbe9", tshadow="#142208", accent="#e3f2b8"),
    },
}


def variant_names(skin):
    return list(VARIANTS.get(skin, VARIANTS["simple"]).keys())


def get_variant(skin, name):
    vs = VARIANTS.get(skin, VARIANTS["simple"])
    return vs.get(name) or next(iter(vs.values()))


_SKIN_BUILDERS = {}       # スキンのキー -> 描く関数(組み込みは render、追加スキンは user が登録する)


USER_SKINS = {}          # キー("user:フォルダ名") -> 設定


TEXTURES = {}            # 質感の名前 -> dict(dir, tile, mode)


MATERIAL_SKINS = {}      # 質感マスクを持つスキンのキー


ADDON_CHOICES = {}       # (スキンのキー, グループ名, 選択肢名) -> dict(dir, files, mode)


SHAPES = ["丸み", "丸", "四角"]    # シンプルとラインの、閉じた状態の形


OPTION_GROUPS = {        # スキンのキー -> [[グループ名, [選択肢...], 既定], ...]
    "simple": [["形", SHAPES, "丸み"]],
    "line": [["内側", ["塗らない", "薄く塗る"], "塗らない"], ["形", SHAPES, "丸み"]],
    "wood": [["蓋", ["なし", "ガラス"], "なし"]],
    "tin": [["蓋", ["なし", "ガラス"], "なし"]],
    "carton": [["閉じ方", ["0枚", "1枚", "2枚", "3枚", "4枚"], "2枚"]],
    "pbag": [["口", ["見える", "見えない"], "見える"]],
}


def option_groups(skin):
    """そのスキンのオプション: [(グループ名, [選択肢], 既定), ...]。質感は、質感マスクを持つスキンに出る。"""
    out = [(g, list(ch), df) for g, ch, df in OPTION_GROUPS.get(skin, [])]
    if skin in MATERIAL_SKINS and TEXTURES:
        out.append(("質感", ["なし"] + sorted(TEXTURES), "なし"))
    return out


def opts_from_legacy(c):
    return {"内側": "薄く塗る" if c.get("fill") else "塗らない", "蓋": "ガラス" if c.get("glass") else "なし",
            "閉じ方": "%d枚" % _clamp(c.get("carton_flaps", 2), 0, 4, 2),
            "口": "見える" if c.get("pbag_visible", True) else "見えない"}


def normalize_opts(d):
    """名前で選ぶオプションを整え、内部で使う古い形の値(fill・glass など)にも写す。"""
    raw = d.get("opts") if isinstance(d.get("opts"), dict) else {}
    o = {str(k)[:20]: str(v)[:20] for k, v in raw.items()}
    for g, ch, df in option_groups(d.get("skin")):
        if o.get(g) not in ch:
            o[g] = df
    d["opts"] = o
    d["fill"] = o.get("内側") == "薄く塗る"
    d["glass"] = o.get("蓋") == "ガラス"
    if o.get("閉じ方", "")[:1] in ("0", "1", "2", "3", "4"):
        d["carton_flaps"] = int(o["閉じ方"][0])
    d["pbag_visible"] = o.get("口") != "見えない"
    return d
