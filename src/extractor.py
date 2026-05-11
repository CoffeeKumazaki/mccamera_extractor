"""
Minecraft Education PDFポートフォリオから写真を抽出するコアロジック。

CLIにもWebアプリにも組み込めるよう、フレームワークに依存しない関数のみ。
入出力はバイト列ベース（ファイルパスではなくBytesIOで扱える）。
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import base64

import fitz  # PyMuPDF
import numpy as np
from PIL import Image


# --- 画像抽出 -------------------------------------------------------------

def extract_raster_images(page: fitz.Page) -> list[Image.Image]:
    """ページに埋め込まれたラスター画像をすべてPIL Imageとして返す。"""
    images: list[Image.Image] = []
    for img_info in page.get_images(full=True):
        xref = img_info[0]
        base = page.parent.extract_image(xref)
        try:
            pil = Image.open(io.BytesIO(base["image"])).convert("RGB")
            images.append(pil)
        except Exception:
            # 1枚のデコード失敗で全体は止めない
            continue
    return images


# --- ポラロイド枠の検出とトリミング ----------------------------------------

def crop_polaroid_frame(
    pil_img: Image.Image,
    content_brightness: int = 220,
    window: int = 5,
    edge_skip: int = 10,
) -> Image.Image:
    """ポラロイド風の白枠を自動検出して写真本体だけを切り出す。

    画像の中心を通る縦線・横線をスキャンし、明るい白枠から暗い写真本体への
    切り替わり位置を見つける。検出失敗時は元画像をそのまま返す。
    """
    arr = np.array(pil_img)
    gray = arr[:, :, :3].mean(axis=2)
    h, w = gray.shape

    def first_below(line: np.ndarray) -> int | None:
        for i in range(edge_skip, len(line) - window):
            if line[i:i + window].mean() < content_brightness:
                return i
        return None

    def last_below(line: np.ndarray) -> int | None:
        for i in range(len(line) - edge_skip - window, window, -1):
            if line[i:i + window].mean() < content_brightness:
                return i + window - 1
        return None

    mid_x, mid_y = w // 2, h // 2
    top = first_below(gray[:, mid_x])
    bottom = last_below(gray[:, mid_x])
    left = first_below(gray[mid_y, :])
    right = last_below(gray[mid_y, :])

    if None in (top, bottom, left, right) or right <= left or bottom <= top:
        return pil_img
    return pil_img.crop((left, top, right + 1, bottom + 1))


# --- PDF処理（バイト列ベース） --------------------------------------------

def extract_photos_from_pdf(
    pdf_bytes: bytes,
    source_name: str,
    crop: bool = True,
    min_size: int = 50,
) -> list[tuple[str, bytes]]:
    """PDFバイト列から全写真を抽出し、(filename, png_bytes)のリストを返す。

    Args:
        pdf_bytes: PDFファイルのバイト列
        source_name: 元ファイル名（出力ファイル名のプレフィックスに使う）
        crop: Trueならポラロイドの白枠を切り取る
        min_size: クロップ後がこのpx未満なら誤検出としてスキップ

    Returns:
        [("filename.png", bytes), ...]
    """
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    stem = Path(source_name).stem
    results: list[tuple[str, bytes]] = []

    for page_num, page in enumerate(doc, start=1):
        images = extract_raster_images(page)
        for img_idx, img in enumerate(images, start=1):
            if crop:
                img = crop_polaroid_frame(img)
            if img.width < min_size or img.height < min_size:
                continue
            filename = f"{stem}_p{page_num:02d}_{img_idx:02d}.png"
            buf = io.BytesIO()
            img.save(buf, "PNG", optimize=True)
            results.append((filename, buf.getvalue()))

    doc.close()
    return results


# --- サムネイル生成 --------------------------------------------------------

def make_thumbnail_data_url(png_bytes: bytes, max_width: int = 200) -> str:
    """PNG バイト列からサムネイル JPEG の data URL を生成する。"""
    img = Image.open(io.BytesIO(png_bytes)).convert("RGB")
    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize(
            (max_width, int(img.height * ratio)),
            Image.LANCZOS,
        )
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=75)
    b64 = base64.b64encode(buf.getvalue()).decode()
    return f"data:image/jpeg;base64,{b64}"


# --- ZIP化 ----------------------------------------------------------------

def build_zip_bytes(photos: list[tuple[str, bytes]]) -> bytes:
    """(filename, bytes)のリストをZIPバイト列にまとめる。"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename, data in photos:
            zf.writestr(filename, data)
    return buf.getvalue()
