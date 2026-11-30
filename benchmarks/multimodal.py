"""Evaluate labeled samples from the Zenodo and PARROT report collections."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from time import perf_counter

from .followup import HERE, Reference, evaluate, predict


_MODALITY_ALIASES = {"MR": "MRI", "RX": "XR", "X-ray": "XR", "PET/CT": "PET"}


def read_zenodo(path: Path) -> dict[str, tuple[str, str]]:
    # The workbook reader is an optional dependency for this benchmark only.
    try:
        from openpyxl import load_workbook
    except ImportError as error:
        raise ValueError("Install openpyxl to read the Zenodo source workbook.") from error

    with path.open("rb") as handle:
        workbook = load_workbook(handle, read_only=True, data_only=True)
        try:
            rows = workbook["Original report"].iter_rows(max_col=5, values_only=True)
            header = next(rows)
            if header[:2] != ("No", "Modality") or header[4] != "original report (english)":
                raise ValueError("The workbook lacks the expected English original-report columns.")
            return {
                str(report_id): (text.strip(), _MODALITY_ALIASES.get(modality.strip(), modality.strip()))
                for report_id, modality, _, _, text in rows
                if isinstance(report_id, int) and isinstance(text, str) and text.strip()
            }
        finally:
            workbook.close()


def read_parrot(path: Path) -> dict[str, tuple[str, str]]:
    reports = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            text = row["translation"].strip()
            modality = row["modality"].strip()
            if text:
                reports[str(row["no"])] = (text, _MODALITY_ALIASES.get(modality, modality))
    return reports


def run_sample(source: str, reports: dict[str, tuple[str, str]], phase: str) -> dict:
    references = {}
    by_modality: dict[str, dict[str, Reference]] = {}
    by_phase: dict[str, dict[str, Reference]] = {}
    with (HERE / "multimodal_followup_labels.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if row["source"] != source or phase not in {"all", row["split"]}:
                continue
            report_id = row["report_id"]
            if report_id in references or report_id not in reports or reports[report_id][1] != row["modality"]:
                raise ValueError(f"Cannot match reference report {report_id!r} to {source} input.")
            label = Reference(
                row["recommended"] == "1",
                tuple(row["acceptable_modalities"].split("|")) if row["acceptable_modalities"] else (),
                row["interval"] or None,
            )
            references[report_id] = label
            by_modality.setdefault(row["modality"], {})[report_id] = label
            by_phase.setdefault(row["split"], {})[report_id] = label

    start = perf_counter()
    scored = reports if phase == "all" else {report_id: reports[report_id] for report_id in references}
    predictions = predict({i: entry[0] for i, entry in scored.items()}, {i: entry[1] for i, entry in scored.items()})
    seconds = perf_counter() - start
    return {
        "reports_processed": len(scored),
        "input_modalities": dict(Counter(modality for _, modality in scored.values())),
        "processing_seconds": seconds,
        "sample_size": len(references),
        "radreport": evaluate(references, predictions),
        "by_input_modality": {m: evaluate(refs, predictions) for m, refs in by_modality.items()},
        "by_phase": {name: evaluate(refs, predictions) for name, refs in by_phase.items()},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--zenodo", type=Path, help="Original and Error Variants Dataset workbook")
    parser.add_argument("--parrot", type=Path, help="PARROT_v1_0.jsonl")
    parser.add_argument("--phase", choices=("all", "development", "verification", "reserve"), default="all")
    args = parser.parse_args()
    if not (args.zenodo or args.parrot):
        parser.error("provide --zenodo, --parrot, or both")

    results = {}
    try:
        if args.zenodo:
            results["zenodo"] = run_sample("zenodo", read_zenodo(args.zenodo), args.phase)
        if args.parrot:
            results["parrot"] = run_sample("parrot", read_parrot(args.parrot), args.phase)
    except (OSError, ValueError, KeyError) as error:
        parser.error(str(error))
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
