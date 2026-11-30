# Follow-up extraction across report types

Radreport processed 2,994 English report texts from two external collections.
On the 199 reports labeled for extraction, the final rules recovered all 56
imaging recommendations and made zero false positive recommendation calls. It
also captured 39 of 39 stated modalities and 12 of 12 stated intervals in the
first-recommendation fields used by CSV export. Three additional labeled negative
reports produced separate candidates for human review.

## Results by input report type

| Report type | Labeled reports | Recommendations found |
|---|---:|---:|
| CT | 51 | 13 of 13 |
| MRI | 51 | 12 of 12 |
| Ultrasound, including cardiac ultrasound | 24 | 8 of 8 |
| Mammography | 24 | 15 of 15 |
| X-ray | 34 | 7 of 7 |
| Angiography | 14 | 1 of 1 |
| PET/CT | 1 | 0 of 0 |

Across these same reports, the earlier extractor detected 46 of 56 labeled
recommendations and produced 15 false positives. On the first pass after
development, it found 14 of 17 recommendations in the 53-report verification
sample, with one false positive. After addressing those errors, Radreport found
4 of 6 recommendations with one false positive on a separate 36-report reserve.
These rounds exposed translation and reporting variants such as clinical referral
headings, MRCP, echocardiographic abbreviations, and repeat X-rays described by
patient positioning. The final results include fixes prompted by all three
rounds. Performance on unseen reports still needs independent validation.

Processing all 2,994 reports checked that they could pass through the parser and
extractor without an exception. Accuracy is measured only on the 199 labeled
reports. PET/CT has a single negative example in this dataset, with positive
PET/CT coverage supplied by the original synthetic suite. The earlier 232-report
[Open-i benchmark](README.md) continues to cover chest X-rays.

## Data and evaluation

- **Original and Error Variants Dataset, Zenodo.** Used only the 256 original
  reports, selected from anonymized routine examinations at one academic center
  and translated from German into English. The source authors reviewed the
  translations. The evaluation uses 84 reports spanning CT, MRI, and X-ray.
  [Dataset](https://doi.org/10.5281/zenodo.17529445) ·
  [Study methods](https://doi.org/10.1007/s00330-026-12697-z)
- **PARROT.** Used the English translations in the pinned JSONL snapshot, which
  contains 2,738 fictional reports written by radiologists. The evaluation uses
  115 reports, including ultrasound, mammography, angiography, and PET/CT.
  [Dataset article](https://doi.org/10.1016/j.ejrai.2025.100066) ·
  [Pinned data](https://github.com/PARROT-reports/PARROT_v1.0/tree/b4aa694dc92e837862db8b2fa7a356611aa3ac13/data)

The reference manifest contains distinct report IDs and sample phases. Samples
are stratified by input modality and enriched for action wording. An AI reviewer
assigned the reference labels by reading the reports before scoring. Independent
clinical review and a prevalence-representative sample are still needed for
deployment-level accuracy estimates. The scores measure whether the report text
contains a follow-up instruction and whether the expected fields were extracted.

## Reproduce

```bash
curl -fL 'https://zenodo.org/api/records/17529445/files/Supplementary%20Material.xlsx/content' -o /tmp/radreport-zenodo.xlsx
curl -fL 'https://raw.githubusercontent.com/PARROT-reports/PARROT_v1.0/b4aa694dc92e837862db8b2fa7a356611aa3ac13/data/PARROT_v1_0.jsonl' -o /tmp/radreport-parrot.jsonl
python -m pip install openpyxl==3.1.5
python -m benchmarks.multimodal --zenodo /tmp/radreport-zenodo.xlsx --parrot /tmp/radreport-parrot.jsonl
```

Pass either input on its own to run a single source. The workbook requires
`openpyxl` for this benchmark. Radreport itself uses the Python standard library.
Pass `--phase development`, `--phase verification`, or `--phase reserve` to score
a single labeled subset with the current extractor.

| Source file | SHA-256 |
|---|---|
| Zenodo workbook | `43fb4fe2aaeb45a3c5c40a04eb1f144bce7e6077ef64015fcf87db85f4a9ecb7` |
| PARROT JSONL | `4dd9610d957c1c82565b90ea5d221a588d699d80ca76c590a049d74f2781a57f` |
