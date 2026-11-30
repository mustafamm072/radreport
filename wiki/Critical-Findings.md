# Critical Findings Detection

`CriticalFindingsDetector` scans the clinically meaningful sections and flags
critical / urgent / significant findings. Rule-based and fully auditable.

```python
from radreport import ReportParser, CriticalFindingsDetector

report = ReportParser().parse(text, modality="CT")
report = CriticalFindingsDetector().detect(report)   # mutates + returns report

active = [cf for cf in report.critical_findings if not cf.negated]
for cf in active:
    print(cf.severity, cf.category, cf.term, "→", cf.context)
```

## Categories & severity

The vocabulary spans `vascular`, `pulmonary`, `neuro`, `abdominal`, `cardiac`,
`spinal`, and `oncologic`. Terms carry fixed `critical`, `urgent`, or
`significant` labels for sorting the output. Use the original report and
clinical context when assessing urgency.

## Negation awareness

The detector looks for negation cues within a punctuation-bounded window. A
term is marked `negated=True` when the rule marks every occurrence as negated.
Hedging and multi-clause sentences can produce false positives or false
negatives. See [Known Issues](Known-Issues).

## Extending the vocabulary

```python
from radreport.critical_findings import CRITICAL_TERMS

CRITICAL_TERMS["tension pneumothorax"] = ("pulmonary", "critical")
CRITICAL_TERMS["septic emboli"] = ("vascular", "urgent")
```

`CriticalFindingsDetector().supported_terms` lists everything currently monitored.

Active (non-negated) findings become contained `Observation`s in
[FHIR export](FHIR-Export).
