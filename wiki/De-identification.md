# De-identification

`Deidentifier` uses local rules to redact matched identifiers in report text.
Each redaction is recorded with its original offset for audit.

```python
from radreport import Deidentifier

result = Deidentifier().deidentify(raw_text)

result.text               # redacted text for review
result.redaction_count    # e.g. 11
result.category_counts()  # {"date": 3, "mrn": 1, "name": 2, ...}

for r in result.redactions:            # audit trail, keyed to ORIGINAL offsets
    print(r.category, r.original, "→", r.replacement, f"@{r.start}:{r.end}")
```

## What it detects

Categories map to the HIPAA Safe Harbor identifiers reliably matchable from text:

| Category | Examples |
|----------|----------|
| `date` | `03/10/2024`, `2024-03-10`, `March 5, 2024` |
| `age` | ages **90+** (`94-year-old`) |
| `ssn` | `123-45-6789` |
| `mrn` | `MRN: 12345678` |
| `accession` | `Accession: A98765432` |
| `phone` | `(555) 123-4567` |
| `email` | `jdoe@example.com` |
| `url` | `http://pacs.hospital.org/...` |
| `ipv4` | `10.0.0.1` |
| `zip` | `DC 20500` (ZIP after a state code) |
| `name` | titled (`Dr. Jane Smith`) and header fields (`Patient Name: …`) |

Age matching requires an age cue, so examples like `6 mm` and `90 mm` are kept.

## Configuration

```python
Deidentifier(
    categories=["date", "name"],          # redact only these
    placeholders={"name": "XXXX"},        # custom token
)

from radreport import deidentify
deidentify(raw_text, categories=["date"])  # one-shot convenience wrapper
```

## CLI

```bash
radreport report.txt --deidentify --critical    # scrub, then parse/detect
```

The CLI replaces input filenames with labels such as `report-1`. Review any
FHIR patient ID you supply separately. In Python, use `result.text` for the
redacted content. `result.redactions` and `result.to_dict()` contain the original
matched text and should be handled as sensitive data.

> **Not a compliance guarantee.** Rule-based de-identification is a strong first
> pass, not certified HIPAA Safe Harbor. Bare names in free narrative (no title
> or label) are **not** caught, and PHI in images/DICOM tags is out of scope.
> Always review output before PHI leaves a controlled environment. See
> [Known Issues](Known-Issues).
