"""Pydantic 数据模型：前后端接口契约的唯一真源。"""
from typing import Literal

from pydantic import BaseModel, Field


class HealthOut(BaseModel):
    status: str = "ok"
    data_source: str = "mock"
    timestamp: str


class SearchItem(BaseModel):
    symbol: str
    name: str
    market: str
    exchange: str


class SearchOut(BaseModel):
    items: list[SearchItem]


class QuoteOut(BaseModel):
    symbol: str
    name: str
    exchange: str
    currency: str
    price: float
    change: float
    change_pct: float
    open: float
    prev_close: float
    high: float
    low: float
    volume: int
    turnover: float
    pe: float | None = None
    market_cap: float | None = None
    is_mock: bool = True
    timestamp: str


class HistoryPoint(BaseModel):
    time: int | str = Field(description="1D 使用 Unix 秒；日线使用 YYYY-MM-DD")
    open: float
    high: float
    low: float
    close: float
    volume: int


class HistoryOut(BaseModel):
    symbol: str
    range: Literal["1D", "5D", "1M", "1Y"]
    points: list[HistoryPoint]
