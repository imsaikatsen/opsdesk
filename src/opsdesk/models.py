from datetime import date
from typing import Literal
from uuid import uuid4
from pydantic import Field, model_validator

from pydantic import BaseModel, EmailStr

Stage = Literal["lead", "qualified", "proposal", "won", "lost"]


class Customer(BaseModel):
    id: str
    name: str
    company: str
    email: str
    stage: Stage
    notes: str
    last_contact: date

class CrmChanges(BaseModel):
    stage: Stage | None = None
    append_note: str | None = Field(default=None, max_length=500)
    last_contact: date | None = None

    @model_validator(mode="after")
    def must_change_something(self):
        if self.stage is None and self.append_note is None and self.last_contact is None:
            raise ValueError("changes must include at least one of: stage, append_note, last_contact")
        return self


class CrmUpdateProposal(BaseModel):
    kind: Literal["crm_update"] = "crm_update"
    proposal_id: str = Field(default_factory=lambda: uuid4().hex[:8])
    customer_id: str
    customer_name: str
    changes: CrmChanges
    reason: str = Field(max_length=300)
    sources: list[str] = []


class EmailProposal(BaseModel):
    kind: Literal["email"] = "email"
    proposal_id: str = Field(default_factory=lambda: uuid4().hex[:8])
    customer_id: str
    to: str
    subject: str = Field(min_length=3, max_length=150)
    body: str = Field(min_length=10, max_length=3000)
    sources: list[str] = []