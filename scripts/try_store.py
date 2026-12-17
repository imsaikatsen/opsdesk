from opsdesk.crm_store import CrmStore

store = CrmStore("data/crm.json")

print(store.get("c004"))
print([c.name for c in store.search("pricing")])
print([c.name for c in store.search("", stage="lead")])
print(store.get("c999"))