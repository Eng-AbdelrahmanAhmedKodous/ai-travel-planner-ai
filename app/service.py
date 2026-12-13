"""Chooses the planner (LLM or offline), handles fallback, and optional place enrichment."""
import logging

from .config import Settings
from .llm_planner import ChatClient, OpenAICompatibleClient, PlannerError, plan_with_llm
from .mock_planner import plan_offline
from .places import enrich_with_coordinates
from .schemas import Trip, TripRequest

log = logging.getLogger("planner")


class TripPlanner:
    def __init__(self, settings: Settings, client: ChatClient | None = None):
        self.settings = settings
        self.client = client
        if self.client is None and settings.use_llm:
            self.client = OpenAICompatibleClient(settings.llm_api_key, settings.llm_base_url, settings.llm_model, settings.llm_timeout)

    @property
    def mode(self) -> str:
        return "llm" if self.client else "mock"

    def generate(self, req: TripRequest) -> Trip:
        if not self.client:
            trip = plan_offline(req)
        else:
            try:
                trip = plan_with_llm(req, self.client, self.settings.llm_model, self.settings.llm_max_attempts)
            except Exception as e:  # PlannerError, network error, rate limit...
                if not self.settings.fallback_to_mock:
                    raise PlannerError(str(e)) from e
                log.error("AI planning failed, using offline planner instead: %s", e)
                trip = plan_offline(req)
        if self.settings.enrich_places:
            trip = enrich_with_coordinates(trip)
        return trip
