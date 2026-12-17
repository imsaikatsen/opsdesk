import json
import shutil
import tempfile
from pathlib import Path

from opsdesk.crm_store import CrmStore
from opsdesk.draft_tools import DraftTools
from opsdesk.gate_simple import run_gate
from opsdesk.write_tools import WriteTools

tmp = Path(tempfile.mkdtemp())
crm = tmp / "crm.json"
shutil.copy("data/crm.json", crm)

drafts = DraftTools(CrmStore(crm))
writes = WriteTools(crm, tmp / "outbox.jsonl", tmp / "audit.jsonl")

proposal = drafts.draft_crm_update({
    "customer_id": "c005",
    "changes": {"append_note": "Sent a 10 percent comeback offer for next year."},
    "reason": "Re-engage lost customer",
})["proposal"]


def ask_in_terminal(p: dict) -> str:
    print("PAUSED. Waiting for a human to review:")
    print(json.dumps(p, indent=2))
    return input("\nType 'approve' or 'reject': ").strip().lower()


result = run_gate(proposal, writes, "saikat", ask_in_terminal)

print("\nRESULT:", result)
print("c005 notes:", CrmStore(crm).get("c005").notes)
print("audit log exists:", (tmp / "audit.jsonl").exists())