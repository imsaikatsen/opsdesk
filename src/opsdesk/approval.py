import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone


def proposal_hash(proposal: dict) -> str:
    canonical = json.dumps(proposal, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Approval:
    proposal_id: str
    proposal_hash: str
    approved_by: str
    approved_at: str


def make_approval(proposal: dict, approved_by: str) -> Approval:
    return Approval(
        proposal_id=proposal["proposal_id"],
        proposal_hash=proposal_hash(proposal),
        approved_by=approved_by,
        approved_at=datetime.now(timezone.utc).isoformat(),
    )