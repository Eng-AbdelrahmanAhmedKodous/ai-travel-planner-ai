"""
Data models. JSON uses camelCase (startDate, estimatedCost...) to match the
React frontend (src/types.ts) and the NestJS backend; Python uses snake_case.
"""
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

Budget = Literal["low", "medium", "high"]
Language = Literal["en", "ar"]

INTERESTS = ["culture", "history", "food", "nature", "adventure", "beaches", "shopping", "nightlife", "relaxation"]
MAX_DAYS = 14


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class TripRequest(CamelModel):
    destination: str = Field(min_length=2, max_length=100)
    start_date: date
    end_date: date
    travelers: int = Field(ge=1, le=20)
    budget: Budget
    interests: list[str] = Field(default_factory=list, max_length=len(INTERESTS))
    notes: Optional[str] = Field(default=None, max_length=500)
    language: Language = "en"

    @field_validator("destination")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("destination is too short")
        return v

    @field_validator("interests")
    @classmethod
    def _known_interests(cls, v: list[str]) -> list[str]:
        unknown = [i for i in v if i not in INTERESTS]
        if unknown:
            raise ValueError(f"unknown interests: {unknown}. Allowed: {INTERESTS}")
        return list(dict.fromkeys(v))  # remove duplicates, keep order

    @model_validator(mode="after")
    def _dates(self) -> "TripRequest":
        if self.end_date < self.start_date:
            raise ValueError("endDate must be on or after startDate")
        if self.num_days > MAX_DAYS:
            raise ValueError(f"trips can be at most {MAX_DAYS} days")
        return self

    @property
    def num_days(self) -> int:
        return (self.end_date - self.start_date).days + 1


class Activity(CamelModel):
    time: str = Field(pattern=r"^\d{2}:\d{2}$")
    title: str
    description: str
    location: str
    category: str
    estimated_cost: float = Field(ge=0)
    lat: Optional[float] = None
    lng: Optional[float] = None


class DayPlan(CamelModel):
    day: int
    date: date
    title: str
    activities: list[Activity] = Field(min_length=1)


class Trip(CamelModel):
    id: str
    destination: str
    start_date: date
    end_date: date
    travelers: int
    budget: Budget
    interests: list[str]
    notes: Optional[str] = None
    days: list[DayPlan]
    tips: list[str]
    estimated_total: float
    currency: str = "USD"
    created_at: datetime
    generated_by: str = Field(default="mock", description="'llm:<model>' or 'mock'")
