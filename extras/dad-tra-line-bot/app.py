from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    ApiClient,
    Configuration,
    MessagingApi,
    PushMessageRequest,
    ReplyMessageRequest,
    TextMessage,
)
from linebot.v3.webhook import WebhookParser
from linebot.v3.webhooks import (
    FollowEvent,
    MessageEvent,
    PostbackEvent,
    TextMessageContent,
)

from bot.config import get_settings
from bot.handlers import handle_follow, handle_postback, handle_text
from bot.line_adapter import to_line_messages

load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("dad-tra-bot")

app = FastAPI(title="爸的火車助手", docs_url=None, redoc_url=None)


def _messaging_api() -> MessagingApi | None:
    settings = get_settings()
    if not settings.line_channel_access_token:
        return None
    return MessagingApi(
        ApiClient(Configuration(access_token=settings.line_channel_access_token))
    )


def _parse_events(body: str, signature: str):
    settings = get_settings()
    secret = settings.line_channel_secret or "local-dev-secret"
    parser = WebhookParser(
        secret,
        skip_signature_verification=lambda: settings.skip_signature,
    )
    return parser.parse(body, signature or "dev")


@app.get("/", response_class=PlainTextResponse)
def root() -> str:
    return "爸的火車助手 webhook 運作中。請把 LINE Webhook URL 設成 /callback"


@app.get("/health", response_class=PlainTextResponse)
def health() -> str:
    return "ok"


@app.post("/callback")
async def callback(request: Request) -> PlainTextResponse:
    body = (await request.body()).decode("utf-8")
    signature = request.headers.get("X-Line-Signature", "")
    try:
        events = _parse_events(body, signature)
    except InvalidSignatureError as exc:
        logger.warning("Invalid LINE signature")
        raise HTTPException(status_code=400, detail="Invalid signature") from exc

    api = _messaging_api()
    if api is None:
        raise HTTPException(status_code=500, detail="尚未設定 LINE_CHANNEL_ACCESS_TOKEN")

    settings = get_settings()
    for event in events:
        result = None
        user_id = getattr(getattr(event, "source", None), "user_id", "") or ""
        if isinstance(event, FollowEvent):
            result = handle_follow()
        elif isinstance(event, PostbackEvent):
            params = {}
            if event.postback.params:
                params = {
                    key: value
                    for key, value in event.postback.params.items()
                    if isinstance(value, str)
                }
            result = handle_postback(user_id, event.postback.data or "", params=params)
        elif isinstance(event, MessageEvent) and isinstance(event.message, TextMessageContent):
            result = handle_text(user_id, event.message.text)

        if result is None:
            continue
        reply_token = getattr(event, "reply_token", None)
        if reply_token and result.messages:
            api.reply_message(
                ReplyMessageRequest(
                    reply_token=reply_token,
                    messages=to_line_messages(result.messages),
                )
            )
        if result.push_to_son and settings.line_son_user_id:
            api.push_message(
                PushMessageRequest(
                    to=settings.line_son_user_id,
                    messages=[TextMessage(text=result.push_to_son)],
                )
            )
    return PlainTextResponse("OK")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=int(os.getenv("PORT", "8000")),
        reload=True,
    )
