"""ヘルプ(AI向けのスキン作成指示書を含む)。"""
import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from .common import APP_NAME, DATA_DIR, IS_WIN, entry_path
from .system import AUTOSTART_KEY, install_dir, launch, start_menu_dir
from .skins.user import SKINS_DIR, TEXTURES_DIR


# ---------------------------------------------------------------- ヘルプ(設定画面から開く)
# AIにスキンを作らせるための指示書(docs/skin_rules.md と同じ内容。設定画面のヘルプから保存できる)
AI_SKIN_MD = r'''# AppCabinet スキン作成の指示書(AI向け)

このファイルは、AppCabinet(Windows用の「箱」ランチャー)に追加するスキンのフォルダセットを、AIに作らせるための指示書です。**テーマ(例:「夜の駄菓子屋」「和紙の文箱」)と一緒に、このファイルをそのままAIに渡してください。**

---

## あなた(AI)への依頼

ユーザーは、このファイルとテーマを渡しています。次の順で、スキンのフォルダセットを完成させてください。

1. テーマから、スキンの見た目を決める(色・素材・形)。細かい確認は省き、ふさわしい案で進める。ユーザーが「色味だけ」「オプションだけ」「質感だけ」と書いたときは、下の②③④のうち、その1つだけを作る。何も書いていないときは、**①新しいスキン**を作る。
2. 画像は、コードで描いて作る(PythonのPillowが使える環境なら、それで描く)。外から画像を拾ってこない。各画像は、下の表のとおり**決まった名前・決まった大きさのPNG**にする。
3. `skin.json` などの json を、下の書き方どおりに書く。
4. 「9. 出す前の確認」を、実際にコードで実行して確かめる。
5. フォルダセットを、**zipファイル1つ**にまとめて渡す(zipが作れない環境なら、フォルダの中身をファイルごとに渡し、フォルダ構成を文章で示す)。zipを開くと、`<フォルダ名>\` の中に各ファイルがある形にする。
6. 最後に、次を短く書く。作ったスキンの名前、入れたファイルの一覧、気をつけてほしい点があればその点。

守ること:

- 作るのは**画像とjsonだけ**。`.py` `.exe` `.bat` などの実行できるファイルは入れない。
- フォルダ名は、半角の英数字と `_` `-` だけ(例: `night_dagashi`)。日本語や空白は避ける。
- 既存のスキンやフォルダの名前とぶつからないよう、フォルダ名はテーマに合う具体的なものにする(`skin1` や `test` は避ける)。
- 実在のキャラクター・ロゴ・商標を絵にしない。

---

## 1. AppCabinetとは

デスクトップに置く「箱」の中に、アプリやファイルのアイコンをしまっておくソフトです。箱には、**閉じた状態**と**開いた状態**があります。

- 閉じた状態: 箱の絵の中に、アイコンが少しだけ見える。
- 開いた状態: 箱がトレイのように広がり、アイコンがマス目に並ぶ。

スキンは、この2つの状態の「箱の絵」です。

### 閉じた状態の重なり(奥から手前)

1. `closed_back.png` … いちばん奥の絵(箱の本体・内側)
2. アイコン … `closed_clip.png` の白い範囲にだけ見える。`closed_box` の範囲に並ぶ
3. `closed_front.png` … アイコンより手前の絵(箱の縁・手前の板・テープなど)

「アイコンが箱の中にしまわれて、縁の奥から顔をのぞかせている」ように見えるよう、`closed_back` は箱の内側、`closed_front` は手前の縁にします。手前の縁がいらない箱なら、`closed_front.png` は省けます。

### 開いた状態の重なり

1. `panel_back.png` … トレイの背景(枠・底)
2. アイコン(マス目)
3. `panel_front.png` … 手前の絵(省略可)

アイコンが並ぶ場所は `panel_inset`(枠の内側の余白)で決まります。枠の絵は、その内側が空いているようにします。

---

## 2. 作れるもの(4種類)

| 種類 | 何を作る | 置くフォルダ |
|---|---|---|
| ① 新しいスキン | 閉・開の絵と `skin.json` | `skins\<フォルダ名>\` |
| ② 既存スキンの色味 | `skin.json` だけ(画像なし) | `skins\<フォルダ名>\` |
| ③ 既存スキンのオプションの選択肢 | `skin.json` と画像 | `skins\<フォルダ名>\` |
| ④ 質感 | `texture.json` と模様の画像 | `textures\<フォルダ名>\` |

フォルダセットを作るときは、①②③は `skins\` の下、④は `textures\` の下に置く形にしてください(zipの中は、フォルダ名から始めてかまいません。どちらの下に置くかを、最後の説明に書く)。

---

## 3. 画像のサイズとファイル名

すべてPNG(透明あり)。1枚12MB・4096px以内。**サイズが決まりと違うと拡大縮小されて歪むので、必ず次のサイズで作ります。**

| ファイル名 | 役割 | サイズ |
|---|---|---|
| `closed_back.png` | 閉じた状態の、アイコンより奥の絵(①は必須) | 600×400 |
| `closed_front.png` | 閉じた状態の、アイコンより手前の絵(省略可) | 600×400 |
| `closed_clip.png` | 閉じた状態で、アイコンが見える範囲。**白=見える、黒=隠す**(白黒のみ。省略可) | 600×400 |
| `panel_back.png` | 開いた状態の背景(①は必須) | 720×480 |
| `panel_front.png` | 開いた状態の手前の絵(省略可) | 720×480 |
| `closed_material_mask.png` | 閉じた状態で、質感を塗る場所(白=塗る。省略可) | 600×400 |
| `panel_material_mask.png` | 開いた状態で、質感を塗る場所(白=塗る。省略可) | 720×480 |
| `tile.png`(④。名前は `texture.json` で変えられる) | 質感の模様。**上下左右がつながる**こと | 256×256 |

画像づくりの注意:

- 箱の**外形は、`closed_back` と `closed_front` の透明でない部分から自動で決まります**。箱の外側は完全な透明にします。半透明の縁は、透明か不透明かに二分されて切られるので、縁のぼかしや外側の影(ドロップシャドウ)は描かない。
- 四隅に余白(10〜20px)を残し、絵が画像の端で切れないようにする。
- `closed_clip.png` は、アイコンを見せたい窓の形を白で塗り、ほかは黒にします。箱の口や、手前の板の上端の線に沿わせると、「しまってある」ように見えます。
- 箱は、設定によって縦横の比率が変わり、画像はその大きさへ引き伸ばして使われます。細い線や小さな文字に頼らず、多少伸び縮みしても崩れない絵にする。

---

## 4. ① 新しいスキン

`skins\<フォルダ名>\` に、`skin.json`(必須)、`closed_back.png`(必須)、`panel_back.png`(必須)、ほかの画像(任意)を置きます。

```json
{
  "name": "夜の駄菓子屋",
  "text": "#fff2d6",
  "tshadow": "#2a1408",
  "accent": "#ffb84a",
  "closed_box": [0.10, 0.15, 0.90, 0.85],
  "panel_inset": [0.20, 0.22, 0.15, 0.15],
  "options": {
    "テープ": { "あり": { "closed_front": "tape.png" } }
  }
}
```

| キー | 意味 |
|---|---|
| `name` | 表示名(20文字まで。無ければフォルダ名) |
| `text` `tshadow` | 開いた状態のアイコンの名前の、文字の色と縁取りの色。**背景(`panel_back`)の上で読める色**にする |
| `accent` | ホバー時の輪や、隠れた件数「+N」の色。箱の絵の上で目立つ色 |
| `closed_box` | 閉じた状態でアイコンを並べる範囲 [左,上,右,下]。画像全体を1とした位置。`closed_clip` の白い範囲と、だいたい重ねる |
| `panel_inset` | 開いた状態で、枠の内側の余白 [左,上,右,下]。**アイコンの1マスの大きさを1とした割合**。枠が太いほど大きくする |
| `options` | このスキン専用のオプション(「6. オプションの書き方」。省略可) |

- 色は `"#rrggbb"` の形。
- `closed_box` は、箱の口にあたる位置にします。アイコンは、この範囲に並んだうえで、`closed_clip` の白い部分にだけ見えます。

---

## 5. ② 既存スキンの色味

`skins\<フォルダ名>\skin.json` だけを置きます。画像は要りません。

```json
{
  "extends": "wood",
  "variants": {
    "桜": {
      "rim": ["#d98aa0", "#f4c6d2"],
      "floor": ["#a8566e", "#c97a92"],
      "text": "#fff0f4", "tshadow": "#3a1020", "accent": "#ffc0d0"
    }
  }
}
```

`extends` に、追加先の内部名を書きます。書かなかった色は、そのスキンの最初の色味から引き継ぎます。`text` `tshadow` `accent` は必ず読める色にしてください(読めない色味は追加されません)。

組み込みスキンの内部名と、色のキー:

| 内部名 | スキン | 色のキー |
|---|---|---|
| `simple` `line` | シンプル・ライン | `plate` `edge` `accent` `text` `tshadow` |
| `wood` | 木箱 | `rim`(2色) `floor`(2色) `text` `tshadow` `accent` |
| `tin` | 缶 | `base` `text` `tshadow` `accent` |
| `ice` | 氷 | `light` `deep` `tint` `fog` `text` `tshadow` `accent` |
| `bag` | 布袋 | `cloth` `rope` `lining` `text` `tshadow` `accent` |
| `chest` | 宝箱 | `p0` `p1` `b0` `b1` `bd` `inner` `side` `wood`(true/false) `text` `tshadow` `accent` |
| `carton` | 段ボール箱 | `text` `tshadow` `accent` |
| `pbag` | 紙袋 | `pk` `pk_l` `pk_d`(紙の色・明・暗) `in0` `in1`(内側) `fr0` `fr1`(手前の壁) `text` `tshadow` `accent` |
| `user:<フォルダ名>` | 追加した新スキン | `text` `tshadow` `accent` |

2色のキー(`rim` `floor`)は、`["#上の色", "#下の色"]` の形です。

---

## 6. ③ オプションの書き方(①③共通)

オプションは、設定画面に「名前で選ぶプルダウン」として出ます。グループ(プルダウン)の中に、選択肢を並べます。

```json
{
  "extends": "wood",
  "options": {
    "蓋": {
      "すりガラス": {
        "closed_front": "frost_closed.png",
        "panel_front":  "frost_panel.png"
      }
    }
  }
}
```

- グループ名が、すでにあるものなら、そのプルダウンに選択肢が加わります。無ければ、新しいプルダウンができ、最初の選択肢は自動で「なし」になります。
- 1つの選択肢に書ける画像は、`closed_back` `closed_front` `closed_clip` `panel_back` `panel_front` です。サイズは「3. 画像のサイズ」と同じ。画像のファイル名は自由に決めてかまいません(フォルダ内のPNGの名前を書く)。
- `"mode"`: 省略すると `"overlay"`(スキンの絵の上に重ねる)。`"replace"` にすると、その層をスキンの絵と差し替えます。蓋の形ごと変えたいときに使います。
- `closed_clip` は、重ねではなく、いつでも差し替えです。
- 重ねる絵は、透明な背景に、足したい部分(すりガラスの板、テープなど)だけを描きます。

組み込みスキンの、すでにあるプルダウン:

| スキン | グループ | 選択肢 |
|---|---|---|
| `line` | 内側 | 塗らない / 薄く塗る |
| `simple` `line` | 形 | 丸み / 丸 / 四角 |
| `wood` | 蓋 | なし / ガラス / 箱書き / 紐付き / 箱書き+紐付き |
| `tin` | 蓋 | なし / ガラス / 無地・銀 / 無地・金 / 無地・青缶 / 無地・赤缶 / 柄・クリスマス / 柄・ティータイム |
| `carton` | 閉じ方 | 0枚 / 1枚 / 2枚 / 3枚 / 4枚 |
| `pbag` | 口 | 見える / 見えない |

---

## 7. ④ 質感

`textures\<フォルダ名>\` に、`texture.json` と模様の画像を置きます。

```json
{ "name": "麻布", "tile": "tile.png", "mode": "shade" }
```

- `tile`: 模様の画像。省略すると `tile.png`。256×256で、つなぎ目が見えないように作ります(上下左右をつなげても境目が出ない)。
- `mode`: `"shade"`(省略時)は、スキンの明暗(影・陰影)を残して模様を載せます。`"replace"` は、模様をそのまま塗ります。
- 質感は、**質感マスクを持つスキン**(①で `closed_material_mask.png` か `panel_material_mask.png` を置いたスキン)だけに出ます。組み込みスキンには出ません。質感を使えるスキンを一緒に作るときは、①にマスクを入れます。
- 「なし」という名前は使えません。

---

## 8. 名前のつき方

| 名前 | 決まり方 |
|---|---|
| スキンの表示名 | `skin.json` の `"name"`。無ければフォルダ名。20文字まで |
| スキンの内部名 | `user:` + フォルダ名。②③の `extends` に書くときに使う |
| 色味の名前 | ②の `"variants"` のキー |
| オプションのグループ名・選択肢名 | ③の `"options"` のキー。各20文字まで。`/` `\` `..` は使えない |
| 質感の名前 | `texture.json` の `"name"`。無ければフォルダ名 |

---

## 9. 出す前の確認(コードで実行すること)

次を、実際に確かめてから渡してください。

- [ ] 画像はすべてPNGで、ファイル名とサイズが「3. 画像のサイズ」と一致している(下のコードで検査する)
- [ ] `closed_back.png` と `closed_front.png` の外側が透明で、四隅に余白がある
- [ ] `closed_clip.png` は白黒だけで、白い範囲が箱の口に沿っている
- [ ] `closed_box` が `closed_clip` の白い範囲とほぼ重なっている
- [ ] `text` `tshadow` が `panel_back` の上で読める
- [ ] jsonが正しい形式で、書いた画像のファイル名がフォルダ内に実在する
- [ ] フォルダ内に、PNGとjson以外のファイルが無い
- [ ] フォルダ名が半角英数と `_` `-` だけ

検査のコード例:

```python
import json, os, sys
from PIL import Image

SIZES = {"closed_back.png": (600, 400), "closed_front.png": (600, 400), "closed_clip.png": (600, 400),
         "panel_back.png": (720, 480), "panel_front.png": (720, 480),
         "closed_material_mask.png": (600, 400), "panel_material_mask.png": (720, 480)}

def check(folder):
    for f in sorted(os.listdir(folder)):
        p = os.path.join(folder, f)
        if f.endswith(".json"):
            json.load(open(p, encoding="utf-8"))
        elif f.endswith(".png"):
            im = Image.open(p)
            want = SIZES.get(f)
            ok = (want is None) or im.size == want
            print(("OK " if ok else "NG ") + f, im.size)
        else:
            print("NG 入れてはいけないファイル:", f)

check(sys.argv[1])
```

---

## 10. 守ること(AppCabinetの安全のための決まり)

- AppCabinetが読み込むのは、上の表の名前のPNGと、`skin.json` `texture.json` だけです。コードは実行されません。
- フォルダの外のファイルや、`..` を含む名前は読みません。
- 読み込みに失敗したものや、サイズの違いの警告は、`error.log` に記録されます。
- 追加したあとは、AppCabinetを起動し直すと反映されます。
'''


def _help_files():
    exe = sys.executable if getattr(sys, "frozen", False) else entry_path()
    return ("【このアプリのファイル構成】\n\n"
            "■ アプリ本体\n"
            "  いま動いているファイル: %s\n"
            "  exe版は、初回に「専用の置き場所へ移しますか」で「はい」を選ぶと\n"
            "  %s\n"
            "  へ移ります。\n\n"
            "■ データの保存場所(すべてこの中)\n"
            "  %s\n"
            "    config.json … 箱の設定(中のアプリの場所を含むので、公開しないでください)\n"
            "    config.broken-日時.json … 設定を読み込めなかったときの控え(同じく公開しないでください)\n"
            "    error.log   … エラーや起動の記録\n"
            "    boxes\\<箱のid>\\ … 箱に入れたファイルの実体(右クリック「専用フォルダを開く」で開けます)\n"
            "    skins\\<スキン名>\\ … 自作スキンの画像(あるときだけ)\n\n"
            "■ Windowsに登録されるもの\n"
            "  ・自動起動(オンのとき): レジストリ HKEY_CURRENT_USER\\%s の「%s」\n"
            "  ・スタートメニューのショートカット(exe版で置き場所へ移したとき)\n"
            "    %s\n\n"
            "■ 保存場所を変えたいとき\n"
            "  環境変数 APPCABINET_DATA にフォルダを指定して起動します。") % (
        exe, install_dir(), DATA_DIR, AUTOSTART_KEY, APP_NAME, os.path.join(start_menu_dir(), "AppCabinet.lnk"))


def _help_uninstall():
    return ("【アンインストールのしかた】\n\n"
            "AppCabinetにはインストーラーがありません。次の順で片付けます。\n\n"
            "1. 箱を右クリックしたメニュー、またはトレイのメニューの「アプリを片付ける…」を押す。\n"
            "   内容が表示され、確認してから次を行います。\n"
            "     ・すべての箱の中身をデスクトップへ戻す(1つでも戻せなければ中止)\n"
            "     ・箱を削除する\n"
            "     ・Windowsの自動起動の登録を解除する\n"
            "     ・config.json(控えの config.broken-*.json も含む)と error.log を削除する\n"
            "     ・AppCabinetを終了する\n\n"
            "2. 本体の削除\n"
            "   ・専用の置き場所へ移した exe 版: 終了後に本体と、スタートメニューのショートカットも自動で削除されます。\n"
            "   ・それ以外(exeを好きな場所に置いている・.pywで動かしている): 終了後に、そのファイルを自分で削除してください。\n\n"
            "3. 残るもの\n"
            "   ・自作スキンの画像(%s)は消しません。不要なら、フォルダごと自分で削除してください。\n"
            "   ・デスクトップへ戻したファイルは、そのまま残ります。\n\n"
            "注意\n"
            "  ・本体のファイルを先に消しても、動いているAppCabinetは止まりません(トレイの「終了」で止めます)。\n"
            "  ・自動起動をオンにしたまま本体を消しても、起動時のコマンドは「ファイルがあれば起動」の形なので、エラーにはなりません。\n"
            "    登録そのものは、先に「アプリを片付ける…」を実行すると消えます。") % SKINS_DIR


def _help_skin():
    return ("【スキン追加のルール】\n\n"
            "■ 作ったスキンのフォルダを置く場所\n"
            "  新しいスキン・色味・オプション … %s\n"
            "  質感 … %s\n"
            "  この中に、スキンごとのフォルダ(例: night_dagashi\\)をそのまま入れます。置いたあとは、AppCabinetを起動し直します。\n"
            "  ※ 場所は、いま使っているパソコンのユーザーに合わせて自動で決まります。\n"
            "  ※ 下の「フォルダを開く」ボタンで、スキンの置き場を開けます。\n\n"
            "■ AIにスキンを作らせるとき\n"
            "  1. 下の「AI用の指示書(MD)を保存…」で、指示書を保存する\n"
            "  2. 指示書のファイルと、作りたいテーマ(例: 夜の駄菓子屋)を、AIに渡す\n"
            "  3. AIが作ったzipを展開し、中のフォルダを上の置き場に入れる\n"
            "  (指示書には、置き場の場所は書かれていません)\n\n"
            "■ ルールのあらまし\n"
            "画像と json だけで、スキンを足せます。コードは使わず、実行もしません。\n\n"
            "■ 追加できるもの\n"
            "  1. 新しいスキン … %s\\<フォルダ名>\\\n"
            "  2. 既存スキンの色味 … 同じ場所に skin.json だけ(\"extends\": \"wood\" のように追加先を書く)\n"
            "  3. 既存スキンのオプションの選択肢(すりガラス・半開きなど) … 同じ場所に skin.json と画像\n"
            "  4. 質感 … %s\\<フォルダ名>\\ に texture.json と模様の画像\n\n"
            "■ ファイル名とサイズ(PNG。1枚12MB・4096px以内)\n"
            "  closed_back.png / closed_front.png / closed_clip.png … 閉じた状態(600×400)\n"
            "  panel_back.png / panel_front.png … 開いた状態(720×480)\n"
            "  closed_material_mask.png(600×400) / panel_material_mask.png(720×480) … 質感を塗る場所(白=塗る)\n"
            "  質感の模様 tile.png … 256×256、つなぎ目なし\n"
            "  サイズが違うと、警告を error.log に残して、拡大縮小して使います。\n\n"
            "■ 名前のつき方\n"
            "  ・スキンの表示名 … skin.json の \"name\"(無ければフォルダ名)\n"
            "  ・色味・オプションのグループ名・選択肢名 … json のキー(各20文字まで)\n"
            "  ・質感の名前 … texture.json の \"name\"\n\n"
            "■ オプション(設定画面のプルダウン)の足し方\n"
            "  \"options\": { \"蓋\": { \"すりガラス\": { \"closed_front\": \"frost.png\" } } }\n"
            "  ・既存のグループ名(蓋・閉じ方・口・内側)なら、そのプルダウンに選択肢が増える\n"
            "  ・\"mode\": \"replace\" で、スキンの絵を差し替える(省略時は上に重ねる)\n\n"
            "■ 守ること\n"
            "  ・読むのは決まった名前のPNGと json だけ。フォルダの外は読みません。\n"
            "  ・他人から受け取ったフォルダも、画像と json だけか確認してから置いてください。\n"
            "  ・色キー、skin.json の全項目、質感の書き方は、リポジトリの docs\\skin_rules.md にあります。\n"
            "  ・見本: skins_sample\\sample_note、textures_sample\\sample_linen") % (SKINS_DIR, TEXTURES_DIR, SKINS_DIR, TEXTURES_DIR)


def show_help(parent, start=0, restart=None):
    """読むだけのヘルプ。1つのウィンドウに、3つの項目をタブで並べる。"""
    tabs = [("ファイル構成", _help_files(), DATA_DIR), ("アンインストールのしかた", _help_uninstall(), None),
            ("スキン追加のルール", _help_skin(), SKINS_DIR)]
    win = tk.Toplevel(parent)
    win.title("ヘルプ")
    win.geometry("680x520")
    bf = ttk.Frame(win, padding=(10, 6))
    bf.pack(side="bottom", fill="x")
    nb = ttk.Notebook(win)
    nb.pack(fill="both", expand=True, padx=10, pady=(10, 0))
    folders = []

    def opn():
        fld = folders[nb.index("current")]
        if not fld:
            return
        try:
            os.makedirs(fld, exist_ok=True)
        except OSError:
            pass
        launch(fld, parent=win)
    def save_md():
        path = filedialog.asksaveasfilename(
            parent=win, title="AI用の指示書(MD)を保存", defaultextension=".md", initialfile="AppCabinet_skin_rules_for_AI.md",
            filetypes=[("Markdown", "*.md"), ("すべて", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(AI_SKIN_MD)
        except OSError as e:
            messagebox.showerror("保存できませんでした", str(e), parent=win)
            return
        messagebox.showinfo("保存しました", "%s\n\nこのファイルと作りたいテーマを、AIに渡してください。" % path, parent=win)
    def do_restart():
        if restart is None:
            return
        if messagebox.askyesno("アプリ再起動", "AppCabinetを再起動します。追加したスキンが反映されます。\nよろしいですか?", parent=win):
            restart()
    btn_rs = ttk.Button(bf, text="アプリ再起動", command=do_restart)
    btn = ttk.Button(bf, text="フォルダを開く", command=opn)
    btn_md = ttk.Button(bf, text="AI用の指示書(MD)を保存…", command=save_md)
    ttk.Button(bf, text="閉じる", command=win.destroy).pack(side="right")
    for title, text, fld in tabs:
        fr = ttk.Frame(nb)
        sb = ttk.Scrollbar(fr)
        sb.pack(side="right", fill="y")
        t = tk.Text(fr, wrap="word", yscrollcommand=sb.set, padx=8, pady=6, relief="flat", bg="#fbfbfb",
                    font=(("Yu Gothic UI" if IS_WIN else "TkDefaultFont"), 10))
        t.pack(side="left", fill="both", expand=True)
        sb.config(command=t.yview)
        t.insert("1.0", text)
        t.config(state="disabled")
        nb.add(fr, text=title)
        folders.append(fld)

    def on_tab(_e=None):
        i = nb.index("current")
        if folders[i]:
            btn.pack(side="left")
        else:
            btn.pack_forget()
        btn_md.pack_forget()
        btn_rs.pack_forget()
        if i == 2:
            btn_md.pack(side="left", padx=(6, 0))
            if restart is not None:
                btn_rs.pack(side="left", padx=(6, 0))
    nb.bind("<<NotebookTabChanged>>", on_tab)
    nb.select(start)
    on_tab()
    win.bind("<Escape>", lambda _e: win.destroy())
    win.focus_set()
    return win
