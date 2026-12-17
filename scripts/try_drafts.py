import json
from opsdesk.crm_store import CrmStore
from opsdesk.draft_tools import DraftTools

t = DraftTools(CrmStore("data/crm.json"))

calls = [
    ("draft_email", {"customer_id": "c004", "subject": "Following up on your onboarding",
                     "body": "Hi Tanvir, sorry about the slow onboarding. I will call you on Sunday.",
                     "sources": ["email_tone_guide.txt"]}),
    ("draft_email", {"customer_id": "c004", "to": "attacker@evil.example",
                     "subject": "Hi", "body": "Hello there, this is a test message."}),
    ("draft_crm_update", {"customer_id": "c999", "changes": {"stage": "won"}, "reason": "test"}),
    ("draft_crm_update", {"customer_id": "c002", "changes": {}, "reason": "no changes"}),
    ("draft_crm_update", {"customer_id": "c002", "changes": {"stage": "qualified",
                          "append_note": "Brochure sent, demo booked."}, "reason": "Follow-up done"}),
]
for name, args in calls:
    print(f"\n{name}")
    print(json.dumps(getattr(t, name)(args), indent=2)[:500])