# Import pipeline fixtures — fabricated placeholders, not the real documents

Every file here is **synthetic**. None corresponds to a real employer or
employee, and none contains real names, amounts, ID/immigration details, or
disciplinary records. They exist only to exercise the cold-start import
pipeline (DEVELOPMENT_PLAN.md E4-T04) in tests.

The household's actual documents turned out to be **six local-only Markdown
files**, not the four docx/pdf the tech plan assumed
(家庭协作沟通平台_技术开发方案_V1.0.md §5.8). Per the project decision they are
**never committed and never used as fixtures** — they are git-ignored
(`docs/work/`) and imported locally by the user through the console once they
supply their own API key. These fixtures stand in for them permanently in CI.

| Fixture | Extractor branch | What it covers |
|---|---|---|
| `sample_house_rules.docx` | `DocxTextExtractor` | Chinese rules (baby-crying safety, steel-wool cleaning) |
| `sample_house_rules.pdf` | `PdfTextExtractor` | English rules (nap time, kitchen knives) |
| `sample_house_rules_emoji_sections.md` | `MarkdownTextExtractor` | Emoji-prefixed chapter headers + numbered rule lists — mirrors the real documents' *structure* (not content), verifying emoji/heading/list text survives UTF-8 round-tripping |
| `sample_house_rules_trilingual.md` | `MarkdownTextExtractor` | zh/en/Burmese-script parallel paragraphs — verifies multi-script (Han + Latin + Burmese Unicode) extraction in one file |

All files extract cleanly with `worker.importer.extractors.extract_text` and
feed `apps/worker/tests/importer/` end to end (the LLM structured-extraction
step is mocked there; real-document extraction quality is validated by the
user locally, not in CI).