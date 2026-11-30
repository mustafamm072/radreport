import csv
import io
import json
import os
from pathlib import Path

import pytest

from radreport import (
    Measurement,
    RecommendationExtractor,
    ReportComparator,
    ReportParser,
    TemplateMatcher,
    compare_reports,
)
from radreport.cli import main


def test_parser_preserves_prose_and_recognizes_standalone_headings():
    text = (
        "FINDINGS\r\nFindings consistent with an unchanged nodule.\r\n"
        "IMPRESSION : Nodule is unchanged.\r\nFollow-up CT in 6 months is recommended.\r\n"
        "RECOMMENDATIONS:\r\nNone."
    )
    report = ReportParser().parse(text)

    assert report.findings_text == "Findings consistent with an unchanged nodule."
    assert report.impression.endswith("Follow-up CT in 6 months is recommended.")
    assert report.get_section("recommendation").raw_text == "None."


def test_dimensions_are_counted_once_in_source_order():
    text = "FINDINGS: A 5 mm focus, a 1.2 × .8 x 0 cm lesion, and a separate .8 cm focus."
    report = ReportParser().parse(text)

    assert [m.dimensions_mm for m in report.all_measurements] == [[5], [12, 8, 0], [8]]
    assert report.to_flat_dict()["measurement_count"] == 3
    assert report.get_section("findings").findings[0].measurements == report.all_measurements


@pytest.mark.parametrize("interval", ["6-12 months", "6–12 months", "6 to 12 months"])
def test_follow_up_intervals_preserve_a_range(interval):
    report = ReportParser().parse(f"IMPRESSION:\nFollow-up CT in {interval} is recommended.")
    rec, = RecommendationExtractor().extract(report).recommendations

    assert (rec.interval, rec.modality) == ("6-12 months", "CT")


def test_follow_up_heading_supplies_context_and_pet_ct_keeps_pet_modality():
    report = ReportParser().parse("FOLLOW-UP: PET/CT in 3 months.")
    rec, = RecommendationExtractor().extract(report).recommendations

    assert (rec.interval, rec.modality) == ("3 months", "PET")


@pytest.mark.parametrize("sentence", [
    "CT was performed 3 months ago.",
    "Do not repeat CT in 3 months.",
])
def test_recommendation_heading_does_not_turn_history_or_negation_into_follow_up(sentence):
    report = ReportParser().parse(f"RECOMMENDATION: {sentence}")
    assert RecommendationExtractor().extract(report).recommendations == []


def test_template_coverage_excludes_study_title_and_indication_without_findings():
    matcher = TemplateMatcher()
    parser = ReportParser()
    report = parser.parse("CT abdomen and pelvis, liver protocol\nINDICATION: Liver disease.", modality="CT")

    match = matcher.match(report)
    assert match.template_key == "ct_abdomen_pelvis"
    assert match.covered_items == []
    unsectioned = matcher.match(parser.parse("Liver appears normal."), template=match.template_key)
    assert [item.key for item in unsectioned.covered_items] == ["liver"]


@pytest.mark.parametrize(("text", "modality"), [
    ("FINDINGS: The chest and lungs are clear.", "US"),
    ("FINDINGS: No acute abnormality.", "CT"),
    ("FINDINGS: No intracranial abnormality. The thorax is clear.", "CT"),
])
def test_template_auto_selection_can_abstain(text, modality):
    matcher = TemplateMatcher()
    report = ReportParser().parse(text, modality=modality)

    assert matcher.classify(report) is None
    with pytest.raises(ValueError, match="explicit template key"):
        matcher.match(report)


def test_comparison_pairs_same_side_even_when_findings_change_order():
    current = "FINDINGS: Right kidney mass 9 mm. Left kidney mass 12 mm."
    prior = "FINDINGS: Left kidney mass 12 mm. Right kidney mass 6 mm."
    result = compare_reports(current, prior)

    grown, = result.by_status("increased")
    assert (grown.prior_mm, grown.current_mm) == (6, 9)
    assert result.by_status("stable")[0].prior_mm == 12


def test_unchanged_measurement_stays_stable_with_zero_thresholds():
    text = "FINDINGS: Right kidney mass 9 mm."
    result = compare_reports(text, text, min_abs_mm=0, min_pct=0)
    assert result.status_counts() == {"stable": 1}


def test_comparison_skips_findings_with_only_empty_measurements():
    report = ReportParser().parse("FINDINGS: Right kidney mass.")
    report.get_section("findings").findings[0].measurements.append(Measurement("", [], "mm"))
    assert ReportComparator().compare(report, report).comparisons == []


def test_partial_batch_preserves_array_and_hides_input_names(tmp_path, capsys):
    good = tmp_path / "private-good.txt"
    good.write_text("\ufeffIMPRESSION: Clear lungs.", encoding="utf-8")
    missing = tmp_path / "private-missing.txt"
    output = tmp_path / "result.json"

    with pytest.raises(SystemExit) as error:
        main([str(missing), str(good), "--deidentify", "--output", str(output)])

    assert error.value.code == 1
    diagnostic = capsys.readouterr()
    rows = json.loads(output.read_text(encoding="utf-8"))
    assert len(rows) == 1
    assert rows[0]["source_file"] == "report-2"
    assert rows[0]["impression"] == "Clear lungs."
    assert "[error] report-1:" in diagnostic.err
    assert "private" not in diagnostic.err + output.read_text(encoding="utf-8")


def test_cli_can_process_stdin_into_csv(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("FINDINGS: Nodule 10 x 4 mm.\n"))
    main(["-", "--format", "csv"])

    output = capsys.readouterr()
    row, = csv.DictReader(io.StringIO(output.out))
    assert row["source_file"] == "-"
    assert row["measurement_count"] == "1"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes require mkfifo")
def test_cli_rejects_named_pipe_paths_before_reading(tmp_path, monkeypatch, capsys):
    pipe = tmp_path / "report.fifo"
    os.mkfifo(pipe)

    def unexpected_read(*args, **kwargs):
        pytest.fail("CLI tried to read a non-regular input path")

    monkeypatch.setattr(Path, "read_text", unexpected_read)
    with pytest.raises(SystemExit) as error:
        main([str(pipe)])
    assert error.value.code == 1
    assert "Input must be a regular file" in capsys.readouterr().err


def test_compare_supports_stdin_and_hides_source_names(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("FINDINGS: Kidney mass 12 mm.\n"))
    prior = tmp_path / "private-prior.txt"
    prior.write_text("FINDINGS: Kidney mass 8 mm.\n", encoding="utf-8")

    main(["-", "--compare", str(prior), "--deidentify"])

    output = json.loads(capsys.readouterr().out)
    assert output["status_counts"] == {"increased": 1}
    assert (output["current_file"], output["prior_file"]) == ("report-1", "report-2")


def test_compare_handles_invalid_utf8_without_traceback(tmp_path, capsys):
    bad = tmp_path / "private-current.txt"
    bad.write_bytes(b"\xff")

    with pytest.raises(SystemExit) as error:
        main([str(bad), "--compare", "prior.txt", "--deidentify"])

    output = capsys.readouterr()
    assert error.value.code == 1
    assert "[error] report-1:" in output.err
    assert "private-current" not in output.err
    assert not output.out


@pytest.mark.parametrize("flags", [
    ["--compare", "prior.txt", "--format", "csv"],
    ["--fhir", "--template", "ct_chest"],
    ["--fhir", "--recommend"],
    ["--patient-id", "pt-1"],
])
def test_cli_rejects_flags_that_would_be_ignored(flags):
    with pytest.raises(SystemExit) as error:
        main(["current.txt", *flags])
    assert error.value.code == 2


def test_cli_protects_inputs_from_output_aliases(tmp_path):
    report = tmp_path / "report.txt"
    text = "FINDINGS: Clear lungs."
    report.write_text(text, encoding="utf-8")
    alias = tmp_path / "alias.txt"
    alias.symlink_to(report)

    with pytest.raises(SystemExit) as error:
        main([str(report), "--output", str(alias)])

    assert error.value.code == 2
    assert report.read_text(encoding="utf-8") == text
