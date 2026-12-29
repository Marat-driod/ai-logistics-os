import pytest

from app.services.pdf_reader import extract_pdf_text


def make_pdf(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET"
    objs = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n{o}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offs:
        out += f"{off:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n"
    ).encode()
    return out


def test_reads_text():
    assert "Hello cargo 100 kg" in extract_pdf_text(make_pdf("Hello cargo 100 kg"))


def test_not_pdf():
    with pytest.raises(ValueError, match="не PDF"):
        extract_pdf_text(b"hello world")


def test_empty_file():
    with pytest.raises(ValueError, match="пустой"):
        extract_pdf_text(b"")


def test_too_big():
    with pytest.raises(ValueError, match="5 МБ"):
        extract_pdf_text(b"%PDF" + b"0" * (5 * 1024 * 1024))


def test_pdf_without_text():
    with pytest.raises(ValueError, match="нет текста"):
        extract_pdf_text(make_pdf(""))
