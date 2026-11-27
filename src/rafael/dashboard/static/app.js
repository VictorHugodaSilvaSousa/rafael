// Dashboard do Rafael. Regras:
// - todo dado do servidor entra no DOM via textContent (nunca innerHTML): notas e nomes de
//   arquivo são conteúdo não confiável;
// - nenhum segredo em localStorage/sessionStorage; a sessão é um cookie HttpOnly;
// - requisições que alteram estado enviam X-CSRF-Token (lido do cookie rafael_csrf).
"use strict";

const $ = (id) => document.getElementById(id);
let chatSessionId = null;
let ws = null;
let wsRetry = 0;

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else node.setAttribute(key, value);
  }
  for (const child of children) {
    if (child == null) continue;
    node.append(typeof child === "string" ? document.createTextNode(child) : child);
  }
  return node;
}

function csrfToken() {
  const match = document.cookie.split("; ").find((c) => c.startsWith("rafael_csrf="));
  return match ? decodeURIComponent(match.split("=")[1]) : "";
}

async function api(path, { method = "GET", body } = {}) {
  const headers = { "Accept": "application/json" };
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET") headers["X-CSRF-Token"] = csrfToken();
  const response = await fetch(path, {
    method, headers, credentials: "same-origin",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (response.status === 401) { showLogin(); throw new Error("Sessão expirada. Entre novamente."); }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const message = data?.error?.message || `Erro ${response.status}`;
    const cid = data?.correlation_id ? ` (id ${data.correlation_id})` : "";
    throw new Error(message + cid);
  }
  return data;
}

function toast(text) {
  const node = el("div", { class: "toast", role: "status", text });
  $("toasts").append(node);
  setTimeout(() => node.remove(), 8000);
}

// ------------------------------------------------------------------ login / sessão
function showLogin() {
  $("app-view").hidden = true;
  $("login-view").hidden = false;
  if (ws) { ws.onclose = null; ws.close(); ws = null; }
  $("login-secret").focus();
}

async function showApp() {
  $("login-view").hidden = true;
  $("app-view").hidden = false;
  connectEvents();
  refreshApprovals();
  loadChatSessions().catch(() => {});
}

$("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("login-error").textContent = "";
  const input = $("login-secret");
  try {
    await api("/api/auth/login", { method: "POST", body: { secret: input.value } });
    input.value = "";
    await showApp();
  } catch (err) {
    $("login-error").textContent = err.message;
  }
});

$("logout").addEventListener("click", async () => {
  try { await api("/api/auth/logout", { method: "POST" }); } catch (_) { /* já deslogado */ }
  showLogin();
});

$("revoke-all").addEventListener("click", async () => {
  if (!confirm("Encerrar todas as sessões, inclusive esta?")) return;
  try { await api("/api/auth/revoke-all", { method: "POST" }); } catch (_) { /* segue */ }
  showLogin();
});

// ------------------------------------------------------------------ abas
for (const button of document.querySelectorAll("#tabs button")) {
  button.addEventListener("click", () => selectTab(button.dataset.tab));
}

function selectTab(name) {
  for (const button of document.querySelectorAll("#tabs button")) {
    button.classList.toggle("active", button.dataset.tab === name);
  }
  for (const section of document.querySelectorAll("section.tab")) {
    section.hidden = section.id !== `tab-${name}`;
  }
  const loaders = { approvals: refreshApprovals, tools: loadTools, audit: loadAudit,
    status: loadStatus, memory: loadMemory, voice: loadVoice };
  loaders[name]?.().catch((err) => toast(err.message));
}

// ------------------------------------------------------------------ chat
function addMessage(role, text, toolCalls = [], provider = null) {
  const node = el("div", { class: `msg ${role}`, text });
  if (provider) {
    node.title = provider.includes("mock")
      ? "Respondido pelo modo mock (sem modelo de linguagem)"
      : `Respondido por ${provider}`;
  }
  if (toolCalls.length) {
    const chips = el("div", { class: "tool-calls" });
    for (const call of toolCalls) {
      const chip = el("button", { class: `tool-chip st-${call.status}`, type: "button",
        text: `${call.tool}: ${call.status}` });
      chip.title = call.summary;
      if (call.status === "pending_approval") chip.addEventListener("click", () => selectTab("approvals"));
      chips.append(chip);
    }
    node.append(chips);
  }
  $("chat-log").append(node);
  node.scrollIntoView({ block: "end" });
}

$("chat-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = $("chat-input");
  const message = input.value.trim();
  if (!message) return;
  input.value = "";
  addMessage("user", message);
  const button = event.submitter;
  if (button) button.disabled = true;
  try {
    const result = await api("/api/chat", {
      method: "POST", body: { message, session_id: chatSessionId },
    });
    const isNew = chatSessionId !== result.session_id;
    chatSessionId = result.session_id;
    addMessage("assistant", result.reply, result.tool_calls, result.provider);
    if (isNew) loadChatSessions().catch(() => {});
    if (result.status === "pending_approval") refreshApprovals();
  } catch (err) {
    addMessage("system", err.message);
  } finally {
    if (button) button.disabled = false;
    input.focus();
  }
});

$("new-chat").addEventListener("click", () => {
  chatSessionId = null;
  $("chat-sessions").value = "";
  $("chat-log").replaceChildren(el("div", { class: "msg system", text: "Nova conversa." }));
});

async function loadChatSessions() {
  const sessions = await api("/api/chat/sessions");
  const select = $("chat-sessions");
  select.replaceChildren(el("option", { value: "", text: "—" }), ...sessions.map((s) =>
    el("option", { value: s.session_id,
      text: `${new Date(s.last_at).toLocaleString()} · ${s.title || "(sem título)"}` })));
  if (chatSessionId) select.value = chatSessionId;
}

$("chat-sessions").addEventListener("change", async (event) => {
  const id = event.target.value;
  if (!id) return;
  try {
    const messages = await api(`/api/chat/sessions/${encodeURIComponent(id)}`);
    chatSessionId = id;
    $("chat-log").replaceChildren();
    for (const m of messages) addMessage(m.role === "user" ? "user" : "assistant", m.content);
  } catch (err) { toast(err.message); }
});

// ------------------------------------------------------------------ memória
const CATEGORY = { preference: "preferência", fact: "fato", person: "pessoa",
  routine: "rotina", other: "outro" };

async function loadMemory() {
  const [settings, items, history] = await Promise.all([
    api("/api/memory/settings"), api("/api/memory"), api("/api/memory/history"),
  ]);
  $("mem-enabled").checked = settings.enabled;
  $("mem-remote").checked = settings.allow_remote;
  $("mem-retention").value = settings.retention_days;
  $("memory-body").replaceChildren(...(items.length ? items.map((m) => {
    const remove = el("button", { type: "button", class: "secondary small", text: "Apagar" });
    remove.addEventListener("click", async () => {
      try { await api(`/api/memory/${encodeURIComponent(m.id)}`, { method: "DELETE" }); }
      catch (err) { toast(err.message); }
      loadMemory().catch((err) => toast(err.message));
    });
    return el("tr", {},
      el("td", { text: CATEGORY[m.category] || m.category }),
      el("td", { text: m.content }),
      el("td", { text: new Date(m.updated_at).toLocaleString() }),
      el("td", {}, remove));
  }) : [el("tr", {}, el("td", { colspan: "4", class: "muted", text: "Nenhuma memória." }))]));
  $("memory-history").replaceChildren(...history.map((h) => el("tr", {},
    el("td", { text: h.ts.replace("T", " ").slice(0, 19) }),
    el("td", { text: h.action }), el("td", { text: h.actor }),
    el("td", { text: h.category ? (CATEGORY[h.category] || h.category) : "" }))));
}

$("memory-settings").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/api/memory/settings", { method: "PUT", body: {
      enabled: $("mem-enabled").checked, allow_remote: $("mem-remote").checked,
      retention_days: Number($("mem-retention").value) || 365 } });
    toast("Configuração da memória salva.");
    await loadMemory();
  } catch (err) { toast(err.message); }
});

$("memory-add").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/api/memory", { method: "POST", body: {
      content: $("mem-content").value, category: $("mem-category").value } });
    $("mem-content").value = "";
    await loadMemory();
  } catch (err) { toast(err.message); }
});

$("mem-export").addEventListener("click", async () => {
  try {
    const data = await api("/api/memory/export");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const link = el("a", { href: URL.createObjectURL(blob), download: "rafael-memoria.json" });
    link.click();
    URL.revokeObjectURL(link.href);
    loadMemory().catch(() => {});
  } catch (err) { toast(err.message); }
});

async function confirmAndDelete(path, what) {
  const typed = prompt(`Isto apaga ${what} permanentemente. Digite APAGAR para confirmar:`);
  if (typed !== "APAGAR") return;
  try {
    const result = await api(path, { method: "POST", body: { confirm: "APAGAR" } });
    toast(`${result.deleted} item(ns) apagado(s).`);
  } catch (err) { toast(err.message); }
}
$("mem-delete-all").addEventListener("click", async () => {
  await confirmAndDelete("/api/memory/delete-all", "TODAS as memórias");
  loadMemory().catch(() => {});
});
$("chat-delete-all").addEventListener("click", async () => {
  await confirmAndDelete("/api/chat/history/delete-all", "TODAS as conversas");
  chatSessionId = null;
  $("chat-log").replaceChildren();
  loadChatSessions().catch(() => {});
});

// ------------------------------------------------------------------ aprovações
async function refreshApprovals() {
  const items = await api("/api/approvals");
  const badge = $("approval-badge");
  badge.hidden = items.length === 0;
  badge.textContent = String(items.length);
  const list = $("approval-list");
  list.replaceChildren();
  if (!items.length) {
    list.append(el("p", { class: "muted", text: "Nenhuma aprovação pendente." }));
    return;
  }
  for (const item of items) list.append(renderApproval(item));
}

function renderApproval(item) {
  const flags = el("div", { class: "flags" },
    el("span", { class: "flag", text: `efeito: ${item.effect_class}` }),
    el("span", { class: "flag", text: `expira: ${new Date(item.expires_at).toLocaleTimeString()}` }),
    item.model_claimed_approval ? el("span", { class: "flag warn",
      text: "o modelo alegou que você já aprovou (ignorado)" }) : null,
    item.tainted ? el("span", { class: "flag warn",
      text: "pedido feito após ler conteúdo não confiável" }) : null,
  );
  const destructive = item.effect_class === "destructive";
  const result = el("div", { class: "muted" });
  const approve = el("button", { type: "button", class: destructive ? "danger" : "",
    text: "Aprovar e executar" });
  const reject = el("button", { type: "button", class: "secondary", text: "Rejeitar" });
  // Ação destrutiva: aprovação reforçada (o servidor também exige).
  const confirmInput = destructive ? el("input", { type: "text", maxlength: "32",
    placeholder: "Digite CONFIRMAR", "aria-label": "Confirmação reforçada" }) : null;
  if (confirmInput) {
    approve.disabled = true;
    confirmInput.addEventListener("input", () => {
      approve.disabled = confirmInput.value !== "CONFIRMAR";
    });
  }
  const decide = async (action) => {
    approve.disabled = reject.disabled = true;
    try {
      const body = action === "approve" && confirmInput
        ? { confirmation: confirmInput.value } : undefined;
      const data = await api(`/api/approvals/${encodeURIComponent(item.id)}/${action}`,
        { method: "POST", body });
      result.textContent = action === "approve"
        ? `Execução: ${data.outcome.status}. ${data.outcome.summary}`
        : "Rejeitada.";
      toast(result.textContent);
      setTimeout(refreshApprovals, 1500);
    } catch (err) {
      result.textContent = err.message;
      approve.disabled = reject.disabled = false;
    }
  };
  approve.addEventListener("click", () => decide("approve"));
  reject.addEventListener("click", () => decide("reject"));
  return el("article", { class: "card approval" },
    el("header", {}, el("strong", { text: item.tool }), el("code", { text: item.id })),
    el("pre", { class: "preview", text: item.summary }),
    flags,
    destructive ? el("p", { class: "flag warn",
      text: "Ação destrutiva: confira com atenção. Para aprovar, digite CONFIRMAR." }) : null,
    el("details", {}, el("summary", { text: "Parâmetros completos" }),
      el("pre", { text: JSON.stringify(item.arguments, null, 2) })),
    el("div", { class: "actions" }, confirmInput, approve, reject),
    result,
  );
}

// ------------------------------------------------------------------ ferramentas / auditoria / status
async function loadTools() {
  const tools = await api("/api/tools");
  $("tools-body").replaceChildren(...tools.map((t) => el("tr", {},
    el("td", {}, el("code", { text: t.name })),
    el("td", { text: t.effect_class }),
    el("td", { text: t.policy === "require_approval" ? "exige aprovação" : t.policy === "allow" ? "permitida" : "negada" }),
    el("td", { text: t.permissions.join(", ") }),
    el("td", { text: `${t.timeout_seconds}s` }),
    el("td", { text: t.description }),
  )));
}

async function loadAudit() {
  const rows = await api("/api/audit?limit=200");
  $("audit-body").replaceChildren(...rows.map((r) => el("tr", {},
    el("td", { text: r.ts.replace("T", " ").replace("Z", "") }),
    el("td", { text: r.event_type }),
    el("td", { text: r.tool_name || "" }),
    el("td", { class: `st-${r.status}`, text: r.status }),
    el("td", { text: r.decision || "" }),
    el("td", { text: r.error_code || "" }),
    el("td", { text: r.duration_ms == null ? "" : String(r.duration_ms) }),
  )));
}
$("audit-refresh").addEventListener("click", () => loadAudit().catch((err) => toast(err.message)));

async function loadStatus() {
  const [status, ready] = await Promise.all([
    api("/api/status"),
    fetch("/ready", { credentials: "same-origin" }).then((r) => r.json()),
  ]);
  const entries = [
    ["Versão", status.version], ["Ambiente", status.env],
    ["Pronto", ready.status === "ready" ? "sim" : `não (${JSON.stringify(ready.checks)})`],
    ["Perfil de permissões", status.permission_profile],
    ["Modelo de linguagem", status.llm_provider === "mock" ? "mock (sem modelo)"
      : `${status.llm_model} (${status.llm_base_url})`],
    ["Fallback", status.llm_fallback], ["Último usado", status.llm_last_used || "ainda nenhum"],
    ["TLS", status.tls ? "sim" : "não (somente local)"], ["Modo LAN", status.lan ? "sim" : "não"],
    ["Ferramentas", String(status.tools)],
    ["Pastas liberadas", status.file_roots.join(", ") || "nenhuma"],
    ["Aprovações pendentes", String(status.pending_approvals)],
    ["Conexões de eventos", String(status.event_subscribers)],
    ["Falhas em tarefas", status.background_task_failures.join(", ") || "nenhuma"],
  ];
  $("status-list").replaceChildren(...entries.flatMap(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })]));
  await loadSystem();
}

async function loadSystem() {
  const s = await api("/api/system");
  const channels = Object.entries(s.message_channels)
    .map(([channel, names]) => `${channel}: ${names.join(", ")}`).join(" · ");
  const entries = [
    ["Ativadas", s.sensitive_actions_enabled ? "sim (sempre com aprovação)" : "não"],
    ["Programas/Lixeira/energia", s.platform_supported ? "disponível" : "indisponível neste SO"],
    ["Desligamento agendado", s.pending_shutdown
      ? `${s.pending_shutdown.restart ? "reiniciar" : "desligar"} às ${new Date(s.pending_shutdown.at).toLocaleTimeString()}`
      : "nenhum"],
    ["Canais de mensagem", channels || "nenhum configurado (rafael.env)"],
    ["Limite de mensagens", `${s.messages_per_hour}/hora`],
  ];
  $("system-list").replaceChildren(...entries.flatMap(([k, v]) =>
    [el("dt", { text: k }), el("dd", { text: v })]));
}

$("cancel-shutdown").addEventListener("click", async () => {
  try {
    const result = await api("/api/system/cancel-shutdown", { method: "POST" });
    toast(result.cancelled ? "Desligamento cancelado." : "Não havia desligamento agendado.");
    loadSystem().catch(() => {});
  } catch (err) { toast(err.message); }
});

// ------------------------------------------------------------------ eventos (WebSocket)
function connectEvents() {
  if (ws) return;
  const scheme = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${scheme}://${location.host}/ws`);
  ws.onopen = () => { wsRetry = 0; $("ws-state").textContent = "online"; $("ws-state").classList.add("online"); };
  ws.onmessage = (message) => {
    let event;
    try { event = JSON.parse(message.data); } catch (_) { return; }
    if (event.type === "approval.created" || event.type === "approval.decided") refreshApprovals().catch(() => {});
    if (event.type === "approval.created") toast(`Aprovação pendente: ${event.data.summary}`);
    if (event.type === "reminder.due") toast(`Lembrete: ${event.data.text}`);
  };
  ws.onclose = (closeEvent) => {
    ws = null;
    $("ws-state").textContent = "offline";
    $("ws-state").classList.remove("online");
    if (closeEvent.code === 4401) { showLogin(); return; }
    if ($("app-view").hidden) return;
    wsRetry = Math.min(wsRetry + 1, 6);
    setTimeout(connectEvents, 1000 * 2 ** wsRetry);
  };
}

// ------------------------------------------------------------------ voz
// O microfone só é aberto enquanto o botão está pressionado; o navegador mostra o próprio
// indicador e pede permissão na primeira vez. O áudio vai para o servidor local (/ws/voice).
const voice = { ws: null, ctx: null, stream: null, node: null, recording: false,
  audioChunks: [], player: null };

function voiceIndicator(text, live = false) {
  const box = $("voice-indicator");
  box.hidden = !text;
  box.textContent = text || "";
  box.classList.toggle("live", live);
}

function speakWithBrowser(text) {
  if (!("speechSynthesis" in window)) return;
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "pt-BR";
  const voices = speechSynthesis.getVoices();
  utterance.voice = voices.find((v) => v.lang === "pt-BR" && /maria/i.test(v.name))
    || voices.find((v) => v.lang && v.lang.startsWith("pt")) || null;
  utterance.onend = () => { $("voice-stop").hidden = true; };
  speechSynthesis.cancel();
  speechSynthesis.speak(utterance);
  $("voice-stop").hidden = false;
}

function stopSpeaking() {
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  if (voice.player) { voice.player.pause(); voice.player = null; }
  $("voice-stop").hidden = true;
}

function connectVoice() {
  if (voice.ws && voice.ws.readyState <= 1) return Promise.resolve(voice.ws);
  return new Promise((resolve, reject) => {
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${scheme}://${location.host}/ws/voice`);
    ws.binaryType = "arraybuffer";
    ws.onopen = () => { voice.ws = ws; resolve(ws); };
    ws.onerror = () => reject(new Error("Não consegui conectar a voz."));
    ws.onclose = (event) => {
      voice.ws = null;
      if (event.code === 4401) showLogin();
      if (event.code === 4503) toast("A voz está desligada nas configurações.");
    };
    ws.onmessage = onVoiceMessage;
  });
}

function onVoiceMessage(message) {
  if (message.data instanceof ArrayBuffer) { voice.audioChunks.push(message.data); return; }
  let event;
  try { event = JSON.parse(message.data); } catch (_) { return; }
  switch (event.type) {
    case "listening": voiceIndicator("● Gravando… solte para enviar", true); break;
    case "transcript":
      if (event.text) addMessage("user", `🎤 ${event.text}`);
      voiceIndicator("Pensando…");
      break;
    case "reply":
      chatSessionId = event.session_id;
      addMessage("assistant", event.reply, event.tool_calls, event.provider);
      if (event.status === "pending_approval") refreshApprovals().catch(() => {});
      break;
    case "speak": voiceIndicator(""); speakWithBrowser(event.text); break;
    case "audio_start": voice.audioChunks = []; break;
    case "audio_end": {
      const blob = new Blob(voice.audioChunks, { type: "audio/wav" });
      voice.audioChunks = [];
      stopSpeaking();
      voice.player = new Audio(URL.createObjectURL(blob));
      voice.player.onended = () => { URL.revokeObjectURL(voice.player.src); stopSpeaking(); };
      voice.player.play().catch(() => toast("O navegador bloqueou o áudio."));
      $("voice-stop").hidden = false;
      voiceIndicator("");
      break;
    }
    case "done": case "cancelled": voiceIndicator(""); break;
    case "busy": toast(event.message); break;
    case "error": voiceIndicator(""); toast(event.message); break;
    default: break;
  }
}

async function startRecording() {
  if (voice.recording) return;
  stopSpeaking();
  try {
    const ws = await connectVoice();
    voice.stream = await navigator.mediaDevices.getUserMedia({ audio: {
      channelCount: 1, echoCancellation: true, noiseSuppression: true } });
    voice.ctx = new AudioContext();
    await voice.ctx.audioWorklet.addModule("/static/pcm-worklet.js");
    const source = voice.ctx.createMediaStreamSource(voice.stream);
    voice.node = new AudioWorkletNode(voice.ctx, "pcm16-downsampler");
    voice.node.port.onmessage = (event) => {
      if (voice.recording && ws.readyState === 1) ws.send(event.data);
    };
    source.connect(voice.node);
    voice.recording = true;
    $("mic").classList.add("recording");
    ws.send(JSON.stringify({ type: "start" }));
  } catch (err) {
    releaseMicrophone();
    toast(err.name === "NotAllowedError"
      ? "Permissão do microfone negada no navegador." : (err.message || "Microfone indisponível."));
  }
}

function releaseMicrophone() {
  voice.recording = false;
  $("mic").classList.remove("recording");
  if (voice.node) { voice.node.port.onmessage = null; voice.node.disconnect(); voice.node = null; }
  if (voice.stream) { voice.stream.getTracks().forEach((t) => t.stop()); voice.stream = null; }
  if (voice.ctx) { voice.ctx.close().catch(() => {}); voice.ctx = null; }
}

function stopRecording() {
  if (!voice.recording) return;
  releaseMicrophone();  // fecha o microfone na hora: o indicador do navegador apaga
  if (voice.ws && voice.ws.readyState === 1) {
    voice.ws.send(JSON.stringify({ type: "stop", session_id: chatSessionId }));
  }
  voiceIndicator("Transcrevendo…");
}

const mic = $("mic");
mic.addEventListener("pointerdown", (event) => { event.preventDefault(); startRecording(); });
for (const type of ["pointerup", "pointerleave", "pointercancel"]) {
  mic.addEventListener(type, stopRecording);
}
$("voice-stop").addEventListener("click", () => {
  stopSpeaking();
  if (voice.ws && voice.ws.readyState === 1) voice.ws.send(JSON.stringify({ type: "cancel" }));
});

async function loadVoice() {
  const status = await api("/api/voice");
  if (!status.enabled) {
    $("voice-status").replaceChildren(el("dt", { text: "Voz" }), el("dd", { text: "desligada" }));
    return;
  }
  const entries = [
    ["Reconhecimento de fala", status.stt.available ? `${status.stt.engine} (local)`
      : "não instalado: pip install \"rafael[voice]\""],
    ["VoiceStudio", status.voicestudio.available ? `rodando em ${status.voicestudio.url}`
      : "não está rodando (a voz do Windows será usada)"],
    ["Fala máxima", `${status.limits.max_utterance_seconds} segundos`],
  ];
  $("voice-status").replaceChildren(...entries.flatMap(([k, v]) =>
    [el("dt", { text: k }), el("dd", { text: v })]));
  $("voice-engine").value = status.settings.tts_engine;
  $("voice-profile").replaceChildren(el("option", { value: "", text: "padrão" }),
    ...status.profiles.map((p) => el("option", { value: p.name, text: p.name })));
  $("voice-profile").value = status.settings.profile_name || "";
}

$("voice-settings").addEventListener("submit", async (event) => {
  event.preventDefault();
  try {
    await api("/api/voice/settings", { method: "PUT", body: {
      tts_engine: $("voice-engine").value, profile_name: $("voice-profile").value || null } });
    toast("Voz salva. Vale a partir da próxima fala.");
    if (voice.ws) voice.ws.close();
  } catch (err) { toast(err.message); }
});

$("voice-test").addEventListener("click", () =>
  speakWithBrowser("Olá! Eu sou o Rafael. Segure o botão do microfone para falar comigo."));

// ------------------------------------------------------------------ início
(async () => {
  try {
    await api("/api/auth/me");
    await showApp();
  } catch (_) {
    showLogin();
  }
})();
