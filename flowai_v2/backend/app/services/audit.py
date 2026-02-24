from app.models.domain import AuditEvent
from app.services.repository import get_repo


class AuditService:
    def __init__(self) -> None:
        self.repo = get_repo()

    def log(self, event: AuditEvent) -> None:
        self.repo.append_audit(event)


def get_audit_service() -> AuditService:
    return AuditService()
