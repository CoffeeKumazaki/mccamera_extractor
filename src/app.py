"""
Flaskによる写真抽出Webアプリ。

ローカル起動:
    pip install -r requirements.txt
    python app.py
    → http://localhost:5000 をブラウザで開く
"""

from __future__ import annotations

import io
import threading
import time
import uuid

from flask import Flask, jsonify, render_template, request, send_file

from extractor import (
    build_zip_bytes,
    extract_photos_from_pdf,
    make_thumbnail_data_url,
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100MB

# --- セッションストア ------------------------------------------------------

_sessions: dict[str, dict] = {}
_sessions_lock = threading.Lock()
SESSION_TTL = 600  # 10分


def _cleanup_sessions() -> None:
    """TTL超過セッションを削除する。"""
    now = time.time()
    expired = [k for k, v in _sessions.items() if now - v["created"] > SESSION_TTL]
    for k in expired:
        del _sessions[k]


# --- ルーティング ----------------------------------------------------------


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/preview", methods=["POST"])
def preview():
    """PDFから画像を抽出し、サムネイル一覧をJSON返却する。

    フォームフィールド:
        pdfs: PDFファイル（複数可）
        crop: "true" / "false"（デフォルト: "true"）

    Returns:
        200: {"session_id": "...", "images": [{"filename": "...", "thumbnail": "data:..."}]}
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

    session_id = uuid.uuid4().hex
    images_response = []
    for filename, png_bytes in all_photos:
        thumbnail = make_thumbnail_data_url(png_bytes)
        images_response.append({"filename": filename, "thumbnail": thumbnail})

    with _sessions_lock:
        _cleanup_sessions()
        _sessions[session_id] = {
            "created": time.time(),
            "photos": all_photos,
        }

    return jsonify({"session_id": session_id, "images": images_response})


@app.route("/image/<session_id>/<filename>")
def image(session_id: str, filename: str):
    """セッション内の個別画像をフルサイズで返す（プレビュー拡大用）。"""
    with _sessions_lock:
        session = _sessions.get(session_id)

    if not session:
        return jsonify({"error": "セッションが見つかりません"}), 404

    for fn, data in session["photos"]:
        if fn == filename:
            return send_file(
                io.BytesIO(data),
                mimetype="image/png",
                download_name=fn,
            )

    return jsonify({"error": "画像が見つかりません"}), 404


@app.route("/download", methods=["POST"])
def download():
    """選択された画像をZIPで返す。

    JSON入力:
        session_id: プレビュー時に返されたセッションID
        filenames: ダウンロードするファイル名のリスト

    Returns:
        200: application/zip
        400: {"error": "..."}
    """
    data = request.get_json()
    if not data:
        return jsonify({"error": "リクエストが不正です"}), 400

    session_id = data.get("session_id")
    filenames = data.get("filenames", [])

    if not session_id or not filenames:
        return jsonify({"error": "セッションIDまたはファイル名が不足しています"}), 400

    with _sessions_lock:
        session = _sessions.pop(session_id, None)

    if not session:
        return jsonify({"error": "セッションが見つかりません（期限切れの可能性があります）"}), 400

    filenames_set = set(filenames)
    selected = [(fn, data) for fn, data in session["photos"] if fn in filenames_set]

    if not selected:
        return jsonify({"error": "選択された写真がありません"}), 400

    zip_bytes = build_zip_bytes(selected)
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
