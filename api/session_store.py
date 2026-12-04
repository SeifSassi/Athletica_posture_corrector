import json
import os
import urllib.error
import urllib.request
import uuid
from typing import Any, Dict, Optional


class SessionStore:
    def __init__(self) -> None:
        self.start_url = os.getenv("SESSION_BACKEND_START_URL", "").strip()
        self.stop_url = os.getenv("SESSION_BACKEND_STOP_URL", "")
        self.auth_token = os.getenv("SESSION_BACKEND_AUTH_TOKEN", "").strip()
        self.timeout_seconds = float(os.getenv("SESSION_BACKEND_TIMEOUT", "8"))

    def create_session(self, payload: Dict[str, Any]) -> str:
        # Default behavior is local-only session creation.
        # Configure SESSION_BACKEND_START_URL explicitly to use an external backend.
        if not self.start_url:
            return str(uuid.uuid4())

        response = self._post_json(self.start_url, payload)
        session_id = self._extract_session_id(response)
        if not session_id:
            raise RuntimeError(
                f"Backend start API did not return a session id. Response: {response}"
            )
        return session_id

    def stop_session(self, session_id: str, final_stats: Dict[str, Any]) -> bool:
        if not self.stop_url:
            return True

        payload = {
            "session_id": session_id,
            "final_stats": final_stats,
        }
        self._post_json(self.stop_url, payload)
        return True

    def _post_json(self, url: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if self.auth_token:
            headers["Authorization"] = f"Bearer {self.auth_token}"

        request = urllib.request.Request(
            url,
            data=body,
            headers=headers,
            method="POST",
        )

        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                raw = response.read().decode("utf-8")
                if not raw.strip():
                    return {}
                return json.loads(raw)
        except urllib.error.HTTPError as exc:
            details = self._read_error_payload(exc)
            raise RuntimeError(
                f"Backend API HTTP {exc.code} for {url}: {details or exc.reason}"
            ) from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Backend API unreachable ({url}): {exc}") from exc
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Backend API returned invalid JSON for {url}") from exc

    @staticmethod
    def _extract_session_id(payload: Dict[str, Any]) -> str:
        candidates = [
            payload.get("sessionId"),
            payload.get("session_id"),
            payload.get("id"),
        ]
        for value in candidates:
            if value is not None and str(value).strip():
                return str(value).strip()
        return ""

    @staticmethod
    def _read_error_payload(exc: urllib.error.HTTPError) -> Optional[str]:
        try:
            raw = exc.read().decode("utf-8")
            return raw.strip()
        except Exception:
            return None
