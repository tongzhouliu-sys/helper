# Import pipeline fixtures — placeholder, not the real documents

`sample_house_rules.docx` and `sample_house_rules.pdf` are synthetic
placeholders generated for developing and testing the cold-start import
pipeline (DEVELOPMENT_PLAN.md E4-T04). The tech plan calls for the
household's actual four existing standards documents
(家庭协作沟通平台_技术开发方案_V1.0.md §5.8); those are pending from the
user and will replace these two files once provided.

Both files extract cleanly with `worker.importer.extractors.extract_text`
and are used by `apps/worker/tests/importer/` to exercise the parsing +
structured-extraction pipeline end to end in the meantime.
