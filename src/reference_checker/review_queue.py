"""Build an auditable review queue from local matching evidence."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from io import StringIO

from .normalization import extract_domain, normalize_text
from .predatory_db import PredatoryDbMatch

EXACT = "Exact match"
POSSIBLE = "Possible match"
UNVERIFIED = "Not verified"
PENDING = "Not reviewed"
CONFIRMED = "Confirmed match"
DISMISSED = "Dismissed match"

_METHODS = {
    "name": ("Name index", "Matched a registry name-index entry; it may be an alias or abbreviation."),
    "domain": ("Domain", "The URL domain matches a registry domain or its parent; that does not identify a journal by itself."),
    "abbrev-name": ("Abbreviation expansion", "The parsed abbreviation expands to a name found in the list; expansions are not proof of identity."),
    "abbrev-fuzzy-name": ("Similar abbreviation expansion", "A title produced by abbreviation expansion resembles a listed name."),
    "fuzzy-name": ("Similar name", "The name resembles a listed name under the selected matching settings."),
    "text-name": ("Name in reference text", "A listed name appears in the reference text, not necessarily as the journal or publisher."),
}
_BASIS_RANK = {
    "name": 1, "abbrev-name": 0, "domain": 2, "text-name": 3,
    "abbrev-fuzzy-name": 4, "fuzzy-name": 5,
}


@dataclass(frozen=True)
class ReviewItem:
    queue_id: str
    reference_number: int
    reference: str
    status: str
    source_list: str = ""
    record_name: str = ""
    record_type: str = ""
    record_domain: str = ""
    method: str = ""
    evidence: str = ""
    reason: str = ""
    source: str = ""
    source_url: str = ""

    def decision(self, decisions: dict[str, str]) -> str:
        if self.status == UNVERIFIED:
            return "Not applicable"
        return decisions.get(self.queue_id, PENDING)


def _direct_name(match: PredatoryDbMatch) -> bool:
    name = normalize_text(match.record.name)
    return bool(name and match.basis == "name" and normalize_text(match.matched_value) == name)


def _record_domain(match: PredatoryDbMatch) -> str:
    record = match.record
    return extract_domain(record.url_domain or record.url or record.url_root) or ""


def _record_key(match: PredatoryDbMatch) -> tuple[str, ...]:
    record = match.record
    if record.entry_id:
        return ("id", record.entry_id)
    return ("name", record.entry_type, normalize_text(record.name), _record_domain(match))


def _rank(match: PredatoryDbMatch) -> tuple[bool, int, float, str]:
    return (
        not _direct_name(match),
        _BASIS_RANK.get(match.basis, 99),
        -(match.score or 0.0),
        normalize_text(match.record.name),
    )


def build_review_items(
    reference_number: int,
    reference: str,
    *,
    registry_matches: list[PredatoryDbMatch],
    watchlist_matches: list[PredatoryDbMatch],
    registry_available: bool,
    watchlist_available: bool,
    registry_enabled: bool,
    watchlist_enabled: bool,
) -> list[ReviewItem]:
    """Use the strongest evidence per record per source, never a legitimacy verdict."""
    types_by_name: dict[str, set[str]] = {}
    domains_by_name: dict[str, set[str]] = {}
    for match in registry_matches + watchlist_matches:
        if _direct_name(match):
            name = normalize_text(match.record.name)
            types_by_name.setdefault(name, set()).add(match.record.entry_type)
            domain = _record_domain(match)
            if domain:
                domains_by_name.setdefault(name, set()).add(domain)

    items: list[ReviewItem] = []
    for source_list, matches in (
        ("Bundled registry", registry_matches),
        ("Custom watchlist", watchlist_matches),
    ):
        seen: set[tuple[str, ...]] = set()
        for match in sorted(matches, key=_rank):
            key = _record_key(match)
            if key in seen:
                continue
            seen.add(key)
            record = match.record
            name = normalize_text(record.name)
            direct = _direct_name(match)
            ambiguous = (
                len(types_by_name.get(name, ())) > 1
                or len(domains_by_name.get(name, ())) > 1
            )
            status = EXACT if direct and not ambiguous else POSSIBLE
            method, reason = _METHODS.get(match.basis, ("Other evidence", "Review the matched record manually."))
            if direct:
                method = "Direct normalized name"
                reason = (
                    "The parsed name equals the listed name after normalization, but multiple record types or domains share that name."
                    if ambiguous else "The full parsed name equals the listed name after normalization."
                )
            evidence = match.matched_value
            if match.expanded_title:
                evidence += f" → {match.expanded_title}"
            items.append(ReviewItem(
                queue_id=f"{reference_number}-{len(items) + 1}",
                reference_number=reference_number,
                reference=reference,
                status=status,
                source_list=source_list,
                record_name=record.name,
                record_type=record.entry_type,
                record_domain=_record_domain(match),
                method=method,
                evidence=evidence,
                reason=reason,
                source=record.source or source_list,
                source_url=record.source_url or "",
            ))
    if items:
        return items

    def describe(label: str, enabled: bool, available: bool) -> str:
        if not enabled:
            return f"{label}: not run."
        return f"{label}: no candidate found." if available else f"{label}: no list available."

    return [ReviewItem(
        queue_id=f"{reference_number}-0",
        reference_number=reference_number,
        reference=reference,
        status=UNVERIFIED,
        reason=" ".join((
            describe("Bundled registry", registry_enabled, registry_available),
            describe("Custom watchlist", watchlist_enabled, watchlist_available),
        )),
    )]


def _csv_value(value: str | int) -> str | int:
    # Treat user-entered/reference text as text in spreadsheet applications.
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n"))
        or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


def review_csv(items: list[ReviewItem], decisions: dict[str, str]) -> bytes:
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow((
        "Queue ID", "Reference number", "Reference", "Match status", "List",
        "Matched record", "Record type", "Record domain", "Match method", "Matched evidence",
        "Reason", "Source", "Source URL", "Reviewer decision",
    ))
    for item in items:
        writer.writerow(_csv_value(value) for value in (
            item.queue_id, item.reference_number, item.reference, item.status, item.source_list,
            item.record_name, item.record_type, item.record_domain, item.method, item.evidence,
            item.reason, item.source, item.source_url, item.decision(decisions),
        ))
    return output.getvalue().encode("utf-8-sig")
