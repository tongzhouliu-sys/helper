"""Monthly summary PDF (§6-F4, §1 "PDF 导出 | WeasyPrint"): a bilingual
HTML document rendered to PDF. The font stack names CJK + Latin families
covering the whole language set (zh CJK; en/tl/id Latin), so WeasyPrint
embeds glyphs for every supported language (§7 "四语字体嵌入验证").

WeasyPrint is imported lazily inside render_summary_pdf: the wheel is
pure-Python but loads libpango/libcairo via ctypes at import time, which
aren't present in every environment (CI text-only, this dev sandbox).
Keeping the import lazy lets this module — and the HTML builder, which is
the part unit tests exercise — import anywhere; only actual rendering
needs the native libs.
"""

from datetime import date
from html import escape
from typing import Any

# Bilingual section labels (canonical zh / recipient language). Kept here,
# not in the model output, since the four-section structure is locked
# (product §3.5) and its labels are presentation, not content.
_SECTION_LABELS = {
    "improved": {"zh": "已改善", "en": "Improved", "tl": "Napabuti", "id": "Membaik"},
    "recognition": {"zh": "认可", "en": "Recognition", "tl": "Pagkilala", "id": "Apresiasi"},
    "in_progress": {"zh": "进行中", "en": "In progress", "tl": "Isinasagawa", "id": "Berlangsung"},
    "attention": {
        "zh": "需注意",
        "en": "Needs attention",
        "tl": "Bigyang-pansin",
        "id": "Perhatian",
    },
}
_SECTION_ORDER = ("improved", "recognition", "in_progress", "attention")

FONT_STACK = (
    '"Noto Sans CJK SC", "Noto Sans", "Noto Sans Myanmar", '
    '"WenQuanYi Zen Hei", "DejaVu Sans", sans-serif'
)


def _label(section: str, lang: str) -> str:
    labels = _SECTION_LABELS[section]
    second = labels.get(lang)
    zh = labels["zh"]
    return zh if second is None or lang == "zh" else f"{zh} / {second}"


def build_summary_html(
    sections: dict[str, Any],
    *,
    period_type: str,
    range_start: date,
    range_end: date,
    recipient_lang: str,
) -> str:
    """Bilingual (canonical zh + recipient language) monthly-summary HTML.
    Section bodies are the canonical-language narrative as generated;
    labels are bilingual so a non-zh recipient can navigate the structure."""
    title = "月度沟通总结" if period_type == "monthly" else "周期沟通总结"
    blocks = []
    for key in _SECTION_ORDER:
        body = escape(str(sections.get(key) or "").strip()) or "—"
        blocks.append(
            f"<section><h2>{escape(_label(key, recipient_lang))}</h2><p>{body}</p></section>"
        )
    body_html = "\n".join(blocks)
    return f"""<!doctype html>
<html lang="zh">
<head><meta charset="utf-8"><style>
  @page {{ size: A4; margin: 2cm; }}
  body {{ font-family: {FONT_STACK}; color: #222; line-height: 1.6; }}
  h1 {{ font-size: 20px; border-bottom: 2px solid #444; padding-bottom: 6px; }}
  h2 {{ font-size: 15px; margin-top: 18px; color: #333; }}
  p {{ white-space: pre-wrap; }}
  .range {{ color: #666; font-size: 12px; }}
</style></head>
<body>
  <h1>{escape(title)}</h1>
  <p class="range">{range_start.isoformat()} — {range_end.isoformat()}</p>
  {body_html}
</body>
</html>"""


def render_pdf(html: str) -> bytes:
    """HTML → PDF bytes. Imports WeasyPrint lazily (see module docstring);
    raises RuntimeError with a clear message where the native libs are
    absent. Shared by every export view (summaries, onboarding print)."""
    try:
        import weasyprint  # type: ignore[import-untyped]  # noqa: PLC0415 — lazy, see docstring
    except OSError as exc:  # libpango/libcairo missing
        raise RuntimeError(
            "WeasyPrint's native libraries (pango/cairo) are unavailable; "
            "install them in the deployment image to render PDFs"
        ) from exc
    return bytes(weasyprint.HTML(string=html).write_pdf())


def render_summary_pdf(html: str) -> bytes:
    """Back-compat alias for the summary export path (§6-F4)."""
    return render_pdf(html)
