"""Read-only join of explicit GSC and Keyword Planner snapshots, never a ranking."""
import unicodedata
from datetime import date, datetime

from .contracts import valid_project_id


def _key(word):
    if not isinstance(word, str) or not 1 <= len(word.strip()) <= 200 or any(ord(c) < 32 for c in word):
        raise ValueError("Invalid keyword")
    return " ".join(unicodedata.normalize("NFC", word).casefold().split())


def _count(value):
    if type(value) is not int or not 0 <= value <= 10**12:
        raise ValueError("Invalid count")
    return value


def combine_keywords(*, project_id, gsc, planner, location_id, language_id):
    """Both snapshots must be assembled by a future trusted project-scoped host.
    Planner may include existing GSC terms; no SEO opportunity is consumed.
    Missing snapshots are None. Values are not independently authenticated here.
    """
    valid_project_id(project_id)
    if any(not isinstance(v, str) or not v.isascii() or not v.isdigit() for v in (location_id, language_id)):
        raise ValueError("Explicit market required")
    result = {}
    for source, snapshot in (("gsc", gsc), ("planner", planner)):
        if snapshot is None:
            continue
        if snapshot.get("project_id") != project_id or snapshot.get("data_nature") != "real":
            raise ValueError("Wrong project or non-real snapshot")
        rows = snapshot.get("keywords")
        if not isinstance(rows, list) or len(rows) > 5000:
            raise ValueError("Invalid keyword snapshot")
        if source == "gsc":
            period = snapshot["period"]
            if date.fromisoformat(period["start"]) > date.fromisoformat(period["end"]):
                raise ValueError("Invalid GSC period")
        else:
            if snapshot.get("location_id") != location_id or snapshot.get("language_id") != language_id:
                raise ValueError("Wrong Planner market")
            if datetime.fromisoformat(snapshot["collected_at"]).utcoffset() is None:
                raise ValueError("Timestamp offset required")
        seen = set()
        for row in rows:
            k = _key(row["query"] if source == "gsc" else row["keyword"])
            if k in seen:
                raise ValueError("Duplicate normalized keyword; aggregate upstream")
            seen.add(k)
            item = result.setdefault(k, {"keyword": k, "gsc": None, "planner": None})
            if source == "gsc":
                item[source] = {"clicks": _count(row["clicks"]), "impressions": _count(row["impressions"]),
                                "period": dict(period), "nature": "observed_gsc"}
            else:
                volume = row.get("avg_monthly_searches")
                item[source] = {"avg_monthly_searches": None if volume is None else _count(volume),
                                "collected_at": snapshot["collected_at"], "location_id": location_id,
                                "language_id": language_id, "nature": "historical_estimate"}
    return [result[k] for k in sorted(result)]
