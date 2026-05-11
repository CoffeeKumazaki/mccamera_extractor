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


# --- ポラロイド枠のトリミング -----------------------------------------------

def crop_polaroid_frame(pil_img: Image.Image) -> Image.Image:
    """Minecraft Educationのポラロイド枠を固定比率で切り取る。

    実測値（680×680画像）:
        左 47px (≈7%), 右 49px (≈7%), 上 47px (≈7%), 下 124px (≈18%)
    Minecraft Educationは固定レイアウトで出力するため、比率が一定。
    写真の中身に依存しないので100%安定。
    """
    w, h = pil_img.size
    return pil_img.crop((
        int(w * 0.07),   # left
        int(h * 0.07),   # top
        int(w * 0.93),   # right
        int(h * 0.82),   # bottom（下はキャプション欄分を多めに切る）
    ))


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
