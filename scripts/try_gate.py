import json
import shutil
import tempfile
from pathlib import Path

from langgraph.types import Command

from opsdesk.crm_store import CrmStore
from opsdesk.draft_tools import DraftTools
from opsdesk.gate import build_gate
from opsdesk.write_tools import WriteTools

tmp = Path(tempfile.mkdtemp())
crm = tmp / "crm.json"
shutil.copy("data/crm.json", crm)

drafts = DraftTools(CrmStore(crm))
writes = WriteTools(crm, tmp / "outbox.jsonl", tmp / "audit.jsonl")
gate = build_gate(writes, approver="saikat")

proposal = drafts.draft_crm_update({
    "customer_id": "c005",
    "changes": {"append_note": "Sent a 10 percent comeback offer for next year."},
    "reason": "Re-engage lost customer",
})["proposal"]

config = {"configurable": {"thread_id": "demo-1"}}

out = gate.invoke({"proposal": proposal}, config)       # runs until the pause
print("PAUSED. Waiting for a human to review:")
print(json.dumps(out["__interrupt__"][0].value["proposal"], indent=2))

answer = input("\nType 'approve' or 'reject': ").strip().lower()
final = gate.invoke(Command(resume=answer), config)     # human answer resumes the graph

print("\nRESULT:", final["result"])
print("c005 notes:", CrmStore(crm).get("c005").notes)
print("audit log exists:", (tmp / "audit.jsonl").exists())