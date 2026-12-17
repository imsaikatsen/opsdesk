from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .approval import make_approval
from .write_tools import WriteTools


class GateState(TypedDict, total=False):
    proposal: dict
    decision: str
    result: dict


def build_gate(writes: WriteTools, approver: str):
    def approval_node(state: GateState) -> dict:
        # Execution stops here until a human resumes the graph with an answer.
        decision = interrupt({"proposal": state["proposal"]})
        return {"decision": decision}

    def execute_node(state: GateState) -> dict:
        proposal = state["proposal"]
        if state["decision"] != "approve":          # anything else = rejected
            return {"result": {"ok": False, "status": "rejected"}}
        approval = make_approval(proposal, approver)  # created ONLY here
        if proposal["kind"] == "crm_update":
            return {"result": writes.apply_crm_update(proposal, approval)}
        if proposal["kind"] == "email":
            return {"result": writes.send_email(proposal, approval)}
        return {"result": {"ok": False, "status": "refused", "reason": "unknown proposal kind"}}

    g = StateGraph(GateState)
    g.add_node("approval", approval_node)
    g.add_node("execute", execute_node)
    g.add_edge(START, "approval")
    g.add_edge("approval", "execute")
    g.add_edge("execute", END)
    return g.compile(checkpointer=InMemorySaver())