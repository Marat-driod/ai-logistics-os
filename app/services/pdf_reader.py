import io
import logging

from pypdf import PdfReader

log = logging.getLogger("logistics.pdf")

MAX_BYTES = 5 * 1024 * 1024
MAX_PAGES = 20


def extract_pdf_text(data: bytes) -> str:
    """Достаёт текст из PDF. При проблемах кидает ValueError с понятным текстом."""
    if not data:
        raise ValueError("файл пустой")
    if len(data) > MAX_BYTES:
        raise ValueError("файл больше 5 МБ")
    if not data.startswith(b"%PDF"):
        raise ValueError("это не PDF-файл")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ValueError("PDF защищён паролем")
        pages = reader.pages[:MAX_PAGES]
        text = "\n".join((p.extract_text() or "") for p in pages)
    except ValueError:
        raise
    except Exception as e:
        log.warning("pdf read failed: %s", e)
        raise ValueError(f"не удалось прочитать PDF ({e})")
    text = text.strip()
    if not text:
        raise ValueError("в PDF нет текста (похоже на скан), нужен OCR")
    log.info("pdf ok pages=%s chars=%s", len(pages), len(text))
    return text
