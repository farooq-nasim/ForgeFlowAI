from datetime import datetime
from pathlib import Path
from threading import Thread
from uuid import uuid4

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile

from app.agents.ingest_agent import create_ingest_agent
from app.core.config import get_settings
from app.core.governance import enforce_actor_scope
from app.models.api import APIResponse, IngestRunRequest
from app.models.domain import IngestPolicy, IngestRequest, IngestRun, RunStatus, SourceConnection, SourceType
from app.services.repository import get_repo

router = APIRouter(prefix="/api/v1/ingest", tags=["ingest"])
repo = get_repo()
settings = get_settings()


def _spawn_ingest_job(ingest_req: IngestRequest, run_id: str) -> None:
    def _job() -> None:
        try:
            agent = create_ingest_agent()
            agent.run(ingest_req, run_id=run_id)
        except Exception as e:
            item = repo.get_run(run_id)
            if item:
                item["status"] = "failed"
                item["ended_at"] = item.get("ended_at") or None
                item["error"] = str(e)
                item.setdefault("logs", [])
                item["logs"] = list(item["logs"]) + [f"Async ingest crash: {e}"]
                failed = IngestRun(
                    run_id=item["run_id"],
                    tenant_id=item["tenant_id"],
                    domain_id=item.get("domain_id") or "default",
                    data_product_id=item.get("data_product_id") or "default",
                    source_id=item["source_id"],
                    status=RunStatus.FAILED,
                    started_at=item["started_at"],
                    ended_at=datetime.utcnow(),
                    error=item.get("error"),
                    stats=item.get("stats") or {},
                    logs=item.get("logs") or [],
                )
                repo.save_run(failed)

    Thread(target=_job, daemon=True).start()


@router.post("/run", response_model=APIResponse)
def run_ingest(req: IngestRunRequest, request: Request):
    try:
        enforce_actor_scope(
            request,
            tenant_id=req.tenant_id,
            domain_id=req.domain_id,
            data_product_id=req.data_product_id,
            action="ingest.run",
        )
        run_id = str(uuid4())[:12]
        pending_run = IngestRun(
            run_id=run_id,
            tenant_id=req.tenant_id,
            domain_id=req.domain_id,
            data_product_id=req.data_product_id,
            source_id=req.source_id,
            status=RunStatus.RUNNING,
            logs=["Ingest request accepted"],
            stats={"domain_name": str(req.domain_name or "").strip()},
        )
        # Persist run synchronously before returning so immediate polling
        # does not hit a transient "run not found".
        repo.save_run(pending_run)

        policy_payload = dict(req.policy or {})
        policy_payload.setdefault("allow_schema_evolution", True)
        policy_payload.setdefault("require_approval_on_schema_break", False)
        policy_payload.setdefault("mapping_gate_enabled", False)
        policy_payload.setdefault("quality_gate_enabled", False)
        policy_payload.setdefault("contract_enforcement_enabled", False)
        policy_payload.setdefault("profile_enabled", True)
        ingest_req = IngestRequest(
            tenant_id=req.tenant_id,
            domain_id=req.domain_id,
            domain_name=req.domain_name,
            data_product_id=req.data_product_id,
            source_id=req.source_id,
            objects=req.objects,
            user_prompt=req.user_prompt,
            policy=IngestPolicy(**policy_payload),
            approval_id=req.approval_id,
        )
        _spawn_ingest_job(ingest_req, run_id)
        return APIResponse(
            success=True,
            message="ingest running",
            data={"run_id": run_id, "status": "running"},
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/runs/{run_id}", response_model=APIResponse)
def get_run(run_id: str, request: Request):
    repo = get_repo()
    item = repo.get_run(run_id)
    if not item:
        raise HTTPException(status_code=404, detail="run not found")
    enforce_actor_scope(
        request,
        tenant_id=str(item.get("tenant_id") or "default"),
        domain_id=str(item.get("domain_id") or "default"),
        data_product_id=str(item.get("data_product_id") or "default"),
        action="ingest.get_run",
    )
    return APIResponse(success=True, message="ok", data=item)


@router.get("/runs", response_model=APIResponse)
def list_runs(
    request: Request,
    tenant_id: str = "default",
    domain_id: str = "default",
    data_product_id: str = "default",
    source_id: str | None = None,
    limit: int = 20,
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="ingest.list_runs",
    )
    items = repo.list_runs(
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        source_id=source_id,
        limit=limit,
    )
    return APIResponse(success=True, message="ok", data={"items": items, "count": len(items)})


@router.post("/runs/{run_id}/logs/clear", response_model=APIResponse)
def clear_run_logs(run_id: str, request: Request):
    item = repo.clear_run_logs(run_id)
    if not item:
        raise HTTPException(status_code=404, detail="run not found")
    enforce_actor_scope(
        request,
        tenant_id=str(item.get("tenant_id") or "default"),
        domain_id=str(item.get("domain_id") or "default"),
        data_product_id=str(item.get("data_product_id") or "default"),
        action="ingest.clear_logs",
    )
    return APIResponse(success=True, message="logs cleared", data=item)


@router.post("/upload", response_model=APIResponse)
async def upload_and_ingest(
    request: Request,
    tenant_id: str = Form("default"),
    domain_id: str = Form("default"),
    domain_name: str = Form(""),
    data_product_id: str = Form("default"),
    source_name: str = Form("file_upload"),
    user_prompt: str | None = Form(None),
    files: list[UploadFile] = File(...),
):
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        action="ingest.upload",
    )
    if not files:
        raise HTTPException(status_code=400, detail="no files provided")

    batch_id = str(uuid4())[:8]
    base_dir = Path(settings.lakehouse_root).expanduser().resolve() / tenant_id / domain_id / data_product_id / "uploads" / batch_id
    base_dir.mkdir(parents=True, exist_ok=True)

    uploaded_names: list[str] = []
    for up in files:
        filename = Path(up.filename or "").name
        if not filename:
            continue
        target = base_dir / filename
        data = await up.read()
        target.write_bytes(data)
        uploaded_names.append(filename)

    if not uploaded_names:
        raise HTTPException(status_code=400, detail="no valid files uploaded")

    source_id = str(uuid4())[:12]
    src = SourceConnection(
        source_id=source_id,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        name=f"{source_name}_{batch_id}",
        source_type=SourceType.FILE,
        config={"base_path": str(base_dir), "domain_name": str(domain_name or "").strip()},
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    repo.save_source(src)

    run_id = str(uuid4())[:12]
    pending_run = IngestRun(
        run_id=run_id,
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
        source_id=source_id,
        status=RunStatus.RUNNING,
        logs=[f"File upload accepted: {len(uploaded_names)} file(s)"],
        stats={"domain_name": str(domain_name or "").strip()},
    )
    repo.save_run(pending_run)

    ingest_req = IngestRequest(
        tenant_id=tenant_id,
        domain_id=domain_id,
        domain_name=domain_name,
        data_product_id=data_product_id,
        source_id=source_id,
        objects=uploaded_names,
        user_prompt=user_prompt,
        policy=IngestPolicy(
            profile_enabled=True,
            profile_use_cache=False,
            allow_schema_evolution=True,
            require_approval_on_schema_break=False,
            mapping_gate_enabled=False,
            quality_gate_enabled=False,
            contract_enforcement_enabled=False,
        ),
        approval_id=None,
    )
    _spawn_ingest_job(ingest_req, run_id)
    return APIResponse(
        success=True,
        message="upload ingest running",
        data={
            "run_id": run_id,
            "source_id": source_id,
            "domain_id": domain_id,
            "domain_name": str(domain_name or "").strip(),
            "data_product_id": data_product_id,
            "files": uploaded_names,
            "base_path": str(base_dir),
            "status": "running",
        },
    )
