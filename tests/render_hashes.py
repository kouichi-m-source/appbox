"""全スキンを同じ乱数の種で描いて、画像のハッシュをJSONで出す。
使い方: python tests/render_hashes.py <リポジトリのフォルダ> <出力ファイル>
    python tests/render_hashes.py --compare before.json after.json
見た目を変えないはずの変更で、変更前後を同じPCで描いて比べるためのもの(PCが違うとフォントなどで値が変わる)。"""
import hashlib
import json
import os
import sys
import tempfile


def render(root):
    os.environ["APPCABINET_DATA"] = tempfile.mkdtemp(prefix="appcabinet-render-")
    os.environ["APPBOX_DATA"] = os.environ["APPCABINET_DATA"]    # 比較相手が改名前の場合
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from load_app import load_app
    app = load_app(os.path.abspath(root))

    def icon(_path, size=128):
        return app.placeholder_icon("a", size)

    def digest(im):
        return hashlib.sha256(im.tobytes()).hexdigest()

    result = {}
    paths = ["item%d" % i for i in range(7)]
    for skin in app.SKIN_KEYS:
        for variant in app.variant_names(skin):
            for style in app.STYLE_KEYS:
                normal, hover = app.render_closed(paths, 192, 192, style, skin, variant, 1234, icon_fn=icon)
                result["/".join((skin, variant, style))] = [digest(normal), digest(hover)]
            panel = app.render_panel_bg(skin, variant, 320, 240, 192, 1234, False)
            result["/".join((skin, variant, "panel"))] = digest(panel)
    return result


def compare(before, after):
    with open(before, encoding="utf-8") as f:
        a = json.load(f)
    with open(after, encoding="utf-8") as f:
        b = json.load(f)
    diff = sorted(k for k in set(a) | set(b) if a.get(k) != b.get(k))
    print("比べた画像: %d / 違うもの: %d" % (len(set(a) | set(b)), len(diff)))
    for k in diff[:20]:
        print("  " + k)
    if diff:    # 意図した見た目の変更もあるので、失敗にはせず、警告として出す
        print("::warning::描いた画像が変更前と %d 件違います" % len(diff))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")    # Windowsの既定の文字コードでは日本語を出せない
    if sys.argv[1] == "--compare":
        compare(sys.argv[2], sys.argv[3])
    else:
        with open(sys.argv[2], "w", encoding="utf-8") as f:
            json.dump(render(sys.argv[1]), f, ensure_ascii=False, sort_keys=True)
