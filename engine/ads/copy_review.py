"""Conservative offline responsive-search-ad text checks; not platform approval."""
import unicodedata


def check_copy(*, headlines, descriptions, evidence_ids, allowed_evidence_ids):
    """Evidence IDs are supplied by the trusted host, not generated proof.
    Current platform specs, factual claims, landing and tracking need human review.
    """
    for lines, lo, hi, width in ((headlines, 3, 15, 30), (descriptions, 2, 4, 90)):
        if type(lines) is not list or not lo <= len(lines) <= hi:
            raise ValueError("Invalid number of ad assets")
        seen = set()
        for line in lines:
            if not isinstance(line, str) or not line.strip() or line != line.strip():
                raise ValueError("Invalid ad text")
            if any(unicodedata.category(c).startswith("C") for c in line):
                raise ValueError("Control characters forbidden")
            if sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in line) > width:
                raise ValueError("Ad asset too long")
            key = " ".join(unicodedata.normalize("NFC", line).casefold().split())
            if key in seen:
                raise ValueError("Duplicate ad asset")
            seen.add(key)
    if (type(evidence_ids) is not list or not evidence_ids or len(evidence_ids) > 50
            or any(not isinstance(e, str) or e not in allowed_evidence_ids for e in evidence_ids)):
        raise ValueError("Known evidence references required")
    return {"status": "structure_valid_only", "launch_ready": False,
            "requires_human_review": True, "requires_current_platform_specs": True}
