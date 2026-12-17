import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from .approval import Approval, proposal_hash
from .crm_store import CrmStore
from .models import CrmUpdateProposal, EmailProposal


class WriteTools:
    """The only code that can change the CRM or send email. Every call needs an Approval."""

    def __init__(self, crm_path, outbox_path, audit_path):
        self.crm_path = Path(crm_path)
        self.outbox_path = Path(outbox_path)
        self.audit_path = Path(audit_path)

    # ---------- shared safety checks ----------
    def _audit(self, proposal: dict, status: str, detail: str, approval: Approval | None):
        entry = {
            "time": datetime.now(timezone.utc).isoformat(),
            "proposal_id": proposal.get("proposal_id"),
            "kind": proposal.get("kind"),
            "status": status,
            "detail": detail,
            "approved_by": approval.approved_by if approval else None,
        }
        with open(self.audit_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")

    def _already_executed(self, proposal_id: str) -> bool:
        if not self.audit_path.exists():
            return False
        for line in self.audit_path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["proposal_id"] == proposal_id and row["status"] == "executed":
                return True
        return False

    def _refuse(self, proposal: dict, approval, reason: str) -> dict:
        self._audit(proposal, "refused", reason, approval)
        return {"ok": False, "status": "refused", "reason": reason}
    def record_rejection(self, proposal: dict, rejected_by: str) -> None:
        self._audit(proposal, "rejected", f"rejected by {rejected_by}", None)
    def _check(self, proposal: dict, approval, kind: str) -> str | None:
        if approval is None:
            return "no approval provided"
        if proposal.get("kind") != kind:
            return f"wrong proposal kind, expected {kind}"
        if approval.proposal_id != proposal.get("proposal_id"):
            return "approval is for a different proposal"
        if approval.proposal_hash != proposal_hash(proposal):
            return "proposal changed after it was approved"
        if self._already_executed(proposal["proposal_id"]):
            return "this proposal was already executed"
        return None

    # ---------- write actions ----------
    def apply_crm_update(self, proposal: dict, approval: Approval | None) -> dict:
        reason = self._check(proposal, approval, "crm_update")
        if reason:
            return self._refuse(proposal, approval, reason)
        try:
            p = CrmUpdateProposal(**proposal)
        except ValidationError:
            return self._refuse(proposal, approval, "proposal failed validation")

        raw = json.loads(self.crm_path.read_text(encoding="utf-8-sig"))
        target = next((c for c in raw["customers"] if c["id"] == p.customer_id), None)
        if target is None:
            return self._refuse(proposal, approval, "customer no longer exists")

        ch = p.changes
        if ch.stage is not None:
            target["stage"] = ch.stage
        if ch.last_contact is not None:
            target["last_contact"] = ch.last_contact.isoformat()
        if ch.append_note:
            stamp = datetime.now(timezone.utc).date().isoformat()
            target["notes"] = f"{target['notes']} [{stamp}] {ch.append_note}"

        # atomic write: temp file in the same folder, then replace
        fd, tmp_name = tempfile.mkstemp(dir=self.crm_path.parent, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(raw, f, indent=2)
        os.replace(tmp_name, self.crm_path)

        self._audit(proposal, "executed", f"updated {p.customer_id}", approval)
        return {"ok": True, "status": "executed", "customer_id": p.customer_id}

    def send_email(self, proposal: dict, approval: Approval | None) -> dict:
        reason = self._check(proposal, approval, "email")
        if reason:
            return self._refuse(proposal, approval, reason)
        try:
            p = EmailProposal(**proposal)
        except ValidationError:
            return self._refuse(proposal, approval, "proposal failed validation")

        customer = CrmStore(self.crm_path).get(p.customer_id)
        if customer is None or customer.email != p.to:
            return self._refuse(proposal, approval, "recipient does not match the CRM record")

        # fake send: write to an outbox file instead of a real mail server
        with open(self.outbox_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"to": p.to, "subject": p.subject, "body": p.body}) + "\n")

        self._audit(proposal, "executed", f"email queued to {p.to}", approval)
        return {"ok": True, "status": "executed", "to": p.to}