from typing import Any, Generic, Protocol, TypeVar
from uuid import UUID

from pydantic import BaseModel, Field

T = TypeVar("T")


class AgentContext(BaseModel):
    project_id: UUID
    workflow_run_id: UUID | None = None
    inputs: dict[str, Any] = Field(default_factory=dict)


class AgentResult(BaseModel, Generic[T]):
    data: T
    warnings: list[str] = Field(default_factory=list)
    model: str = "mock"
    prompt_version: str = "v1"
    input_tokens: int | None = None
    output_tokens: int | None = None
    latency_ms: int = 0


class BaseAgent(Protocol[T]):
    name: str

    async def run(self, context: AgentContext) -> AgentResult[T]:
        ...
