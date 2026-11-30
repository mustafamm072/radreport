"""Extract follow-up imaging instructions from report text for human review."""

import re
from typing import Iterator, Optional

from .report_schema import FollowUpRecommendation, ParsedReport


# A modality can serve as an action target or describe a study already done.
# Short abbreviations that are ordinary words in prose are case-sensitive.
_MODALITIES = re.compile(
    r"\b(?:"
    r"(?P<PET>pet(?:\s*[/ -]\s*ct)?|positron emission tomography)|"
    r"(?P<CT>(?:cct|ctpa|cta|ctp|ct)|computed tomography)|"
    r"(?P<MRI>mri|mra|mrcp|(?-i:MR)|magnetic resonance(?: imaging)?|cholangiopancreatograph\w*)|"
    r"(?P<US>(?-i:US|TEE|TTE)|ultrasound|ultrasonogra\w*|sonogra\w*|sonograms?|echocardiogra\w*)|"
    r"(?P<mammography>mammogra\w*|tomosynthesis)|"
    r"(?P<XR>x(?:[ -]?rays?|[- ]x{3,})|xr|cxr|radiogra\w*|(?:chest|plain|shoulder|follow[- ]?up|interval) films?|"
    r"(?:rib|skeletal) (?:series|survey|views?)|"
    r"(?:pa|ap|posteroanterior|anteroposterior) (?:view|projection)s?|"
    r"(?:pa and lateral|decubitus|oblique|apical lordotic|additional|dedicated) (?:views?|films?|images?))|"
    r"(?P<fluoroscopy>fluoroscop\w*)|"
    r"(?P<NM>nuclear medicine|(?-i:NM)|bone scans?|scintigraphy|h?ida scans?|v/q scans?)|"
    r"(?P<DXA>de?xa|bone densitometry)"
    r")\b",
    re.IGNORECASE,
)
_STUDY = re.compile(r"\b(?:imaging|re[- ]?imaging|scans?|stud(?:y|ies))\b", re.IGNORECASE)
_ADDITIONAL_IMAGING = re.compile(
    r"\b(?:additional|further|repeat|interval|serial|cross[- ]sectional|dedicated)\s+"
    r"(?:\w+[ -]){0,2}(?:imaging|scans?|stud(?:y|ies)|views?|films?|examinations?)\b",
    re.IGNORECASE,
)
_REPEAT_STUDY = re.compile(r"\brepeat\s+(?:(?:this|the|same)\s+)?(?:study|examination|exam)\b", re.IGNORECASE)
_DIAGNOSTIC_PURPOSE = re.compile(
    r"\b(?:to (?:further |better )?(?:evaluate|assess|characterize|confirm|define|document|ensure|exclude|rule out)|"
    r"(?:for|to allow) (?:better |more detailed |further )?(?:evaluation|characterization|assessment)|"
    r"to resolution)\b", re.IGNORECASE,
)
_REDACTED = r"(?:\b(?:x{3,}|_{3,})\b|\[(?:redacted|removed)\]|\[\*\*[^\]]*\*\*\])"
_OBSCURED_STUDY = re.compile(
    rf"{_REDACTED}\s+(?:scans?|imaging|(?:of\s+(?:the\s+)?)?(?:chest|thorax|abdomen|pelvis)|"
    rf"with high[- ]resolution)\b|"
    rf"\b(?:high[- ]resolution|contrast[- ]enhanced)\s+{_REDACTED}", re.IGNORECASE,
)

_FORWARD_ACTION = re.compile(
    r"\b(?:recommend(?:\s+that)?|consider|advise|obtain|order|arrange|schedule|"
    r"request|plan for|proceed with|would benefit from)\b|"
    r"(?:^|[,:(]\s*|\b(?:we|I|would|please)\s+)suggest\b", re.IGNORECASE,
)
_PROPOSAL = re.compile(
    r"\b(?:recommend(?:s|ed)?|(?:is|are|would be|could be) suggested|consider(?:ation)?|advis(?:e[ds]?|able)|"
    r"(?:may|might|would|should|could|can)\s+be\s+(?:helpful|useful|reasonable|indicated|warranted|appropriate|"
    r"of (?:benefit|value)|(?:done|obtained|performed|ordered|recommended|considered|initiated|pursued|"
    r"arranged|scheduled|followed up))|"
    r"(?:is|are) (?:indicated|warranted)|(?:may|might|would|could) (?:benefit from|consider)|"
    r"(?:may|would|could|can) (?:help (?:to )?)?(?:further )?(?:assess|evaluate|characterize|confirm)|"
    r"(?:may|might|will) require|should undergo|(?:is|would be) likely to be sufficient|"
    r"needs?|requires?|warrants?|requested)\b", re.IGNORECASE,
)
_NEGATED_TEST = re.compile(
    r"\bno\s+(?P<test>[^,;.!?]{1,70}?)\s+(?:(?:is|are|was|were)\s+)?"
    r"(?:needed|required|indicated|recommended|necessary|planned|warranted)\b", re.IGNORECASE,
)
_FOLLOW_UP = re.compile(r"\b(?:follow(?:ed)?[- ]?ups?|surveillance|repeat)\b", re.IGNORECASE)
_FOLLOW_TO_RESOLUTION = re.compile(
    r"\bfollow(?:ing)?\s+(?:(?:this|the)\s+)?(?:\w+\s+){1,4}to resolution\b", re.IGNORECASE,
)
_NEGATED = re.compile(
    r"\bno\s+(?:(?:further|additional|routine|immediate|short[- ]term)\s+)*"
    r"(?:follow[- ]?up|surveillance|repeat|imaging|need (?:for|to))\b|"
    r"\b(?:not|never)\s+(?:(?:routinely|currently|usually)\s+)?"
    r"(?:needed|required|indicated|recommended|necessary|warranted|advised|recommend|repeat|obtain|follow[- ]?up)\b|"
    r"\b(?:unnecessary|not a candidate for follow[- ]?up)\b|"
    r"\bno\s+(?:\w+\s+){1,2}(?:follow[- ]?up|surveillance)\b", re.IGNORECASE,
)
_PAST_ACTION = re.compile(
    r"\b(?:follow[- ]?up|surveillance|repeat)\b[^.;!?]{0,70}\b"
    r"(?:show(?:s|ed)|demonstrate(?:s|d)|document(?:s|ed)|reveal(?:s|ed)|confirm(?:s|ed)|"
    r"(?:was|were|has been|have been) (?:performed|obtained|completed)|"
    r"(?:previously|already) (?:performed|obtained|completed|recommended)|negative for)\b",
    re.IGNORECASE,
)
_PAST_MODALITY = re.compile(
    r"\b(?:prior|previous|previously|earlier|most recent|preoperative|baseline|compared (?:with|to)|"
    r"compar(?:e|ison) (?:with|to)|seen on|identified on)\s+(?:\w+\s+){0,3}$|\bpre[- ]$",
    re.IGNORECASE,
)
_OBSERVED_MODALITY = re.compile(
    r"\s+(?:findings\s+)?(?:show(?:s|ed)?|demonstrate[ds]?|reveal(?:s|ed)?|suggest(?:s|ed)?|"
    r"indicate[ds]?)\b", re.IGNORECASE,
)
_PAST_PROPOSAL = re.compile(
    r"\b(?:previously|earlier|at the prior (?:exam|visit))\s+(?:recommended|advised|suggested)\b|"
    r"\b(?:was|were|had been)\s+(?:recommended|advised|suggested)\b[^,;.!?]{0,35}"
    r"\b(?:ago|last (?:week|month|year)|on the prior (?:exam|visit))\b",
    re.IGNORECASE,
)
_PRIOR_REVIEW = re.compile(
    r"\b(?:compar(?:e|ison)|review|correlation)\s+(?:(?:with|to|of)\s+)?(?:the\s+)?"
    r"(?:interval\s+)?(?:prior|previous|outside|existing)\b|"
    r"\b(?:prior|previous|outside|existing)\s+comparison (?:studies|images|films)\b",
    re.IGNORECASE,
)
_ASSESSABILITY = re.compile(
    r"\b(?:as far as|to the extent that) (?:it )?(?:can|could) be assessed\b", re.IGNORECASE,
)
_NON_IMAGING = re.compile(
    r"\b(?:clinical follow[- ]?up|clinic(?:al)? (?:visit|review|correlation)|"
    r"(?:outpatient|office|surgical) (?:visit|follow[- ]?up)|"
    r"follow[- ]?up\s+(?:with\s+(?:the\s+)?(?:referring|ordering|treating|primary|clinician|physician|"
    r"cardiolog\w*|pulmonolog\w*|neurolog\w*|oncolog\w*|surgeon)|in (?:clinic|the office))|"
    r"biopsy|tissue sampling|laboratory (?:test|follow[- ]?up)|blood (?:test|work)|"
    r"consultation|therapy with|treatment with|(?:lumbar|spinal) puncture)\b", re.IGNORECASE,
)
_IMAGE_GUIDANCE = re.compile(
    r"[-\s]+guided\s+(?:[\w-]+\s+){0,2}(?:biopsy|sampling|aspiration|drainage|injection|ablation|puncture)\b",
    re.IGNORECASE,
)
_CONDITION = re.compile(
    r"\b(?:if|unless|otherwise|provided that|depending on|as (?:clinically )?(?:indicated|warranted|appropriate)|"
    r"consider(?:ation)?|(?:may|might|could) be (?:helpful|useful|indicated|considered|warranted))\b", re.IGNORECASE,
)
_URGENCY = re.compile(
    r"\b(?:urgent(?:ly)?|emergent(?:ly)?|immediate(?:ly)?|stat|asap|as soon as possible)\b", re.IGNORECASE,
)
_UNCERTAIN_EVALUATION = re.compile(
    r"\b(?:additional|further|repeat)\s+(?:evaluation|investigation|assessment|work[- ]?up|characterization|clarification)\b",
    re.IGNORECASE,
)
_DIRECTED_EVALUATION = re.compile(
    r"\b(?:further|additional) (?:evaluation|assessment|characterization) (?:with|by)\b|"
    r"\b(?:would|could|may) (?:better|further) (?:define|characterize|evaluate|assess)\b|"
    r"\b(?:can|could|may|would) be (?:better |further )?(?:evaluated|characterized|assessed)\b|"
    r"\b(?:verification|reassessment)\s+(?:is\s+)?suggested\s+(?:with|on|using)\b",
    re.IGNORECASE,
)
_PLANNED_CONTROL = re.compile(r"\b(?:planned|recommended|scheduled|further)\s+control\b", re.IGNORECASE)
_FOLLOW_UP_PROTOCOL = re.compile(
    r"\bfollow[- ]?up\s+(?:according to|per|in keeping with)\s+(?:the\s+)?[\w -]{0,35}\bprotocol\b",
    re.IGNORECASE,
)
_FOLLOW_UP_IMAGING_DIRECTIVE = re.compile(
    r"\bfor\s+(?:early\s+|short[- ]interval\s+)?follow[- ]?up\s+"
    r"(?:imaging|in\s+(?:(?:a|the)\s+)?(?:seated|sitting|standing|upright|lateral|supine)\s+position)[.!]?$",
    re.IGNORECASE,
)
_UNSPECIFIED_STUDIES = re.compile(r"\b(?:complementary|additional)\s+studies\b", re.IGNORECASE)
_MASKED_FALLBACK = re.compile(
    rf"^otherwise\s+(?:consider\s+)?{_REDACTED}\s+scans?"
    rf"(?:\s+of\s+(?:the\s+)?[\w /-]+)?[.!]?$|"
    rf"^{_REDACTED}\s+(?:chest|thorax|abdomen|pelvis),?\s+if\s+(?:clinically\s+)?(?:indicated|warranted)[.!]?$",
    re.IGNORECASE,
)
_MASKED_PROPOSAL = re.compile(
    rf"\b(?:may|might|could|should|would)\s+be\s+{_REDACTED}",
    re.IGNORECASE,
)
_HEADED_STUDY_PREFIX = re.compile(
    r"^(?:(?:a|an|outpatient|routine|diagnostic|chest|head|brain|abdominal|breast|pelvic)\s+)+", re.IGNORECASE,
)
_COMPLETED_STUDY = re.compile(
    r"\b(?:show(?:ed|s)|demonstrate[ds]|revealed|obtained|performed|completed)\b", re.IGNORECASE,
)

_NUMBER_WORDS = {
    word: str(value) for value, word in enumerate((
        "zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
        "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen",
        "nineteen", "twenty",
    ))
}
_NUMBER_WORDS.update({"a": "1", "an": "1"})
_AMOUNT = rf"(?:[0-9]+(?:\.[0-9]+)?|{'|'.join(_NUMBER_WORDS)})"
_UNIT = r"hours?|days?|weeks?|months?|years?|hrs?|wks?|mos?|yrs?"
_INTERVAL = re.compile(
    rf"\b(?P<start>{_AMOUNT})(?:[ -]?(?P<start_unit>{_UNIT})\b(?=\s*(?:[-–—]|\bto\b)))?"
    rf"(?:\s*(?:[-–—]|\bto\b)\s*(?P<end>{_AMOUNT}))?[\s-]*(?P<unit>{_UNIT})\b",
    re.IGNORECASE,
)
_UNIT_NAMES = {"hr": "hour", "wk": "week", "mo": "month", "yr": "year"}
_FUTURE_TIME = re.compile(r"\b(?:in|within|after|at|every)(?:\s+the next)?\s*$", re.IGNORECASE)
_PAST_TIME = re.compile(r"^\s*(?:ago|earlier|prior\b|before\b)", re.IGNORECASE)
_RELATIVE_INTERVALS = (
    (re.compile(r"\b(?:biannual(?:ly)?|semi[- ]?annual(?:ly)?)\b", re.IGNORECASE), "biannual"),
    (re.compile(r"\b(?:annual(?:ly)?|yearly)\b", re.IGNORECASE), "annual"),
    (re.compile(r"\bshort[- ](?:term|interval)\b", re.IGNORECASE), "short-term"),
    (re.compile(r"\btomorrow\b", re.IGNORECASE), "tomorrow"),
    (re.compile(r"\b(?:today|same[- ]day)\b", re.IGNORECASE), "same day"),
)
_NEXT_PERIOD = re.compile(r"\bnext\s+(day|week|month|year)\b", re.IGNORECASE)

_BOUNDARY = re.compile(
    r"(?<!\be\.g\.)(?<!\bi\.e\.)(?<!\bapprox\.)(?<!\bvs\.)(?<=[.!?])\s+|;[ \t]*|\n[ \t]*\n|"
    r"\n(?=[ \t]*(?:[-*•][ \t]|\d+[.)][ \t]|(?:recommend|consider|obtain|repeat)\b))|"
    r"(?:,\s*|\s+)\b(?:but|however|instead|alternatively)\b[ ,]*|"
    r"\s+and\s+(?=(?:then\s+)?(?:recommend|consider|obtain|repeat|schedule|arrange)\b|"
    r"follow[- ]?up\s+to\s+resolution\b)",
    re.IGNORECASE,
)
_JOINED_TEST = re.compile(r"(?:\s+and(?:\s+then)?\s+|,?\s+along with\s+|\n[ \t]*)", re.IGNORECASE)
_LINKED_MODALITIES = re.compile(r"\b(?:and|or|versus|vs)\b|^\s*/\s*$", re.IGNORECASE)
_ALTERNATIVE_ACTION = re.compile(r"\bor\s+(?:alternatively\s+)?(?:consider|obtain|repeat|schedule)\b", re.IGNORECASE)
_SCREENING_PLAN = re.compile(r"\b(?:resum(?:e|ing)|routine|annual|yearly|regular)\s+screening\b", re.IGNORECASE)


def _extract_interval(text: str) -> tuple[Optional[str], bool]:
    """Return a normalized interval and whether it has a forward time marker."""
    matches = [match for match in _INTERVAL.finditer(text) if not _PAST_TIME.match(text[match.end():])]
    if matches:
        match = next((item for item in matches if _FUTURE_TIME.search(text[:item.start()])), matches[0])
        raw_start = match["start"].lower()
        start = _NUMBER_WORDS.get(raw_start, raw_start)
        unit = match["unit"].lower().rstrip("s")
        unit = _UNIT_NAMES.get(unit, unit)
        future = bool(_FUTURE_TIME.search(text[:match.start()]))
        if match["end"] is None:
            return f"{start} {unit if start == '1' else unit + 's'}", future

        raw_end = match["end"].lower()
        end = _NUMBER_WORDS.get(raw_end, raw_end)
        if match["start_unit"]:
            first_unit = match["start_unit"].lower().rstrip("s")
            first_unit = _UNIT_NAMES.get(first_unit, first_unit)
            if first_unit != unit:
                first = first_unit if start == "1" else first_unit + "s"
                last = unit if end == "1" else unit + "s"
                return f"{start} {first} to {end} {last}", future
        return f"{start}-{end} {unit}s", future

    for pattern, interval in _RELATIVE_INTERVALS:
        if pattern.search(text):
            return interval, False
    period = _NEXT_PERIOD.search(text)
    if period:
        return f"next {period[1].lower()}", False
    return None, False


def _modality_options(text: str) -> tuple[str, ...]:
    # A forward action narrows the target in clauses like "Given the CT findings,
    # recommend MRI". Use the whole clause for passive recommendations.
    action = _FORWARD_ACTION.search(text)
    targets = [
        match for match in _MODALITIES.finditer(text)
        if not _PAST_MODALITY.search(text[:match.start()])
        and not _OBSERVED_MODALITY.match(text, match.end())
        and not _IMAGE_GUIDANCE.match(text, match.end())
    ]
    if action:
        targets = [match for match in targets if match.start() >= action.end()]
    else:
        proposal = _PROPOSAL.search(text)
        if proposal and len(targets) > 1:
            preceding = [match for match in targets if match.end() <= proposal.start()]
            if len(preceding) > 1:
                between = text[preceding[-2].end():preceding[-1].start()]
                if len(between.split()) > 8 or not _LINKED_MODALITIES.search(between):
                    targets = preceding[-1:]
    return tuple(dict.fromkeys(match.lastgroup for match in targets))


def _recommendation(text: str, section_name: str, report_modality: Optional[str]) -> Optional[FollowUpRecommendation]:
    # A conditional exception can contain its own negation; evaluate the action
    # after the comma, while keeping the condition in the evidence returned.
    conditional_prefix = re.match(r"^(?:if|unless|provided that)\b[^,]+,\s*", text, re.IGNORECASE)
    action = text[conditional_prefix.end():] if conditional_prefix else text
    negated_test = _NEGATED_TEST.search(action)
    if _NEGATED.search(action) or (
        negated_test and (_MODALITIES.search(negated_test["test"]) or _STUDY.search(negated_test["test"]))
    ):
        return None

    modalities = _modality_options(action)
    interval, future_time = _extract_interval(action)
    forward_action = _FORWARD_ACTION.search(action)
    target = action[forward_action.end():] if forward_action else action
    proposal = _PROPOSAL.search(action)
    follow_up = _FOLLOW_UP.search(action)
    diagnostic_purpose = _DIAGNOSTIC_PURPOSE.search(action)
    additional_imaging = _ADDITIONAL_IMAGING.search(target)
    unspecified_studies = _UNSPECIFIED_STUDIES.search(target)
    imaging = bool(modalities or _STUDY.search(target) or additional_imaging)
    if unspecified_studies and not (modalities or follow_up):
        imaging = False
    obscured = bool(not modalities and _OBSCURED_STUDY.search(target))
    repeat_test = follow_up and follow_up.group().lower() == "repeat" and imaging
    if (_PAST_ACTION.search(action) or _PAST_PROPOSAL.search(action)) and not (forward_action or future_time):
        return None
    planned_control = imaging and _PLANNED_CONTROL.search(action)
    prior_review = _PRIOR_REVIEW.search(action)
    follow_up_with_alternative = follow_up and follow_up.end() <= prior_review.start() if prior_review else False
    if prior_review and not ((forward_action and imaging) or repeat_test or planned_control or follow_up_with_alternative):
        return None
    if _NON_IMAGING.search(target) and not (modalities or additional_imaging):
        return None

    # A suggestion without a modality can still be evidence for a follow-up
    # request. Bare mentions of an existing scan do not qualify.
    planned_imaging = (imaging or obscured) and (proposal or forward_action or future_time)
    follow_up_plan = follow_up and (
        proposal or forward_action or interval or diagnostic_purpose or section_name == "recommendation"
    )
    follow_to_resolution = (proposal or forward_action) and _FOLLOW_TO_RESOLUTION.search(action)
    imaging_directive = (
        imaging and _FOLLOW_UP_IMAGING_DIRECTIVE.search(action) and not _COMPLETED_STUDY.search(action)
    )
    implied_imaging = (
        (obscured or additional_imaging) and diagnostic_purpose
        or (imaging or obscured) and _DIRECTED_EVALUATION.search(target) and not _ASSESSABILITY.search(action)
        or obscured and _MASKED_FALLBACK.fullmatch(target)
        or imaging and diagnostic_purpose and _MASKED_PROPOSAL.search(target)
    )
    headed_instruction = section_name == "recommendation" and modalities and (
        interval or (
            not _COMPLETED_STUDY.search(action)
            and _MODALITIES.match(_HEADED_STUDY_PREFIX.sub("", action, count=1))
        )
    )
    screening = modalities and interval and _SCREENING_PLAN.search(action)
    imaging_uncertain = not (
        planned_imaging or follow_up_plan or follow_to_resolution or imaging_directive or repeat_test or implied_imaging
        or headed_instruction or screening or planned_control or _FOLLOW_UP_PROTOCOL.search(action)
    )
    if imaging_uncertain and not (
        (proposal or forward_action)
        and (_UNCERTAIN_EVALUATION.search(action) or unspecified_studies or section_name == "recommendation")
    ):
        return None

    if not modalities and report_modality and _REPEAT_STUDY.search(action):
        modalities = _modality_options(report_modality)

    review_reasons = []
    if imaging_uncertain:
        review_reasons.append("imaging_uncertain")
    if _CONDITION.search(text):
        review_reasons.append("conditional")
    if not modalities:
        review_reasons.append("modality_unspecified")
    if len(modalities) > 1 and interval and (
        _ALTERNATIVE_ACTION.search(action) or sum(1 for _ in _INTERVAL.finditer(action)) > 1
    ):
        interval = None
        review_reasons.append("interval_scope_uncertain")
    elif interval is None:
        review_reasons.append("interval_unspecified")
    if len(modalities) > 1:
        review_reasons.append("multiple_modalities")
    if obscured:
        review_reasons.append("redacted_study")
    return FollowUpRecommendation(
        text=text,
        interval=interval,
        modality=modalities[0] if modalities else None,
        urgency="urgent" if _URGENCY.search(action) else "routine",
        modality_options=modalities if len(modalities) > 1 else (),
        review_reasons=tuple(review_reasons),
    )


def _clauses(text: str) -> Iterator[str]:
    """Split on boundaries and before a second test with its own interval."""
    for sentence in _BOUNDARY.split(text):
        start = 0
        for join in _JOINED_TEST.finditer(sentence):
            left = sentence[start:join.start()]
            right = sentence[join.end():]
            target = _HEADED_STUDY_PREFIX.sub("", right, count=1)
            if _MODALITIES.search(left) and _MODALITIES.match(target) and _extract_interval(right)[1]:
                yield left.strip()
                start = join.end()
        yield sentence[start:].strip()


class RecommendationExtractor:
    """Attach follow-up imaging instructions and evidence to a parsed report."""

    def extract(self, report: ParsedReport) -> ParsedReport:
        """Populate recommendations in place and return the same report."""
        # Keep impression and recommendation sections ahead of supplemental
        # findings so the first result still serves the existing flat export.
        primary = [section for section in report.sections if section.name in {"recommendation", "impression"}]
        supplemental = [section for section in report.sections if section.name in {"findings", "preamble"}]
        seen: set[str] = set()
        recommendations = []
        candidates = []
        for section in primary + supplemental:
            for text in _clauses(section.raw_text):
                key = " ".join(text.lower().rstrip(".!?").split())
                if not key or key in seen:
                    continue
                recommendation = _recommendation(text, section.name, report.modality)
                if recommendation is not None:
                    seen.add(key)
                    if "imaging_uncertain" in recommendation.review_reasons:
                        candidates.append(recommendation)
                    else:
                        recommendations.append(recommendation)
        report.recommendations = recommendations
        report.follow_up_candidates = candidates
        return report
