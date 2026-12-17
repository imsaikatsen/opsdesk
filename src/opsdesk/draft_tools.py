from pydantic import BaseModel, Field, ValidationError

from .crm_store import CrmStore
from .models import CrmChanges, CrmUpdateProposal, EmailProposal

PENDING_NOTE = "Nothing has been saved or sent. Show this proposal to the user and wait for approval."


class DraftCrmUpdateInput(BaseModel):
    customer_id: str = Field(min_length=1, max_length=20)
    changes: CrmChanges
    reason: str = Field(min_length=3, max_length=300)
    sources: list[str] = []


class DraftEmailInput(BaseModel):
    customer_id: str = Field(min_length=1, max_length=20)
    subject: str
    body: str
    sources: list[str] = []


def _invalid(e: ValidationError) -> dict:
    problems = [f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()]
    return {"ok": False, "error": "invalid arguments", "problems": problems}


class DraftTools:
    """Draft tools create proposals only. They have no way to change the CRM or send mail."""

    def __init__(self, store: CrmStore):
        self.store = store

    def draft_crm_update(self, args: dict) -> dict:
        try:
            inp = DraftCrmUpdateInput(**args)
        except ValidationError as e:
            return _invalid(e)
        customer = self.store.get(inp.customer_id)
        if customer is None:
            return {"ok": False, "error": f"No customer with id {inp.customer_id}. Use search_customers first."}
        proposal = CrmUpdateProposal(
            customer_id=customer.id, customer_name=customer.name,
            changes=inp.changes, reason=inp.reason, sources=inp.sources,
        )
        return {"ok": True, "status": "pending_approval",
                "proposal": proposal.model_dump(mode="json"), "message": PENDING_NOTE}

    def draft_email(self, args: dict) -> dict:
        try:
            inp = DraftEmailInput(**args)
        except ValidationError as e:
            return _invalid(e)
        customer = self.store.get(inp.customer_id)
        if customer is None:
            return {"ok": False, "error": f"No customer with id {inp.customer_id}. Use search_customers first."}
        try:
            proposal = EmailProposal(
                customer_id=customer.id, to=customer.email,   # resolved by code, not by the model
                subject=inp.subject, body=inp.body, sources=inp.sources,
            )
        except ValidationError as e:
            return _invalid(e)
        return {"ok": True, "status": "pending_approval",
                "proposal": proposal.model_dump(mode="json"), "message": PENDING_NOTE}