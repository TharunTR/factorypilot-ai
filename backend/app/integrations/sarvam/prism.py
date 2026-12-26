"""Sarvam Prism operational decision classification adapter (POST /v2/systemone).

Safety boundary: classifies incident category and suggested review queue ONLY.
NEVER classifies machine safety, repair urgency authorization, or hazardous work clearance.
"""

from app.integrations.sarvam.client import SarvamHTTPClient
from app.integrations.sarvam.errors import SarvamResponseError
from app.schemas.intelligence import PrismClassifyResponse, PrismQuestionResult

_QUESTIONS = {
    "incident_type": {
        "type": "choice",
        "instructions": "Classify the primary reported maintenance incident type.",
        "criteria": {
            "mechanical": "Bearings, spindle, gears, belts, chuck, vibration, grinding noise",
            "electrical": "Motors, wiring, circuit breakers, power loss, drives, sparks",
            "hydraulic_pneumatic": "Oil leaks, valves, pressure drops, cylinders, compressed air",
            "coolant_lubrication": "Coolant pump, flow blockage, lubrication, overheating coolant",
            "control_plc": "CNC controller, PLC alarms, sensors, software, homing errors",
            "other": "Unclear, incomplete, or general non-specific report",
        },
    },
    "review_queue": {
        "type": "choice",
        "instructions": "Suggest the initial maintenance review queue (routing suggestion only).",
        "criteria": {
            "mechanical_team": "Mechanical technicians handling spindles, bearings, tooling",
            "electrical_team": "Electricians handling drives, motors, wiring, PLC alarms",
            "hydraulic_team": "Fluid-power technicians handling leaks, pumps, valves, coolant",
            "general_supervisor_triage": "Needs supervisor review because report is unclear/mixed",
        },
    },
}


class SarvamPrismService:
    """Calibrated probability classifier using Sarvam Prism (0 output tokens)."""

    def __init__(self, client: SarvamHTTPClient) -> None:
        self._client = client

    async def classify(self, text: str) -> PrismClassifyResponse:
        model = self._client.settings.sarvam_prism_model
        payload, latency_ms = await self._client.request_json(
            "POST",
            "/v2/systemone",
            json_body={"model": model, "state": text, "questions": _QUESTIONS},
            use_bearer_auth=True,
        )
        answers = payload.get("answers")
        if not isinstance(answers, dict):
            raise SarvamResponseError(
                "Sarvam Prism response missing 'answers'.",
                status_code=502,
                error_code="missing_prism_answers",
            )

        def _parse_choice(key: str) -> PrismQuestionResult:
            raw = answers.get(key)
            if not isinstance(raw, dict) or "choice" not in raw:
                raise SarvamResponseError(
                    f"Sarvam Prism missing classification for '{key}'.",
                    status_code=502,
                    error_code="missing_prism_choice",
                )
            probs = raw.get("probabilities") or {}
            return PrismQuestionResult(
                choice=str(raw["choice"]),
                confidence=float(raw.get("confidence", 0.0)),
                probabilities={str(k): round(float(v), 4) for k, v in probs.items()},
            )

        return PrismClassifyResponse(
            incident_type=_parse_choice("incident_type"),
            review_queue=_parse_choice("review_queue"),
            model=model,
            latency_ms=latency_ms,
        )

    async def classify_feedback(
        self, text: str
    ) -> tuple[PrismQuestionResult, PrismQuestionResult, PrismQuestionResult, float]:
        """Classify customer feedback sentiment, theme, and action signal (0 output tokens)."""
        model = self._client.settings.sarvam_prism_model
        questions = {
            "sentiment": {
                "type": "choice",
                "instructions": "Classify the customer's overall sentiment.",
                "criteria": {
                    "positive": "Satisfied, praising quality, speed, price, or trust",
                    "neutral": "Balanced, factual, or unclear sentiment",
                    "negative": "Complaint, defect, delay, frustration, or poor value",
                },
            },
            "topic": {
                "type": "choice",
                "instructions": "Classify the primary customer trend or issue topic.",
                "criteria": {
                    "quality_defect": "Defects, breakage, vibration, noise, tolerance, finish",
                    "delivery_speed": "Shipping delays, late delivery, fast dispatch, lead time",
                    "pricing_value": "Too expensive, price hike, value for money, discount",
                    "ethical_sustainability": (
                        "Eco-friendly, safety, ethical sourcing, recyclability"
                    ),
                    "packaging": "Damaged packaging, labeling, unboxing, protection",
                    "product_feature": "Design, usability, fit, compatibility, new feature demand",
                },
            },
            "action_signal": {
                "type": "choice",
                "instructions": "Suggest which manufacturing focus this feedback signals.",
                "criteria": {
                    "quality_review": "Check machine calibration, maintenance, or inspection",
                    "fulfillment_check": "Audit dispatch, inventory buffer, or logistics lead time",
                    "pricing_review": "Review margin, supplier cost, or packaging cost",
                    "growth_opportunity": "Trending demand or strength to highlight in marketing",
                    "monitor": "Log and watch for repeat mentions",
                },
            },
        }
        payload, latency_ms = await self._client.request_json(
            "POST",
            "/v2/systemone",
            json_body={"model": model, "state": text, "questions": questions},
            use_bearer_auth=True,
        )
        answers = payload.get("answers")
        if not isinstance(answers, dict):
            raise SarvamResponseError(
                "Sarvam Prism response missing 'answers'.",
                status_code=502,
                error_code="missing_prism_answers",
            )

        def _parse(key: str) -> PrismQuestionResult:
            raw = answers.get(key)
            if not isinstance(raw, dict) or "choice" not in raw:
                raise SarvamResponseError(
                    f"Sarvam Prism missing feedback classification for '{key}'.",
                    status_code=502,
                    error_code="missing_prism_choice",
                )
            probs = raw.get("probabilities") or {}
            return PrismQuestionResult(
                choice=str(raw["choice"]),
                confidence=float(raw.get("confidence", 0.0)),
                probabilities={str(k): round(float(v), 4) for k, v in probs.items()},
            )

        return _parse("sentiment"), _parse("topic"), _parse("action_signal"), latency_ms
