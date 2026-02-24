from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import create_engine, text

from app.core.governance import enforce_actor_scope
from app.models.api import APIResponse, SourceCreateRequest
from app.models.domain import SourceConnection, SourceType
from app.services.repository import get_repo

router = APIRouter(prefix="/api/v1/sources", tags=["sources"])


@router.post("", response_model=APIResponse)
def create_source(req: SourceCreateRequest, request: Request):
    repo = get_repo()
    enforce_actor_scope(
        request,
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        action="sources.create",
    )
    try:
        st = SourceType(req.source_type)
    except Exception:
        raise HTTPException(status_code=400, detail=f"unsupported source_type={req.source_type}")

    cfg = dict(req.config or {})
    if req.domain_name:
        cfg["domain_name"] = str(req.domain_name).strip()
    if st == SourceType.POSTGRES:
        has_url = isinstance(cfg.get("url"), str) and bool(cfg.get("url", "").strip())
        has_fields = all(bool(str(cfg.get(k, "")).strip()) for k in ("host", "database", "username"))
        if not (has_url or has_fields):
            raise HTTPException(
                status_code=400,
                detail="postgres source config requires either 'url' or fields: host, database, username, password",
            )

    source = SourceConnection(
        source_id=str(uuid4())[:12],
        tenant_id=req.tenant_id,
        domain_id=req.domain_id,
        data_product_id=req.data_product_id,
        name=req.name,
        source_type=st,
        config=cfg,
        credentials_ref=req.credentials_ref,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )
    repo.save_source(source)
    return APIResponse(success=True, message="source created", data={"source_id": source.source_id})


@router.get("", response_model=APIResponse)
def list_sources(
    request: Request,
    tenant_id: str,
    domain_id: str | None = "default",
    data_product_id: str | None = "default",
):
    repo = get_repo()
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id or "default",
        data_product_id=data_product_id or "default",
        action="sources.list",
    )
    items = repo.list_sources(
        tenant_id=tenant_id,
        domain_id=domain_id,
        data_product_id=data_product_id,
    )
    for item in items:
        raw_cfg = item.get("config")
        cfg: dict[str, object] = raw_cfg if isinstance(raw_cfg, dict) else {}
        item["domain_name"] = str(cfg.get("domain_name") or "")
    return APIResponse(success=True, message="ok", data={"items": items, "count": len(items)})


@router.delete("/{source_id}", response_model=APIResponse)
def delete_source(source_id: str, request: Request):
    repo = get_repo()
    src = repo.get_source(source_id)
    if not src:
        raise HTTPException(status_code=404, detail="source not found")
    enforce_actor_scope(
        request,
        tenant_id=str(src.get("tenant_id") or "default"),
        domain_id=str(src.get("domain_id") or "default"),
        data_product_id=str(src.get("data_product_id") or "default"),
        action="sources.delete",
    )
    deleted = repo.delete_source(source_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="source not found")
    return APIResponse(success=True, message="source deleted", data={"source_id": source_id, "deleted": deleted})


@router.delete("", response_model=APIResponse)
def delete_all_sources(
    request: Request,
    tenant_id: str,
    domain_id: str | None = "default",
    data_product_id: str | None = "default",
):
    repo = get_repo()
    enforce_actor_scope(
        request,
        tenant_id=tenant_id,
        domain_id=domain_id or "default",
        data_product_id=data_product_id or "default",
        action="sources.delete_all",
    )
    # Keep backward compatibility for now: this remains tenant-scoped delete.
    deleted = repo.delete_sources_by_tenant(tenant_id)
    return APIResponse(success=True, message="sources deleted", data={"tenant_id": tenant_id, "deleted": deleted})


def _postgres_url_from_config(cfg: dict) -> str | None:
    url = cfg.get("url")
    if isinstance(url, str) and url.strip():
        return url.strip()
    host = str(cfg.get("host") or "").strip()
    database = str(cfg.get("database") or "").strip()
    username = str(cfg.get("username") or "").strip()
    password = str(cfg.get("password") or "").strip()
    port = cfg.get("port", 5432)
    if not (host and database and username):
        return None
    if password:
        return f"postgresql://{username}:{password}@{host}:{port}/{database}"
    return f"postgresql://{username}@{host}:{port}/{database}"


def _mysql_url_from_config(cfg: dict) -> str | None:
    url = cfg.get("url")
    if isinstance(url, str) and url.strip():
        return url.strip()
    host = str(cfg.get("host") or "").strip()
    database = str(cfg.get("database") or "").strip()
    username = str(cfg.get("username") or "").strip()
    password = str(cfg.get("password") or "").strip()
    port = cfg.get("port", 3306)
    if not (host and database and username):
        return None
    if password:
        return f"mysql+pymysql://{username}:{password}@{host}:{port}/{database}"
    return f"mysql+pymysql://{username}@{host}:{port}/{database}"


def _sqlserver_url_from_config(cfg: dict) -> str | None:
    url = cfg.get("url")
    if isinstance(url, str) and url.strip():
        return url.strip()
    host = str(cfg.get("host") or "").strip()
    database = str(cfg.get("database") or "").strip()
    username = str(cfg.get("username") or "").strip()
    password = str(cfg.get("password") or "").strip()
    port = cfg.get("port", 1433)
    if not (host and database and username):
        return None
    # Default SQLAlchemy SQL Server URL (requires appropriate ODBC driver installed)
    if password:
        return f"mssql+pyodbc://{username}:{password}@{host}:{port}/{database}?driver=ODBC+Driver+17+for+SQL+Server"
    return f"mssql+pyodbc://{username}@{host}:{port}/{database}?driver=ODBC+Driver+17+for+SQL+Server"


@router.post("/{source_id}/test", response_model=APIResponse)
def test_source(source_id: str):
    repo = get_repo()
    src = repo.get_source(source_id)
    if not src:
        raise HTTPException(status_code=404, detail="source not found")

    st = str(src.get("source_type") or "").strip().lower()
    cfg = dict(src.get("config") or {})

    try:
        if st == "postgres":
            url = _postgres_url_from_config(cfg)
            if not url:
                raise ValueError("postgres source missing url or host/database/username fields")
            engine = create_engine(url, pool_pre_ping=True)
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return APIResponse(success=True, message="connection test passed", data={"source_id": source_id})

        if st == "mysql":
            url = _mysql_url_from_config(cfg)
            if not url:
                raise ValueError("mysql source missing url or host/database/username fields")
            engine = create_engine(url, pool_pre_ping=True)
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return APIResponse(success=True, message="connection test passed", data={"source_id": source_id})

        if st == "sqlserver":
            url = _sqlserver_url_from_config(cfg)
            if not url:
                raise ValueError("sqlserver source missing url or host/database/username fields")
            engine = create_engine(url, pool_pre_ping=True)
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return APIResponse(success=True, message="connection test passed", data={"source_id": source_id})

        raise ValueError(f"test not implemented for source_type={st}")
    except Exception as e:
        return APIResponse(
            success=False,
            message="connection test failed",
            data={"source_id": source_id, "error": str(e)},
        )
