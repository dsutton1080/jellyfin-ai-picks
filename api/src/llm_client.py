from __future__ import annotations

import httpx


class LLMClient:
    """Thin OpenAI-compatible chat completions client (works with llama.cpp / llama-swap)."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        *,
        timeout: float = 180.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            timeout=timeout,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> "LLMClient":
        return self

    async def __aexit__(self, *_exc) -> None:
        await self.aclose()

    async def ping(self) -> bool:
        try:
            r = await self._client.get("/models", timeout=5.0)
            return r.status_code == 200
        except httpx.HTTPError:
            return False

    async def chat_json(
        self,
        system: str,
        user: str,
        *,
        temperature: float = 0.7,
        max_tokens: int = 4096,
    ) -> str:
        """Send a chat completion, asking the server for JSON output. Returns the raw content string."""
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        r = await self._client.post("/chat/completions", json=payload)
        r.raise_for_status()
        body = r.json()
        return body["choices"][0]["message"]["content"]
