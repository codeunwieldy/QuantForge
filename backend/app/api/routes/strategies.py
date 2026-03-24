"""Strategy management routes."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.common import PaginatedResponse
from app.api.schemas.strategy import (
    CompileResult,
    StrategyCloneRequest,
    StrategyCreate,
    StrategyListItem,
    StrategyPreflightRequest,
    StrategyResponse,
    StrategyUpdate,
)
from app.dependencies import get_current_user
from app.infrastructure.database import get_session
from app.models.strategy import Strategy
from app.models.user import User
from app.services.strategy_compiler import StrategyCompilerService

router = APIRouter(tags=["strategies"])
compiler_service = StrategyCompilerService()


@router.get("/", response_model=PaginatedResponse[StrategyListItem])
async def list_strategies(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """List all strategies for the current user."""
    offset = (page - 1) * page_size

    count_result = await session.execute(
        select(func.count(Strategy.id)).where(
            Strategy.user_id == user.id,
            Strategy.is_archived == False,
        )
    )
    total = count_result.scalar() or 0

    result = await session.execute(
        select(Strategy)
        .where(Strategy.user_id == user.id, Strategy.is_archived == False)
        .order_by(Strategy.updated_at.desc())
        .offset(offset)
        .limit(page_size)
    )
    strategies = result.scalars().all()

    items = [
        StrategyListItem.model_validate(s) for s in strategies
    ]

    return PaginatedResponse.create(items=items, total=total, page=page, page_size=page_size)


@router.post("/", response_model=StrategyResponse, status_code=status.HTTP_201_CREATED)
async def create_strategy(
    body: StrategyCreate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Create a new strategy."""
    strategy = Strategy(
        user_id=user.id,
        name=body.name,
        description=body.description,
        source_type=body.source_type,
        source_code=body.source_code,
    )
    session.add(strategy)
    await session.flush()
    return StrategyResponse.model_validate(strategy)


@router.get("/{strategy_id}", response_model=StrategyResponse)
async def get_strategy(
    strategy_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Get a strategy by ID."""
    result = await session.execute(
        select(Strategy).where(Strategy.id == strategy_id, Strategy.user_id == user.id)
    )
    strategy = result.scalar_one_or_none()
    if strategy is None:
        raise HTTPException(status_code=404, detail="Strategy not found")
    return StrategyResponse.model_validate(strategy)


@router.put("/{strategy_id}", response_model=StrategyResponse)
async def update_strategy(
    strategy_id: UUID,
    body: StrategyUpdate,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Update a strategy."""
    result = await session.execute(
        select(Strategy).where(Strategy.id == strategy_id, Strategy.user_id == user.id)
    )
    strategy = result.scalar_one_or_none()
    if strategy is None:
        raise HTTPException(status_code=404, detail="Strategy not found")

    update_data = body.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(strategy, key, value)

    if "source_code" in update_data:
        strategy.version += 1
        strategy.compiled_ir = None  # Invalidate compiled IR

    await session.flush()
    return StrategyResponse.model_validate(strategy)


@router.delete("/{strategy_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_strategy(
    strategy_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Soft delete (archive) a strategy."""
    result = await session.execute(
        select(Strategy).where(Strategy.id == strategy_id, Strategy.user_id == user.id)
    )
    strategy = result.scalar_one_or_none()
    if strategy is None:
        raise HTTPException(status_code=404, detail="Strategy not found")

    strategy.is_archived = True
    await session.flush()


@router.post("/{strategy_id}/compile", response_model=CompileResult)
async def compile_strategy(
    strategy_id: UUID,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Compile a strategy and return validation results."""
    result = await compiler_service.compile_strategy(strategy_id, session, user.id)
    return CompileResult(**result)


@router.post("/preflight", response_model=CompileResult)
async def preflight_strategy_compile(
    body: StrategyPreflightRequest,
    user: User = Depends(get_current_user),
):
    """Compile a draft strategy before it is saved."""
    del user
    result = compiler_service.compile_source(
        source_code=body.source_code,
        source_type=body.source_type,
    )
    return CompileResult(
        success=result["success"],
        ir=result["ir"],
        errors=result["errors"],
        warnings=result["warnings"],
    )


@router.post("/{strategy_id}/clone", response_model=StrategyResponse)
async def clone_strategy(
    strategy_id: UUID,
    body: StrategyCloneRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Clone a strategy with a new name."""
    result = await session.execute(
        select(Strategy).where(Strategy.id == strategy_id, Strategy.user_id == user.id)
    )
    original = result.scalar_one_or_none()
    if original is None:
        raise HTTPException(status_code=404, detail="Strategy not found")

    clone = Strategy(
        user_id=user.id,
        name=body.name,
        description=original.description,
        source_type=original.source_type,
        source_code=original.source_code,
        compiled_ir=original.compiled_ir,
    )
    session.add(clone)
    await session.flush()
    return StrategyResponse.model_validate(clone)
