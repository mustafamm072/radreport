import csv
import io
import json

import pytest

from radreport import RecommendationExtractor, ReportParser
from radreport.cli import main


def extract(text, modality=None):
    return RecommendationExtractor().extract(ReportParser().parse(text, modality=modality))


@pytest.mark.parametrize(("text", "modality", "interval"), [
    ("FINDINGS: For characterization, a contrast-enhanced CT is recommended.", "CT", None),
    ("IMPRESSION: If the opacity does not resolve, obtain MRI in a week.", "MRI", "1 week"),
    ("IMPRESSION: US could help further characterize the finding.", "US", None),
    ("IMPRESSION: Consider reimaging in 24 hours.", None, "24 hours"),
    ("IMPRESSION: Annual screening mammography.", "mammography", "annual"),
    ("IMPRESSION: A follow-up MRI in one month to six weeks is advised.", "MRI", "1 month to 6 weeks"),
    ("IMPRESSION: A repeat radiograph will be obtained tomorrow.", "XR", "tomorrow"),
    ("FINDINGS: Consider a fluoroscopic examination for further assessment.", "fluoroscopy", None),
    ("IMPRESSION: Given the abnormality on US, CT in 6 months is recommended.", "CT", "6 months"),
    ("IMPRESSION: Obtain CT in six months to compare with MRI.", "CT", "6 months"),
    ("IMPRESSION: Recommend ultrasound-guided biopsy and a follow-up CT in 3 months.", "CT", "3 months"),
    ("IMPRESSION: Recommend clinical correlation and follow-up to resolution.", None, None),
    ("FINDINGS: Obtain an abdominal CT\nwith contrast within two to four weeks.", "CT", "2-4 weeks"),
    ("IMPRESSION: No further CT is recommended, but repeat ultrasound in four weeks.", "US", "4 weeks"),
    ("IMPRESSION: A radiograph obtained two weeks ago is available. Repeat the study next month.", "XR", "next month"),
    ("RECOMMENDATION: Chest CT with contrast.", "CT", None),
    ("IMPRESSION: Comparison to outside films may help. If unavailable, CT could be XXXX to better define this.", "CT", None),
])
def test_extracts_imaging_plans_from_varied_report_wording(text, modality, interval):
    recommendation, = extract(text, modality="XR").recommendations
    assert (recommendation.modality, recommendation.interval) == (modality, interval)


@pytest.mark.parametrize("text", [
    "Repeat CT showed no acute abnormality.",
    "CT findings suggest pneumonia.",
    "A chest CT was recommended last year.",
    "Comparison with prior surveillance mammograms is requested.",
    "Clinical follow-up for the findings on CT.",
    "No new chest X-ray follow-up is needed.",
    "No further chest CT is recommended.",
    "Recommend CT-guided biopsy.",
    "Considering differences in technique XXXX the appearance is unchanged.",
])
def test_does_not_turn_other_mentions_into_imaging_plans(text):
    report = extract(f"IMPRESSION: {text}")
    assert report.recommendations == []
    assert report.follow_up_candidates == []


def test_separate_imaging_plans_keep_their_own_timing():
    report = extract("IMPRESSION: Obtain CT in two months and MRI in three months.")
    assert [(rec.modality, rec.interval) for rec in report.recommendations] == [
        ("CT", "2 months"), ("MRI", "3 months"),
    ]


@pytest.mark.parametrize("header", [
    "CLINICAL INFORMATION:", "Clinic\n", "Clinical Information, Question, Justification for Procedure:",
    "Requested examination:", "EXAM REQUEST:",
])
def test_referral_headings_keep_existing_imaging_requests_out_of_follow_up(header):
    report = extract(f"{header}\nRequest for repeat MRI on 15 May.\n\nAssessment: Findings are unchanged.")
    assert report.get_section("indication") is not None
    assert report.recommendations == []


@pytest.mark.parametrize(("text", "modality", "interval"), [
    ("Assessment\nConsider further clarification, e.g. dedicated MRI.", "MRI", None),
    ("Assessment\nFor this lesion, MRCP is recommended in 18 months.", "MRI", "18 months"),
    ("Assessment: Possible renal cyst. Consider follow-up, e.g. in one year.", None, "1 year"),
    ("Impression: BIRADS 2. Further follow-up according to the oncological protocol.", None, None),
    ("Findings and Assessment: The lesion requires further evaluation, specifically a breast ultrasound.", "US", None),
    ("Assessment: Planned control in X-ray examination or comparison with previous films is recommended.", "XR", None),
    ("Findings: A focal opacity persists, for follow-up imaging.", None, None),
    ("Assessment: Regular follow-up is likely to be sufficient.", None, None),
    ("Findings: The structure appears enlarged. Verification suggested on PA projection.", "XR", None),
    ("Assessment: Comparable to pre-CT. MRCP in 18 months may be considered.", "MRI", "18 months"),
    ("Assessment: A TEE examination is recommended to clarify the finding.", "US", None),
    ("Findings: Chest X-ray AP, possibly a trace effusion, for early follow-up in a sitting position.", "XR", None),
])
def test_extraction_supports_translated_and_subspecialty_reports(text, modality, interval):
    rec, = extract(text).recommendations
    assert (rec.modality, rec.interval) == (modality, interval)


def test_annual_follow_up_does_not_inherit_timing_from_a_separate_exam():
    report = extract("Annual MRI follow-ups are recommended, along with a breast ultrasound in 6 months.")
    assert [(rec.modality, rec.interval) for rec in report.recommendations] == [
        ("MRI", "annual"), ("US", "6 months"),
    ]


def test_inline_referral_metadata_ends_at_the_findings_intro():
    text = (
        "A CT was performed. Clinical data: The patient has a headache. "
        "A follow-up CT from an earlier order was requested.\n"
        "The CT of the head shows: A small indeterminate lesion. MRI is recommended."
    )
    report = extract(text)
    assert report.get_section("indication").raw_text.startswith("The patient has a headache.")
    rec, = report.recommendations
    assert rec.modality == "MRI"


def test_unspecified_studies_are_review_candidates():
    report = extract("Impression: Correlate with symptoms and consider complementary studies if warranted.")
    assert report.recommendations == []
    assert report.follow_up_candidates[0].review_reasons[0] == "imaging_uncertain"


@pytest.mark.parametrize("text", [
    "As far as could be assessed with the changed radiograph position, the effusion has regressed.",
    "Therapy with anti-inflammatory drugs for five days is recommended, followed by a follow-up here.",
    "Ultrasound findings suggest an acute finding: specialist consultation is recommended.",
])
def test_observational_and_clinical_follow_up_stay_out_of_imaging_results(text):
    assert extract(f"Findings: {text}").recommendations == []


def test_modalities_with_separate_timing_are_marked_for_review():
    report = extract("IMPRESSION: Recommend MRI if no improvement, or repeat radiograph in 3 months.")
    recommendation, = report.recommendations
    assert recommendation.modality_options == ("MRI", "XR")
    assert recommendation.interval is None
    assert "interval_scope_uncertain" in recommendation.review_reasons


def test_redacted_imaging_and_unclear_workup_have_distinct_outputs():
    report = extract("IMPRESSION: Consider XXXX scan for further evaluation. Further workup is advised.")
    recommendation, = report.recommendations
    assert recommendation.modality is None
    assert "redacted_study" in recommendation.review_reasons
    candidate, = report.follow_up_candidates
    assert candidate.text == "Further workup is advised."
    assert "imaging_uncertain" in candidate.review_reasons
    assert report.to_flat_dict()["recommendation_count"] == 1

    # Re-running extraction replaces the earlier results instead of appending.
    RecommendationExtractor().extract(report)
    assert len(report.recommendations) == len(report.follow_up_candidates) == 1


@pytest.mark.parametrize("output_format", ["json", "csv"])
def test_cli_exposes_follow_up_candidates(monkeypatch, capsys, output_format):
    monkeypatch.setattr("sys.stdin", io.StringIO("IMPRESSION: Consider additional evaluation."))
    main(["-", "--recommend", "--format", output_format])
    output = capsys.readouterr().out

    if output_format == "json":
        parsed = json.loads(output)
        assert parsed["recommendations"] == []
        assert "imaging_uncertain" in parsed["follow_up_candidates"][0]["review_reasons"]
    else:
        parsed, = csv.DictReader(io.StringIO(output))
        assert parsed["recommendation_count"] == "0"
        assert parsed["follow_up_candidate_count"] == "1"
        assert "imaging_uncertain" in parsed["follow_up_review_reasons"]
