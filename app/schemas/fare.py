"""
Pydantic schemas for fare estimation.

Defines the strict contract between the LLM output and the application.
Every field is validated; any deviation from the schema will raise a
Pydantic ValidationError before the response reaches the client.
"""

from enum import Enum
from typing import List

from pydantic import BaseModel, Field


class Aggregator(str, Enum):
    """Supported ride-hailing aggregators."""

    UBER = "Uber"
    OLA = "Ola"
    RAPIDO = "Rapido"


class Route(BaseModel):
    """
    A single fare estimate for one specific service tier from one aggregator.

    For example, Uber alone may produce multiple Route entries under "cab":
      - UberGo (Mini), UberX (Sedan), Uber Premier, Uber XL, etc.

    Attributes:
        aggregator:   Which platform this estimate belongs to.
        display_name: The specific service tier name as shown in the app
                      (e.g. "UberGo", "Ola Mini", "Rapido Bike").
        min_fare:     Lower-bound fare in INR (clear-traffic scenario).
        max_fare:     Upper-bound fare in INR (peak-hour / surge scenario).
    """

    aggregator: Aggregator
    display_name: str = Field(
        ...,
        min_length=1,
        description="Specific service tier name as it appears in the app",
        examples=[
            "UberGo", "Uber Premier", "Uber XL", "Uber Moto",
            "Ola Mini", "Ola Sedan", "Ola Prime", "Ola Bike",
            "Rapido Bike", "Rapido Auto", "Rapido Cab Economy",
            "Rapido Cab Premium", "Rapido Cab XL",
        ],
    )
    min_fare: int = Field(..., ge=0, description="Minimum fare in INR")
    max_fare: int = Field(..., ge=0, description="Maximum fare in INR")


class FareEstimateResponse(BaseModel):
    """
    Top-level response returned to the client, grouping fare estimates
    by vehicle category. Each category contains multiple entries — one
    per aggregator per service tier.
    """

    bike: List[Route] = Field(
        default_factory=list,
        description="Two-wheeler estimates (e.g. Uber Moto, Ola Bike, Rapido Bike)",
    )
    auto: List[Route] = Field(
        default_factory=list,
        description="Auto-rickshaw estimates (e.g. Uber Auto, Ola Auto, Rapido Auto)",
    )
    cab: List[Route] = Field(
        default_factory=list,
        description="Cab estimates with all tiers (e.g. UberGo, Uber Premier, Ola Mini, Ola Sedan, Ola Prime, Rapido Cab Economy, Rapido Cab Premium, Rapido Cab XL)",
    )


class FareEstimateRequest(BaseModel):
    """Incoming request payload from the client."""

    source: str = Field(
        ...,
        min_length=1,
        examples=["Koramangala, Bangalore"],
        description="Pickup location",
    )
    destination: str = Field(
        ...,
        min_length=1,
        examples=["Whitefield, Bangalore"],
        description="Drop-off location",
    )
