# AppBox スキン追加のルール

画像と `json` だけでスキンを足せます。コードは書かず、実行もしません。追加できるものは次の4種類です。

| 追加するもの | 置く場所 | 何が増えるか |
|---|---|---|
| ① 新しいスキン | `skins\<フォルダ名>\` | 「見た目」の選択肢 |
| ② 既存スキンへの追加(色味) | `skins\<フォルダ名>\`(`extends` を書く) | 既存スキンの「色味」 |
| ③ 既存スキンへの追加(オプション) | 同上 | 既存スキンの設定のプルダウンの選択肢 |
| ④ 質感 | `textures\<フォルダ名>\` | 質感マスクを持つスキンの「質感」 |

置き場所の元は `%APPDATA%\AppBox\`(環境変数 `APPBOX_DATA` で変えた場合はそのフォルダ)です。設定画面の「ヘルプ」から、フォルダを開けます。追加したあとは、AppBoxを起動し直してください。

## 1. 名前のつき方

| 名前 | 決まり方 |
|---|---|
| スキンの表示名 | `skin.json` の `"name"`。無ければフォルダ名。20文字まで |
| スキンの内部名 | `user:` + フォルダ名。②③で `extends` に書くときに使う |
| 色味の名前 | ②の `"variants"` のキー |
| オプションのグループ名・選択肢名 | ③の `"options"` のキー。各20文字まで。`/` `\` `..` は使えない |
| 質感の名前 | `texture.json` の `"name"`。無ければフォルダ名。「なし」は使えない |
| 組み込みスキンの内部名 | `simple` `line` `wood` `tin` `ice` `bag` `chest` `carton` `pbag` |

同じ表示名のスキンがすでにあると、後から読み込んだほうに「(追加)」が付きます。

## 2. 画像のサイズとファイル名

PNG(透明あり)です。1枚12MB・4096px以内。**サイズが違う画像は、警告を `error.log` に記録して、拡大縮小して使います**(箱の縦横比と合わないと歪みます)。

| ファイル名 | 役割 | サイズ |
|---|---|---|
| `closed_back.png` | 閉じた状態の、アイコンより奥の絵 | 600×400 |
| `closed_front.png` | 閉じた状態の、アイコンより手前の絵 | 600×400 |
| `closed_clip.png` | 閉じた状態でアイコンが見える範囲(白=見える、黒=隠す。透明は使わず白黒) | 600×400 |
| `panel_back.png` | 開いた状態の背景 | 720×480 |
| `panel_front.png` | 開いた状態の手前の絵 | 720×480 |
| `closed_material_mask.png` | 閉じた状態で、質感を塗る場所(白=塗る) | 600×400 |
| `panel_material_mask.png` | 開いた状態で、質感を塗る場所(白=塗る) | 720×480 |
| `tile.png`(質感。名前は `texture.json` で変えられる) | 質感の模様。つなぎ目なし | 256×256 |

ファイル名は `skin.json` から別の名前で指すこともできます(オプションの画像)。**フォルダの外は読みません。**

## 3. ① 新しいスキン

`skins\<フォルダ名>\` に、次を置きます。

- `skin.json`(必須)
- `closed_back.png`(必須)、`panel_back.png`(必須)
- ほかの画像(任意)

```json
{
  "name": "サンプル(ふせん)",
  "text": "#3a3220",
  "tshadow": "#fffbe8",
  "accent": "#d08a00",
  "closed_box": [0.10, 0.15, 0.90, 0.85],
  "panel_inset": [0.20, 0.22, 0.15, 0.15],
  "options": {
    "テープ": { "あり": { "closed_front": "tape.png" } }
  }
}
```

| キー | 意味 |
|---|---|
| `name` | 表示名 |
| `text` `tshadow` | 開いた状態の名前の文字色と縁取り色 |
| `accent` | ホバー時の輪、隠れた件数「+N」の色 |
| `closed_box` | 閉じた状態でアイコンを並べる範囲 [左,上,右,下]。画像全体を1とした位置 |
| `panel_inset` | 開いた状態の枠の内側の余白 [左,上,右,下]。1マスの大きさを1とした割合 |
| `options` | このスキン専用のオプション(下の「⑤ オプションの書き方」) |

- 外形は、`closed_back.png` と `closed_front.png` の透明部分から自動で決まります。半透明の縁は0か1で判定され、切られます。
- 質感を使いたいときは、`closed_material_mask.png` と `panel_material_mask.png` を置きます。どちらかがあれば「質感」のプルダウンが出ます。

## 4. ② 既存スキンへの追加(色味)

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

色のキーは、スキンごとに違います。

| スキン | 色のキー |
|---|---|
| `simple` `line` | `plate` `edge` `accent` `text` `tshadow` |
| `wood` | `rim`(2色) `floor`(2色) `text` `tshadow` `accent` |
| `tin` | `base` `text` `tshadow` `accent` |
| `ice` | `light` `deep` `tint` `fog` `text` `tshadow` `accent` |
| `bag` | `cloth` `rope` `lining` `text` `tshadow` `accent` |
| `chest` | `p0` `p1` `b0` `b1` `bd` `inner` `side` `wood`(true/false) `text` `tshadow` `accent` |
| `carton` `pbag` | `text` `tshadow` `accent` |
| 追加したスキン(`user:…`) | `text` `tshadow` `accent` |

色は `"#rrggbb"` の形です。

## 5. ⑤ オプションの書き方(① ③ 共通)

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

- グループ名が、すでにあるもの(組み込みでは `蓋` `閉じ方` `口` `内側`)なら、そのプルダウンに選択肢が加わります。無ければ、新しいプルダウンができ、最初の選択肢は自動で「なし」になります。
- 1つの選択肢に書ける画像は、`closed_back` `closed_front` `closed_clip` `panel_back` `panel_front` です。サイズは上の表と同じです。
- `"mode"`: 省略すると `"overlay"`(スキンの絵の上に重ねる)。`"replace"` にすると、その層をスキンの絵と差し替えます(段ボール箱の「半開き」のように、蓋の形ごと変えたいとき)。
- `closed_clip` は、重ねではなく、いつでも差し替えです。

組み込みスキンの既存のプルダウン(今は新しい選択肢を足せる場所):

| スキン | グループ | 選択肢 |
|---|---|---|
| `line` | 内側 | 塗らない / 薄く塗る |
| `wood` `tin` | 蓋 | なし / ガラス |
| `carton` | 閉じ方 | 1枚 / 2枚 / 3枚 / 4枚 |
| `pbag` | 口 | 見える / 見えない |

## 6. ④ 質感

`textures\<フォルダ名>\` に、`texture.json` と模様の画像を置きます。

```json
{ "name": "麻布", "tile": "tile.png", "mode": "shade" }
```

- `tile`: 模様の画像。省略すると `tile.png`。256×256で、つなぎ目が見えないように作ります。箱の大きさに合わせて拡大縮小し、敷き詰めます。
- `mode`: `"shade"`(省略時)は、スキンの明暗(影・陰影)を残して模様を載せます。`"replace"` は、模様をそのまま塗ります。
- 質感は、**質感マスクを持つスキン**(③で `closed_material_mask.png` か `panel_material_mask.png` を置いたスキン)だけに出ます。組み込みスキンには出ません。

## 7. 守ること

- 読み込むのは、上の表の名前のPNGと、`skin.json` `texture.json` だけです。フォルダの外のファイルや、`..` を含む名前は読みません。
- 他人から受け取ったフォルダも、画像と `json` だけであることを確認してから置いてください。
- 読み込みに失敗したものや、決まりと違うサイズの警告は、`%APPDATA%\AppBox\error.log` に記録されます。
- スキンを消すときは、フォルダごと削除します。そのスキンを使っていた箱は、「シンプル」に戻ります。
- 追加するフォルダの見本は、リポジトリの `skins_sample\sample_note\` と `textures_sample\sample_linen\` です。
