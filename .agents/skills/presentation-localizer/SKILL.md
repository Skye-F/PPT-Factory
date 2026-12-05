---
name: presentation-localizer
description: Localize an existing Chinese presentation into separate Korean and English editable decks using confirmed enterprise terminology, full-page context and source-bound translation units. Use for presentation translation, bilingual versions and terminology revisions.
---

# Presentation Localizer

Use scripts/localization/run.py from the current project root with the project Python. Read the source deck, confirmed context and glossary before translation. Keep user/task terminology ahead of general terminology; resolve duplicate source terms before confirmation. Save private terminology only with explicit approval to the task directory.

1. Extract the exact source using action extract with --source, --glossary and --output. Glossary schema is schemas/glossary.schema.json. Confirm required languages en/ko. Explain unsupported font and source features before writing.
2. Read the complete contexts per slide/chart/notes. Translate logical paragraphs with audience and domain in mind. Keep numbers, dates, units, negations and brand literals accurate. Glossary entries may protect full negative phrases. Check meaning manually; token checks cannot prove semantic fidelity.
3. Produce a bundle with confirmed=true, source_sha256, request_sha256 and translations.en/ko. Each unit ID maps to an explicit list with exactly the original run count. Assign translation across runs deliberately to preserve emphasis and hyperlink ownership; do not collapse rich text silently.
4. Apply each language independently with --request, --source, --glossary, --bundle, --language and --output. Reject missing/unknown units, changed source, missing terminology, placeholder residue and changed numeric tokens. For date or numeric-language transformations that need a different token representation, stop and establish an explicit approved equivalence before adding support; do not evade checks.
5. Render both files in PowerPoint and read back texts, table cells, chart labels/data, notes and brand objects. Chart string caches and embedded workbook labels must agree. Record font substitutions, semantic questions and layout findings for the fitting phase. Fixed fixture tests, actual model generation and language review are separate evidence.

The translation model is the current authorized AI host by default. This package does not install a model or send documents to an additional provider. Do not invent translations for unknown terms or promise semantic accuracy from structural checks. Translation and final preview confirmation remain separate user decisions unless explicitly skipped.
