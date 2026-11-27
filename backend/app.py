import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.client import OllamaClientError, chatOnce
from backend.config import SlotConfig, getSlot, loadSlots
from backend.database import (
    addMessage,
    createConversation,
    deleteConversation,
    getConversation,
    getMessages,
    initDb,
    listConversations,
)


PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
MAX_MESSAGE_CHARS = 16000

app = FastAPI(title="Local LLM Hub")

if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


class ChatRequest(BaseModel):
    conversationId: str | None = Field(default=None, alias="conversation_id")
    slot: str
    message: str
    stream: bool = False

    model_config = {
        "populate_by_name": True,
    }


def errorJson(message: str, errorCode: str, statusCode: int) -> JSONResponse:
    return JSONResponse(
        status_code=statusCode,
        content={"error": message, "code": errorCode},
    )


def getKeepAliveSetting() -> str | int | None:
    rawKeepAlive = os.getenv("OLLAMA_KEEP_ALIVE")
    if not rawKeepAlive:
        return None
    cleaned = rawKeepAlive.strip()
    if cleaned.isdigit():
        return int(cleaned)
    return cleaned


@app.on_event("startup")
def onStartup() -> None:
    initDb()
    loadSlots()


@app.get("/")
def serveIndex() -> FileResponse:
    indexPath = FRONTEND_DIR / "index.html"
    if not indexPath.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html not found.")
    return FileResponse(indexPath)


@app.get("/api/slots")
def apiGetSlots() -> dict[str, Any]:
    try:
        slots = loadSlots()
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    slotList = [
        {
            "name": slot.name,
            "label": slot.label,
            "model": slot.model,
        }
        for slot in slots.values()
    ]
    return {"slots": slotList}


@app.get("/api/conversations")
def apiListConversations(slot: str | None = Query(default=None)) -> dict[str, Any]:
    if slot:
        try:
            getSlot(slot)
        except KeyError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    conversations = listConversations(slotName=slot)
    return {"conversations": conversations}


@app.get("/api/conversations/{conversationId}")
def apiGetConversation(conversationId: str) -> dict[str, Any]:
    conv = getConversation(conversationId)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")

    messages = getMessages(conversationId)
    return {
        "id": conv["id"],
        "slot": conv["slot"],
        "title": conv["title"],
        "createdAt": conv["createdAt"],
        "updatedAt": conv["updatedAt"],
        "messages": messages,
    }


@app.delete("/api/conversations/{conversationId}")
def apiDeleteConversation(conversationId: str) -> dict[str, Any]:
    deleted = deleteConversation(conversationId)
    if not deleted:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True, "id": conversationId}


def assemblePromptMessages(slotConfig: SlotConfig, priorMessages: list[dict[str, Any]]) -> list[dict[str, str]]:
    assembled: list[dict[str, str]] = []
    if slotConfig.systemPrompt:
        assembled.append({"role": "system", "content": slotConfig.systemPrompt})

    for msg in priorMessages:
        role = msg.get("role")
        content = msg.get("content")
        if role in ("system", "user", "assistant") and isinstance(content, str):
            assembled.append({"role": role, "content": content})

    return assembled


@app.post("/api/chat")
def apiChat(req: ChatRequest) -> Any:
    cleanedMessage = req.message.strip()
    if not cleanedMessage:
        return errorJson("Message cannot be empty.", "EMPTY_MESSAGE", 400)
    if len(cleanedMessage) > MAX_MESSAGE_CHARS:
        return errorJson(
            f"Message exceeds maximum length of {MAX_MESSAGE_CHARS} characters.",
            "MESSAGE_TOO_LONG",
            400,
        )

    try:
        slotConfig = getSlot(req.slot)
    except KeyError:
        return errorJson(f"Unknown slot '{req.slot}'.", "INVALID_SLOT", 400)
    except (FileNotFoundError, ValueError) as exc:
        return errorJson(str(exc), "CONFIG_ERROR", 500)

    if req.conversationId:
        conv = getConversation(req.conversationId)
        if not conv:
            return errorJson("Conversation not found.", "CONVERSATION_NOT_FOUND", 404)
        if conv["slot"] != slotConfig.name:
            return errorJson(
                f"Conversation belongs to slot '{conv['slot']}', not '{slotConfig.name}'.",
                "SLOT_MISMATCH",
                400,
            )
        conversationId = conv["id"]
    else:
        created = createConversation(slotName=slotConfig.name)
        conversationId = created["id"]

    addMessage(conversationId=conversationId, role="user", content=cleanedMessage)

    historyRows = getMessages(conversationId)
    ollamaMessages = assemblePromptMessages(slotConfig, historyRows)

    try:
        replyText = chatOnce(
            modelName=slotConfig.model,
            messages=ollamaMessages,
            options=slotConfig.options,
            keepAlive=getKeepAliveSetting(),
        )
    except OllamaClientError as exc:
        return errorJson(exc.message, exc.errorCode, exc.statusCode)

    savedReply = addMessage(
        conversationId=conversationId,
        role="assistant",
        content=replyText,
        autoTitleFromUser=False,
    )

    return {
        "conversation_id": conversationId,
        "conversationId": conversationId,
        "slot": slotConfig.name,
        "reply": {
            "id": savedReply["id"],
            "role": "assistant",
            "content": replyText,
        },
    }