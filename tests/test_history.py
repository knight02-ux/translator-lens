from datetime import UTC, datetime

from translator_lens.history import HistoryEntry, HistoryStore


def test_history_store_appends_and_enforces_limit(tmp_path) -> None:
    store = HistoryStore(tmp_path / "history.jsonl", limit=2)

    for index in range(3):
        store.append(
            HistoryEntry(
                source_text=f"source {index}",
                translated_text=f"translated {index}",
                source_lang="auto",
                target_lang="en",
                provider="test",
                created_at=datetime(2026, 1, index + 1, tzinfo=UTC),
            )
        )

    entries = store.list_entries()
    assert [entry.source_text for entry in entries] == ["source 1", "source 2"]
