from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
import json
from pathlib import Path

from translator_lens.config import default_data_dir


@dataclass(frozen=True, slots=True)
class HistoryEntry:
    source_text: str
    translated_text: str
    source_lang: str
    target_lang: str
    provider: str
    created_at: datetime

    def to_json(self) -> str:
        data = asdict(self)
        data["created_at"] = self.created_at.isoformat()
        return json.dumps(data, ensure_ascii=False)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> "HistoryEntry":
        created_raw = str(data["created_at"])
        created_at = datetime.fromisoformat(created_raw)
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=UTC)
        return cls(
            source_text=str(data["source_text"]),
            translated_text=str(data["translated_text"]),
            source_lang=str(data["source_lang"]),
            target_lang=str(data["target_lang"]),
            provider=str(data["provider"]),
            created_at=created_at,
        )


class HistoryStore:
    def __init__(self, path: Path | None = None, limit: int = 50) -> None:
        if limit < 0:
            raise ValueError("limit cannot be negative")
        self.path = path or default_data_dir() / "history.jsonl"
        self.limit = limit

    def append(self, entry: HistoryEntry) -> None:
        self.append_many([entry])

    def append_many(self, new_entries: list[HistoryEntry]) -> None:
        if self.limit == 0:
            return
        new_entries = [entry for entry in new_entries if entry.source_text]
        if not new_entries:
            return
        entries = self.list_entries()
        entries.extend(new_entries)
        entries = entries[-self.limit :]
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            "".join(item.to_json() + "\n" for item in entries),
            encoding="utf-8",
        )

    def list_entries(self) -> list[HistoryEntry]:
        if not self.path.exists():
            return []
        entries: list[HistoryEntry] = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            entries.append(HistoryEntry.from_dict(json.loads(line)))
        return entries
