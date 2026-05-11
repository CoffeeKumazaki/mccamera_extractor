# mccamera-extractor

Extract photos from Minecraft Education PDF portfolios.

Minecraft Education の PDF ポートフォリオから写真を抽出する Web アプリ。

## Features

- Upload one or more Minecraft Education PDF portfolios
- Automatic photo extraction with optional white-border cropping
- Thumbnail preview with full-size lightbox view
- Selective download — pick the photos you want, bundled as a ZIP
- In-memory session store with automatic cleanup (no database required)

## Requirements

- Python 3.10+
- [uv](https://docs.astral.sh/uv/) (recommended) or pip

## Quick Start

```bash
cd src
uv sync
uv run python app.py
```

Open http://localhost:5000 in your browser.

## Usage

1. **Upload** — Drag-and-drop or select one or more PDF files.
2. **Preview** — Extracted photos are shown as thumbnails. Click any thumbnail to view it full-size.
3. **Download** — Select the photos you want and download them as a ZIP archive.

## Project Structure

```
src/
├── app.py              # Flask web application
├── extractor.py        # PDF photo extraction logic
├── pyproject.toml      # Project metadata & dependencies
├── uv.lock             # Locked dependencies
└── templates/
    └── index.html      # Single-page frontend
docs/
└── SPEC.md             # Specification document
```

## Configuration

| Setting | Default | Description |
|---|---|---|
| `MAX_CONTENT_LENGTH` | 100 MB | Maximum upload size per request |
| `SESSION_TTL` | 600 s (10 min) | Time before extracted images are purged from memory |
| `port` | 5000 | Flask development server port |

## Tech Stack

- **[Flask](https://flask.palletsprojects.com/)** — Web framework
- **[PyMuPDF](https://pymupdf.readthedocs.io/)** — PDF parsing and image extraction
- **[Pillow](https://pillow.readthedocs.io/)** — Image processing and thumbnail generation

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Commit your changes
4. Open a pull request

## License

[MIT](LICENSE)
