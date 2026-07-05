"""Document text extraction (§5.8): docx via python-docx, pdf via a
lightweight extractor, markdown/plain text via a straight UTF-8 decode.

The tech plan names docling for PDF; docling pulls in ~5GB of ML
dependencies (torch/transformers/opencv/rapidocr) for layout analysis
this pipeline doesn't need, since the actual understanding happens one
step later in draft_extraction.py's LLM structured extraction — plain
text extraction is enough input for that. pypdf is a drop-in swap point
(same extract_text(filename, bytes) -> str contract) if a specific
document's layout later turns out to need docling's table/column
awareness.

Markdown support was added when the household's real documents turned out
to be plain .md files rather than the docx/pdf the tech plan assumed. No
markdown syntax is stripped — headings/lists/emoji are left intact because
the semantic structuring happens in the LLM step, and the extraction
prompt is deliberately format-agnostic. The real documents stay local-only
and are never committed; the committed .md fixtures are fabricated
placeholders (see fixtures/README.md).
"""

from io import BytesIO
from pathlib import Path
from typing import Protocol

import pypdf
from docx import Document


class DocumentTextExtractor(Protocol):
    def extract_text(self, file_bytes: bytes) -> str: ...


class DocxTextExtractor:
    def extract_text(self, file_bytes: bytes) -> str:
        document = Document(BytesIO(file_bytes))
        return "\n".join(p.text for p in document.paragraphs if p.text.strip())


class PdfTextExtractor:
    def extract_text(self, file_bytes: bytes) -> str:
        reader = pypdf.PdfReader(BytesIO(file_bytes))
        return "\n".join(page.extract_text() or "" for page in reader.pages)


class MarkdownTextExtractor:
    def extract_text(self, file_bytes: bytes) -> str:
        # utf-8-sig tolerates a stray leading BOM (common from editors/exports)
        # instead of leaking a ﻿ into the prompt. A genuinely non-UTF-8
        # file raises UnicodeDecodeError, which run_import_job records as a
        # failed job — matching every other extractor's error contract.
        return file_bytes.decode("utf-8-sig")


class UnsupportedDocumentTypeError(Exception):
    """No extractor registered for this file's suffix."""


_EXTRACTORS_BY_SUFFIX: dict[str, DocumentTextExtractor] = {
    ".docx": DocxTextExtractor(),
    ".pdf": PdfTextExtractor(),
    ".md": MarkdownTextExtractor(),
}


def extract_text(filename: str, file_bytes: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    extractor = _EXTRACTORS_BY_SUFFIX.get(suffix)
    if extractor is None:
        raise UnsupportedDocumentTypeError(f"no extractor registered for {suffix!r}")
    return extractor.extract_text(file_bytes)
