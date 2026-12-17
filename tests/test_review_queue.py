import csv
from io import StringIO
from pathlib import Path

from streamlit.testing.v1 import AppTest

from reference_checker.models import ReferenceEntry
from reference_checker.predatory_db import PredatoryDbProvider
from reference_checker.review_queue import (
    CONFIRMED,
    DISMISSED,
    EXACT,
    PENDING,
    POSSIBLE,
    UNVERIFIED,
    build_review_items,
    review_csv,
)


def _registry(tmp_path: Path) -> PredatoryDbProvider:
    source = tmp_path / "registry.csv"
    source.write_text(
        "name,type,url_domain,abbr,entry_id,source,source_url\n"
        "Unique Botany Journal,journal,botany.invalid,UBJ,1,Synthetic registry,https://registry.invalid/1\n"
        "Ecology Journal Letters,journal,north.invalid,,2,Synthetic registry,https://registry.invalid/2\n"
        "Ecology Journal Letters,journal,south.invalid,,3,Synthetic registry,https://registry.invalid/3\n",
        encoding="utf-8",
    )
    abbr = tmp_path / "abbr_to_full.json"
    abbr.write_text('{"abbr_to_full": {"UBJ": ["Unique Botany Journal"]}}', encoding="utf-8")
    return PredatoryDbProvider.from_csv_paths([source], abbreviation_paths=[abbr])


def _items(provider, ref, *, number=1):
    matches = provider.match_reference(ref, fuzzy=True)
    return build_review_items(
        number, ref.raw_text, registry_matches=matches, watchlist_matches=[],
        registry_available=True, watchlist_available=False,
        registry_enabled=True, watchlist_enabled=False,
    )


def test_direct_name_is_exact_and_multiple_bases_are_deduplicated(tmp_path):
    queue = _items(_registry(tmp_path), ReferenceEntry(
        raw_text="Reference input", journal="Unique Botany Journal",
        url="https://www.botany.invalid/article",
    ))
    assert len(queue) == 1
    assert queue[0].status == EXACT
    assert queue[0].method == "Direct normalized name"
    assert queue[0].source_url == "https://registry.invalid/1"
    assert queue[0].decision({}) == PENDING


def test_alias_and_parent_domain_are_only_possible(tmp_path):
    provider = _registry(tmp_path)
    abbreviation = _items(provider, ReferenceEntry(raw_text="Abbreviated", journal="UBJ"))[0]
    assert abbreviation.status == POSSIBLE
    assert abbreviation.evidence.startswith("UBJ")
    domain = _items(provider, ReferenceEntry(
        raw_text="URL only", url="https://sub.botany.invalid/article",
    ))[0]
    assert domain.status == POSSIBLE
    assert domain.method == "Domain"


def test_same_name_at_two_domains_remains_ambiguous(tmp_path):
    queue = _items(_registry(tmp_path), ReferenceEntry(
        raw_text="Some reference", journal="Ecology Journal Letters",
    ))
    assert len(queue) == 2
    assert {item.status for item in queue} == {POSSIBLE}
    assert {item.record_domain for item in queue} == {"north.invalid", "south.invalid"}
    assert all("multiple record types or domains" in item.reason for item in queue)


def test_unverified_reasons_are_distinct(tmp_path):
    queue = _items(_registry(tmp_path), ReferenceEntry(raw_text="No hit"))[0]
    assert queue.status == UNVERIFIED
    assert "no candidate found" in queue.reason
    assert "not run" in queue.reason
    missing = build_review_items(
        1, "Reference", registry_matches=[], watchlist_matches=[],
        registry_available=False, watchlist_available=False,
        registry_enabled=True, watchlist_enabled=False,
    )[0]
    assert missing.status == UNVERIFIED
    assert "no list available" in missing.reason
    assert missing.decision({missing.queue_id: CONFIRMED}) == "Not applicable"


def test_export_contains_source_evidence_and_independent_decisions(tmp_path):
    provider = _registry(tmp_path)
    ref = ReferenceEntry(raw_text="=fictional spreadsheet expression", journal="Unique Botany Journal")
    first = _items(provider, ref, number=1)[0]
    second = _items(provider, ref, number=2)[0]
    queue = [first, second]
    csv_bytes = review_csv(queue, {first.queue_id: CONFIRMED, second.queue_id: DISMISSED})
    rows = list(csv.DictReader(StringIO(csv_bytes.decode("utf-8-sig"))))
    assert [row["Reviewer decision"] for row in rows] == [CONFIRMED, DISMISSED]
    assert [row["Match status"] for row in rows] == [EXACT, EXACT]
    assert rows[0]["Reference"] == "'=fictional spreadsheet expression"
    assert rows[0]["Matched record"] == "Unique Botany Journal"
    assert rows[0]["Source URL"] == "https://registry.invalid/1"


def test_offline_queue_ui_records_filters_exports_and_resets(tmp_path, monkeypatch):
    provider = _registry(tmp_path)
    # Streamlit 1.49 AppTest cannot re-serialize the existing segmented
    # control's single selected value; exercise its built-in radio fallback.
    monkeypatch.delattr("streamlit.segmented_control", raising=False)
    monkeypatch.setattr(PredatoryDbProvider, "load_default", classmethod(lambda cls, base_dir=None: provider))
    app = AppTest.from_file(Path(__file__).resolve().parents[1] / "app.py", default_timeout=20).run()
    next(toggle for toggle in app.toggle if toggle.label == "DOAJ lookup").set_value(False)
    app.text_area(key="reference_text").set_value(
        "Doe, J. (2020). Sample study. Unique Botany Journal, 1(2), 3-4.\n"
        "Doe, J. (2020). Related study. Ecology Journal Letters, 1(2), 3-4.\n"
        "Roe, J. (2020). Unlisted study. Distant Archaic Maps, 2(3), 4-5."
    )

    def press(label):
        next(button for button in app.button if button.label == label).click().run()
        assert not app.exception
        assert not app.error

    def select(label, value):
        next(box for box in app.selectbox if box.label == label).select(value).run()
        assert not app.exception

    def download_is_rendered():
        assert any(
            button.proto.label == "Download review queue CSV"
            for button in app.get("download_button")
        )

    press("Review references")
    queue = app.session_state["review_queue"]
    assert [item.status for item in queue] == [EXACT, POSSIBLE, POSSIBLE, UNVERIFIED]
    download_is_rendered()

    press("Confirm match")
    assert app.session_state["review_decisions"] == {queue[0].queue_id: CONFIRMED}
    select("Match status", POSSIBLE)
    press("Dismiss match")
    assert app.session_state["review_decisions"] == {
        queue[0].queue_id: CONFIRMED, queue[1].queue_id: DISMISSED,
    }
    decisions = app.session_state["review_decisions"]
    rows = list(csv.DictReader(StringIO(review_csv(queue, decisions).decode("utf-8-sig"))))
    assert [row["Reviewer decision"] for row in rows] == [
        CONFIRMED, DISMISSED, PENDING, "Not applicable",
    ]
    select("Decision filter", DISMISSED)
    press("Clear decision")
    assert app.session_state["review_decisions"] == {queue[0].queue_id: CONFIRMED}
    select("Match status", UNVERIFIED)
    select("Decision filter", "All decisions")
    assert not any(button.label == "Confirm match" for button in app.button)
    press("Review references")
    assert app.session_state["review_decisions"] == {}
