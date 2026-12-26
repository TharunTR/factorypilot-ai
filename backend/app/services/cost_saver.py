"""Content-hashed in-memory AI cache & real usage counter to avoid duplicate Sarvam API spend."""

import hashlib
import json
import threading
import time
from dataclasses import dataclass
from typing import Any

from app.schemas.domain import AIUsageSummary


@dataclass
class _CacheEntry:
    value: Any
    expires_at: float


class AICostSaver:
    """Thread-safe exact-match cache with TTL and honest API usage/savings counters."""

    def __init__(self, ttl_seconds: int = 3600, max_entries: int = 256) -> None:
        self._ttl_seconds = ttl_seconds
        self._max_entries = max_entries
        self._lock = threading.Lock()
        self._cache: dict[str, _CacheEntry] = {}
        self._live_calls: dict[str, int] = {
            "saaras": 0,
            "sarvam-105b": 0,
            "bulbul": 0,
            "sarvam-vision": 0,
            "embeddinggemma-2": 0,
            "mayura": 0,
            "sarvam-prism": 0,
        }
        self._cache_hits: dict[str, int] = {
            "saaras": 0,
            "sarvam-105b": 0,
            "bulbul": 0,
            "sarvam-vision": 0,
            "embeddinggemma-2": 0,
            "mayura": 0,
            "sarvam-prism": 0,
        }
        self._failed_calls: dict[str, int] = {
            "saaras": 0,
            "sarvam-105b": 0,
            "bulbul": 0,
            "sarvam-vision": 0,
            "embeddinggemma-2": 0,
            "mayura": 0,
            "sarvam-prism": 0,
        }
        self._tts_chars_saved = 0
        self._llm_chars_saved = 0
        self._stt_bytes_saved = 0
        self._duplicate_submissions_prevented = 0

    @staticmethod
    def hash_key(namespace: str, payload: Any) -> str:
        raw = (
            payload
            if isinstance(payload, bytes)
            else json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
        )
        digest = hashlib.sha256(raw).hexdigest()
        return f"{namespace}:{digest}"

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                return None
            if entry.expires_at < now:
                self._cache.pop(key, None)
                return None
            return entry.value

    def set(self, key: str, value: Any) -> None:
        now = time.monotonic()
        with self._lock:
            if len(self._cache) >= self._max_entries:
                expired = [k for k, v in self._cache.items() if v.expires_at < now]
                for k in expired:
                    self._cache.pop(k, None)
                if len(self._cache) >= self._max_entries:
                    oldest_key = next(iter(self._cache))
                    self._cache.pop(oldest_key, None)
            self._cache[key] = _CacheEntry(value=value, expires_at=now + self._ttl_seconds)

    def record_live_call(self, product: str) -> None:
        with self._lock:
            self._live_calls[product] = self._live_calls.get(product, 0) + 1

    def record_failure(self, product: str) -> None:
        with self._lock:
            self._failed_calls[product] = self._failed_calls.get(product, 0) + 1

    def record_cache_hit(self, product: str, saved_units: int = 0) -> None:
        with self._lock:
            self._cache_hits[product] = self._cache_hits.get(product, 0) + 1
            if product == "bulbul":
                self._tts_chars_saved += saved_units
            elif product == "sarvam-105b":
                self._llm_chars_saved += saved_units
            elif product == "saaras":
                self._stt_bytes_saved += saved_units

    def record_duplicate_prevented(self) -> None:
        with self._lock:
            self._duplicate_submissions_prevented += 1

    def summary(self) -> AIUsageSummary:
        with self._lock:
            total_live = sum(self._live_calls.values())
            total_hits = sum(self._cache_hits.values())
            denom = total_live + total_hits
            hit_rate = round((total_hits / denom) * 100, 1) if denom > 0 else 0.0
            return AIUsageSummary(
                live_calls=dict(self._live_calls),
                cache_hits=dict(self._cache_hits),
                failed_calls=dict(self._failed_calls),
                total_live_calls=total_live,
                total_cache_hits=total_hits,
                cache_hit_rate_percent=hit_rate,
                tts_characters_saved_by_cache=self._tts_chars_saved,
                llm_input_chars_saved_by_cache=self._llm_chars_saved,
                stt_bytes_saved_by_cache=self._stt_bytes_saved,
                duplicate_submissions_prevented=self._duplicate_submissions_prevented,
                cache_entries=len(self._cache),
            )
