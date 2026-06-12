"""
API endpoints for fare estimation.

Each endpoint is thin: validate input, delegate to the service layer,
handle errors, return a structured response.
"""

import json
import logging

from fastapi import APIRouter, HTTPException, status
from pydantic import ValidationError
from groq import APITimeoutError, APIConnectionError

from app.schemas.fare import FareEstimateRequest, FareEstimateResponse
from app.services.llm_service import LLMService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Fare Estimation"])

# Single service instance shared across requests (stateless, connection-pooled).
_llm_service = LLMService()


@router.post(
    "/estimate",
    response_model=FareEstimateResponse,
    summary="Estimate ride fares",
    description=(
        "Accepts a source and destination, queries the Groq LLM, "
        "and returns categorized fare estimates for bike, auto, and cab."
    ),
)
async def estimate_fare(payload: FareEstimateRequest) -> FareEstimateResponse:
    """
    **POST /api/estimate**

    Request body:
    ```json
    { "source": "Koramangala, Bangalore", "destination": "Whitefield, Bangalore" }
    ```

    Returns fare estimates grouped by vehicle category.
    """
    try:
        result = await _llm_service.estimate_fares(
            source=payload.source,
            destination=payload.destination,
        )
        return result

    except (APITimeoutError, APIConnectionError) as exc:
        logger.error("Groq API unreachable: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="The fare estimation service is temporarily unavailable. Please try again shortly.",
        ) from exc

    except json.JSONDecodeError as exc:
        logger.error("LLM returned non-JSON response: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to parse the fare estimation response. Please retry.",
        ) from exc

    except ValidationError as exc:
        logger.error("LLM JSON did not match expected schema: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The fare estimation response was malformed. Please retry.",
        ) from exc

    except Exception as exc:
        logger.exception("Unexpected error during fare estimation")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred. Please try again later.",
        ) from exc
