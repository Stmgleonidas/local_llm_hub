from collections.abc import Iterator
import json
import os
from typing import Any
from urllib import error, request


DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
DEFAULT_TIMEOUT_SEC = 120.0


class OllamaClientError(Exception):
    def __init__(self, message: str, errorCode: str = "OLLAMA_ERROR", statusCode: int = 502):
        super().__init__(message)
        self.message = message
        self.errorCode = errorCode
        self.statusCode = statusCode


class OllamaUnavailableError(OllamaClientError):
    def __init__(self, message: str = "Ollama service is unreachable."):
        super().__init__(message=message, errorCode="OLLAMA_UNAVAILABLE", statusCode=503)


class OllamaTimeoutError(OllamaClientError):
    def __init__(self, message: str = "Ollama request timed out."):
        super().__init__(message=message, errorCode="OLLAMA_TIMEOUT", statusCode=504)


def getOllamaHost(hostOverride: str | None = None) -> str:
    rawHost = hostOverride or os.getenv("OLLAMA_HOST") or DEFAULT_OLLAMA_HOST
    return rawHost.rstrip("/")


def buildChatPayload(
    modelName: str,
    messages: list[dict[str, str]],
    options: dict[str, Any] | None = None,
    stream: bool = False,
    keepAlive: str | int | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": modelName,
        "messages": messages,
        "stream": stream,
    }
    if options:
        payload["options"] = options
    if keepAlive is not None:
        payload["keep_alive"] = keepAlive
    return payload


def chatOnce(
    modelName: str,
    messages: list[dict[str, str]],
    options: dict[str, Any] | None = None,
    keepAlive: str | int | None = None,
    hostOverride: str | None = None,
    timeoutSec: float = DEFAULT_TIMEOUT_SEC,
) -> str:
    url = f"{getOllamaHost(hostOverride)}/api/chat"
    payload = buildChatPayload(
        modelName=modelName,
        messages=messages,
        options=options,
        stream=False,
        keepAlive=keepAlive,
    )
    bodyBytes = json.dumps(payload).encode("utf-8")

    req = request.Request(
        url=url,
        data=bodyBytes,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with request.urlopen(req, timeout=timeoutSec) as resp:
            rawBody = resp.read().decode("utf-8")
    except error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise OllamaTimeoutError() from exc
        raise OllamaUnavailableError(f"Cannot connect to Ollama at {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise OllamaTimeoutError() from exc

    try:
        parsed = json.loads(rawBody)
    except json.JSONDecodeError as exc:
        raise OllamaClientError("Invalid JSON response from Ollama.") from exc

    if isinstance(parsed, dict) and parsed.get("error"):
        raise OllamaClientError(f"Ollama error: {parsed['error']}")

    messageObj = parsed.get("message") if isinstance(parsed, dict) else None
    content = messageObj.get("content") if isinstance(messageObj, dict) else None

    if not isinstance(content, str):
        raise OllamaClientError("Ollama response missing assistant message content.")

    return content


def streamChat(
    modelName: str,
    messages: list[dict[str, str]],
    options: dict[str, Any] | None = None,
    keepAlive: str | int | None = None,
    hostOverride: str | None = None,
    timeoutSec: float = DEFAULT_TIMEOUT_SEC,
) -> Iterator[str]:
    url = f"{getOllamaHost(hostOverride)}/api/chat"
    payload = buildChatPayload(
        modelName=modelName,
        messages=messages,
        options=options,
        stream=True,
        keepAlive=keepAlive,
    )
    bodyBytes = json.dumps(payload).encode("utf-8")

    req = request.Request(
        url=url,
        data=bodyBytes,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        resp = request.urlopen(req, timeout=timeoutSec)
    except error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise OllamaTimeoutError() from exc
        raise OllamaUnavailableError(f"Cannot connect to Ollama at {url}: {exc.reason}") from exc
    except TimeoutError as exc:
        raise OllamaTimeoutError() from exc

    with resp:
        while True:
            try:
                rawLine = resp.readline()
            except TimeoutError as exc:
                raise OllamaTimeoutError("Ollama stream timed out while generating.") from exc
            except OSError as exc:
                raise OllamaClientError(f"Stream read failed: {exc}") from exc

            if not rawLine:
                break

            lineText = rawLine.decode("utf-8").strip()
            if not lineText:
                continue

            try:
                chunk = json.loads(lineText)
            except json.JSONDecodeError as exc:
                raise OllamaClientError("Malformed JSON chunk in Ollama stream.") from exc

            if not isinstance(chunk, dict):
                continue

            if chunk.get("error"):
                raise OllamaClientError(f"Ollama stream error: {chunk['error']}")

            msgObj = chunk.get("message")
            if isinstance(msgObj, dict):
                delta = msgObj.get("content")
                if isinstance(delta, str) and delta:
                    yield delta

            if chunk.get("done") is True:
                break