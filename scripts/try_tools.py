import json
from opsdesk.crm_store import CrmStore
from opsdesk.knowledge import KnowledgeBase
from opsdesk.read_tools import ReadTools

tools = ReadTools(CrmStore("data/crm.json"), KnowledgeBase("data/knowledge"))

calls = [
    ("get_customer", {"customer_id": "c999"}),
    ("search_customers", {"query": "pricing", "stage": "maybe"}),
    ("search_customers", {"query": "complained"}),
    ("search_knowledge", {"query": "refund policy"}),
    ("search_knowledge", {"query": "x"}),
]
for name, args in calls:
    print(f"\n{name}({args})")
    print(json.dumps(getattr(tools, name)(args), indent=2)[:400])