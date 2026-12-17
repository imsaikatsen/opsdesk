import json
from pathlib import Path

from .models import Customer, Stage


class CrmStore:
    """Read-only access to the CRM. No write methods yet, on purpose."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def _load(self) -> list[Customer]:
        with open(self.path, encoding="utf-8-sig") as f:
            raw = json.load(f)
        return [Customer(**c) for c in raw["customers"]]

    def get(self, customer_id: str) -> Customer | None:
        for c in self._load():
            if c.id == customer_id:
                return c
        return None

    def search(self, query: str, stage: Stage | None = None) -> list[Customer]:
        q = query.lower().strip()
        results = []
        for c in self._load():
            if stage and c.stage != stage:
                continue
            haystack = f"{c.name} {c.company} {c.email} {c.notes}".lower()
            if q in haystack:
                results.append(c)
        return results