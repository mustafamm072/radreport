"""
Core radiology report parser.
Extracts structured data from free-text radiology reports.
"""

import re
from typing import Optional
from .report_schema import (
    ParsedReport, ReportSection, Measurement, Finding
)


# Common section headers across radiology report styles.
# A header must end at a colon or occupy its own line. A colon also identifies
# inline headers that start after sentence punctuation.
SECTION_PATTERNS = {
    name: rf"(?im)(?:^[ \t]*(?:{aliases})[ \t]*(?::[ \t]*|\r?$)|(?<=[.!?])[ \t]+(?:{aliases})[ \t]*:[ \t]*)"
    for name, aliases in {
        "indication": (
            r"indications?|clinic|history|reason[ \t]+for[ \t]+(?:exam(?:ination)?|study)|"
            r"(?:clinical|research)[ \t]+(?:indication|history|information|data|query|question)"
            r"(?:[ \t]*(?:[,/][ \t]*(?:indication|question|justification(?: for procedure)?)))*|"
            r"(?:clinical[ \t]*/[ \t]*indication)|question|requested[ \t]+exam(?:ination)?|exam[ \t]+request|"
            r"examination[ \t]+request"
        ),
        "technique": r"technique|procedure|protocol|method",
        "comparison": r"comparison|prior[ \t]+(?:study|exam)|previous",
        "findings": (
            r"findings?(?:[ \t]+and[ \t]+assessment)?|technique[ \t]+and[ \t]+findings|observations?|results?|"
            r"(?:the[ \t]+)?(?:ct|mri|ultrasound|radiograph)[ \t]+(?:\w+[ \t]+){0,8}(?:shows|demonstrates)"
        ),
        "impression": r"impressions?|conclusions?|summary|assessment|diagnosis",
        "recommendation": r"recommendations?|follow[- ]?up|advised",
    }.items()
}

_NUMBER = r"(?:\d+(?:\.\d+)?|\.\d+)"
_DIMENSION_SEPARATOR = r"\s*[xX×]\s*"
_MEASUREMENT = re.compile(
    rf"(?<![\w.])(?P<dimensions>{_NUMBER}(?:{_DIMENSION_SEPARATOR}{_NUMBER}){{0,2}})"
    r"\s*(?P<unit>mm|cm|in)\b",
    re.IGNORECASE,
)

# Anatomy subsection keywords for finding-level parsing
ANATOMY_KEYWORDS = [
    "lung", "lungs", "heart", "cardiac", "mediastinum", "pleura", "pleural",
    "liver", "spleen", "kidney", "kidneys", "pancreas", "adrenal", "gallbladder",
    "bowel", "colon", "appendix", "bladder", "uterus", "ovary", "prostate",
    "aorta", "vascular", "lymph", "lymphadenopathy",
    "brain", "cerebral", "ventricle", "sulci", "white matter", "posterior fossa",
    "spine", "vertebra", "disc", "cord", "canal",
    "bone", "osseous", "fracture", "joint",
    "soft tissue", "chest wall", "abdomen", "pelvis",
]


def _normalize_measurement(value: float, unit: str) -> float:
    """Normalize all measurements to millimeters."""
    unit = unit.lower()
    if unit == "cm":
        return round(value * 10, 2)
    if unit == "in":
        return round(value * 25.4, 2)
    return round(value, 2)


def _extract_measurements(text: str) -> list[Measurement]:
    """Extract and normalize all measurements from a text block."""
    measurements = []
    seen = set()

    for match in _MEASUREMENT.finditer(text):
        raw = match.group()
        if raw in seen:
            continue
        seen.add(raw)

        unit = match["unit"].lower()
        dimensions = re.split(_DIMENSION_SEPARATOR, match["dimensions"])
        measurements.append(Measurement(
            raw=raw,
            dimensions_mm=[_normalize_measurement(float(value), unit) for value in dimensions],
            unit_original=unit,
        ))

    return measurements


def _split_into_sections(text: str) -> dict[str, str]:
    """
    Split report text into labeled sections.
    Returns a dict of section_name -> raw text content.
    """
    # Find all section header positions
    hits = []
    for section_name, pattern in SECTION_PATTERNS.items():
        for match in re.finditer(pattern, text):
            hits.append((match.start(), match.end(), section_name))

    if not hits:
        # No sections detected — treat the whole thing as findings
        return {"findings": text.strip()}

    hits.sort(key=lambda x: x[0])

    sections = {}
    for i, (_, end, name) in enumerate(hits):
        next_start = hits[i + 1][0] if i + 1 < len(hits) else len(text)
        content = text[end:next_start].strip()
        # If the same section appears twice, concatenate
        if name in sections:
            sections[name] = sections[name] + "\n" + content
        else:
            sections[name] = content

    # Capture any text before the first section header as preamble
    if hits[0][0] > 0:
        preamble = text[:hits[0][0]].strip()
        if preamble:
            sections["preamble"] = preamble

    return sections


def _extract_findings_from_section(text: str) -> list[Finding]:
    """
    Parse individual findings from a findings section.
    Groups sentences by anatomy keyword when possible.
    """
    findings = []
    sentences = re.split(r'(?<=[.!?])\s+|\n', text)

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue

        anatomy = None
        lower = sentence.lower()
        for kw in ANATOMY_KEYWORDS:
            if kw in lower:
                anatomy = kw
                break

        measurements = _extract_measurements(sentence)

        findings.append(Finding(
            text=sentence,
            anatomy=anatomy,
            measurements=measurements,
        ))

    return findings


class ReportParser:
    """
    Main parser class for radiology free-text reports.

    Usage:
        parser = ReportParser()
        result = parser.parse(report_text)
    """

    def parse_batch(
        self,
        texts: list,
        modality: Optional[str] = None,
    ) -> list:
        """
        Parse a list of report texts.

        Args:
            texts:    List of raw report strings.
            modality: Modality hint applied to all reports (e.g. "CT").

        Returns:
            List of ParsedReport objects, one per input.
            Entries that fail (empty text, etc.) are returned as None.
        """
        results = []
        for text in texts:
            try:
                results.append(self.parse(text, modality=modality))
            except ValueError:
                results.append(None)
        return results

    def parse(self, text: str, modality: Optional[str] = None) -> ParsedReport:
        """
        Parse a free-text radiology report into structured data.

        Args:
            text:     Raw report text (plain text or lightly formatted).
            modality: Optional hint — "CT", "MRI", "XR", "US", "NM", etc.

        Returns:
            ParsedReport dataclass with sections, findings, measurements.
        """
        if not text or not text.strip():
            raise ValueError("Report text cannot be empty.")

        raw_sections = _split_into_sections(text)

        sections: list[ReportSection] = []
        all_measurements: list[Measurement] = []

        for name, content in raw_sections.items():
            measurements = _extract_measurements(content)
            all_measurements.extend(measurements)

            findings = []
            if name in ("findings", "impression"):
                findings = _extract_findings_from_section(content)

            sections.append(ReportSection(
                name=name,
                raw_text=content,
                findings=findings,
                measurements=measurements,
            ))

        # Pull out impression text for convenience
        impression_text = raw_sections.get("impression", "")
        findings_text = raw_sections.get("findings", "")

        return ParsedReport(
            raw_text=text,
            modality=modality,
            sections=sections,
            impression=impression_text,
            findings_text=findings_text,
            all_measurements=all_measurements,
        )
