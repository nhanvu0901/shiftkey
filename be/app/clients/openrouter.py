"""All OpenRouter HTTP requests, retries and disk caching live here."""

import hashlib
import json
import tempfile
import time
from pathlib import Path

import requests

from app.core.config import Settings
from app.core.exceptions import AIError


BASE_URL = "https://openrouter.ai"
RETRY_STATUSES = {429, 500, 502, 503, 524, 529}


class OpenRouterClient:
    def __init__(self, settings: Settings):
        self.cache_mode = settings.cache_mode
        self.cache_dir = settings.cache_dir
        self.api_key = settings.api_key
        self.request_timeout = settings.request_timeout

    def post_json(self, path: str, body: dict) -> dict:
        digest = hashlib.sha256((path + json.dumps(body, sort_keys=True)).encode()).hexdigest()
        cache_file = self.cache_dir / f"{digest}.json"
        if self.cache_mode != "off" and cache_file.exists():
            try:
                cached = json.loads(cache_file.read_text())
                if not isinstance(cached, dict) or "error" in cached:
                    raise ValueError("Invalid cached response")
                return cached
            except (OSError, ValueError):
                raise AIError("The AI cache is unreadable. Remove the damaged cache file and run readwrite again.") from None
        if self.cache_mode == "readonly":
            raise AIError("No matching AI cache. Run readwrite with an API key once before using readonly.")
        if not self.api_key.strip():
            raise AIError("Set OPENROUTER_API_KEY in .env before running readwrite.")
        if self.cache_mode != "off":
            try:
                self.cache_dir.mkdir(parents=True, exist_ok=True)
                # Fail before a paid request if cache storage cannot be written.
                with tempfile.TemporaryFile(dir=self.cache_dir):
                    pass
            except OSError:
                raise AIError("Unable to write the AI cache. Check CACHE_DIR and directory permissions.") from None

        for attempt in range(4):
            try:
                response = requests.post(
                    BASE_URL + path, json=body,
                    headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                    timeout=self.request_timeout,
                )
            except requests.RequestException:
                raise AIError("Unable to reach OpenRouter. Check your connection and try again.") from None
            if response.status_code in RETRY_STATUSES and attempt < 3:
                time.sleep(2 ** (attempt + 1))
                continue
            if not 200 <= response.status_code < 300:
                raise AIError(f"OpenRouter returned HTTP {response.status_code}. Check your API key, credits and model settings.")
            break
        try:
            result = response.json()
        except ValueError:
            raise AIError("OpenRouter returned invalid JSON. Please try again.") from None
        if not isinstance(result, dict):
            # A malformed model payload becomes missing fields for the pipeline
            # to mark for review rather than aborting it.
            result = {}
        if "error" in result:
            raise AIError("OpenRouter returned an invalid response. Check your model settings and try again.")

        if self.cache_mode == "off":
            return result

        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            # Readers never see a partially written response.
            with tempfile.NamedTemporaryFile(mode="w", dir=self.cache_dir, suffix=".tmp", delete=False) as handle:
                temp_path = Path(handle.name)
                json.dump(result, handle)
            temp_path.replace(cache_file)
        except OSError:
            raise AIError("Unable to save the AI cache. Check permissions for CACHE_DIR.") from None
        return result
