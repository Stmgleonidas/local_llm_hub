const appState = {
  activeSlot: "test1",
  activeConversationId: null,
  conversations: [],
  isSending: false
};

const slotSelectEl = document.getElementById("slot-select");
const newChatBtnEl = document.getElementById("new-chat-btn");
const conversationListEl = document.getElementById("conversation-list");
const activeSlotBadgeEl = document.getElementById("active-slot-badge");
const statusTextEl = document.getElementById("status-text");
const errorBannerEl = document.getElementById("error-banner");
const messagesEl = document.getElementById("messages");
const chatFormEl = document.getElementById("chat-form");
const promptInputEl = document.getElementById("prompt-input");
const sendBtnEl = document.getElementById("send-btn");

function setStatus(text) {
  statusTextEl.textContent = text;
}

function showError(message) {
  errorBannerEl.textContent = message;
  errorBannerEl.classList.remove("hidden");
}

function clearError() {
  errorBannerEl.textContent = "";
  errorBannerEl.classList.add("hidden");
}

function setBusyState(busy) {
  appState.isSending = busy;
  promptInputEl.disabled = busy;
  sendBtnEl.disabled = busy;
  newChatBtnEl.disabled = busy;
  slotSelectEl.disabled = busy;
  setStatus(busy ? "EXEC // WAITING_OLLAMA" : "IDLE");
}

function syncSlotIndicator() {
  activeSlotBadgeEl.textContent = `SLOT // ${appState.activeSlot}`;
}

function renderMessages(messageList) {
  messagesEl.innerHTML = "";

  for (const msg of messageList) {
    const cardEl = document.createElement("div");
    cardEl.className = `message ${msg.role}`;

    const roleEl = document.createElement("div");
    roleEl.className = "message-role";
    roleEl.textContent = msg.role;

    const bodyEl = document.createElement("div");
    bodyEl.textContent = msg.content;

    cardEl.appendChild(roleEl);
    cardEl.appendChild(bodyEl);
    messagesEl.appendChild(cardEl);
  }

  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function appendMessage(role, content) {
  const cardEl = document.createElement("div");
  cardEl.className = `message ${role}`;

  const roleEl = document.createElement("div");
  roleEl.className = "message-role";
  roleEl.textContent = role;

  const bodyEl = document.createElement("div");
  bodyEl.textContent = content;

  cardEl.appendChild(roleEl);
  cardEl.appendChild(bodyEl);
  messagesEl.appendChild(cardEl);
  messagesEl.scrollTop = messagesEl.scrollHeight;
}

function renderConversationList() {
  conversationListEl.innerHTML = "";

  for (const item of appState.conversations) {
    const liEl = document.createElement("li");
    liEl.className = "conversation-item";
    if (item.id === appState.activeConversationId) {
      liEl.classList.add("active");
    }

    const titleEl = document.createElement("span");
    titleEl.textContent = item.title || `thread_${item.id}`;
    titleEl.addEventListener("click", () => {
      if (!appState.isSending) {
        selectConversation(item.id);
      }
    });

    const deleteBtnEl = document.createElement("button");
    deleteBtnEl.type = "button";
    deleteBtnEl.className = "conversation-delete";
    deleteBtnEl.textContent = "x";
    deleteBtnEl.title = "Delete thread";
    deleteBtnEl.addEventListener("click", (event) => {
      event.stopPropagation();
      if (!appState.isSending) {
        deleteConversation(item.id);
      }
    });

    liEl.appendChild(titleEl);
    liEl.appendChild(deleteBtnEl);
    conversationListEl.appendChild(liEl);
  }
}

async function parseErrorResponse(response) {
  try {
    const data = await response.json();
    if (typeof data.detail === "string") {
      return data.detail;
    }
    if (typeof data.error === "string") {
      return data.error;
    }
    if (typeof data.message === "string") {
      return data.message;
    }
  } catch {
    // Fall back to HTTP status text if body is not JSON
  }
  return `HTTP ${response.status}: ${response.statusText}`;
}

async function loadSlots() {
  clearError();
  const response = await fetch("/api/slots");
  if (!response.ok) {
    throw new Error(await parseErrorResponse(response));
  }

  const data = await response.json();
  const slotNames = Array.isArray(data)
    ? data.map((s) => (typeof s === "string" ? s : s.name || s.slot)).filter(Boolean)
    : Array.isArray(data.slots)
      ? data.slots.map((s) => (typeof s === "string" ? s : s.name || s.slot)).filter(Boolean)
      : Object.keys(data);

  if (slotNames.length > 0) {
    slotSelectEl.innerHTML = "";
    for (const name of slotNames) {
      const optionEl = document.createElement("option");
      optionEl.value = name;
      optionEl.textContent = name;
      slotSelectEl.appendChild(optionEl);
    }

    if (!slotNames.includes(appState.activeSlot)) {
      appState.activeSlot = slotNames[0];
    }
    slotSelectEl.value = appState.activeSlot;
  }

  syncSlotIndicator();
}

async function loadConversations() {
  const query = encodeURIComponent(appState.activeSlot);
  const response = await fetch(`/api/conversations?slot=${query}`);
  if (!response.ok) {
    throw new Error(await parseErrorResponse(response));
  }

  const data = await response.json();
  appState.conversations = Array.isArray(data)
    ? data
    : Array.isArray(data.conversations)
      ? data.conversations
      : [];

  renderConversationList();
}

async function selectConversation(conversationId) {
  clearError();
  setStatus("LOADING_THREAD");

  try {
    const response = await fetch(`/api/conversations/${encodeURIComponent(conversationId)}`);
    if (!response.ok) {
      throw new Error(await parseErrorResponse(response));
    }

    const data = await response.json();
    appState.activeConversationId = data.id ?? conversationId;
    if (data.slot) {
      appState.activeSlot = data.slot;
      slotSelectEl.value = appState.activeSlot;
      syncSlotIndicator();
    }

    const threadMessages = Array.isArray(data.messages) ? data.messages : [];
    renderMessages(threadMessages);
    renderConversationList();
    setStatus("IDLE");
  } catch (err) {
    setStatus("ERROR");
    showError(err.message || "Failed to load conversation.");
  }
}

async function deleteConversation(conversationId) {
  clearError();
  setStatus("DELETING_THREAD");

  try {
    const response = await fetch(`/api/conversations/${encodeURIComponent(conversationId)}`, {
      method: "DELETE"
    });
    if (!response.ok) {
      throw new Error(await parseErrorResponse(response));
    }

    if (appState.activeConversationId === conversationId) {
      startNewThread();
    }
    await loadConversations();
    setStatus("IDLE");
  } catch (err) {
    setStatus("ERROR");
    showError(err.message || "Failed to delete conversation.");
  }
}

function startNewThread() {
  clearError();
  appState.activeConversationId = null;
  renderMessages([]);
  renderConversationList();
  promptInputEl.focus();
  setStatus("IDLE");
}

async function handleChatSubmit(event) {
  event.preventDefault();
  if (appState.isSending) {
    return;
  }

  const promptText = promptInputEl.value.trim();
  if (!promptText) {
    return;
  }

  clearError();
  setBusyState(true);
  appendMessage("user", promptText);
  promptInputEl.value = "";

  const payload = {
    conversation_id: appState.activeConversationId,
    slot: appState.activeSlot,
    message: promptText,
    stream: false
  };

  try {
    const response = await fetch("/api/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify(payload)
    });

    if (!response.ok) {
      throw new Error(await parseErrorResponse(response));
    }

    const data = await response.json();
    if (data.conversation_id !== undefined && data.conversation_id !== null) {
      appState.activeConversationId = data.conversation_id;
    }

    const replyText =
      data.reply?.content ??
      data.response ??
      data.message?.content ??
      (typeof data.reply === "string" ? data.reply : "");

    if (replyText) {
      appendMessage("assistant", replyText);
    }

    await loadConversations();
    setBusyState(false);
  } catch (err) {
    setBusyState(false);
    setStatus("ERROR");
    showError(err.message || "Request failed.");
  }
}

slotSelectEl.addEventListener("change", async (event) => {
  appState.activeSlot = event.target.value;
  appState.activeConversationId = null;
  syncSlotIndicator();
  renderMessages([]);
  clearError();

  try {
    await loadConversations();
  } catch (err) {
    showError(err.message || "Failed to load conversations for slot.");
  }
});

newChatBtnEl.addEventListener("click", () => {
  startNewThread();
});

promptInputEl.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    chatFormEl.requestSubmit();
  }
});

chatFormEl.addEventListener("submit", handleChatSubmit);

async function initApp() {
  setStatus("INIT");
  try {
    await loadSlots();
    await loadConversations();
    setStatus("IDLE");
  } catch (err) {
    setStatus("ERROR");
    showError(err.message || "Failed to initialize UI.");
  }
}

initApp();