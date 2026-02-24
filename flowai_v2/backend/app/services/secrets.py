from __future__ import annotations

from typing import Any


class SecretsProvider:
    """Abstraction for secret retrieval.

    Replace with Vault/SM implementations in customer deployments.
    """

    def resolve(self, credentials_ref: str | None, inline_config: dict[str, Any]) -> dict[str, Any]:
        if not credentials_ref:
            return inline_config
        # Placeholder for enterprise secret manager lookup.
        return inline_config
