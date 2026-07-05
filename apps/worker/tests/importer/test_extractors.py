"""Document text extraction acceptance case (DEVELOPMENT_PLAN.md E4-T04):
both fixture formats extract cleanly; an unsupported suffix is refused.
"""

from pathlib import Path

import pytest
from worker.importer.extractors import UnsupportedDocumentTypeError, extract_text

FIXTURES = Path(__file__).resolve().parents[2] / "worker" / "importer" / "fixtures"


def test_extract_text_from_docx_fixture() -> None:
    data = (FIXTURES / "sample_house_rules.docx").read_bytes()
    text = extract_text("sample_house_rules.docx", data)
    assert "宝宝哭闹时" in text
    assert "钢丝球" in text


def test_extract_text_from_pdf_fixture() -> None:
    data = (FIXTURES / "sample_house_rules.pdf").read_bytes()
    text = extract_text("sample_house_rules.pdf", data)
    assert "Baby nap time" in text
    assert "Kitchen knives" in text


def test_unsupported_suffix_raises() -> None:
    with pytest.raises(UnsupportedDocumentTypeError):
        extract_text("notes.txt", b"plain text")
