"""
Flaskによる写真抽出Webアプリ。

ローカル起動:
    pip install -r requirements.txt
    python app.py
    → http://localhost:5000 をブラウザで開く
"""

from __future__ import annotations

import io

from flask import Flask, jsonify, render_template, request, send_file

from extractor import build_zip_bytes, extract_photos_from_pdf

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100MB


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/extract", methods=["POST"])
def extract():
    """PDFファイルを受け取って、抽出した写真をZIPで返す。

    フォームフィールド:
        pdfs: PDFファイル（複数可）
        crop: "true" / "false"（デフォルト: "true"）

    Returns:
        200: application/zip
        400: {"error": "..."}
    """
    files = request.files.getlist("pdfs")
    crop = request.form.get("crop", "true").lower() == "true"

    if not files or not any(f.filename for f in files):
        return jsonify({"error": "PDFファイルが選択されていません"}), 400

    all_photos: list[tuple[str, bytes]] = []
    for f in files:
        if not f.filename.lower().endswith(".pdf"):
            continue
        try:
            photos = extract_photos_from_pdf(f.read(), f.filename, crop=crop)
        except Exception as e:
            return jsonify({"error": f"{f.filename} の処理中にエラー: {e}"}), 400
        all_photos.extend(photos)

    if not all_photos:
        return jsonify({"error": "写真が見つかりませんでした"}), 400

    zip_bytes = build_zip_bytes(all_photos)
    return send_file(
        io.BytesIO(zip_bytes),
        mimetype="application/zip",
        as_attachment=True,
        download_name="minecraft_photos.zip",
    )


@app.errorhandler(413)
def too_large(_e):
    return jsonify({"error": "ファイルが大きすぎます（上限100MB）"}), 413


if __name__ == "__main__":
    app.run(debug=True, port=5000)
