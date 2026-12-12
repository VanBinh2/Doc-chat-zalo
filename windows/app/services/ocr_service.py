"""Dịch vụ OCR hình ảnh bằng Tesseract (hỗ trợ tiếng Việt & tiếng Anh) và dán từ Clipboard."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Any


class OcrService:
    """Trích xuất văn bản từ ảnh voucher trên Windows mà không lưu ảnh gốc mặc định."""

    COMMON_WINDOWS_PATHS = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]

    @classmethod
    def find_tesseract_executable(cls, custom_path: str | None = None) -> str | None:
        if custom_path:
            p = Path(custom_path.strip().strip('"'))
            if p.exists() and p.is_file():
                return str(p)
        cmd = shutil.which("tesseract")
        if cmd:
            return cmd
        if os.name == "nt":
            for path in cls.COMMON_WINDOWS_PATHS:
                if Path(path).exists():
                    return path
        return None

    @classmethod
    def get_detailed_status(cls, custom_path: str | None = None) -> dict[str, Any]:
        """Kiểm tra chi tiết tesseract.exe, phiên bản và gói ngôn ngữ vie + eng."""
        exe = cls.find_tesseract_executable(custom_path=custom_path)
        if not exe:
            return {
                "installed": False,
                "path": "",
                "version": "",
                "langs": [],
                "has_vie": False,
                "has_eng": False,
                "summary": "Chưa tìm thấy Tesseract OCR (tùy chọn — lọc văn bản và Gemini vẫn hoạt động bình thường).",
            }
        version_line = ""
        langs: list[str] = []
        flags = 0x08000000 if os.name == "nt" else 0
        try:
            out = subprocess.check_output(
                [exe, "--version"],
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=6,
                creationflags=flags,
            )
            version_line = next((line.strip() for line in out.splitlines() if line.strip()), "")
        except Exception:
            version_line = ""

        try:
            import pytesseract

            pytesseract.pytesseract.tesseract_cmd = exe
            langs = list(pytesseract.get_languages(config=""))
        except Exception:
            try:
                lout = subprocess.check_output(
                    [exe, "--list-langs"],
                    text=True,
                    encoding="utf-8",
                    errors="ignore",
                    timeout=6,
                    creationflags=flags,
                )
                langs = [
                    ln.strip()
                    for ln in lout.splitlines()
                    if ln.strip() and not ln.strip().lower().startswith("list of available languages")
                ]
            except Exception:
                langs = []

        has_vie = "vie" in langs
        has_eng = "eng" in langs
        missing_notes: list[str] = []
        if not has_vie:
            missing_notes.append("thiếu vie")
        if not has_eng:
            missing_notes.append("thiếu eng")
        suffix = f" ({', '.join(missing_notes)})" if missing_notes else " (đầy đủ vie + eng)"
        ver_txt = f" | {version_line}" if version_line else ""
        return {
            "installed": True,
            "path": exe,
            "version": version_line,
            "langs": langs,
            "has_vie": has_vie,
            "has_eng": has_eng,
            "summary": f"Sẵn sàng: {exe}{ver_txt}{suffix}",
        }

    @classmethod
    def check_status(cls, custom_path: str | None = None) -> tuple[bool, str]:
        info = cls.get_detailed_status(custom_path=custom_path)
        return bool(info["installed"]), str(info["summary"])

    @classmethod
    def extract_text_from_image(cls, image_obj: Any, custom_path: str | None = None) -> str:
        """Tiền xử lý ảnh nhẹ (grayscale + contrast) và trích xuất văn bản qua pytesseract."""
        from PIL import ImageEnhance, ImageOps
        import pytesseract

        exe = cls.find_tesseract_executable(custom_path=custom_path)
        if not exe:
            raise FileNotFoundError(
                "Chưa tìm thấy Tesseract OCR. Vui lòng cài Tesseract OCR hoặc chọn đường dẫn tesseract.exe trong Cài đặt."
            )
        pytesseract.pytesseract.tesseract_cmd = exe

        gray = ImageOps.grayscale(image_obj)
        enhanced = ImageEnhance.Contrast(gray).enhance(1.6)
        try:
            return pytesseract.image_to_string(enhanced, lang="vie+eng").strip()
        except Exception:
            # Dự phòng chỉ dùng eng nếu người dùng chưa cài gói dữ liệu tiếng Việt vie.traineddata
            return pytesseract.image_to_string(enhanced, lang="eng").strip()

    @classmethod
    def extract_from_file(cls, image_path: Path, custom_path: str | None = None) -> str:
        from PIL import Image

        with Image.open(image_path) as img:
            return cls.extract_text_from_image(img, custom_path=custom_path)

    @classmethod
    def extract_from_clipboard(cls, custom_path: str | None = None) -> str | None:
        """Đọc ảnh trực tiếp từ Clipboard Windows mà không lưu xuống ổ đĩa."""
        from PIL import Image, ImageGrab

        grabbed = ImageGrab.grabclipboard()
        if grabbed is None:
            return None
        if isinstance(grabbed, Image.Image):
            return cls.extract_text_from_image(grabbed, custom_path=custom_path)
        if isinstance(grabbed, list) and grabbed:
            first = Path(str(grabbed[0]))
            if first.exists() and first.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
                return cls.extract_from_file(first, custom_path=custom_path)
        return None
