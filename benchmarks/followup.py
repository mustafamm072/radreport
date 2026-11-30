"""Score Radreport follow-up extraction against fixed reference labels."""

import argparse
import csv
import json
import random
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Optional

from radreport import RecommendationExtractor, ReportParser


HERE = Path(__file__).resolve().parent
FOLLOW_UP_WORD = re.compile(r"\bfollow[- ]?up\b", re.IGNORECASE)


@dataclass(frozen=True)
class Reference:
    recommended: bool
    acceptable_modalities: tuple[str, ...]
    interval: Optional[str]


def parse_population(path: Path) -> dict[str, tuple[str, str]]:
    """Reconstruct eligible Open-i reports using their source sections."""
    population = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.DictReader(handle)
        fields = ("indication", "comparison", "findings", "impression")
        if not set(("uid", *fields)).issubset(rows.fieldnames or []):
            raise ValueError("Expected the Indiana University indiana_reports.csv columns.")
        for row in rows:
            sections = {field: (row[field] or "").strip() for field in fields}
            clinical_text = "\n".join(sections[field] for field in ("findings", "impression"))
            if not clinical_text.strip():
                continue
            report_id = row["uid"]
            if report_id in population:
                raise ValueError(f"Duplicate report ID {report_id!r} in input CSV.")
            text = "\n\n".join(f"{field.upper()}:\n{body}" for field, body in sections.items() if body)
            population[report_id] = (text, clinical_text)
    return population


def predict(reports: dict[str, str], modalities: dict[str, str]) -> dict[str, dict]:
    parser = ReportParser()
    extractor = RecommendationExtractor()
    return {
        report_id: extractor.extract(parser.parse(text, modality=modalities[report_id])).to_flat_dict(
            include_follow_up_review=True,
        )
        for report_id, text in reports.items()
    }


def scores(tp: int, fp: int, fn: int, tn: int) -> dict:
    def ratio(numerator: int, denominator: int) -> Optional[float]:
        return numerator / denominator if denominator else None

    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
    }


def evaluate(references: dict[str, Reference], predictions: dict[str, dict]) -> dict:
    counts = Counter()
    review_counts = Counter()
    modality_total = interval_total = modality_correct = interval_correct = 0
    false_positives = []
    false_negatives = []
    for report_id, reference in references.items():
        prediction = predictions[report_id]
        flagged = bool(prediction["recommendation_count"])
        counts[reference.recommended, flagged] += 1
        included_for_review = flagged or bool(prediction["follow_up_candidate_count"])
        review_counts[reference.recommended, included_for_review] += 1
        if flagged and not reference.recommended:
            false_positives.append(report_id)
        if not flagged and reference.recommended:
            false_negatives.append(report_id)
        if reference.acceptable_modalities:
            modality_total += 1
            modality_correct += prediction["follow_up_modality"] in reference.acceptable_modalities
        if reference.interval is not None:
            interval_total += 1
            interval_correct += prediction["follow_up_interval"] == reference.interval
    return {
        "detection": scores(counts[True, True], counts[False, True], counts[True, False], counts[False, False]),
        "detection_with_review_candidates": scores(
            review_counts[True, True], review_counts[False, True], review_counts[True, False], review_counts[False, False],
        ),
        "modality": {"correct": modality_correct, "total": modality_total},
        "interval": {"correct": interval_correct, "total": interval_total},
        "false_positive_ids": false_positives,
        "false_negative_ids": false_negatives,
    }


def write_review_packets(
    directory: Path,
    reports: dict[str, str],
    predictions: dict[str, dict],
    strata: dict[str, dict[str, Reference]],
) -> None:
    """Give each report opposite review modes across two reviewers."""
    rng = random.Random(718)
    first, second = [], []
    for labels in strata.values():
        sample = rng.sample(sorted(labels), 12)
        first.extend(sample[:6])
        second.extend(sample[6:])
    rng.shuffle(first)
    rng.shuffle(second)

    directory.mkdir(parents=True)
    for name, modes in (("a", ("manual", "assisted")), ("b", ("assisted", "manual"))):
        with (directory / f"reviewer-{name}.csv").open("x", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow([
                "mode", "report_id", "report", "suggested_follow_up", "suggested_modality",
                "suggested_interval", "suggested_review_reasons", "reviewer_follow_up", "reviewer_modality",
                "reviewer_interval", "elapsed_seconds",
            ])
            for mode, block in zip(modes, (first, second)):
                for report_id in block:
                    row = predictions[report_id]
                    suggested = ("", "", "", "")
                    if mode == "assisted":
                        status = "yes" if row["recommendation_count"] else (
                            "uncertain" if row["follow_up_candidate_count"] else "no"
                        )
                        suggested = (
                            status, row["follow_up_modality"], row["follow_up_interval"], row["follow_up_review_reasons"],
                        )
                    writer.writerow([mode, report_id, reports[report_id], *suggested, "", "", "", ""])


def load_references(filename: str) -> tuple[dict[str, Reference], dict[str, dict[str, Reference]]]:
    strata: dict[str, dict[str, Reference]] = {}
    references = {}
    with (HERE / filename).open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            report_id = row["report_id"]
            if report_id in references:
                raise ValueError(f"Duplicate report ID {report_id!r} in {filename}.")
            reference = Reference(
                row["recommended"] == "1",
                tuple(row["acceptable_modalities"].split("|")) if row["acceptable_modalities"] else (),
                row["interval"] or None,
            )
            references[report_id] = reference
            strata.setdefault(row["stratum"], {})[report_id] = reference
    return references, strata


def run_openi(path: Path, review_packets: Optional[Path] = None) -> dict:
    population = parse_population(path)
    references, strata = load_references("openi_followup_labels.csv")
    additional, _ = load_references("openi_followup_additional_labels.csv")
    verification, _ = load_references("openi_followup_verification_labels.csv")
    sample_ids = references.keys() | additional.keys() | verification.keys()
    if len(sample_ids) != len(references) + len(additional) + len(verification):
        raise ValueError("Open-i benchmark samples must use distinct report IDs.")
    missing = sample_ids - population.keys()
    if missing:
        raise ValueError(f"The source CSV lacks {len(missing)} labeled reports.")

    reports = {report_id: text for report_id, (text, _) in population.items()}
    modalities = dict.fromkeys(reports, "XR")
    start = perf_counter()
    predictions = predict(reports, modalities)
    seconds = perf_counter() - start
    if review_packets is not None:
        write_review_packets(review_packets, reports, predictions, strata)

    baseline = Counter(
        (reference.recommended, bool(FOLLOW_UP_WORD.search(population[report_id][1])))
        for report_id, reference in references.items()
    )
    return {
        "sample_size": len(references),
        "radreport": evaluate(references, predictions),
        "by_stratum": {name: evaluate(labels, predictions) for name, labels in strata.items()},
        "additional_sample": {"sample_size": len(additional), "radreport": evaluate(additional, predictions)},
        "verification_sample": {"sample_size": len(verification), "radreport": evaluate(verification, predictions)},
        "follow_up_keyword_baseline": scores(
            baseline[True, True], baseline[False, True], baseline[True, False], baseline[False, False],
        ),
        "eligible_corpus": {
            "reports": len(population),
            "reports_flagged": sum(bool(row["recommendation_count"]) for row in predictions.values()),
            "keyword_reports_flagged": sum(bool(FOLLOW_UP_WORD.search(text)) for _, text in population.values()),
            "processing_seconds": seconds,
        },
    }


def run_synthetic() -> dict:
    cases = json.loads((HERE / "synthetic_followup.json").read_text(encoding="utf-8"))
    references = {
        row["report_id"]: Reference(row["recommended"], tuple(row["acceptable_modalities"]), row["interval"])
        for row in cases
    }
    predictions = predict(
        {row["report_id"]: row["text"] for row in cases},
        {row["report_id"]: row["modality"] for row in cases},
    )
    return {"sample_size": len(references), "radreport": evaluate(references, predictions)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--openi", type=Path, help="Indiana University indiana_reports.csv (optional)")
    parser.add_argument("--review-packets", type=Path, help="Write blinded reviewer CSVs into a new directory")
    args = parser.parse_args()
    if args.review_packets and not args.openi:
        parser.error("--review-packets requires --openi")
    result = {"synthetic": run_synthetic()}
    if args.openi:
        try:
            result["openi"] = run_openi(args.openi, args.review_packets)
        except (OSError, ValueError) as error:
            parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
