import shutil
import tempfile
from pathlib import Path

from opsdesk.approval import make_approval
from opsdesk.crm_store import CrmStore
from opsdesk.draft_tools import DraftTools
from opsdesk.write_tools import WriteTools

tmp = Path(tempfile.mkdtemp())
crm = tmp / "crm.json"
shutil.copy("data/crm.json", crm)

drafts = DraftTools(CrmStore(crm))
writes = WriteTools(crm, tmp / "outbox.jsonl", tmp / "audit.jsonl")

p = drafts.draft_crm_update({
    "customer_id": "c002",
    "changes": {"stage": "qualified", "append_note": "Brochure sent, demo booked."},
    "reason": "Follow-up done",
})["proposal"]

print("1 no approval  :", writes.apply_crm_update(p, None))

approval = make_approval(p, "saikat")
tampered = {**p, "changes": {**p["changes"], "stage": "won"}}
print("2 tampered     :", writes.apply_crm_update(tampered, approval))

print("3 approved     :", writes.apply_crm_update(p, approval))
print("  c002 now     :", CrmStore(crm).get("c002"))

print("4 replay       :", writes.apply_crm_update(p, approval))

e = drafts.draft_email({
    "customer_id": "c004", "subject": "Following up on your onboarding",
    "body": "Hi Tanvir, sorry about the slow onboarding. I will call you on Sunday.",
})["proposal"]
print("5 email        :", writes.send_email(e, make_approval(e, "saikat")))
print("  outbox       :", (tmp / "outbox.jsonl").read_text())

print("audit log:")
print((tmp / "audit.jsonl").read_text())