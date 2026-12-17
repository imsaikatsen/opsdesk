"""Streamlit operations console for the Opsdesk CRM prototype.

Run with: streamlit run app.py
Install with: pip install -e ".[app,agent]"
"""

from __future__ import annotations

import json
import os
from datetime import date, datetime, timezone
from pathlib import Path

import streamlit as st

from opsdesk.config import load_local_env
from opsdesk.crm_store import CrmStore
from opsdesk.draft_tools import DraftTools
from opsdesk.knowledge import KnowledgeBase
from opsdesk.models import Stage
from opsdesk.read_tools import ReadTools
from opsdesk.write_tools import WriteTools
from opsdesk.gate_simple import run_gate


ROOT = Path(__file__).resolve().parent


load_local_env(ROOT / ".env")
CRM_PATH = Path(os.getenv("OPSDESK_CRM_PATH", ROOT / "data" / "crm.json"))
KNOWLEDGE_PATH = Path(os.getenv("OPSDESK_KNOWLEDGE_PATH", ROOT / "data" / "knowledge"))
KNOWLEDGE_BACKEND = os.getenv("OPSDESK_KNOWLEDGE_BACKEND", "keyword").strip().lower()
STATE_DIR = Path(os.getenv("OPSDESK_STATE_DIR", ROOT / "data" / "runtime"))
QUEUE_PATH = STATE_DIR / "proposals.json"
AUDIT_PATH = STATE_DIR / "audit.jsonl"
OUTBOX_PATH = STATE_DIR / "outbox.jsonl"
STAGES = list(Stage.__args__)

st.set_page_config(page_title="Opsdesk | Sales operations", page_icon="O", layout="wide", initial_sidebar_state="expanded")

@st.cache_resource
def services():
    if KNOWLEDGE_BACKEND == "keyword":
        kb = KnowledgeBase(KNOWLEDGE_PATH)
    elif KNOWLEDGE_BACKEND == "pgvector":
        database_url = os.getenv("DATABASE_URL")
        api_key = os.getenv("GEMINI_API_KEY")
        if not database_url:
            raise RuntimeError("Set DATABASE_URL to enable pgvector policy search.")
        if not api_key:
            raise RuntimeError("Set GEMINI_API_KEY to generate policy query embeddings.")
        from google import genai
        from opsdesk.vector_knowledge import GeminiEmbedder, PgVectorKnowledgeBase

        client = genai.Client(api_key=api_key)
        embedder = GeminiEmbedder(client)
        kb = PgVectorKnowledgeBase(database_url, embedder)
    else:
        raise ValueError(
            "OPSDESK_KNOWLEDGE_BACKEND must be either 'keyword' or 'pgvector'."
        )
    return CrmStore(CRM_PATH), kb


def load_queue() -> list[dict]:
    if not QUEUE_PATH.exists():
        return []
    try:
        payload = json.loads(QUEUE_PATH.read_text(encoding="utf-8"))
        return payload if isinstance(payload, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def save_queue(rows: list[dict]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    temp = QUEUE_PATH.with_suffix(".tmp")
    temp.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(QUEUE_PATH)


def add_proposal(proposal: dict) -> None:
    rows = load_queue()
    rows.insert(0, {"proposal": proposal, "status": "pending_approval", "created_at": datetime.now(timezone.utc).isoformat(), "handled_at": None, "handled_by": None, "result": None})
    save_queue(rows)


def page_header(kicker: str, title: str, description: str) -> None:
    st.caption(kicker)
    st.title(title)
    st.write(description)


def crm_change_descriptions(changes: dict) -> list[str]:
    """Turn stored CRM field changes into text a reviewer can understand."""
    descriptions = []
    if changes.get("stage"):
        descriptions.append(f"Change the sales stage to **{changes['stage'].replace('_', ' ').title()}**.")
    if changes.get("append_note"):
        descriptions.append(f"Add this note to the customer record: “{changes['append_note']}”")
    if changes.get("last_contact"):
        try:
            contact_date = date.fromisoformat(changes["last_contact"]).strftime("%B %-d, %Y")
        except (TypeError, ValueError):
            contact_date = str(changes["last_contact"])
        descriptions.append(f"Set the last-contact date to **{contact_date}**.")
    return descriptions


def show_crm_changes(changes: dict) -> None:
    descriptions = crm_change_descriptions(changes)
    st.markdown("**Requested changes**")
    if descriptions:
        for description in descriptions:
            st.markdown(f"- {description}")
    else:
        st.caption("No readable changes were included in this proposal.")


def assistant_error_message(exc: Exception) -> str:
    """Translate Gemini API failures into clear guidance without exposing internals."""
    details = f"{getattr(exc, 'code', '')} {getattr(exc, 'status', '')} {exc}".upper()
    if "429" in details or "RESOURCE_EXHAUSTED" in details or "QUOTA" in details:
        return (
            "The AI assistant has reached its current usage limit. Try again later, "
            "or check the Gemini API quota and billing settings for this key. "
            "No draft was submitted."
        )
    if "503" in details or "UNAVAILABLE" in details:
        return (
            "The AI assistant is temporarily busy. Please wait a little and try again. "
            "This is a temporary service issue, not necessarily a usage limit. "
            "No draft was submitted."
        )
    return "The AI assistant couldn’t complete that request. Please try again later. No draft was submitted."


try:
    store, kb = services()
except (RuntimeError, ValueError) as exc:
    st.error(f"Search configuration error: {exc}")
    st.stop()
read_tools = ReadTools(store, kb)
draft_tools = DraftTools(store)
customers = store.search("")
queue = load_queue()
pending_count = sum(row.get("status") == "pending_approval" for row in queue)

with st.sidebar:
    st.markdown("# Opsdesk")
    st.caption("CRM and follow-ups")
    search_label = "pgvector semantic" if KNOWLEDGE_BACKEND == "pgvector" else "local keyword"
    st.caption(f"Policy search: {search_label}")
    page = st.radio("Go to", ["Overview", "Customers", "Drafts & approvals", "Assistant", "Readiness"])
    st.divider()
    st.metric("Awaiting review", pending_count)
    st.caption("Drafts wait for a reviewer before execution.")


if page == "Overview":
    page_header("Overview", "Sales overview", "Pipeline, recent customer activity, and items waiting for review.")
    total = len(customers)
    active = sum(c.stage not in ("won", "lost") for c in customers)
    needs_followup = sum((date.today() - c.last_contact).days >= 14 and c.stage not in ("won", "lost") for c in customers)
    a, b, c, d = st.columns(4)
    a.metric("Total customers", total)
    b.metric("Open opportunities", active)
    c.metric("Follow-ups due", needs_followup)
    d.metric("Awaiting review", pending_count)
    left, right = st.columns([1.35, 1])
    with left:
        st.subheader("Customers by stage")
        stage_counts = {stage: sum(x.stage == stage for x in customers) for stage in STAGES}
        for stage, amount in stage_counts.items():
            label, count = st.columns([4, 1])
            label.write(stage.title())
            count.write(f"**{amount}**")
            st.progress(amount / max(total, 1), text=f"{amount} of {total} customers")
        st.subheader("Recent activity")
        ordered = sorted(customers, key=lambda x: x.last_contact, reverse=True)
        header = st.columns([3, 1, 1])
        header[0].caption("CUSTOMER")
        header[1].caption("STAGE")
        header[2].caption("LAST CONTACT")
        for customer in ordered:
            name, stage, contacted = st.columns([3, 1, 1])
            name.markdown(f"**{customer.name}**  \n{customer.company}")
            stage.write(customer.stage.title())
            contacted.write(customer.last_contact.isoformat())
    with right:
        st.subheader("Waiting for review")
        if pending_count:
            for row in [r for r in queue if r.get("status") == "pending_approval"][:4]:
                p = row["proposal"]
                st.markdown(f"**{p.get('customer_name') or p.get('customer_id')}** · {p['kind'].replace('_', ' ').title()}")
                st.caption(p.get("reason") or p.get("subject") or "No summary provided")
                st.divider()
        else:
            st.info("No proposals are waiting for review.")
        st.caption("CRM changes and email drafts stay pending until a reviewer approves them.")


elif page == "Customers":
    page_header("CRM", "Customers", "Find a customer record, then prepare an update or email draft for review.")
    q1, q2 = st.columns([3, 1])
    query = q1.text_input("Search", placeholder="Name, company, email, or notes")
    stage_filter = q2.selectbox("Stage", ["All stages", *[s.title() for s in STAGES]])
    shown = store.search(query, stage=stage_filter.lower() if stage_filter != "All stages" else None)
    if not shown:
        st.info("No customer matches. Try another name or remove the stage filter.")
    else:
        st.caption(f"{len(shown)} customer{'s' if len(shown) != 1 else ''} found")
        selected_id = st.selectbox("Select a customer", [x.id for x in shown], format_func=lambda cid: next(f"{x.name} · {x.company}" for x in shown if x.id == cid))
        selected = store.get(selected_id)
        st.subheader("Customer record")
        with st.container(border=True):
            left, right = st.columns([1, 1])
            left.markdown(f"### {selected.name}")
            left.write(selected.company)
            left.caption(selected.email)
            right.markdown(f"**Stage**  {selected.stage.title()}\n\n**Last contact**  {selected.last_contact.isoformat()}")
            st.markdown("**Notes**")
            st.write(selected.notes)
        crm_tab, email_tab = st.tabs(["Propose CRM update", "Draft an email"])
        with crm_tab:
            with st.form("crm_update_form"):
                new_stage = st.selectbox("Stage", ["No change", *[s.title() for s in STAGES]])
                note = st.text_area("Append a note", max_chars=500, placeholder="Add a concise, factual note")
                contact_date = st.date_input("Set last contact date", value=selected.last_contact)
                reason = st.text_input("Reason for this change", max_chars=300)
                submitted = st.form_submit_button("Add to review queue", type="primary")
            if submitted:
                changes = {"append_note": note or None, "last_contact": contact_date.isoformat() if contact_date != selected.last_contact else None}
                if new_stage != "No change":
                    changes["stage"] = new_stage.lower()
                result = draft_tools.draft_crm_update({"customer_id": selected.id, "changes": changes, "reason": reason, "sources": []})
                if result.get("ok"):
                    add_proposal(result["proposal"])
                    st.success("Update added to the review queue. The CRM has not been changed.")
                    st.rerun()
                else:
                    st.error(" · ".join(result.get("problems", [result.get("error", "Could not create proposal.")])) )
        with email_tab:
            with st.form("email_form"):
                subject = st.text_input("Subject")
                body = st.text_area("Message", height=180, max_chars=3000)
                sources = st.multiselect("Policy references", [p.name for p in KNOWLEDGE_PATH.glob("*.txt")])
                submitted = st.form_submit_button("Save email draft for review", type="primary")
            if submitted:
                result = draft_tools.draft_email({"customer_id": selected.id, "subject": subject, "body": body, "sources": sources})
                if result.get("ok"):
                    add_proposal(result["proposal"])
                    st.success("Email draft added to the review queue. Nothing has been sent.")
                    st.rerun()
                else:
                    st.error(" · ".join(result.get("problems", [result.get("error", "Could not create email draft.")])) )


elif page == "Drafts & approvals":
    page_header("Review", "Drafts and approvals", "Check the details before approving a CRM change or email draft.")
    if not queue:
        st.info("The review queue is empty. Draft a CRM update or email from a customer record.")
    reviewer = st.text_input("Reviewer name", value=os.getenv("OPSDESK_REVIEWER", ""), placeholder="Required for the audit record")
    for index, row in enumerate(queue):
        p = row["proposal"]
        status = row.get("status", "pending_approval")
        title = p.get("customer_name") or p.get("customer_id")
        status_label = {
            "pending_approval": "Pending review",
            "executed": "Completed",
            "rejected": "Rejected",
            "refused": "Not completed",
        }.get(status, status.replace("_", " ").title())
        with st.expander(f"{title} · {p['kind'].replace('_', ' ').title()} · {status_label}", expanded=status == "pending_approval"):
            st.caption(f"Proposal {p.get('proposal_id')} · Created {row.get('created_at', 'unknown')}")
            if p["kind"] == "email":
                st.markdown(f"**To:** {p['to']}  \n**Subject:** {p['subject']}")
                st.text(p["body"])
            else:
                st.markdown(f"**Reason:** {p.get('reason', '')}")
                show_crm_changes(p.get("changes", {}))
            if p.get("sources"):
                st.caption("Policy references: " + ", ".join(p["sources"]))
            if status == "pending_approval":
                approve_col, reject_col = st.columns(2)
                approve_label = "Approve and add to local outbox" if p["kind"] == "email" else "Approve and update CRM"
                # Proposal IDs can collide in an old or manually edited local queue.
                # Include the row index so every rendered widget still has its own key.
                widget_key = f"{p.get('proposal_id', 'proposal')}_{index}"
                if approve_col.button(approve_label, key=f"approve_{widget_key}", type="primary", disabled=not reviewer.strip()):
                    STATE_DIR.mkdir(parents=True, exist_ok=True)
                    writes = WriteTools(CRM_PATH, OUTBOX_PATH, AUDIT_PATH)
                    try:
                        result = run_gate(p, writes, reviewer.strip(), lambda _: "approve")
                    except Exception as exc:
                        st.error(f"Execution failed: {exc}")
                    else:
                        queue[index].update(status=result.get("status", "refused"), handled_at=datetime.now(timezone.utc).isoformat(), handled_by=reviewer.strip(), result=result)
                        save_queue(queue)
                        st.rerun()
                if reject_col.button("Reject proposal", key=f"reject_{widget_key}", disabled=not reviewer.strip()):
                    STATE_DIR.mkdir(parents=True, exist_ok=True)
                    writes = WriteTools(CRM_PATH, OUTBOX_PATH, AUDIT_PATH)
                    writes.record_rejection(p, reviewer.strip())
                    queue[index].update(status="rejected", handled_at=datetime.now(timezone.utc).isoformat(), handled_by=reviewer.strip(), result={"ok": False, "status": "rejected"})
                    save_queue(queue)
                    st.rerun()
                if not reviewer.strip():
                    st.caption("Enter a reviewer name above to enable decisions.")
            else:
                st.caption(f"Reviewed by {row.get('handled_by') or 'unknown'} · {row.get('handled_at') or ''}")
                result = row.get("result") or {}
                if status == "executed" and p["kind"] == "email":
                    st.success(f"Saved to the local outbox for {p.get('to')}. No email was sent.")
                elif status == "executed" and p["kind"] == "crm_update":
                    st.success(f"CRM record updated for {title}.")
                elif status == "rejected":
                    st.info("Proposal rejected. No changes were made.")
                elif status == "refused":
                    st.error(result.get("reason", "The action could not be completed."))
                else:
                    st.caption("No result details are available.")


elif page == "Assistant":
    page_header("Optional assistant", "Ask about the pipeline", "The assistant can look up records and prepare drafts. A reviewer must approve every action.")
    if not os.getenv("GEMINI_API_KEY") or not os.getenv("GEMINI_MODEL"):
        st.info("AI assistance is not configured. Set GEMINI_API_KEY and GEMINI_MODEL to enable it. Customer search and manual drafting work without AI.")
    else:
        request = st.text_area("What do you need?", placeholder="For example: Draft a short follow-up for Tanvir about the onboarding delay.", height=110)
        if st.button("Ask assistant", type="primary", disabled=not request.strip()):
            with st.spinner("Reviewing customer and policy information…"):
                try:
                    from google import genai
                    from opsdesk.agent import run_agent
                    output = run_agent(genai.Client(), os.environ["GEMINI_MODEL"], request, read_tools, draft_tools)
                    st.session_state["assistant_output"] = output
                except Exception as exc:
                    st.error(assistant_error_message(exc))
        output = st.session_state.get("assistant_output")
        if output:
            st.markdown("#### Response")
            st.write(output.get("reply") or "No response text was returned.")
            for proposal_index, proposal in enumerate(output.get("proposals", [])):
                st.markdown(f"**Draft ready · {proposal.get('kind', '').replace('_', ' ').title()} · {proposal.get('customer_name') or proposal.get('customer_id')}**")
                if proposal["kind"] == "email":
                    st.caption(f"To: {proposal['to']} · {proposal['subject']}")
                    st.text(proposal["body"])
                else:
                    show_crm_changes(proposal.get("changes", {}))
                if st.button("Add this draft to review queue", key=f"queue_{proposal.get('proposal_id', 'proposal')}_{proposal_index}"):
                    add_proposal(proposal)
                    st.success("Queued for human review. Nothing was changed or sent.")
                    st.rerun()


else:
    page_header("Project status", "Production readiness", "Current controls and work remaining before deployment.")
    st.warning("This is a local prototype using sample data. Production use requires the launch blockers in AGENTS.md to be addressed.")
    st.markdown("Progress and owners are tracked in **AGENTS.md** at the project root.")
    checks = [
        ("Local CRM browsing and manual draft creation", "Implemented"),
        ("Policy semantic search with Gemini embeddings and pgvector", "Opt-in · requires Postgres setup and index migration"),
        ("Persistent local proposal queue", "Implemented · single-user prototype"),
        ("Human decision requires reviewer name", "Implemented"),
        ("Authentication, role based access, and reviewer identity", "Needs production design"),
        ("Concurrent queue updates and transactional storage", "Needs production design"),
        ("Durable audit trail, retention, and tamper protection", "Needs production design"),
        ("Real mail provider with delivery status and idempotency", "Not implemented · local outbox only"),
        ("Automated safety, approval, and UI regression coverage", "Not implemented"),
    ]
    for label, status in checks:
        with st.container(border=True):
            left, right = st.columns([3, 2])
            left.write(label)
            right.caption(status)
    with st.expander("Runtime files"):
        st.code(f"CRM: {CRM_PATH}\nPolicy folder: {KNOWLEDGE_PATH}\nProposal queue: {QUEUE_PATH}\nAudit: {AUDIT_PATH}\nEmail outbox: {OUTBOX_PATH}")
