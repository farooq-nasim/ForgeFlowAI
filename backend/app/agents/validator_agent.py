"""Validator/Summarizer Agent — stub (to be implemented in next iteration)."""
from app.agents.base_agent import BaseAgent, AgentState
from app.models.schemas import AgentType
from typing import Any, Callable

class ValidatorAgent(BaseAgent):
    """Validates pipeline steps and produces PASSED/FAILED reports. Coming soon."""

    def __init__(self, model=None):
        super().__init__(AgentType.VALIDATOR, model=model)

    def _get_tools(self) -> list[Callable]: return []
    def _get_system_prompt(self) -> str: return "Validator Agent"
    def _get_task_prompt(self, **kwargs) -> str: return "Validate pipeline"
    def _process_result(self, state: AgentState) -> dict[str, Any]:
        return {"status": "stub", "message": "Validator Agent not yet implemented"}

def create_validator_agent(model=None): return ValidatorAgent(model=model)
