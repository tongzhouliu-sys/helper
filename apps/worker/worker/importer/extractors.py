"""Document text extraction (§5.8): docx via python-docx, pdf via a
lightweight extractor.

The tech plan names docling for PDF; docling pulls in ~5GB of ML
dependencies (torch/transformers/opencv/rapidocr) for layout analysis
this pipeline doesn't need, since the actual understanding happens one
step later in draft_extraction.py's LLM structured extraction — plain
text extraction is enough input for that. pypdf is a drop-in swap point
(same extract_text(filename, bytes) -> str contract) if a specific
document's layout later turns out to need docling's table/column
awareness.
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


class UnsupportedDocumentTypeError(Exception):
    """No extractor registered for this file's suffix."""


_EXTRACTORS_BY_SUFFIX: dict[str, DocumentTextExtractor] = {
    ".docx": DocxTextExtractor(),
    ".pdf": PdfTextExtractor(),
}


def extract_text(filename: str, file_bytes: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    extractor = _EXTRACTORS_BY_SUFFIX.get(suffix)
    if extractor is None:
        raise UnsupportedDocumentTypeError(f"no extractor registered for {suffix!r}")
    return extractor.extract_text(file_bytes)
