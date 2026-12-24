"""改名前(AppBox)からの引き継ぎ。旧名は、このファイルにまとめる。

アプリのほかの部分より先に読み込むので、標準ライブラリだけを使う。"""
import json
import os
import sys

OLD_NAME = "AppBox"
OLD_MUTEX = "AppBoxLauncher_SingleInstance"
OLD_ENV = "APPBOX_DATA"
OLD_EXE = OLD_NAME + ".exe"
OLD_LNK = OLD_NAME + ".lnk"

notes = []          # ログの準備ができる前に起きたこと(起動時に書く)


def _default_dirs(name):
    """(新しい保存先, 改名前の保存先)"""
    if sys.platform == "win32":
        root = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(root, name), os.path.join(root, OLD_NAME)
    home = os.path.expanduser("~")
    return os.path.join(home, "." + name.lower()), os.path.join(home, "." + OLD_NAME.lower())


def rewrite_paths(config_path, old, new):
    """config.json の、箱の中身のうち旧フォルダを指す場所を、新フォルダに書き換える。"""
    if not os.path.isfile(config_path):
        return
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    head = os.path.normcase(os.path.abspath(old)) + os.sep
    changed = False
    for box in cfg.get("containers", []):
        items = box.get("items") if isinstance(box, dict) else None
        if not isinstance(items, list):
            continue
        for i, p in enumerate(items):
            if isinstance(p, str) and os.path.normcase(os.path.abspath(p)).startswith(head):
                items[i] = os.path.join(os.path.abspath(new), os.path.abspath(p)[len(head):])
                changed = True
    if changed:
        tmp = config_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, config_path)


def move_data(old, new):
    """保存データを旧フォルダから移し、使うフォルダを返す。移せないときは旧フォルダのまま使う。"""
    config = os.path.join(new, "config.json")
    if not os.path.isdir(old):
        try:                        # 移した直後に止まった場合の、書き換えのやり直し
            rewrite_paths(config, old, new)
        except Exception as e:
            notes.append("保存場所の書き換えに失敗しました: %r" % e)
        return new
    if os.path.isfile(config):
        return new
    try:
        if os.path.isdir(new):
            os.rmdir(new)           # 空のときだけ消える
        os.rename(old, new)
    except OSError as e:
        notes.append("保存データを移せないので、前のフォルダを使います: %r" % e)
        return old
    try:
        rewrite_paths(config, old, new)
    except Exception as e:
        notes.append("設定を書き換えられないので、前のフォルダに戻します: %r" % e)
        try:
            os.rename(new, old)
        except OSError:
            return new
        return old
    notes.append("保存データを引き継ぎました")
    return new


def data_dir(name, env_name):
    """使う保存先。環境変数の指定があれば、移さずにそのまま使う。"""
    env = os.environ.get(env_name) or os.environ.get(OLD_ENV)
    if env:
        return os.path.abspath(env)
    new, old = _default_dirs(name)
    return move_data(old, new)
