"""Strategy compilation service."""

from typing import Any, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import CompilationError, NotFoundError
from app.models.strategy import Strategy
from engine.strategy.compiler import StrategyCompiler


class StrategyCompilerService:
    """Service for compiling and validating strategies."""

    def __init__(self):
        self.compiler = StrategyCompiler()

    async def compile_strategy(
        self,
        strategy_id: UUID,
        session: AsyncSession,
        user_id: UUID | None = None,
    ) -> dict[str, Any]:
        """Compile a strategy and store the IR."""
        where_clause = [Strategy.id == strategy_id]
        if user_id is not None:
            where_clause.append(Strategy.user_id == user_id)
        result = await session.execute(
            select(Strategy).where(*where_clause)
        )
        strategy = result.scalar_one_or_none()
        if strategy is None:
            raise NotFoundError(f"Strategy {strategy_id} not found")

        compile_result = self.compiler.compile(
            strategy.source_code,
            strategy.source_type,
        )

        if compile_result.success:
            strategy.compiled_ir = compile_result.ir
            await session.flush()

        return {
            "success": compile_result.success,
            "ir": compile_result.ir,
            "errors": compile_result.errors,
            "warnings": compile_result.warnings,
        }

    def compile_source(
        self,
        source_code: str,
        source_type: str = "python",
        params: Optional[dict[str, Any]] = None,
    ) -> dict[str, Any]:
        """Compile source code without database interaction."""
        compile_result = self.compiler.compile(source_code, source_type, params=params)

        return {
            "success": compile_result.success,
            "strategy": compile_result.strategy,
            "ir": compile_result.ir,
            "errors": compile_result.errors,
            "warnings": compile_result.warnings,
        }
