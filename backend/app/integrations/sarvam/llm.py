"""Sarvam 105B structured breakdown extraction adapter (POST /v2/chat/completions)."""

import json
from typing import Any

from pydantic import ValidationError

from app.integrations.sarvam.client import SarvamHTTPClient
from app.integrations.sarvam.errors import SarvamResponseError
from app.schemas.ai import BreakdownExtractionResult

_EXTRACTION_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "machine_code_candidate": {"type": ["string", "null"]},
        "reported_symptoms": {"type": "array", "items": {"type": "string"}},
        "reported_operating_status": {
            "type": "string",
            "enum": ["STOPPED", "RUNNING_DEGRADED", "INTERMITTENT", "UNKNOWN"],
        },
        "context_notes": {"type": ["string", "null"]},
        "proposed_priority": {
            "type": "string",
            "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
        },
        "missing_fields": {"type": "array", "items": {"type": "string"}},
        "clarification_questions": {"type": "array", "items": {"type": "string"}},
        "uncertainty_flags": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "machine_code_candidate",
        "reported_symptoms",
        "reported_operating_status",
        "context_notes",
        "proposed_priority",
        "missing_fields",
        "clarification_questions",
        "uncertainty_flags",
    ],
    "additionalProperties": False,
}

_SYSTEM_PROMPT = (
    "You are an industrial maintenance intake assistant for FactoryPilot AI. "
    "Extract ONLY facts explicitly reported by the shop-floor operator into JSON. "
    "Rules:\n"
    "1. NEVER diagnose root cause as fact or prescribe repair instructions.\n"
    "2. NEVER declare any machine safe or authorize hazardous work.\n"
    "3. If machine identifier, symptom, or current operating status is missing or ambiguous, "
    "list it in missing_fields and ask short, clear clarification_questions.\n"
    "4. Record any uncertainty or transcription ambiguity in uncertainty_flags.\n"
    "5. proposed_priority is a suggestion only; a human supervisor decides.\n"
    "6. Respond strictly in JSON matching the requested schema."
)


class SarvamLLMService:
    """Adapter for Sarvam 105B on the recommended OpenAI-compatible V2 endpoint."""

    def __init__(self, client: SarvamHTTPClient) -> None:
        self._client = client

    async def extract_breakdown(
        self,
        *,
        report_text: str,
        known_machines: list[str] | None = None,
        language_hint: str | None = None,
    ) -> tuple[BreakdownExtractionResult, str | None, float]:
        model = self._client.settings.sarvam_llm_model
        machine_context = (
            f"Known factory machine codes: {', '.join(known_machines[:50])}."
            if known_machines
            else "No known machine catalog provided."
        )
        lang_context = f"Reported language hint: {language_hint}." if language_hint else ""
        user_content = f"{machine_context}\n{lang_context}\nOperator report:\n{report_text}"

        body: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.2,
            "max_tokens": 2048,
            # Disable internal thinking mode for fast, deterministic structured extraction
            # and to avoid content=None reasoning-budget exhaustion on sarvam-105b.
            "reasoning_effort": None,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "breakdown_extraction",
                    "schema": _EXTRACTION_JSON_SCHEMA,
                },
            },
        }

        payload, latency_ms = await self._client.request_json(
            "POST",
            "/v2/chat/completions",
            json_body=body,
            use_bearer_auth=True,
        )

        request_id = payload.get("id") or payload.get("request_id")
        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            raise SarvamResponseError(
                "Sarvam 105B response missing 'choices'.",
                status_code=502,
                error_code="missing_choices",
                request_id=request_id,
            )

        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise SarvamResponseError(
                "Sarvam 105B returned empty content (check reasoning_effort / max_tokens).",
                status_code=502,
                error_code="empty_llm_content",
                request_id=request_id,
            )

        try:
            parsed = json.loads(content)
            result = BreakdownExtractionResult.model_validate(parsed)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise SarvamResponseError(
                "Sarvam 105B output failed structured schema validation.",
                status_code=502,
                error_code="schema_validation_failed",
                request_id=request_id,
            ) from exc

        return result, request_id, latency_ms

    async def generate_shift_briefing(
        self,
        *,
        stats_snapshot: dict[str, Any],
        language_code: str = "en-IN",
    ) -> tuple[str, str | None, float]:
        """Generate a factual 3-sentence shift handover briefing using sarvam-105b-conversations.

        Uses the conversational variant (0 reasoning tokens vs up to 1,023+ wasted tokens on
        base sarvam-105b), cutting latency ~6x and avoiding empty-content budget exhaustion.
        """
        model = self._client.settings.sarvam_llm_conversations_model
        lang_name = {
            "en-IN": "English",
            "hi-IN": "Hindi (Devanagari script)",
            "kn-IN": "Kannada (Kannada script)",
        }.get(language_code, "English")

        system_prompt = (
            f"Write a brief 3-sentence spoken shift handover in plain {lang_name} "
            "using only the exact numbers in the JSON. No markdown or emojis."
        )
        body: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(stats_snapshot)},
            ],
            "temperature": 0.2,
            "max_tokens": 512,
        }
        payload, latency_ms = await self._client.request_json(
            "POST",
            "/v2/chat/completions",
            json_body=body,
            use_bearer_auth=True,
        )
        request_id = payload.get("id") or payload.get("request_id")
        choices = payload.get("choices")
        message = (
            choices[0].get("message")
            if isinstance(choices, list) and choices and isinstance(choices[0], dict)
            else None
        )
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise SarvamResponseError(
                "Sarvam 105B returned empty briefing content.",
                status_code=502,
                error_code="empty_briefing_content",
                request_id=request_id,
            )
        return content.strip(), request_id, latency_ms

    async def generate_ops_insight(
        self,
        *,
        pillar: str,
        stats_snapshot: dict[str, Any],
        language_code: str = "en-IN",
    ) -> tuple[str, str | None, float]:
        """Generate a concise executive recommendation grounded ONLY in submitted numbers."""
        model = self._client.settings.sarvam_llm_conversations_model
        lang_name = {
            "en-IN": "English",
            "hi-IN": "Hindi (Devanagari script)",
            "kn-IN": "Kannada (Kannada script)",
        }.get(language_code, "English")
        focus = {
            "inflation": "supplier renegotiation, margin protection, and cost pass-through",
            "inventory": "shortage prevention, excess stock cash release, and at-risk jobs",
            "trends": "quality alerts, delivery speed, and evolving customer demand",
        }.get(pillar, "operations")
        system_prompt = (
            f"Write 3 short plain sentences in {lang_name} advising a manufacturing SME owner "
            f"on {focus}. Use ONLY facts and numbers in the JSON snapshot. "
            "Never invent market prices or competitor stats. No markdown or emojis."
        )
        body: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(stats_snapshot)},
            ],
            "temperature": 0.2,
            "max_tokens": 512,
        }
        payload, latency_ms = await self._client.request_json(
            "POST",
            "/v2/chat/completions",
            json_body=body,
            use_bearer_auth=True,
        )
        request_id = payload.get("id") or payload.get("request_id")
        choices = payload.get("choices")
        message = (
            choices[0].get("message")
            if isinstance(choices, list) and choices and isinstance(choices[0], dict)
            else None
        )
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise SarvamResponseError(
                "Sarvam returned empty ops insight.",
                status_code=502,
                error_code="empty_insight_content",
                request_id=request_id,
            )
        return content.strip(), request_id, latency_ms
