from app.connectors.registry import get_registry
from app.connectors.adapters.postgres import PostgresConnector
from app.connectors.adapters.files import FileConnector
from app.connectors.adapters.rest import RestConnector
from app.connectors.adapters.stream import StreamConnector


def register_builtin_connectors() -> None:
    reg = get_registry()
    reg.register(PostgresConnector())
    reg.register(FileConnector())
    reg.register(RestConnector())
    reg.register(StreamConnector())
