"""Live CLI smoke test for Sarvam AI APIs (Saaras v4, Sarvam 105B, Bulbul v4-flash).

Usage (from repo root):
    backend/.venv/Scripts/python.exe scripts/test_sarvam_api.py
    backend/.venv/Scripts/python.exe scripts/test_sarvam_api.py --audio sample.wav

Never prints SARVAM_API_KEY. Reads configuration from .env or environment variables.
"""

import argparse
import asyncio
import base64
import mimetypes
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.integrations.sarvam import (  # noqa: E402
    BulbulTTSService,
    SaarasSTTService,
    SarvamHTTPClient,
    SarvamLLMService,
)
from app.integrations.sarvam.errors import SarvamError  # noqa: E402
from app.schemas.ai import SpeakRequest  # noqa: E402


async def main() -> int:
    parser = argparse.ArgumentParser(description="Verify Sarvam AI API connectivity.")
    parser.add_argument("--audio", type=Path, default=None, help="Optional <=30s audio for Saaras")
    parser.add_argument("--save-tts", type=Path, default=None, help="Optional output .wav path")
    args = parser.parse_args()

    settings = get_settings()
    if not settings.sarvam_configured:
        print("ERROR: SARVAM_API_KEY is not set.")
        print("Copy .env.example to .env and add your key from https://indus.sarvam.ai/key-management")
        return 1

    client = SarvamHTTPClient(settings=settings)
    failures = 0

    print(f"Testing Sarvam AI at {settings.sarvam_base_url} (key loaded, hidden)")

    # 1. Sarvam 105B
    llm = SarvamLLMService(client)
    try:
        extraction, req_id, latency_ms = await llm.extract_breakdown(
            report_text="CNC-04 spindle is overheating and stopped during Shift A.",
            known_machines=["CNC-04", "VMC-02", "LATHE-01"],
            language_hint="en-IN",
        )
        print(
            f"[PASS] {settings.sarvam_llm_model} ({latency_ms}ms, req={req_id}): "
            f"{extraction.model_dump_json()}"
        )
    except SarvamError as exc:
        failures += 1
        print(
            f"[FAIL] {settings.sarvam_llm_model}: "
            f"{exc.error_code or exc.status_code} {exc.message}"
        )

    # 2. Bulbul v4-flash
    tts = BulbulTTSService(client)
    tts_res = await tts.synthesize(
        SpeakRequest(
            text="FactoryPilot AI report received for CNC 04.",
            language_code="en-IN",
            output_audio_codec="wav",
        )
    )
    if not tts_res.fallback_used and tts_res.audio_base64:
        print(
            f"[PASS] {settings.sarvam_tts_model} "
            f"({tts_res.latency_ms}ms, req={tts_res.request_id}): "
            f"{len(tts_res.audio_base64)} base64 chars"
        )
        if args.save_tts:
            args.save_tts.write_bytes(base64.b64decode(tts_res.audio_base64))
            print(f"       Saved audio to {args.save_tts}")
    else:
        failures += 1
        print(f"[FAIL] {settings.sarvam_tts_model}: {tts_res.fallback_reason}")

    # 3. Saaras v4 (optional audio clip)
    if args.audio is not None:
        if not args.audio.is_file():
            failures += 1
            print(f"[FAIL] Audio file not found: {args.audio}")
        else:
            stt = SaarasSTTService(client)
            content_type = mimetypes.guess_type(args.audio.name)[0] or "application/octet-stream"
            try:
                res = await stt.transcribe(
                    file_bytes=args.audio.read_bytes(),
                    filename=args.audio.name,
                    content_type=content_type,
                    mode="codemix",
                    keyterms=["CNC-04", "spindle", "coolant", "PLC"],
                )
                print(
                    f"[PASS] {settings.sarvam_stt_model} "
                    f"({res.latency_ms}ms, req={res.request_id}, "
                    f"lang={res.language_code}): {res.transcript!r}"
                )
            except SarvamError as exc:
                failures += 1
                print(
                    f"[FAIL] {settings.sarvam_stt_model}: "
                    f"{exc.error_code or exc.status_code} {exc.message}"
                )
    else:
        print(f"[SKIP] {settings.sarvam_stt_model}: pass --audio <file.wav> to test live STT.")

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
