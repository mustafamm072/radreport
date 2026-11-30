# CLI Reference

After `pip install radreport`, the `radreport` command handles single-file and
batch processing.

```bash
radreport report.txt                                   # parse → JSON
radreport - --recommend < report.txt                  # read one report from stdin
radreport report.txt --critical                        # + critical findings
radreport report.txt --critical --recommend            # + follow-up recs
radreport report.txt --fhir --patient-id pt-001 -m CT  # FHIR DiagnosticReport
radreport report.txt --deidentify --critical           # scrub PHI first
radreport current.txt --compare prior.txt -m CT         # interval change
radreport report.txt --template                        # completeness (auto template)
radreport report.txt --template ct_abdomen_pelvis      # completeness (named)
radreport --list-templates                             # list template keys
radreport reports/*.txt --critical -o batch.json       # batch → JSON array
radreport reports/*.txt --critical --recommend --format csv -o cohort.csv
```

## Flags

| Flag | Short | Description |
|------|-------|-------------|
| `--modality MOD` | `-m` | CT, MRI, XR, US, NM, PET … |
| `--critical` | `-c` | Run critical findings detection |
| `--recommend` | `-r` | Extract follow-up imaging recommendations |
| `--deidentify` | `-d` | Redact PHI before parsing |
| `--compare PRIOR` | | Compare input against a prior study; interval-change JSON |
| `--template [NAME]` | | Completeness vs a template; omit NAME to auto-select |
| `--list-templates` | | Print available template keys and exit |
| `--fhir` | `-f` | Export FHIR R4 DiagnosticReport (implies `--critical`) |
| `--patient-id ID` | | FHIR Patient resource ID (with `--fhir`) |
| `--format FMT` | `--fmt` | `json` (default) or `csv` |
| `--output FILE` | `-o` | Write to FILE instead of stdout |

## Output shapes

- **JSON:** One input produces an object. Multiple inputs produce an array, even
  when only one input succeeds. Parsed-report JSON includes `source_file`, and
  `--template` adds a `template` block. `--compare` produces a comparison object.
- **CSV** → one flat row per report (see `ParsedReport.to_flat_dict`). With
  `--template`, completeness columns are appended.
- With `--recommend`, JSON includes all recommendations and any
  `follow_up_candidates`. CSV includes the first recommendation's modality
  options and a report-level candidate count and review reasons.
- **FHIR:** Each result is a `DiagnosticReport`. Multiple inputs produce an
  array of these resources.
- **Exit codes:** `0` means all inputs succeeded. `1` means an input or output
  failed. For a partial batch failure, the successful results are still written.
  If every input fails, no results are written. Argument errors exit with `2`.
  Diagnostics go to stderr so stdout can be piped to another command.

## Notes & incompatibilities

- Use `-` once to read a single report from stdin, including as either side of
  a comparison. Files are read as UTF-8, with an optional byte order mark.
- `--compare` requires one current report and emits JSON. Use `--deidentify` or
  `--modality` with it as needed.
- `--fhir` supports the critical-finding flags and `--patient-id`. Use parsed
  JSON or CSV to request recommendations or template output.
- `--deidentify` labels inputs `report-1`, `report-2`, and so on by argument
  order in output and diagnostics. Review redacted content before sharing.
- An unknown `--template` key is rejected with the list of valid keys.

See also: [Report Templates](Report-Templates), [Interval Change](Interval-Change),
[De-identification](De-identification).
