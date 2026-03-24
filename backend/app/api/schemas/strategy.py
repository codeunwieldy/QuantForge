"""Strategy API schemas."""

from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from pydantic import BaseModel, Field

from app.api.schemas.common import BaseSchema


class StrategyCreate(BaseModel):
    """Schema for creating a strategy."""
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    source_type: str = Field(default="python", pattern="^(python|yaml|visual)$")
    source_code: str = Field(..., min_length=1)


class StrategyUpdate(BaseModel):
    """Schema for updating a strategy."""
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = None
    source_type: Optional[str] = Field(None, pattern="^(python|yaml|visual)$")
    source_code: Optional[str] = None


class StrategyPreflightRequest(BaseModel):
    """Schema for compiling an unsaved strategy draft."""
    source_type: str = Field(default="python", pattern="^(python|yaml|visual)$")
    source_code: str = Field(..., min_length=1)


class StrategyResponse(BaseSchema):
    """Strategy response schema."""
    id: UUID
    user_id: UUID
    name: str
    description: Optional[str]
    source_type: str
    source_code: str
    compiled_ir: Optional[dict[str, Any]]
    version: int
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class StrategyListItem(BaseSchema):
    """Lightweight strategy item for list views."""
    id: UUID
    name: str
    description: Optional[str]
    source_type: str
    version: int
    is_archived: bool
    created_at: datetime
    updated_at: datetime


class CompileResult(BaseModel):
    """Result of strategy compilation."""
    success: bool
    ir: Optional[dict[str, Any]] = None
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class StrategyCloneRequest(BaseModel):
    """Request to clone a strategy."""
    name: str = Field(..., min_length=1, max_length=255)
