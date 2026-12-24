"""定数、保存先、ログ、色、フォント。"""
import os
import re
import sys
import time
import traceback

from PIL import Image, ImageFont


try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
    DND_ERROR = ""
except Exception:
    DND_ERROR = traceback.format_exc()          # ログの準備ができてから、起動時に書く
    TkinterDnD = None
    DND_FILES = None
    HAS_DND = False


IS_WIN = sys.platform == "win32"


APP_NAME = "AppBox"


APP_VERSION = "1.3.0"


if os.environ.get("APPBOX_DATA"):          # 環境変数で保存先を指定できる(README参照)
    DATA_DIR = os.path.abspath(os.environ["APPBOX_DATA"])
elif IS_WIN:
    DATA_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), APP_NAME)
else:
    DATA_DIR = os.path.join(os.path.expanduser("~"), ".appbox")


CONFIG_PATH = os.path.join(DATA_DIR, "config.json")


LOG_PATH = os.path.join(DATA_DIR, "error.log")


_RS = getattr(Image, "Resampling", Image)


LANCZOS = _RS.LANCZOS


BICUBIC = _RS.BICUBIC


KEY_RGB = (1, 2, 3)                 # 角の透明化に使う色


KEY_HEX = "#010203"


MIN_S = 14                          # 閉じた状態で描くアイコンの最小サイズ(px)


MAX_CELLS = 12                      # 容器の幅・高さの上限(マス)


STYLES = [
    ("grid", "整列", "小さなアイコンを格子状に並べる"),
    ("fan", "重ね並べ", "半分ずつ重ねて並べる"),
    ("pile", "放り込み", "向きを散らして重ねる"),
]


STYLE_KEYS = [k for k, _, _ in STYLES]


THEMES = {
    "夜の海": dict(plate="#1f2a3a", edge="#3b4d66", accent="#6f9bd1", text="#e8eef7"),
    "霧の朝": dict(plate="#e4e8ee", edge="#bcc4d1", accent="#6f86ad", text="#26303f"),
    "若葉": dict(plate="#2c4636", edge="#496b56", accent="#93cfa2", text="#eaf5ec"),
    "夕焼け": dict(plate="#4a2f3b", edge="#7b4c5c", accent="#f2a37c", text="#fbece6"),
    "墨": dict(plate="#1d1d20", edge="#3d3d42", accent="#b0b0ba", text="#ececf0"),
    "砂浜": dict(plate="#eee2ca", edge="#d2bf98", accent="#c28a47", text="#3b3326"),
}


DEFAULT_THEME = "夜の海"


# トレイの名前の位置(1文字目: t=上 / b=下、2文字目: l=左 / c=中央 / r=右)
NAME_POS_KEYS = ("tl", "tc", "tr", "bl", "bc", "br")


# ---------------------------------------------------------------- ログ
def mask_user(text):
    """ログにユーザー名が残らないように、ユーザーのフォルダを ~ に置き換える。"""
    home = os.path.expanduser("~")
    parts = [re.escape(p) for p in re.split(r"[\\/]+", home.rstrip("\\/"))]
    if len(parts) > 1:                  # repr() で \ が2つになったパスも拾う
        text = re.sub(r"[\\/]+".join(parts) + r"""(?=$|[\\/\s'"),:;\]])""", "~", text, flags=re.I)
    # 短い名前(KOUICH~1 など)や、ほかのユーザーのフォルダ
    return re.sub(r"""[A-Za-z]:[\\/]+Users[\\/]+[^\\/'"\r\n]+(?=[\\/])""", "~", text, flags=re.I)


def _write_log(text):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write("[%s]%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), mask_user(text)))
    except Exception:
        pass


_logged_once = set()


def log_exc_once(prefix):
    """描画のたびに通る場所用。同じ内容は1回だけ書く。"""
    if prefix not in _logged_once:
        _logged_once.add(prefix)
        log_exc(prefix)


def log_exc(prefix=""):
    _write_log(" %s\n%s" % (prefix, traceback.format_exc()))


def log_info(msg):
    _write_log(" %s" % msg)


def _excepthook(et, ev, tb):
    _write_log("\n%s" % "".join(traceback.format_exception(et, ev, tb)))


sys.excepthook = _excepthook


# ---------------------------------------------------------------- 色の補助
def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(c1, c2, t):
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def shade(c, f):
    if f >= 1:
        return mix(c, (255, 255, 255), min(1.0, f - 1))
    return mix(c, (0, 0, 0), 1 - f)


def to_hex(c):
    return "#%02x%02x%02x" % tuple(c)


# ---------------------------------------------------------------- フォント
_FONT_CANDIDATES = [
    "YuGothM.ttc", "meiryo.ttc", "msgothic.ttc", "YuGothR.ttc",
    "NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "DejaVuSans.ttf",
]


_FONT_CACHE = {}


def get_font(size):
    size = max(6, int(size))
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    f = None
    for name in _FONT_CANDIDATES:
        try:
            f = ImageFont.truetype(name, size)
            break
        except Exception:
            continue
    if f is None:
        f = ImageFont.load_default()
    _FONT_CACHE[size] = f
    return f


def _clamp(v, lo, hi, default):
    try:
        v = int(v)
    except Exception:
        return default
    return max(lo, min(hi, v))


def entry_path():
    """ソースから起動するときに使う app_box_launcher.pyw の場所。"""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "app_box_launcher.pyw")
