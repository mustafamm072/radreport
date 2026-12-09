# Follow-up Recommendations

`RecommendationExtractor` finds follow-up imaging instructions in impression,
recommendation, and findings sections. Unsectioned text is treated as findings.
Direct requests such as `Recommend chest CT`, conditional suggestions such as
`If the opacity persists, consider MRI`, and shorthand under a recommendation
heading can all produce results.

```python
from radreport import ReportParser, RecommendationExtractor

text = "IMPRESSION: If the finding persists, consider CT or MRI in six to eight weeks."
report = RecommendationExtractor().extract(ReportParser().parse(text))

for rec in report.recommendations:
    print(rec.text, rec.interval, rec.modality, rec.modality_options, rec.review_reasons)

for candidate in report.follow_up_candidates:
    print(candidate.text, candidate.review_reasons)
```

The result includes the original wording. The normalized interval in this example
is `6-8 weeks`, and `modality_options` includes both `CT` and `MRI`. If different
alternatives have separate timings, the shared interval is left blank for review.

## Review the output

- `recommendations` contains evidence of proposed imaging. Conditional requests,
  redacted study descriptions, missing details, and multiple modalities can
  carry `review_reasons`. Unknown fields remain empty.
- `follow_up_candidates` contains possible follow-up wording where the intended
  action is unclear, such as `Further evaluation is recommended.` Check the
  original report to decide whether it calls for imaging.
- The rules account for common negations, completed imaging, requests to compare
  existing studies, and non-imaging follow-up. Wording outside those patterns can
  still be missed or misread.

`radreport report.txt --recommend` exports the complete JSON results. Add
`--format csv` for one row per report, with the first recommendation's structured
fields and a report-level review summary. Python callers can request the same
review columns with `report.to_flat_dict(include_follow_up_review=True)`.

[Compare four synthetic reports with explicit, vague, ambiguous, and negated follow-up wording](Field-Note-Follow-up-Timing.md). The field note includes a runnable script and its exact output.
