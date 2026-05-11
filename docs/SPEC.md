# Minecraft Education 写真抽出 Webアプリ 仕様書

## 概要

Minecraft EducationのPDFポートフォリオから写真を抽出してZIPでダウンロードできる
Flaskベースのローカル/小規模デプロイ向けWebアプリ。ブラウザでPDFをドラッグ&ドロップ
するとZIPが返ってくる。

## 起動方法

```bash
cd src
uv sync
uv run python app.py
```

ブラウザで `http://localhost:5000` を開く。

## ファイル構成

```
mccamera_extractor/
├── .gitignore
├── README.md
├── docs/
│   └── SPEC.md               # 本ファイル（仕様書）
└── src/                       # デプロイ単位（コピーすればそのまま動く）
    ├── pyproject.toml         # 依存パッケージ・プロジェクト定義
    ├── uv.lock                # 依存ロックファイル
    ├── app.py                 # Flaskアプリ（ルーティングのみ、約60行）
    ├── extractor.py           # 抽出ロジック（フレームワーク非依存、約110行）
    └── templates/
        └── index.html         # シングルページUI（HTML+CSS+JS、約200行）
```

## アーキテクチャ

```
[ブラウザ]                          [Flask app.py]              [extractor.py]
   │                                     │                          │
   │ ① GET /                             │                          │
   │ ──────────────────────────────────→│                          │
   │ ←──── index.html ───────────────── │                          │
   │                                     │                          │
   │ ② PDFをドラッグ&ドロップ            │                          │
   │ ③ POST /preview                     │                          │
   │    (multipart/form-data)            │                          │
   │ ──────────────────────────────────→│                          │
   │                                     │ extract_photos_from_pdf()│
   │                                     │ ────────────────────────→│
   │                                     │ ←─── [(filename, bytes)]│
   │                                     │ make_thumbnail_data_url()│
   │                                     │ ────────────────────────→│
   │                                     │ ←─── data:image/jpeg... │
   │                                     │ セッションに画像保存     │
   │ ←──── JSON (thumbnails) ──────────│                          │
   │ ④ サムネイルグリッド表示・選択      │                          │
   │                                     │                          │
   │ ⑤ POST /download                   │                          │
   │    (JSON: session_id + filenames)   │                          │
   │ ──────────────────────────────────→│                          │
   │                                     │ セッションから画像取得   │
   │                                     │ build_zip_bytes()        │
   │                                     │ ────────────────────────→│
   │                                     │ ←──── ZIPバイト列 ──────│
   │ ←──── application/zip ────────────│                          │
   │ ⑥ ブラウザが自動ダウンロード        │                          │
```

**重要な設計判断:** `extractor.py` はFlaskに依存しない純粋なロジック。
バイト列ベースのインターフェース（`pdf_bytes -> [(filename, png_bytes)]`）にしてあるので、
CLI版・FastAPI移行・AWS Lambda化・テスト等への流用が容易。

## API仕様

### `GET /`
トップページ（`templates/index.html`）を返す。

### `POST /preview`

PDFから画像を抽出し、サムネイル一覧をJSON返却する。フルサイズ画像はサーバーのメモリセッションに保持（TTL: 10分）。

**リクエスト** (`multipart/form-data`):

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `pdfs` | File[] | ✓ | PDFファイル（複数可、`.pdf`以外は無視） |
| `crop` | "true" \| "false" | | ポラロイド枠を切り取るか（デフォルト: true） |

**レスポンス**:

| ステータス | Content-Type | 内容 |
|---|---|---|
| 200 | `application/json` | `{"session_id": "...", "images": [{"filename": "...", "thumbnail": "data:image/jpeg;base64,..."}]}` |
| 400 | `application/json` | `{"error": "メッセージ"}` |
| 413 | `application/json` | ファイル過大（100MB超） |

### `POST /download`

プレビューで選択された画像をZIPで返す。セッションは使い捨て（ダウンロード後に削除）。

**リクエスト** (`application/json`):

| フィールド | 型 | 必須 | 説明 |
|---|---|---|---|
| `session_id` | string | ✓ | `/preview` で返されたセッションID |
| `filenames` | string[] | ✓ | ダウンロードするファイル名のリスト |

**レスポンス**:

| ステータス | Content-Type | 内容 |
|---|---|---|
| 200 | `application/zip` | 選択された写真を含むZIP（`minecraft_photos.zip`） |
| 400 | `application/json` | `{"error": "メッセージ"}` |

## 制限

- **最大アップロードサイズ**: 100MB（`MAX_CONTENT_LENGTH`で設定）
- **タイムアウト**: Flask開発サーバーはデフォルトでなし。本番デプロイ時はWSGIサーバー（gunicorn等）の設定に依存。
- **同時実行**: 開発サーバー（`app.run`）はシングルスレッド。複数ユーザー想定なら gunicorn 等を使う。

## コア抽出ロジック（再掲）

`extractor.py` の主要関数:

### `extract_raster_images(page)`
PyMuPDFの `page.get_images(full=True)` でxref一覧を取得し、`extract_image()` で
バイト列として取り出してPILで読み込む。タイトルページなど画像のないページは空リスト。

### `crop_polaroid_frame(pil_img)`
画像の中央を通る縦線・横線をスキャンし、白枠から写真本体への明度切り替わりを検出。
- 連続`window=5`ピクセルの平均輝度が`content_brightness=220`を下回る位置を境界とみなす
- 4辺すべて検出できればクロップ、失敗時は原画返却（クラッシュしない）

**なぜ中央線スキャンか:** 行/列全体での暗ピクセルカウントだと枠の角マーカーが
誤検出される。中央線なら枠の中央のクリーンな部分を通るので確実。

### `extract_photos_from_pdf(pdf_bytes, source_name, crop=True, min_size=50)`
PDFバイト列から全写真を抽出。`(filename, png_bytes)` のリストを返す。
`min_size`未満のものは誤検出として除外。

### `make_thumbnail_data_url(png_bytes, max_width=200)`
PNGバイト列からサムネイルJPEGのdata URLを生成。幅`max_width`に縮小（アスペクト比維持）、
JPEG quality=75でbase64エンコード。プレビュー画面のグリッド表示に使用。

### `build_zip_bytes(photos)`
`(filename, bytes)` のリストをZIPバイト列にする。`ZIP_DEFLATED`で圧縮。

## UI仕様（templates/index.html）

2フェーズ構成:

### アップロード画面（uploadSection）
- ドラッグ&ドロップとファイル選択ボタンの両対応
- 選択中ファイルのリスト表示、個別削除可能
- ポラロイド枠のクロップON/OFFをチェックボックスで切替
- 「写真を抽出」ボタンで `/preview` へPOST
- 処理中スピナー、エラー表示

### プレビュー画面（previewSection）
- サムネイルをグリッド表示（`auto-fill, minmax(160px, 1fr)`）
- 画像カードクリックで選択/解除トグル（選択時は緑ボーダー）
- ツールバー: 「戻る」ボタン、「すべて選択/解除」ボタン、選択数表示（「3 / 5 枚選択中」）
- 「選択した写真をダウンロード」ボタンで `/download` へPOST → ZIP自動ダウンロード
- 0枚選択時はダウンロードボタン無効化

### 共通
- 単一ページ、外部CSS/JSライブラリ非依存（バニラJS）
- アースカラー（Minecraft的）の落ち着いた配色
- `max-width: 960px`（グリッド表示に合わせて拡大）

## エッジケース

| ケース | 挙動 |
|---|---|
| PDFが未選択 | 400 `"PDFファイルが選択されていません"` |
| `.pdf`以外を含む混合アップロード | `.pdf`のみ処理、それ以外は無視 |
| PDF処理中の例外 | 400 `"{ファイル名} の処理中にエラー: ..."` |
| 写真が1枚も見つからない | 400 `"写真が見つかりませんでした"` |
| 100MB超のアップロード | 413 `"ファイルが大きすぎます"` |
| タイトルページのみのPDF | 「写真が見つかりませんでした」（正常） |
| セッション期限切れ（10分） | 400 `"セッションが見つかりません（期限切れの可能性があります）"` |
| 0枚選択でダウンロード | ボタンが無効化されているため不可 |

## デプロイ時の検討事項

ローカル個人利用なら `python app.py` で十分。複数人や常時稼働なら:

```bash
# 本番デプロイ例
cd src
uv add gunicorn
uv run gunicorn -w 2 -b 0.0.0.0:8000 app:app
```

リバースプロキシ（nginx等）の後段に置くのが一般的。HTTPS終端もそこで行う。

## 将来の拡張

- **進捗表示**: 多数PDF処理時にSSE/WebSocketで進捗ストリーム
- **キャプション抽出**: PDFテキストレイヤーから写真キャプションを読み取りファイル名へ
- **認証**: 公開デプロイ用にFlask-Login等
- **永続化**: アップロード履歴・お気に入り保存（SQLite + SQLAlchemy）
- **Dockerfile**: コンテナ化してデプロイ簡易化
- **JPEG出力オプション**: 印刷用途で容量削減
- **OG画像**: SNS共有用のメタタグ

## テスト観点

実装済みで動作確認済み（`flask.testing.FlaskClient`で実行）:

- ✅ `GET /` → 200, HTML
- ✅ `POST /preview` (恐竜PDF) → 200, JSON（session_id + サムネイル一覧）
- ✅ `POST /download` (session_id + filenames) → 200, application/zip

追加で書くと良いテスト:

- PDF未指定 → 400
- 破損PDF → 400（クラッシュしない）
- 複数PDFの連結
- `crop=false` 指定時に原画サイズ（680×680）で出る
- ファイルサイズ上限
- セッション期限切れ → 400
- 部分選択ダウンロード → ZIPに選択分のみ含まれる

## 実装サイズ

| ファイル | 行数 | 用途 |
|---|---|---|
| `app.py` | ~60 | Flask ルーティング |
| `extractor.py` | ~110 | 抽出コアロジック |
| `templates/index.html` | ~200 | UI（HTML+CSS+JS） |
| `requirements.txt` | 4 | 依存 |

合計 ~370行。Claude Codeで拡張する場合のとっかかりとして適度なサイズ。
