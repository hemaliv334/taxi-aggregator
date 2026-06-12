"""
Asynchronous service for interacting with the Groq LLM API.

Strategy (with graceful fallback):
  1. ATTEMPT real-time data via Groq's Compound model (built-in web search).
  2. If the compound model fails (413 / 429 / any error), FALL BACK to
     direct LLM estimation using llama-3.3-70b-versatile.
  3. Parse the result into the strict Pydantic schema.
"""

import json
import logging

from groq import AsyncGroq

from app.core.config import settings
from app.schemas.fare import FareEstimateResponse

logger = logging.getLogger(__name__)

# ── Models ───────────────────────────────────────────────────────────────
SEARCH_MODEL = "compound-beta-mini"       # Built-in web search (lighter)
PARSER_MODEL = "llama-3.3-70b-versatile"  # Structured output + fallback

# ── Max characters from web search to forward to the parser ──────────────
MAX_RESEARCH_CHARS = 2500

# ── Prompts ──────────────────────────────────────────────────────────────
SEARCH_SYSTEM_PROMPT = (
    "You are a concise Indian ride fare researcher. "
    "Search for current fares between the given locations. "
    "Report fare numbers in INR for every service tier: "
    "Uber (Moto, Auto, UberGo, Sedan, Premier, XL), "
    "Ola (Bike, Auto, Mini, Sedan, Prime, SUV), "
    "Rapido (Bike, Auto, Cab Economy, Cab Premium, Cab XL). "
    "Be very brief — just tier names and fare numbers, no explanations."
)

DIRECT_SYSTEM_PROMPT = (
    "You are a localized Indian transit fare simulation engine. "
    "Analyze the source and destination provided by the user. "
    "Calculate a highly realistic distance-based fare range in INR "
    "for EVERY service tier of Uber, Ola, and Rapido:\n"
    "- Bike category: Uber Moto, Ola Bike, Rapido Bike\n"
    "- Auto category: Uber Auto, Ola Auto, Rapido Auto\n"
    "- Cab category: UberGo, Uber Sedan, Uber Premier, Uber XL, "
    "Ola Mini, Ola Sedan, Ola Prime, Ola SUV, Rapido Cab Economy, Rapido Cab Premium, Rapido Cab XL\n\n"
    "The min_fare must assume clear traffic, while the max_fare must "
    "account for heavy peak hours and surge multipliers. "
    "Each service tier must be a separate entry with its display_name "
    "matching the actual app name (e.g. 'UberGo', not 'Mini').\n\n"
    "You MUST respond with valid JSON that conforms EXACTLY to the "
    "following schema:\n"
    f"{json.dumps(FareEstimateResponse.model_json_schema(), indent=2)}"
)

PARSER_SYSTEM_PROMPT = (
    "You are a fare data parser. Extract fare estimates from the research data. "
    "List EVERY service tier separately: "
    "UberGo, Uber Sedan, Uber Premier, Uber XL, Uber Moto, Uber Auto, "
    "Ola Mini, Ola Sedan, Ola Prime, Ola Bike, Ola Auto, "
    "Rapido Bike, Rapido Auto, Rapido Cab Economy, Rapido Cab Premium, Rapido Cab XL. "
    "min_fare = clear traffic, max_fare = peak/surge. "
    "Fill in realistic estimates for any missing tier.\n\n"
    "Respond with valid JSON matching this schema:\n"
    f"{json.dumps(FareEstimateResponse.model_json_schema(), indent=2)}"
)


class LLMService:
    """
    Fare estimation service with web-search-first strategy and
    automatic fallback to direct LLM estimation.
    """

    def __init__(self) -> None:
        self._client = AsyncGroq(api_key=settings.GROQ_API_KEY)

    async def _search_and_parse(
        self, source: str, destination: str
    ) -> FareEstimateResponse:
        """
        Primary path: compound model web search → parser LLM.
        """
        # Step 1: Web search via compound model
        user_query = (
            f"Ride fares from {source} to {destination}: "
            f"Uber, Ola, Rapido bike/auto/cab prices in INR"
        )

        logger.info(
            "Trying web search | model=%s source=%r dest=%r",
            SEARCH_MODEL, source, destination,
        )

        search_response = await self._client.chat.completions.create(
            model=SEARCH_MODEL,
            messages=[
                {"role": "system", "content": SEARCH_SYSTEM_PROMPT},
                {"role": "user", "content": user_query},
            ],
            temperature=0.3,
            max_tokens=512,
        )

        raw_research = search_response.choices[0].message.content or ""

        # Truncate to avoid overflowing parser context
        if len(raw_research) > MAX_RESEARCH_CHARS:
            raw_research = raw_research[:MAX_RESEARCH_CHARS] + "\n...(truncated)"

        logger.info("Web search succeeded (%d chars), parsing into schema", len(raw_research))

        # Step 2: Parse into structured JSON
        parse_message = (
            f"Source: {source}\nDestination: {destination}\n\n"
            f"Research data:\n{raw_research}"
        )

        chat_completion = await self._client.chat.completions.create(
            model=PARSER_MODEL,
            messages=[
                {"role": "system", "content": PARSER_SYSTEM_PROMPT},
                {"role": "user", "content": parse_message},
            ],
            temperature=0.2,
            max_tokens=1024,
            response_format={"type": "json_object"},
        )

        raw_json = chat_completion.choices[0].message.content
        parsed = json.loads(raw_json)
        return FareEstimateResponse.model_validate(parsed)

    async def _direct_estimate(
        self, source: str, destination: str
    ) -> FareEstimateResponse:
        """
        Fallback path: direct LLM estimation without web search.
        Uses the model's training knowledge to produce fare estimates.
        """
        user_message = f"Source: {source}\nDestination: {destination}"

        logger.info(
            "Fallback: direct estimation | model=%s source=%r dest=%r",
            PARSER_MODEL, source, destination,
        )

        chat_completion = await self._client.chat.completions.create(
            model=PARSER_MODEL,
            messages=[
                {"role": "system", "content": DIRECT_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.4,
            max_tokens=1024,
            response_format={"type": "json_object"},
        )

        raw_json = chat_completion.choices[0].message.content
        logger.debug("Direct LLM response: %s", raw_json)

        parsed = json.loads(raw_json)
        return FareEstimateResponse.model_validate(parsed)

    async def estimate_fares(
        self,
        source: str,
        destination: str,
    ) -> FareEstimateResponse:
        """
        Try web search first; fall back to direct estimation on failure.

        Returns:
            A fully validated ``FareEstimateResponse``.

        Raises:
            json.JSONDecodeError: If the model returns invalid JSON.
            pydantic.ValidationError: If the JSON doesn't match the schema.
            groq.APITimeoutError: If the Groq API takes too long.
            groq.APIConnectionError: If we cannot reach the Groq API.
        """
        try:
            return await self._search_and_parse(source, destination)
        except Exception as exc:
            logger.warning(
                "Web search failed (%s: %s), falling back to direct estimation",
                type(exc).__name__, exc,
            )
            return await self._direct_estimate(source, destination)
