from .approval import make_approval
from .write_tools import WriteTools


def run_gate(proposal: dict, writes: WriteTools, approver: str, ask) -> dict:
    """`ask` is a function that shows the proposal to a human and returns their answer."""
    decision = ask(proposal)
    if decision != "approve":  
        writes.record_rejection(proposal, approver)                 
        return {"ok": False, "status": "rejected"}
    approval = make_approval(proposal, approver)
    if proposal["kind"] == "crm_update":
        return writes.apply_crm_update(proposal, approval)
    if proposal["kind"] == "email":
        return writes.send_email(proposal, approval)
    return {"ok": False, "status": "refused", "reason": "unknown proposal kind"}