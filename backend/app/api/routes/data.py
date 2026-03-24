"""Data management routes."""

from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user
from app.infrastructure.database import get_session
from app.models.user import User
from app.services.data_service import DataService

router = APIRouter(tags=["data"])
data_service = DataService()


class SymbolInfo(BaseModel):
    symbol: str
    start_date: str
    end_date: str
    file_size_bytes: int
    frequency: str


class SnapshotCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    symbols: list[str] = Field(..., min_length=1)
    start_date: date
    end_date: date
    frequency: str = "1d"


class SnapshotResponse(BaseModel):
    id: str
    name: str
    symbols: list[str]
    start_date: str
    end_date: str
    frequency: str
    row_count: int | None
    size_bytes: int | None
    created_at: str


class ProviderSyncRequest(BaseModel):
    provider: str = Field(default="polygon")
    symbols: list[str] = Field(default_factory=list)
    universe_name: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    start_datetime: datetime | None = None
    end_datetime: datetime | None = None
    frequency: str = "1d"


@router.get("/symbols")
async def list_symbols():
    """List all available market data symbols."""
    symbols = data_service.list_symbols()
    return {"symbols": symbols, "count": len(symbols)}


@router.get("/symbols/{symbol}", response_model=SymbolInfo)
async def get_symbol_info(symbol: str, frequency: str = Query("1d")):
    """Get information about a market data symbol."""
    try:
        info = data_service.get_symbol_info(symbol, frequency)
        return SymbolInfo(**info)
    except Exception as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/ohlcv")
async def get_ohlcv(
    symbols: str = Query(..., description="Comma-separated symbol list"),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    start_datetime: datetime | None = Query(None),
    end_datetime: datetime | None = Query(None),
    frequency: str = Query("1d"),
):
    """Get OHLCV data for symbols within a date range."""
    symbol_list = [s.strip().upper() for s in symbols.split(",")]
    try:
        range_start = start_datetime or start_date
        range_end = end_datetime or end_date
        if range_start is None or range_end is None:
            raise ValueError("Provide either start_date/end_date or start_datetime/end_datetime")
        df = data_service.load_ohlcv(symbol_list, range_start, range_end, frequency)
        return {
            "data": df.to_dicts(),
            "count": len(df),
            "symbols": symbol_list,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/providers/status")
async def get_provider_status():
    """Return external provider readiness for the data page."""
    return data_service.get_provider_status()


@router.post("/providers/sync", status_code=status.HTTP_202_ACCEPTED)
async def sync_provider_data(
    body: ProviderSyncRequest,
    user: User = Depends(get_current_user),
):
    """Fetch and persist market data from an external provider."""
    del user
    try:
        start = body.start_datetime or body.start_date
        end = body.end_datetime or body.end_date
        if start is None or end is None:
            raise ValueError("Provide either start_date/end_date or start_datetime/end_datetime")
        symbols = [symbol.upper() for symbol in body.symbols]
        if body.universe_name:
            symbols = data_service.collect_universe_symbols(body.universe_name, start, end)
        if not symbols:
            raise ValueError("Provide at least one symbol or select a universe snapshot")
        return await data_service.sync_market_data(
            provider_name=body.provider,
            symbols=symbols,
            start=start,
            end=end,
            frequency=body.frequency,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/snapshots", response_model=SnapshotResponse, status_code=status.HTTP_201_CREATED)
async def create_snapshot(
    body: SnapshotCreateRequest,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Create a data snapshot."""
    try:
        snapshot = await data_service.create_snapshot(
            user_id=user.id,
            name=body.name,
            symbols=body.symbols,
            start_date=body.start_date,
            end_date=body.end_date,
            frequency=body.frequency,
            session=session,
        )
        return SnapshotResponse(
            id=str(snapshot.id),
            name=snapshot.name,
            symbols=snapshot.symbols,
            start_date=str(snapshot.start_date),
            end_date=str(snapshot.end_date),
            frequency=snapshot.frequency,
            row_count=snapshot.row_count,
            size_bytes=snapshot.size_bytes,
            created_at=str(snapshot.created_at),
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/snapshots")
async def list_snapshots(
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """List all data snapshots for the current user."""
    snapshots = await data_service.list_snapshots(user.id, session)
    return {
        "snapshots": [
            {
                "id": str(s.id),
                "name": s.name,
                "symbols": s.symbols,
                "start_date": str(s.start_date),
                "end_date": str(s.end_date),
                "frequency": s.frequency,
                "row_count": s.row_count,
                "size_bytes": s.size_bytes,
                "created_at": str(s.created_at),
            }
            for s in snapshots
        ]
    }


@router.get("/universes")
async def list_universes():
    """List effective-dated tradable universes."""
    return {"items": data_service.list_universes()}


@router.post("/universes/upload", status_code=status.HTTP_201_CREATED)
async def upload_universe(
    universe_name: str = Form(...),
    effective_date: date | None = Form(None),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
):
    """Upload a universe membership CSV."""
    del user
    try:
        csv_bytes = await file.read()
        return data_service.upload_universe_csv(universe_name, csv_bytes, effective_date)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
