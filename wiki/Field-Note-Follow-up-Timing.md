# What to keep when a follow-up recommendation has no interval

Suppose you are building a research table of imaging follow-ups. “Follow-up chest CT in six months is recommended” gives you an exam and a time interval. Replace “in six months” with “in due course” and the exam still belongs in the table. What should go in the interval column?

Here is what RadReport returned for four synthetic English impressions. Each input was parsed independently.

| Input wording | Output collection | Exam | Interval | Review reasons |
| --- | --- | --- | --- | --- |
| Follow-up chest CT in six months is recommended. | `recommendations` | CT | `6 months` | None |
| Follow-up chest CT in due course is recommended. | `recommendations` | CT | `None` | `interval_unspecified` |
| Further evaluation is recommended. | `follow_up_candidates` | Unspecified | Unspecified | `imaging_uncertain`, `modality_unspecified`, `interval_unspecified` |
| No follow-up imaging is recommended. | Both collections empty | | | |

## Reproduce the result

Use Python 3.9 or later. Install the [source revision used for this run](https://github.com/mustafamm072/radreport/tree/61d1eb352db415aaf622ed415952f920afeccb4a) in a Python environment:

```bash
python -m pip install "git+https://github.com/mustafamm072/radreport.git@61d1eb352db415aaf622ed415952f920afeccb4a"
```

```python
from radreport import RecommendationExtractor, ReportParser

parser = ReportParser()
extractor = RecommendationExtractor()
sentences = {
    "explicit": "Follow-up chest CT in six months is recommended.",
    "vague": "Follow-up chest CT in due course is recommended.",
    "unclear": "Further evaluation is recommended.",
    "negated": "No follow-up imaging is recommended.",
}

for case, sentence in sentences.items():
    report = extractor.extract(parser.parse("IMPRESSION: " + sentence))
    print(case)
    for item in report.recommendations:
        print("  recommendation", item.modality, item.interval, list(item.review_reasons))
    for item in report.follow_up_candidates:
        print("  candidate", list(item.review_reasons))
    if not report.recommendations and not report.follow_up_candidates:
        print("  no extracted follow-up")
```

Expected output:

```text
explicit
  recommendation CT 6 months []
vague
  recommendation CT None ['interval_unspecified']
unclear
  candidate ['imaging_uncertain', 'modality_unspecified', 'interval_unspecified']
negated
  no extracted follow-up
```

## How this changes a research table

Two of the four reports produced an imaging recommendation. Only one of those two gave a time interval the parser could normalize. Filtering out blank intervals before counting recommendations would discard the second CT. Counting the vague request as a six-month follow-up would invent information.

Keep the source wording alongside the extracted fields. Count interval completeness among extracted recommendations, and track ambiguous candidates separately for review. The negated sentence is a useful control here. With unfamiliar wording, an empty result alone cannot establish that a report contained no recommendation.

These four constructed examples demonstrate the parser’s behavior for these exact sentences. For evaluation across report collections, see the [follow-up benchmarks](../benchmarks/README.md). If you find wording that changes the result unexpectedly, a synthetic sentence, expected fields, and observed fields make a useful [issue](https://github.com/mustafamm072/radreport/issues).
