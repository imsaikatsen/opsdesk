from opsdesk.knowledge import KnowledgeBase

kb = KnowledgeBase("data/knowledge")
print(len(kb.chunks), "chunks")

for q in ["refund policy", "what is the refund policy for a customer"]:
    print("\nQUERY:", q)
    for h in kb.search(q):
        print(f"  [{h.score}] {h.source}: {h.text[:70]}")