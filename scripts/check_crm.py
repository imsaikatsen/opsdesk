import json
from opsdesk.models import Customer

with open("data/crm.json", encoding="utf-8") as f:
    raw = json.load(f)

customers = [Customer(**c) for c in raw["customers"]]
print(len(customers), "customers loaded")
print(customers[0])