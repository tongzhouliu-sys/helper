"""Monthly summary PDF (DEVELOPMENT_PLAN.md E5-T02): bilingual HTML with
the locked four-section labels; when WeasyPrint's native libs are present
the PDF renders with zh/en/tl/id characters intact.
"""

from datetime import date

import pytest
from worker.export.pdf import build_summary_html, render_summary_pdf

_SECTIONS = {
    "improved": "清洁更细致，主动整理",
    "recognition": "Salamat po / terima kasih",
    "in_progress": "熨烫仍在练习",
    "attention": "注意冰箱食材保质期",
}


def test_build_summary_html_has_bilingual_labels_and_content() -> None:
    html = build_summary_html(
        _SECTIONS,
        period_type="monthly",
        range_start=date(2026, 6, 1),
        range_end=date(2026, 6, 30),
        recipient_lang="en",
    )
    # Bilingual section labels (canonical zh + recipient language).
    assert "已改善 / Improved" in html
    assert "认可 / Recognition" in html
    # Section bodies present, including multi-script content.
    assert "清洁更细致" in html
    assert "Salamat po / terima kasih" in html
    # CJK-capable font family named so WeasyPrint embeds zh glyphs.
    assert "Noto Sans CJK SC" in html


def test_build_summary_html_empty_section_renders_placeholder() -> None:
    html = build_summary_html(
        {"improved": "", "recognition": "", "in_progress": "x", "attention": "y"},
        period_type="monthly",
        range_start=date(2026, 6, 1),
        range_end=date(2026, 6, 30),
        recipient_lang="id",
    )
    assert "已改善 / Membaik" in html  # id label
    assert "—" in html  # empty-body placeholder


def test_render_pdf_when_native_libs_available() -> None:
    html = build_summary_html(
        _SECTIONS,
        period_type="monthly",
        range_start=date(2026, 6, 1),
        range_end=date(2026, 6, 30),
        recipient_lang="en",
    )
    try:
        pdf = render_summary_pdf(html)
    except RuntimeError as exc:
        pytest.skip(f"WeasyPrint native libs unavailable: {exc}")
    assert pdf[:4] == b"%PDF"
    assert len(pdf) > 1000
