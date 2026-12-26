# Sarvam AI Integration Specification

**Last Verified:** 2026-12-25 against `https://docs.sarvam.ai/`  
**Implementation Milestone:** Milestone 4

## Authentication & Errors
- Header: `api-subscription-key: <SARVAM_API_KEY>` (or `Authorization: Bearer <SARVAM_API_KEY>` on `/v2/chat/completions`)
- Key source: `SARVAM_API_KEY` environment variable (from https://indus.sarvam.ai/key-management)
- Standard error shape: `{"error": {"message": "...", "code": "...", "request_id": "..."}}`
- Never retry `400`, `402` (`insufficient_quota_error`), `403` (`invalid_api_key_error`), `413`, `422`.
- Back off exponentially on `429` / `503` honoring `Retry-After` if present.

## Product A — Saaras (`saaras:v4`) — Speech-to-Text
- Endpoint: `POST https://api.sarvam.ai/speech-to-text` (`multipart/form-data`, <= 30 s REST; Batch API for <= 2 hrs)
- Formats: `WAV`, `MP3`, `AAC`, `FLAC`, `OGG/Opus`, `M4A/MP4`, `AIFF`, `AMR`, `WMA`, `WebM`
- Languages: 23 (22 Indian languages + Global/Indian English); omit or `unknown` for auto-detect
- Modes: `transcribe`, `translate`, `verbatim`, `translit`, `codemix`
- Domain accuracy: `keyterms` (up to 50 factory/machine terms, sent as a **JSON array string** in multipart form data — verified live 2026-12-25)
- Response fields: `request_id`, `transcript`, `language_code`, `language_probability`, `diarized_transcript`

## Product B — Sarvam 105B (`sarvam-105b`) — Structured Extraction
- Recommended endpoint: `POST https://api.sarvam.ai/v2/chat/completions` (OpenAI-compatible; `/v1` is legacy)
- Context window: 128K tokens
- Structured outputs: `response_format` with `json_schema` or `json_object`
- Tool calling: `tools` / `tool_choice` only (legacy `functions` rejected)
- Critical gotcha (verified live 2026-12-25): On `/v2/chat/completions`, `sarvam-105b` may still emit reasoning tokens even with `reasoning_effort: null` or `"low"` — on a numeric shift-briefing prompt, it burned `1,023 / 1,024` reasoning tokens (`2,531.86ms`) and returned `content: None`. Using `sarvam-105b-conversations` for short spoken briefings produced `0` reasoning tokens, `57` completion tokens, and **`412.06ms`** latency (~6x faster, ~94% fewer output tokens).

## Product C — Bulbul (`bulbul:v4-flash`) — Text-to-Speech
- Endpoints: `POST https://api.sarvam.ai/text-to-speech`, `POST /text-to-speech/stream`, `wss://api.sarvam.ai/text-to-speech/ws`
- Required: `text` (<= 2,500 chars), `language_code` (BCP-47 across 11 languages: `hi-IN`, `en-IN`, `bn-IN`, `gu-IN`, `kn-IN`, `ml-IN`, `mr-IN`, `pa-IN`, `ta-IN`, `te-IN`, `od-IN`)
- Optional: `model="bulbul:v4-flash"`, `speaker` (default `shubh_enhi_ads`), `output_audio_codec` (`wav` default on REST; `opus` requires `8000/16000/24000/48000` Hz — rejects `22050`), `speech_sample_rate` (`22050` default), `pace` (`0.5`–`2.0`, default `1.0`)
- Response: JSON with `request_id` and `audios` (array of base64-encoded audio strings)
- Mandatory fallback: readable text confirmation if TTS fails or is muted.

## Product D — Sarvam Vision (`sarvam-vision-v1`) — Document AI
- Async job endpoints: `POST /doc-ai/v1/job/parse` (Markdown) and `POST /doc-ai/v1/job/extract` (inline JSON schema), poll `GET /doc-ai/v1/job/{job_id}/status`, fetch `GET /doc-ai/v1/job/{job_id}/results`
- Auth: `api-subscription-key`; file types `.pdf`, `.png`, `.jpg`, `.jpeg`, `.webp`, `.tiff` (`<= 20 MB`)
- Implemented & mock-tested; live PDF upload test pending real CNC manual file.

## Product E — EmbeddingGemma 2 (`embeddinggemma-2`) — Semantic Search
- Endpoint: `POST https://api.sarvam.ai/v2/embeddings` (OpenAI-compatible, `Authorization: Bearer`)
- Output: 768-dim unit-length float vectors (cosine similarity = dot product)
- Prompt prefixes: `"task: search result | query: <q>"` and `"title: <t> | text: <doc>"`
- Verified live 2026-12-26: `625.99ms–665.59ms`, matched `"spindle vibration problem"` → `CNC-04` (`0.8046`) over `HYD-PRESS-01` (`0.6642`). Keyword fallback when unavailable.

## Product F — Mayura (`mayura:v1`) — Operational Translation
- Endpoint: `POST https://api.sarvam.ai/translate` (`api-subscription-key`, max `1,000` chars)
- Modes: `formal`, `modern-colloquial`, `classic-colloquial`, `code-mixed` (`source_language_code="auto"` supported)
- Verified live 2026-12-26: Hindi `919.69ms` (`'Restart करने से पहले CNC-04 coolant pump check कर लीजिए।'`), Kannada `1429.66ms` (`'Restart ಮಾಡೋ ಮೊದಲು spindle lubrication check ಮಾಡಿ.'`).

## Product G — Sarvam Prism (`sarvam-prism`) — Operational Classification
- Endpoint: `POST https://api.sarvam.ai/v2/systemone` (`Authorization: Bearer`, `output_tokens: 0`)
- Returns normalized calibrated probabilities summing to `1.0` for `incident_type` and `review_queue`
- Verified live 2026-12-26: `166.01ms` (`mechanical` `92.3%`) and `319.47ms` (`hydraulic_pneumatic` `96.2%` → `hydraulic_team`).
- Safety boundary: routing aid only — never decides machine safety, urgency authorization, or hazardous work clearance.
