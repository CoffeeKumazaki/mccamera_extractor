# mccamera-extractor

Minecraft Education の PDF ポートフォリオから写真を抽出する Web アプリ。

## クイックスタート

```bash
cd src
uv sync
uv run python app.py
```

ブラウザで http://localhost:5000 を開く。

## プロジェクト構成

```
├── src/            # デプロイ単位（コピーすればそのまま動く）
│   ├── app.py
│   ├── extractor.py
│   ├── pyproject.toml
│   ├── uv.lock
│   └── templates/
│       └── index.html
└── docs/
    └── SPEC.md     # 仕様書
```

詳細は [docs/SPEC.md](docs/SPEC.md) を参照。
