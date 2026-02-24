"""Human-in-the-loop approval queue routes."""
import uuid
from datetime import datetime, timedelta
from fastapi import APIRouter, HTTPException
from app.services.database import get_db_service
from sqlalchemy import text

router = APIRouter(prefix="/api/v1/human-loop", tags=["human-loop"])
db_service = get_db_service()


@router.post("/request")
async def request_approval(body: dict):
    """Agent calls this to request human approval before a critical action."""
    approval_id = str(uuid.uuid4())
    expires_at = datetime.utcnow() + timedelta(minutes=60)
    engine = db_service.get_engine("warehouse")
    import json
    with engine.connect() as conn:
        conn.execute(text("""
            INSERT INTO public.approval_requests
                (id, agent_type, approval_type, title, description, tool_name, tool_args,
                 impact_summary, affected_tables, risk_level, status, expires_at)
            VALUES (:id,:agent_type,:approval_type,:title,:description,:tool_name,
                    CAST(:tool_args AS JSONB),:impact_summary,CAST(:affected_tables AS JSONB),
                    :risk_level,'pending',:expires_at)
        """), {
            "id":              approval_id,
            "agent_type":      body.get("agent_type"),
            "approval_type":   body.get("approval_type"),
            "title":           body.get("title"),
            "description":     body.get("description"),
            "tool_name":       body.get("tool_name"),
            "tool_args":       json.dumps(body.get("tool_args", {})),
            "impact_summary":  body.get("impact_summary"),
            "affected_tables": json.dumps(body.get("affected_tables", [])),
            "risk_level":      body.get("risk_level", "medium"),
            "expires_at":      expires_at,
        })
        conn.commit()
    return {"approval_id": approval_id, "status": "pending", "expires_at": str(expires_at)}


@router.get("/{approval_id}/status")
async def get_approval_status(approval_id: str):
    rows = db_service.execute_query(
        "warehouse",
        "SELECT * FROM public.approval_requests WHERE id=:id",
        {"id": approval_id}
    )
    if not rows:
        raise HTTPException(404, "Approval not found")
    row = rows[0]
    return {
        "approval_id": approval_id,
        "pending":     row["status"] == "pending",
        "approved":    row["status"] == "approved",
        "rejected":    row["status"] == "rejected",
        "tool_args":   row.get("tool_args"),
        "status":      row["status"],
    }


@router.post("/{approval_id}/decide")
async def decide_approval(approval_id: str, body: dict):
    """Human approves or rejects an approval request."""
    import json
    # Accept both payload styles:
    # 1) {"approved": true/false, "reason": "...", "modified_args": {...}}
    # 2) {"decision": "approve"|"reject", "comment": "..."}
    approved = body.get("approved")
    if approved is None:
        decision = str(body.get("decision", "")).lower()
        approved = decision in {"approve", "approved", "true", "1", "yes"}

    reason = body.get("reason") or body.get("comment")
    modified_args = body.get("modified_args")

    status = "approved" if bool(approved) else "rejected"
    engine = db_service.get_engine("warehouse")
    with engine.connect() as conn:
        conn.execute(text("""
            UPDATE public.approval_requests
            SET status=:status, approved_at=CURRENT_TIMESTAMP,
                rejection_reason=:reason,
                tool_args = CASE WHEN :modified_args IS NOT NULL
                            THEN CAST(:modified_args AS JSONB) ELSE tool_args END
            WHERE id=:id
        """), {
            "status":        status,
            "reason":        reason,
            "modified_args": json.dumps(modified_args) if modified_args else None,
            "id":            approval_id,
        })
        conn.commit()
    return {"approval_id": approval_id, "status": status}


@router.get("/pending")
async def list_pending():
    """List all pending approval requests."""
    rows = db_service.execute_query(
        "warehouse",
        "SELECT * FROM public.approval_requests WHERE status='pending' ORDER BY created_at DESC"
    )
    return {"pending": rows, "requests": rows, "total": len(rows)}


@router.get("/history")
async def approval_history(limit: int = 50):
    rows = db_service.execute_query(
        "warehouse",
        "SELECT * FROM public.approval_requests ORDER BY created_at DESC LIMIT :lim",
        {"lim": limit}
    )
    return {"history": rows, "requests": rows}
