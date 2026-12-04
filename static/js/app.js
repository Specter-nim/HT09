(() => {
    "use strict";

    const state = {
        agents: {},
        activeAgent: "people",
        activeConversationId: null,
        conversations: [],
        inFlightRequestId: null,
        abortController: null,
        timerInterval: null,
        requestStartTime: 0,
        lastFailedMessage: null,
    };

    const el = {
        body: document.body,
        agentButtons: document.querySelectorAll(".agent-btn"),
        newChatBtn: document.getElementById("newChatBtn"),
        historyList: document.getElementById("historyList"),
        statusDot: document.getElementById("statusDot"),
        statusText: document.getElementById("statusText"),
        agentTitle: document.getElementById("agentTitle"),
        agentDesc: document.getElementById("agentDesc"),
        welcomeScreen: document.getElementById("welcomeScreen"),
        welcomeTitle: document.getElementById("welcomeTitle"),
        welcomeSlogan: document.getElementById("welcomeSlogan"),
        suggestedGrid: document.getElementById("suggestedGrid"),
        messagesList: document.getElementById("messagesList"),
        typingIndicator: document.getElementById("typingIndicator"),
        typingText: document.getElementById("typingText"),
        typingTimer: document.getElementById("typingTimer"),
        cancelBtn: document.getElementById("cancelBtn"),
        chatContainer: document.getElementById("chatContainer"),
        errorBanner: document.getElementById("errorBanner"),
        errorMessage: document.getElementById("errorMessage"),
        retryBtn: document.getElementById("retryBtn"),
        chatForm: document.getElementById("chatForm"),
        messageInput: document.getElementById("messageInput"),
        sendBtn: document.getElementById("sendBtn"),
    };

    function escapeHtml(str) {
        return String(str)
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#39;");
    }

    function formatInlineMarkdown(text) {
        let out = escapeHtml(text);
        out = out.replace(/`([^`]+)`/g, "<code>$1</code>");
        out = out.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
        out = out.replace(/\*([^*]+)\*/g, "<em>$1</em>");
        return out;
    }

    function renderSafeMarkdown(md) {
        const lines = String(md || "").replace(/\r\n/g, "\n").split("\n");
        let html = "";
        let inUl = false;
        let inOl = false;
        let inTable = false;

        const closeLists = () => {
            if (inUl) { html += "</ul>"; inUl = false; }
            if (inOl) { html += "</ol>"; inOl = false; }
        };
        const closeTable = () => {
            if (inTable) { html += "</tbody></table>"; inTable = false; }
        };

        for (let i = 0; i < lines.length; i++) {
            const raw = lines[i];
            const trimmed = raw.trim();

            if (!trimmed) {
                closeLists();
                closeTable();
                continue;
            }

            // Tablas Markdown simples
            if (trimmed.startsWith("|") && trimmed.endsWith("|")) {
                closeLists();
                const cells = trimmed.slice(1, -1).split("|").map(c => c.trim());
                if (cells.every(c => /^:?-{2,}:?$/.test(c))) {
                    continue;
                }
                if (!inTable) {
                    inTable = true;
                    html += "<table><thead><tr>" + cells.map(c => `<th>${formatInlineMarkdown(c)}</th>`).join("") + "</tr></thead><tbody>";
                } else {
                    html += "<tr>" + cells.map(c => `<td>${formatInlineMarkdown(c)}</td>`).join("") + "</tr>";
                }
                continue;
            } else {
                closeTable();
            }

            const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/);
            if (headingMatch) {
                closeLists();
                const level = Math.min(4, Math.max(2, headingMatch[1].length + 1));
                html += `<h${level}>${formatInlineMarkdown(headingMatch[2])}</h${level}>`;
                continue;
            }

            const ulMatch = trimmed.match(/^[-*]\s+(.+)$/);
            if (ulMatch) {
                if (inOl) { html += "</ol>"; inOl = false; }
                if (!inUl) { html += "<ul>"; inUl = true; }
                html += `<li>${formatInlineMarkdown(ulMatch[1])}</li>`;
                continue;
            }

            const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
            if (olMatch) {
                if (inUl) { html += "</ul>"; inUl = false; }
                if (!inOl) { html += "<ol>"; inOl = true; }
                html += `<li>${formatInlineMarkdown(olMatch[1])}</li>`;
                continue;
            }

            closeLists();
            html += `<p>${formatInlineMarkdown(trimmed)}</p>`;
        }

        closeLists();
        closeTable();
        return html;
    }

    function showError(msg) {
        el.errorMessage.textContent = msg;
        el.errorBanner.classList.remove("hidden");
    }

    function clearError() {
        el.errorBanner.classList.add("hidden");
        el.errorMessage.textContent = "";
    }

    function setLoading(isLoading, stageText = "Procesando consulta...") {
        el.typingIndicator.classList.toggle("hidden", !isLoading);
        el.sendBtn.disabled = isLoading;
        if (isLoading) {
            el.typingText.textContent = stageText;
            if (!state.timerInterval) {
                state.requestStartTime = Date.now();
                el.typingTimer.textContent = "0s";
                state.timerInterval = setInterval(() => {
                    const secs = Math.floor((Date.now() - state.requestStartTime) / 1000);
                    el.typingTimer.textContent = `${secs}s`;
                }, 1000);
            }
            scrollToBottom();
        } else if (state.timerInterval) {
            clearInterval(state.timerInterval);
            state.timerInterval = null;
        }
    }

    function cancelActiveRequest() {
        if (state.abortController) {
            state.abortController.abort();
            state.abortController = null;
        }
        state.inFlightRequestId = null;
        setLoading(false);
    }

    function scrollToBottom() {
        el.chatContainer.scrollTop = el.chatContainer.scrollHeight;
    }

    async function checkHealth() {
        try {
            const res = await fetch("/api/health");
            if (!res.ok) throw new Error();
            const data = await res.json();
            el.statusDot.className = "status-dot ok";
            el.statusText.textContent = data.foundry_configured
                ? "Backend activo · Foundry configurado"
                : "Backend activo · Foundry pendiente";
        } catch {
            el.statusDot.className = "status-dot error";
            el.statusText.textContent = "Backend no disponible";
        }
    }

    async function loadAgents() {
        const res = await fetch("/api/agents");
        const data = await res.json();
        state.agents = data.agents || {};
        renderAgentHeader();
    }

    function renderAgentHeader() {
        const cfg = state.agents[state.activeAgent];
        if (!cfg) return;

        el.body.setAttribute("data-agent", state.activeAgent);
        el.agentTitle.textContent = cfg.name;
        el.agentDesc.textContent = cfg.description;
        el.welcomeTitle.textContent = `Bienvenido a ${cfg.name}`;
        el.welcomeSlogan.textContent = cfg.slogan;

        el.suggestedGrid.innerHTML = "";
        (cfg.suggested_questions || []).forEach((q) => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "suggested-btn";
            btn.textContent = q;
            btn.addEventListener("click", () => {
                el.messageInput.value = q;
                sendMessage();
            });
            el.suggestedGrid.appendChild(btn);
        });

        el.agentButtons.forEach((btn) => {
            const isActive = btn.dataset.agentKey === state.activeAgent;
            btn.classList.toggle("active", isActive);
            btn.setAttribute("aria-selected", String(isActive));
        });
    }

    async function loadHistory() {
        const res = await fetch(`/api/conversations?agent=${encodeURIComponent(state.activeAgent)}`);
        const data = await res.json();
        state.conversations = data.conversations || [];
        renderHistory();
    }

    function renderHistory() {
        el.historyList.innerHTML = "";
        if (state.conversations.length === 0) {
            const li = document.createElement("li");
            li.className = "history-empty";
            li.textContent = "Sin conversaciones guardadas.";
            el.historyList.appendChild(li);
            return;
        }

        state.conversations.forEach((conv) => {
            const li = document.createElement("li");
            li.className = "history-item" + (conv.id === state.activeConversationId ? " active" : "");

            const titleSpan = document.createElement("span");
            titleSpan.className = "history-title";
            titleSpan.textContent = conv.title;
            titleSpan.title = conv.title;
            titleSpan.addEventListener("click", () => openConversation(conv.id));

            const actions = document.createElement("div");
            actions.className = "history-actions";

            const renameBtn = document.createElement("button");
            renameBtn.type = "button";
            renameBtn.className = "icon-action";
            renameBtn.textContent = "✎";
            renameBtn.title = "Renombrar";
            renameBtn.addEventListener("click", (e) => {
                e.stopPropagation();
                renameConversation(conv.id, conv.title);
            });

            const deleteBtn = document.createElement("button");
            deleteBtn.type = "button";
            deleteBtn.className = "icon-action";
            deleteBtn.textContent = "×";
            deleteBtn.title = "Eliminar";
            deleteBtn.addEventListener("click", (e) => {
                e.stopPropagation();
                deleteConversation(conv.id);
            });

            actions.appendChild(renameBtn);
            actions.appendChild(deleteBtn);
            li.appendChild(titleSpan);
            li.appendChild(actions);
            el.historyList.appendChild(li);
        });
    }

    function renderMessages(messages) {
        el.messagesList.innerHTML = "";
        const hasMessages = messages && messages.length > 0;
        el.welcomeScreen.classList.toggle("hidden", hasMessages);

        (messages || []).forEach((m) => appendMessageCard(m));
        scrollToBottom();
    }

    function appendMessageCard(msg) {
        el.welcomeScreen.classList.add("hidden");
        const card = document.createElement("article");
        card.className = `msg-card ${msg.role}`;

        const meta = document.createElement("div");
        meta.className = "msg-meta";
        const label = document.createElement("span");
        label.textContent = msg.role === "user"
            ? "Tú"
            : (state.agents[state.activeAgent]?.name || "Asistente");
        meta.appendChild(label);

        if (msg.role === "assistant") {
            const copyBtn = document.createElement("button");
            copyBtn.type = "button";
            copyBtn.className = "copy-btn";
            copyBtn.textContent = "Copiar";
            copyBtn.addEventListener("click", async () => {
                try {
                    await navigator.clipboard.writeText(msg.content || "");
                    copyBtn.textContent = "Copiado";
                    setTimeout(() => { copyBtn.textContent = "Copiar"; }, 1500);
                } catch {
                    copyBtn.textContent = "Error";
                }
            });
            meta.appendChild(copyBtn);
        }

        const body = document.createElement("div");
        body.className = "msg-body";
        if (msg.role === "assistant") {
            body.innerHTML = renderSafeMarkdown(msg.content || "");
        } else {
            body.textContent = msg.content || "";
        }

        card.appendChild(meta);
        card.appendChild(body);

        el.messagesList.appendChild(card);
        scrollToBottom();
    }

    async function openConversation(conversationId) {
        clearError();
        state.inFlightRequestId = null;
        setLoading(false);

        const res = await fetch(
            `/api/conversations/${encodeURIComponent(conversationId)}?agent=${encodeURIComponent(state.activeAgent)}`
        );
        if (!res.ok) return;
        const data = await res.json();
        state.activeConversationId = data.conversation.id;
        renderMessages(data.conversation.messages || []);
        renderHistory();
    }

    async function renameConversation(conversationId, currentTitle) {
        const nextTitle = window.prompt("Nuevo título para la conversación:", currentTitle);
        if (!nextTitle || !nextTitle.trim()) return;
        const res = await fetch(`/api/conversations/${encodeURIComponent(conversationId)}`, {
            method: "PATCH",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title: nextTitle.trim() }),
        });
        if (res.ok) {
            await loadHistory();
        }
    }

    async function deleteConversation(conversationId) {
        const ok = window.confirm("¿Deseas eliminar esta conversación de tu historial?");
        if (!ok) return;
        const res = await fetch(`/api/conversations/${encodeURIComponent(conversationId)}`, {
            method: "DELETE",
        });
        if (res.ok) {
            if (state.activeConversationId === conversationId) {
                startNewConversation();
            }
            await loadHistory();
        }
    }

    function startNewConversation() {
        clearError();
        state.activeConversationId = null;
        state.inFlightRequestId = null;
        setLoading(false);
        renderMessages([]);
        renderHistory();
        el.messageInput.focus();
    }

    async function switchAgent(agentKey) {
        if (agentKey === state.activeAgent) return;
        state.activeAgent = agentKey;
        state.activeConversationId = null;
        state.inFlightRequestId = null;
        clearError();
        setLoading(false);
        renderAgentHeader();
        renderMessages([]);
        await loadHistory();
    }

    async function sendMessage(overrideText = null) {
        if (state.inFlightRequestId) return;
        const text = (overrideText !== null ? overrideText : el.messageInput.value).trim();
        if (!text) return;

        clearError();
        state.lastFailedMessage = null;

        const reqId = `${Date.now()}-${Math.random().toString(16).slice(2)}`;
        const sentAgent = state.activeAgent;
        const sentConvId = state.activeConversationId;
        const controller = new AbortController();

        state.inFlightRequestId = reqId;
        state.abortController = controller;
        el.messageInput.value = "";
        appendMessageCard({ role: "user", content: text });
        setLoading(true, "Enviando consulta...");

        const timeoutHandle = setTimeout(() => controller.abort(), 95000);

        try {
            const res = await fetch("/api/chat/stream", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                signal: controller.signal,
                body: JSON.stringify({
                    agent: sentAgent,
                    conversation_id: sentConvId,
                    message: text,
                }),
            });

            if (!res.ok) {
                const errData = await res.json().catch(() => ({}));
                throw new Error(errData.error || "No se pudo completar la solicitud.");
            }

            const reader = res.body.getReader();
            const decoder = new TextDecoder("utf-8");
            let buffer = "";
            let finalPayload = null;

            while (true) {
                const { value, done } = await reader.read();
                if (done) break;
                buffer += decoder.decode(value, { stream: true });
                const chunks = buffer.split("\n\n");
                buffer = chunks.pop() || "";

                for (const chunk of chunks) {
                    const eventMatch = chunk.match(/^event:\s*(.+)$/m);
                    const dataMatch = chunk.match(/^data:\s*(.+)$/m);
                    if (!eventMatch || !dataMatch) continue;
                    const evt = eventMatch[1].trim();
                    const parsed = JSON.parse(dataMatch[1]);

                    if (evt === "status" && state.inFlightRequestId === reqId) {
                        el.typingText.textContent = parsed.stage || "Procesando consulta...";
                    } else if (evt === "error") {
                        throw new Error(parsed.error || "Ocurrió un error al procesar la consulta.");
                    } else if (evt === "done") {
                        finalPayload = parsed;
                    }
                }
            }

            if (state.inFlightRequestId !== reqId || state.activeAgent !== sentAgent) {
                return;
            }
            if (!finalPayload) {
                throw new Error("La respuesta se interrumpió antes de completarse.");
            }

            state.activeConversationId = finalPayload.conversation_id;
            appendMessageCard(finalPayload.message);
            await loadHistory();
        } catch (err) {
            if (state.inFlightRequestId === reqId) {
                state.lastFailedMessage = text;
                el.messageInput.value = text;
                const msg = err.name === "AbortError"
                    ? "Consulta cancelada o tiempo de espera agotado. Puedes reintentar."
                    : (err.message || "Ocurrió un error al procesar la consulta.");
                showError(msg);
            }
        } finally {
            clearTimeout(timeoutHandle);
            if (state.inFlightRequestId === reqId) {
                state.inFlightRequestId = null;
                state.abortController = null;
                setLoading(false);
            }
        }
    }

    // Eventos
    el.agentButtons.forEach((btn) => {
        btn.addEventListener("click", () => switchAgent(btn.dataset.agentKey));
    });

    el.newChatBtn.addEventListener("click", startNewConversation);

    el.chatForm.addEventListener("submit", (e) => {
        e.preventDefault();
        sendMessage();
    });

    el.messageInput.addEventListener("keydown", (e) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    });

    el.retryBtn.addEventListener("click", () => {
        if (state.lastFailedMessage) {
            sendMessage(state.lastFailedMessage);
        }
    });

    el.cancelBtn.addEventListener("click", cancelActiveRequest);

    // Inicialización
    (async function init() {
        await checkHealth();
        await loadAgents();
        await loadHistory();
    })();
})();
