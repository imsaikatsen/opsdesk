from typing import Protocol

from pydantic import BaseModel, Field, ValidationError

from .crm_store import CrmStore
from .knowledge import KbHit
from .models import Stage

MAX_RESULTS = 5


class SearchCustomersInput(BaseModel):
    query: str = Field(default="", max_length=100)
    stage: Stage | None = None


class GetCustomerInput(BaseModel):
    customer_id: str = Field(min_length=1, max_length=20)


class SearchKnowledgeInput(BaseModel):
    query: str = Field(min_length=2, max_length=200)


class KnowledgeSearch(Protocol):
    def search(self, query: str, top_k: int = 3) -> list[KbHit]:
        ...


def _invalid(e: ValidationError) -> dict:
    problems = [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()]
    return {"ok": False, "error": "invalid arguments", "problems": problems}


class ReadTools:
    """Read-only tools; validation errors are returned and backend errors propagate."""

    def __init__(self, store: CrmStore, kb: KnowledgeSearch):
        self.store = store
        self.kb = kb

    def search_customers(self, args: dict) -> dict:
        try:
            inp = SearchCustomersInput(**args)
        except ValidationError as e:
            return _invalid(e)
        found = self.store.search(inp.query, stage=inp.stage)[:MAX_RESULTS]
        if not found:
            return {"ok": True, "found": False, "count": 0,
                    "message": "No customers matched. Try a shorter query or no stage filter."}
        return {"ok": True, "found": True, "count": len(found),
                "customers": [c.model_dump(mode="json") for c in found]}

    def get_customer(self, args: dict) -> dict:
        try:
            inp = GetCustomerInput(**args)
        except ValidationError as e:
            return _invalid(e)
        c = self.store.get(inp.customer_id)
        if c is None:
            return {"ok": True, "found": False,
                    "message": f"No customer with id {inp.customer_id}. Use search_customers to find valid ids."}
        return {"ok": True, "found": True, "customer": c.model_dump(mode="json")}

    def search_knowledge(self, args: dict) -> dict:
        try:
            inp = SearchKnowledgeInput(**args)
        except ValidationError as e:
            return _invalid(e)
        hits = self.kb.search(inp.query, top_k=3)
        if not hits:
            return {"ok": True, "found": False,
                    "message": "No policy text matched. Do not guess company policy."}
        return {"ok": True, "found": True,
                "results": [{"source": h.source, "text": h.text} for h in hits]}