# Follow-up extraction benchmark

See the [multimodality evaluation](MULTIMODAL.md) for external CT, MRI,
ultrasound, mammography, X-ray, angiography, and PET/CT report formats.

The revised extractor identified **119 of 119** labeled recommendations across
232 Open-i reports and flagged none of the 113 labeled negatives as imaging
recommendations. These samples informed rule development. They are regression
benchmarks on one collection, with provisional labels and no independent
clinical adjudication.

## Results

| Evaluation | True positives | False positives | False negatives | Precision | Recall |
|---|---:|---:|---:|---:|---:|
| Open-i, original 138 reports | 61 | 0 | 0 | 100% | 100% |
| Open-i, original 138 before the extraction changes | 48 | 0 | 13 | 100% | 79% |
| Open-i, simple follow-up keyword search | 48 | 0 | 13 | 100% | 79% |
| Open-i, additional 64 reports | 38 | 0 | 0 | 100% | 100% |
| Open-i, later sample of 30 reports | 20 | 0 | 0 | 100% | 100% |
| Synthetic, 20 cases across reporting formats | 13 | 0 | 0 | 100% | 100% |

| Open-i wording | Labeled reports | Recommendations detected |
|---|---:|---:|
| Explicit follow-up wording | 48 | 48 of 48 |
| Other action wording | 54 | 13 of 13 |
| Remaining reports | 36 | 0 of 0 |

Across the three real-report samples, the first-recommendation fields captured
**71 of 72** identifiable modalities and **11 of 11** stated intervals. In the
one modality mismatch, the initial sentence left the test unspecified and a
separate recommendation in the output named the test. Three labeled negative
reports contained unclear workup wording and appeared as review candidates.
The synthetic set captured 13 of 13 modalities and 11 of 11 intervals.

## Data and labels

The real-report sample is from the public, de-identified Indiana University
chest X-ray collection. The pinned CSV mirror contains 3,851 reports, of which
3,826 have a nonempty findings or impression field. The sample includes all 48
reports with an explicit follow-up word in those fields, 54 sampled reports with
other action words such as “recommend” or “consider,” and 36 sampled reports from
the remainder. The two samples were drawn with seed `4217` after sorting by
numeric report ID. The committed manifest fixes membership. Precision and recall
describe this enriched sample. It covers one source collection and one input
modality. [Collection paper](https://doi.org/10.1093/jamia/ocv080) ·
[Pinned CSV mirror](https://huggingface.co/datasets/sasi2004/chest-xrays-indiana-university/blob/8d5c73f427234b77fa6d9c4bb2aa162ee08bbc29/indiana_reports.csv)

The 64-report and 30-report samples are disjoint from the original sample and
from each other. They were drawn from the same corpus, using documented sample
strata in each CSV manifest. The samples include reports with broader action
and imaging language and reports outside those keyword groups. The first run
on the 30-report sample found 16 of 20 recommendations. Cases from that run
informed the final rules for shorthand and redacted instructions. The final
numbers measure this tested wording and do not estimate recall on unseen reports.

A single AI reviewer created the reference labels by reading the findings and
impression before running Radreport. The labels include explicit or conditional
requests for additional imaging, including repeat imaging to assess resolution.
Clinical correlation, tissue sampling, requests to compare existing studies,
and descriptions of completed follow-up are outside this task. A redacted test
or interval is left blank when the remaining wording gives insufficient evidence.
An explicit radiography cue, such as a request for additional radiographic views,
can identify the modality even when the test name is partially obscured. The
labels are provisional and would benefit from independent clinical review.

Detection is scored once per report using the presence of any extracted
recommendation. For each report with a known reference interval or modality, the
benchmark compares that field against the first recommendation in CSV output.
Missed reports count as incorrect field extractions. When the report offers
alternative imaging choices, any listed modality counts as correct. The field
score measures the primary recommendation and excludes unspecified fields.
Synthetic cases cover additional formats and modalities and are reported separately.
The runner also reports what happens when unclear workup candidates are included
in the review queue, separately from detected imaging recommendations.

## Reproduce

Run these commands from the repository root. The real reference file contains
only report IDs, sample strata, and labels. Report text comes from the source CSV.

```bash
curl --fail --location --output /tmp/indiana_reports.csv \
  https://huggingface.co/datasets/sasi2004/chest-xrays-indiana-university/resolve/8d5c73f427234b77fa6d9c4bb2aa162ee08bbc29/indiana_reports.csv
python -m benchmarks.followup --openi /tmp/indiana_reports.csv
```

Pass no arguments to run the synthetic cases only. The SHA-256 of the downloaded
CSV used here is `cd7257716f7be4aaf46e55a9ea266b69095372a2f23dc0e19e32a95b0f02e2e6`.

## Measure reviewer time

Radreport processed the 3,826 eligible reports in about 1.5 seconds on the test
machine, with report reconstruction and file I/O outside the timed section.
That measures software throughput. Reviewer time savings remain unmeasured.

```bash
python -m benchmarks.followup --openi /tmp/indiana_reports.csv \
  --review-packets /tmp/radreport-review
```

The command creates two blinded CSVs containing the same 36 reports, with 12
from each stratum. Each report is reviewed manually by one reader and with
Radreport suggestions by the other. One reader starts manually and the other
starts with suggestions. Reviewers should complete only their assigned packet.

1. Start timing each row when the report becomes visible. Read all rows,
   including reports Radreport leaves unflagged. Record whether the report calls
   for additional imaging, the modality and interval if stated, and elapsed seconds.
2. Compare elapsed time across the two conditions using the same report IDs.
   Report total seconds per condition and the median per-report difference.
3. Compare detection misses and field errors alongside time. A faster result
   with more missed recommendations represents a different review outcome.
