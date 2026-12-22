import math
from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int

    @classmethod
    def build(cls, items: list[T], total: int, page: int, page_size: int) -> "Page[T]":
        return cls(
            items=items, total=total, page=page, page_size=page_size, pages=math.ceil(total / page_size) if total else 0
        )


class HealthResponse(BaseModel):
    status: str
    version: str
    database: str
