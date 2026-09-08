from __future__ import annotations

import httpx

LINE_PUSH_URL = "https://api.line.me/v2/bot/message/push"


class LineNotifier:
    def __init__(
        self,
        channel_access_token: str,
        user_id: str,
        client: httpx.Client | None = None,
    ) -> None:
        if not channel_access_token or not user_id:
            raise ValueError("LINE_CHANNEL_ACCESS_TOKEN 與 LINE_USER_ID 都必須設定")
        self.channel_access_token = channel_access_token
        self.user_id = user_id
        self._client = client

    def send(self, text: str) -> None:
        client = self._client or httpx.Client(timeout=20.0)
        owns_client = self._client is None
        try:
            response = client.post(
                LINE_PUSH_URL,
                headers={
                    "Authorization": f"Bearer {self.channel_access_token}",
                    "Content-Type": "application/json",
                },
                json={
                    "to": self.user_id,
                    "messages": [{"type": "text", "text": text}],
                },
            )
            response.raise_for_status()
        finally:
            if owns_client:
                client.close()
