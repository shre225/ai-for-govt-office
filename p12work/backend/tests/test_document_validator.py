from app.ai.document_validator import validate_document, DocumentValidationError
import pytest

def test_empty_file_rejected():
    with pytest.raises(DocumentValidationError):
        validate_document(b"", "x.pdf", "application/pdf")

def test_signature_mismatch_rejected():
    with pytest.raises(DocumentValidationError):
        validate_document(b"not a pdf", "x.pdf", "application/pdf")

def test_extension_mismatch_rejected():
    with pytest.raises(DocumentValidationError):
        validate_document(bytes((0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A)), "x.jpg", "image/png")

def test_valid_png_signature_accepted():
    png_header = bytes((0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A))
    mime, digest = validate_document(png_header, "x.png", "image/png")
    assert mime == "image/png"
    assert len(digest) == 64

def test_valid_jpeg_signature_accepted():
    jpeg_header = bytes((0xFF, 0xD8, 0xFF)) + b"sample"
    mime, digest = validate_document(jpeg_header, "x.jpg", "image/jpeg")
    assert mime == "image/jpeg"
    assert len(digest) == 64

def test_valid_webp_signature_accepted():
    webp = b"RIFF" + bytes((0, 0, 0, 0)) + b"WEBP" + b"sample"
    mime, digest = validate_document(webp, "x.webp", "image/webp")
    assert mime == "image/webp"
    assert len(digest) == 64

def test_mime_extension_mismatch_rejected():
    with pytest.raises(DocumentValidationError):
        validate_document(b"%PDF-1.4", "x.png", "image/png")
