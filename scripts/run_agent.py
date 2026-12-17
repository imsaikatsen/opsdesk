import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from google import genai

from opsdesk.agent import run_agent
from opsdesk.crm_store import CrmStore
from opsdesk.draft_tools import DraftTools
from opsdesk.gate_simple import run_gate
from opsdesk.knowledge import KnowledgeBase
from opsdesk.read_tools import ReadTools
from opsdesk.write_tools import WriteTools

request = " ".join(sys.argv[1:]) or "Follow up with Tanvir about his onboarding complaint."

tmp = Path(tempfile.mkdtemp())
crm = tmp / "crm.json"
shutil.copy(os.environ.get("CRM_SOURCE", "data/crm.json"), crm)

store = CrmStore(crm)
read_tools = ReadTools(store, KnowledgeBase("data/knowledge"))
draft_tools = DraftTools(store)
writes = WriteTools(crm, tmp / "outbox.jsonl", tmp / "audit.jsonl")

client = genai.Client()                      # reads GEMINI_API_KEY from the environment
model = os.environ["GEMINI_MODEL"]

print("REQUEST:", request, "\n")
out = run_agent(client, model, request, read_tools, draft_tools)
print("\nASSISTANT:", out["reply"])


def ask_in_terminal(p: dict) -> str:
    print("\nPAUSED. Waiting for a human to review:")
    print(json.dumps(p, indent=2))
    return input("\nType 'approve' or 'reject': ").strip().lower()


for proposal in out["proposals"]:
    print("\nGATE RESULT:", run_gate(proposal, writes, "saikat", ask_in_terminal))

print("\nOutbox:", (tmp / "outbox.jsonl").read_text() if (tmp / "outbox.jsonl").exists() else "empty")
print("Audit log:", (tmp / "audit.jsonl").read_text() if (tmp / "audit.jsonl").exists() else "none")