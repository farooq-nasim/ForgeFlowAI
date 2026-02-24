"""ML Agent — stub (to be implemented in next iteration)."""
from app.agents.base_agent import BaseAgent, AgentState
from app.models.schemas import AgentType
from typing import Any, Callable

class MLAgent(BaseAgent):
    """Autonomous ML model training and deployment. Coming soon."""

    def __init__(self, model=None):
        super().__init__(AgentType.ML, model=model)

    def _get_tools(self) -> list[Callable]: return []
    def _get_system_prompt(self) -> str: return "ML Agent"
    def _get_task_prompt(self, **kwargs) -> str: return "Train ML model"
    def _process_result(self, state: AgentState) -> dict[str, Any]:
        return {"status": "stub", "message": "ML Agent not yet implemented"}

def create_ml_agent(model=None): return MLAgent(model=model)
