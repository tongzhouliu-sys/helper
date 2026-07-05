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


def test_extract_text_from_markdown_emoji_fixture() -> None:
    data = (FIXTURES / "sample_house_rules_emoji_sections.md").read_bytes()
    text = extract_text("sample_house_rules_emoji_sections.md", data)
    # Emoji section headers, numbered rules, and Chinese content all survive.
    assert "🟢" in text
    assert "钢丝球" in text
    assert "海鲜" in text


def test_extract_text_from_markdown_trilingual_fixture() -> None:
    data = (FIXTURES / "sample_house_rules_trilingual.md").read_bytes()
    text = extract_text("sample_house_rules_trilingual.md", data)
    # Han + Latin + Burmese scripts all round-trip through one UTF-8 decode.
    assert "厨房" in text
    assert "Kitchen" in text
    assert "မီးဖိုချောင်" in text


def test_markdown_extractor_strips_utf8_bom() -> None:
    # A leading BOM (U+FEFF) is stripped rather than leaking into the prompt.
    data = ("﻿" + "# 标题").encode("utf-8")
    assert extract_text("notes.md", data) == "# 标题"


def test_unsupported_suffix_raises() -> None:
    with pytest.raises(UnsupportedDocumentTypeError):
        extract_text("notes.txt", b"plain text")
