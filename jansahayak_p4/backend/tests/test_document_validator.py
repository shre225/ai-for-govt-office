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
        validate_document(b"\\x89PNG\\r\\n\\x1a\\n", "x.jpg", "image/png")
