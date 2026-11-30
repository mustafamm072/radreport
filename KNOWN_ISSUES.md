# Known Issues & Limitations

Radreport applies fixed rules to report text. Use the extracted results for
research, integration work, or human review.

## Parsing

- **Header-driven sectioning.** Recognized labels take a colon or occupy their
  own line. Inline headers need a colon and preceding sentence punctuation.
  Reports with no headers fall back to treating the whole text as findings.
  Unusual or institution-specific headers
  may not be recognized until added to `SECTION_PATTERNS`.
- **Measurement units.** Only `mm`, `cm`, and `in` are normalized. Volumes
  (`cc`, `mL`), areas (`cm²`), and Hounsfield units are not extracted as
  measurements. Ranges (`2–3 cm`) capture only the matched number(s), not the
  range semantics.
- **Anatomy tagging is first-match.** A finding sentence is tagged with the first
  anatomy keyword it contains, from a fixed list. A sentence spanning two organs
  is tagged with only one, and organs outside the keyword list are untagged.
- **Sentence splitting** is regex-based (`.!?`/newlines). Abbreviations with
  periods (e.g. "1.2 cm", "T8-T9") are largely handled, but exotic punctuation
  can still mis-split.

## Critical Findings Detection

- **Fixed vocabulary.** Detection is limited to the terms in `CRITICAL_TERMS`
  (45+ entries). Synonyms, misspellings, and terms outside the list are not
  flagged. The list is extensible at runtime.
- **Negation is lexical and sentence-scoped.** It catches common cues ("no",
  "without", "negative for", …) within the current sentence. It does **not**
  model complex or double negation ("cannot exclude", "not without"), hedging
  ("possibly", "cannot rule out"), or clause boundaries within one long
  sentence. The rules can both miss and overflag mentions.
- **No severity context.** Severity is attached to the term, not the described
  size/acuity. A "tiny" and a "large" pneumothorax carry the same severity label.

## Interval Change (Prior Comparison)

- **Measurable findings only.** Only findings that carry an extractable
  measurement are tracked. Purely qualitative change ("more confluent
  opacities") is out of scope because it cannot be matched reliably from text.
- **Text-based matching.** Findings are paired across studies by anatomy and
  token overlap. Pairs with opposite explicit sides are skipped. Similar
  lesions can still be mismatched, and reworded descriptions can appear as
  separate `resolved` and `new` results. A measurement of the prior size quoted
  in a current finding can influence the comparison. Review the original text.
- **Generic thresholds.** The default 2 mm / 20% change thresholds are loosely
  RECIST/Fleischner-inspired, **not** a certified implementation of any society
  guideline. Tune them for your workflow.
- **Largest-dimension only.** Change is judged on the single largest dimension,
  not volumetric or sum-of-diameters (true RECIST) criteria.

## Follow-up Recommendations

- Extraction depends on recognizable action wording and imaging evidence.
  Redacted terms, new report styles, and instructions that span several
  sentences can still produce misses or false flags.
- When a proposed workup may or may not involve imaging, Radreport can surface
  the source text as a review candidate. An empty result means the rules found no
  matching evidence in the text provided.
- CSV shows the primary recommendation and a report-level review summary. JSON
  includes all extracted recommendations, their source text, and review candidates.

## Report Templates & Completeness

- **Coverage is a textual signal.** An item is "covered" if one of its keywords
  appears in the findings/impression — it does **not** verify the structure was
  evaluated *correctly*, only that it was mentioned. A boilerplate "the visualized
  structures are unremarkable" may leave individual organs uncovered even though
  the study was adequate.
- **Keyword recall.** Coverage depends on the synonyms in each `TemplateItem`.
  Institution-specific phrasing may be missed until added. False "missing" is
  more likely than false "covered".
- **Auto-classification is heuristic.** Template selection uses modality and
  body-region keywords. A report can match the wrong template, or auto-selection
  can fail if the evidence is sparse or tied. Use an explicit `template=` key
  when the study type is known.
- **Small built-in library.** Five study types ship today. Others require a
  custom `ReportTemplate` (see the README).

## De-identification

- **Not a HIPAA Safe Harbor guarantee.** Rule-based redaction is a strong first
  pass, not certified compliance. **Always review output before PHI leaves a
  controlled environment.**
- **Free-narrative names are not caught.** Names are matched only when they carry
  a title (`Dr. Smith`) or a header label (`Patient Name:`). A bare name in prose
  ("discussed with Johnson") is missed.
- **Text only.** PHI burned into images, embedded in DICOM tags, or present in
  non-text attachments is entirely out of scope — this operates on report text.
- **Locale.** Date, phone, ZIP, and SSN patterns are tuned to US formats.
- **Audit records and metadata.** The Python audit includes the original matched
  text. The CLI uses numbered input labels with `--deidentify`. The caller is
  responsible for choosing a suitable output filename and FHIR patient ID.

## FHIR Export

- Emits a `DiagnosticReport` with contained `Observation`s for active critical
  findings. `ImagingStudy`, `Condition`, and body-site-coded observations are on
  the roadmap, not yet implemented.
- Uses **unspecified-body-region** LOINC codes per modality; it does not resolve
  the specific body-region LOINC for the study.
- Extension URLs use an `example.org` placeholder namespace; replace them with
  your own canonical URLs for production interoperability.

## General

- **English only.** All keyword lists and patterns are English-language.
- **Python 3.9+**, standard library only. No optional acceleration.

---

Found something not listed here? Please open an issue:
<https://github.com/mustafamm072/radreport/issues>.
