"""HTTP calls from Streamlit to FastAPI."""
import requests


class BackendError(Exception):
    pass


class BackendClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.strip().rstrip("/")

    def calendar(self) -> list[dict]:
        data = self._request("POST", "/api/calendar/load_event")
        if not isinstance(data, list):
            raise BackendError("The backend returned an unexpected calendar response.")
        return data

    def review(self, notifications: list[dict], cache_mode: str) -> dict:
        data = self._request(
            "POST", "/api/review", timeout=900,
            json={"notifications": notifications}, params={"cache_mode": cache_mode},
        )
        if not isinstance(data, dict) or not isinstance(data.get("matches"), list):
            raise BackendError("The backend returned an unexpected review response.")
        return data

    def check_draft(self, text: str, cache_mode: str, notifications: list[dict] | None = None) -> dict:
        payload = {"text": text}
        if notifications is not None:
            payload["notifications"] = notifications
        data = self._request(
            "POST", "/api/review/draft/check", timeout=900,
            json=payload, params={"cache_mode": cache_mode},
        )
        if not isinstance(data, dict) or "facts_ok" not in data:
            raise BackendError("The backend returned an unexpected draft check response.")
        return data

    def _request(self, method: str, path: str, timeout: int = 15, **kwargs):
        try:
            response = requests.request(
                method, self.base_url + path, timeout=(5, timeout), **kwargs,
            )
        except requests.Timeout:
            raise BackendError("The backend took too long. Wait for it to finish before trying again.") from None
        except requests.RequestException:
            raise BackendError("Cannot connect to FastAPI. Start the backend and check its URL.") from None
        try:
            data = response.json()
        except ValueError:
            raise BackendError("The backend returned an unreadable response. Check its URL and logs.") from None
        if not response.ok:
            detail = data.get("detail", f"Backend request failed (HTTP {response.status_code}).") if isinstance(data, dict) else "Backend request failed."
            if isinstance(detail, str):
                if "No matching AI cache" in detail:
                    detail = "No saved analysis is available. Select Analyze notifications to create it."
                elif "Set OPENROUTER_API_KEY" in detail:
                    detail = "Add OPENROUTER_API_KEY to the project's .env file, restart the backend, then try again."
            if isinstance(detail, list):
                detail = "; ".join(
                    f"{'.'.join(str(part) for part in item.get('loc', []))}: {item.get('msg', 'Invalid value')}"
                    for item in detail if isinstance(item, dict)
                )
            raise BackendError(str(detail))
        return data
