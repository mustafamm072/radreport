"""
Command-line interface for radreport.

Usage:
    radreport report.txt
    radreport report.txt --fhir --patient-id pt-001 --modality CT
    radreport reports/*.txt --critical --recommend --format csv -o batch.csv
    radreport report.txt --deidentify
"""

import argparse
import csv
import io
import json
import sys
from pathlib import Path

from . import (
    CriticalFindingsDetector, Deidentifier, FHIRExporter, ParsedReport,
    RecommendationExtractor, ReportComparator, ReportParser, TEMPLATES, TemplateMatcher,
)

_parser = ReportParser()
_detector = CriticalFindingsDetector()
_extractor = RecommendationExtractor()
_exporter = FHIRExporter()
_deidentifier = Deidentifier()
_comparator = ReportComparator()
_matcher = TemplateMatcher()


def _process(report: ParsedReport, source_label: str, args: argparse.Namespace) -> dict:
    if args.critical or args.fhir:
        _detector.detect(report)
    if args.fhir:
        return _exporter.export(report, patient_id=args.patient_id)
    if args.recommend:
        _extractor.extract(report)

    match = _matcher.match(report, template=args.template) if args.template else None
    if args.fmt == "csv":
        row = {"source_file": source_label, **report.to_flat_dict(include_follow_up_review=args.recommend)}
        if match is not None:
            row.update(match.to_flat_dict())
    else:
        row = report.to_dict()
        row["source_file"] = source_label
        if match is not None:
            row["template"] = match.to_dict()
    return row


def _to_csv(rows: list[dict]) -> str:
    if not rows:
        return ""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def _source_label(source: str, index: int, deidentify: bool) -> str:
    if deidentify:
        return f"report-{index}"
    return "-" if source == "-" else Path(source).name


def _read_report(source: str, label: str, args: argparse.Namespace) -> ParsedReport:
    if source == "-":
        text = sys.stdin.read()
    else:
        path = Path(source)
        if not path.is_file():
            raise ValueError("Input must be a regular file. Use '-' to read from stdin.")
        text = path.read_text(encoding="utf-8")
    text = text.removeprefix("\ufeff")
    if args.deidentify:
        result = _deidentifier.deidentify(text)
        if result.redaction_count:
            print(f"[deid] {label}: redacted {result.redaction_count} span(s) "
                  f"({result.category_counts()})", file=sys.stderr)
        text = result.text
    return _parser.parse(text, modality=args.modality)


def _report_error(label: str, error: Exception) -> None:
    # OSError normally includes the raw path, even if the caller chose a
    # generic label for a de-identification run.
    detail = error.strerror if isinstance(error, OSError) else str(error)
    print(f"[error] {label}: {detail or type(error).__name__}", file=sys.stderr)


def _run_compare(args: argparse.Namespace) -> str:
    current_label = _source_label(args.files[0], 1, args.deidentify)
    prior_label = _source_label(args.compare, 2, args.deidentify)
    reports = []
    for source, label in ((args.files[0], current_label), (args.compare, prior_label)):
        try:
            reports.append(_read_report(source, label, args))
        except (OSError, ValueError) as error:
            _report_error(label, error)
            sys.exit(1)

    out = _comparator.compare(*reports).to_dict()
    out["current_file"] = current_label
    out["prior_file"] = prior_label
    return json.dumps(out, indent=2)


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="radreport",
        description="Parse radiology free-text reports into structured JSON, FHIR, or CSV.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
examples:
  radreport report.txt
  radreport - --recommend < report.txt
  radreport report.txt --fhir --patient-id pt-001 --modality CT
  radreport reports/*.txt --critical --recommend --format csv -o batch.csv
  radreport report.txt --deidentify --critical
  radreport current.txt --compare prior.txt --modality CT
  radreport report.txt --template ct_abdomen_pelvis
  radreport report.txt --template            # auto-select template
""",
    )
    ap.add_argument("files", nargs="*", metavar="FILE",
                    help="UTF-8 report file(s), or '-' to read one report from stdin")
    ap.add_argument("--modality", "-m", metavar="MOD",
                    help="Imaging modality: CT, MRI, XR, US, NM, PET …")
    ap.add_argument("--critical", "-c", action="store_true",
                    help="Run critical findings detection")
    ap.add_argument("--recommend", "-r", action="store_true",
                    help="Extract follow-up imaging recommendations and flag unclear workup instructions")
    ap.add_argument("--deidentify", "-d", action="store_true",
                    help="Redact PHI (dates, MRN, names, phone, …) before parsing")
    ap.add_argument("--compare", metavar="PRIOR",
                    help="Compare the input report against a PRIOR study .txt and "
                         "report interval change (new/increased/decreased/stable/"
                         "resolved). Requires a single input FILE; outputs JSON. "
                         "Use '-' for either the current or the prior report.")
    ap.add_argument("--template", nargs="?", const="auto", metavar="NAME",
                    help="Check report completeness against a structured report "
                         "template. Give a template key (see --list-templates) or "
                         "omit the value to auto-select. Adds a 'template' block to "
                         "JSON output / completeness columns to CSV.")
    ap.add_argument("--list-templates", action="store_true",
                    help="List available report-template keys and exit")
    ap.add_argument("--fhir", "-f", action="store_true",
                    help="Export as FHIR R4 DiagnosticReport (implies --critical; not compatible with --format csv)")
    ap.add_argument("--patient-id", metavar="ID",
                    help="FHIR Patient resource ID (used with --fhir)")
    ap.add_argument("--format", "--fmt", dest="fmt", metavar="FMT",
                    choices=["json", "csv"], default="json",
                    help="Output format: json (default) or csv (flat one-row-per-report)")
    ap.add_argument("--output", "-o", metavar="FILE",
                    help="Write output to FILE instead of stdout")

    args = ap.parse_args(argv)

    if args.list_templates:
        for key, tmpl in TEMPLATES.items():
            print(f"{key}\t{tmpl.name}")
        return

    if not args.files:
        ap.error("the following arguments are required: FILE")

    if args.template not in {None, "auto"} and args.template not in TEMPLATES:
        ap.error(f"unknown template {args.template!r}; "
                 f"available: {', '.join(TEMPLATES)} (or 'auto')")

    sources = args.files + ([args.compare] if args.compare is not None else [])
    if sources.count("-") > 1:
        ap.error("stdin ('-') can only be used for one report")

    if args.compare is not None:
        if len(args.files) != 1:
            ap.error("--compare requires exactly one input FILE (the current study)")
        if args.fmt != "json" or any((args.fhir, args.template, args.critical, args.recommend)):
            ap.error("--compare cannot be combined with CSV, --fhir, --template, --critical, or --recommend")
    if args.fhir and (args.fmt == "csv" or args.template or args.recommend):
        ap.error("--fhir cannot be combined with CSV, --template, or --recommend")
    if args.patient_id is not None and not args.fhir:
        ap.error("--patient-id requires --fhir")

    if args.output:
        for source in sources:
            if source == "-":
                continue
            try:
                same_file = Path(args.output).samefile(source)
            except OSError:
                continue
            if same_file:
                ap.error("--output must be a different file from every report input")

    failed = False
    if args.compare is not None:
        output_str = _run_compare(args)
    else:
        rows = []
        for index, source in enumerate(args.files, start=1):
            label = _source_label(source, index, args.deidentify)
            try:
                report = _read_report(source, label, args)
                rows.append(_process(report, label, args))
            except (OSError, ValueError) as error:
                _report_error(label, error)
                failed = True

        if not rows:
            sys.exit(1)

        if args.fmt == "csv":
            output_str = _to_csv(rows)
        else:
            output_str = json.dumps(rows[0] if len(args.files) == 1 else rows, indent=2)

    if args.output:
        try:
            Path(args.output).write_text(output_str, encoding="utf-8")
        except OSError as error:
            _report_error("output", error)
            sys.exit(1)
    else:
        print(output_str, end="" if output_str.endswith("\n") else "\n")

    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
