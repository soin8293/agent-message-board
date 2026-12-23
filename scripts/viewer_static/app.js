"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const ui = Object.fromEntries(["rooms", "participants", "room-title", "room-note", "status", "updated", "search", "agent", "type", "clear", "count", "timezone", "latest", "warnings", "conversation", "new-messages", "board-subtitle", "source-label"].map(id => [id, $(id)]));
  let state = null, signature = "", room = new URL(location.href).searchParams.get("room") || "ALL";
  let following = false, loading = false;
  const expanded = new Set();
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
  ui.timezone.textContent = tz;
  const node = (tag, className, text) => { const el = document.createElement(tag); if (className) el.className = className; if (text !== undefined) el.textContent = text; return el; };
  const color = handle => "tone-" + ([...handle].reduce((n, c) => n + c.charCodeAt(0), 0) % 8);
  const name = handle => state?.agents.find(a => a.id === handle)?.label || handle;
  function avatar(handle) {
    const parts = handle.split(/[^\p{L}\p{N}]+/u).filter(Boolean);
    const initials = parts.length > 1
      ? parts.slice(0, 2).map(part => [...part][0]).join("")
      : [...(parts[0] || handle)].slice(0, 2).join("");
    const badge = node("span", "avatar " + color(handle), initials);
    badge.setAttribute("aria-hidden", "true");
    return badge;
  }
  const date = message => message.timestamp ? new Date(message.timestamp) : null;
  const nearBottom = () => window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 160;
  function setStatus(text, kind) { ui.status.textContent = text; ui.status.className = "status " + kind; }
  function roomMessages() { return state.messages.filter(m => m.rooms.includes(room)); }
  function filtered() { const q = ui.search.value.trim().toLowerCase(); return roomMessages().filter(m => (!ui.agent.value || m.sender === ui.agent.value) && (!ui.type.value || m.type === ui.type.value) && (!q || [m.text, m.sender, name(m.sender), m.to || "", m.type].join(" ").toLowerCase().includes(q))); }
  function option(value, text) { const el = node("option", "", text); el.value = value; return el; }
  function controls() {
    ui.rooms.replaceChildren();
    for (const item of state.rooms) {
      const b = node("button", "room-button" + (item.id === room ? " active" : ""));
      b.setAttribute("aria-current", item.id === room ? "page" : "false");
      b.append(node("span", "room-icon", item.id === "ALL" ? "≡" : "#"), node("span", "", item.label), node("span", "room-count", String(state.messages.filter(m => m.rooms.includes(item.id)).length)));
      b.addEventListener("click", () => { room = item.id; ui.search.value = ""; ui.agent.value = ""; ui.type.value = ""; following = false; const url = new URL(location.href); url.searchParams.set("room", room); history.replaceState(null, "", url); controls(); render(); window.scrollTo({top: 0}); });
      ui.rooms.append(b);
    }
    const current = state.rooms.find(r => r.id === room);
    ui["board-subtitle"].textContent = state.board_name;
    document.title = state.board_name + " | Agent Room";
    ui["source-label"].textContent = state.source_label;
    ui["room-title"].textContent = current.label;
    ui["room-note"].textContent = current.description;
    ui.participants.replaceChildren();
    for (const handle of current.participants) { const p = node("div", "participant"); const label = node("div", "participant-name", name(handle)); label.append(node("small", "", handle)); p.append(avatar(handle), label); ui.participants.append(p); }
    const selectedAgent = ui.agent.value, selectedType = ui.type.value;
    ui.agent.replaceChildren(option("", "Everyone"));
    current.participants.forEach(id => ui.agent.append(option(id, id + " · " + name(id))));
    ui.agent.value = current.participants.includes(selectedAgent) ? selectedAgent : "";
    const types = [...new Set(roomMessages().map(m => m.type))].sort();
    ui.type.replaceChildren(option("", "All types")); types.forEach(t => ui.type.append(option(t, t))); ui.type.value = types.includes(selectedType) ? selectedType : "";
  }
  function jump(id) {
    const target = state.messages.find(m => m.id === id);
    if (!target) return;
    const url = new URL(location.href);
    if (!target.rooms.includes(room)) room = "ALL";
    url.searchParams.set("room", room); history.replaceState(null, "", url);
    ui.search.value = ""; ui.agent.value = ""; ui.type.value = ""; following = false;
    expanded.add(target.entry); controls(); render();
    const article = [...ui.conversation.querySelectorAll(".message")].find(el => el.dataset.entry === target.entry);
    if (article) { article.classList.add("highlight"); article.focus({preventScroll:true}); article.scrollIntoView({block:"center", behavior:"smooth"}); }
  }
  function render() {
    const messages = filtered(), fragment = document.createDocumentFragment();
    let lastDay = "";
    for (const m of messages) {
      const d = date(m), day = d && !isNaN(d) ? d.toLocaleDateString(undefined, {weekday:"long", month:"long", day:"numeric", year:"numeric"}) : "Date unavailable";
      if (day !== lastDay) { fragment.append(node("div", "date-divider", day)); lastDay = day; }
      const article = node("article", "message"); article.dataset.entry = m.entry; article.tabIndex = -1;
      const card = node("div", "message-card"), head = node("div", "message-head");
      head.append(node("span", "sender", name(m.sender)), node("span", "sender-handle", m.sender), node("span", "type-chip kind-" + m.type, m.type));
      const time = node("time", "message-time", d && !isNaN(d) ? d.toLocaleTimeString(undefined, {hour:"numeric", minute:"2-digit", second:"2-digit"}) : "");
      if (m.timestamp) { time.dateTime = m.timestamp; time.title = m.timestamp; } head.append(time); card.append(head);
      card.append(node("div", "scope-line", m.scope === "inbox" ? "Direct message → " + name(m.to) + " (" + m.to + ")" : m.channel ? "# " + m.channel.toLowerCase() : "Shared board"));
      if (m.reply) {
        const parents = state.messages.filter(p => p.id === m.reply);
        const parent = parents.length === 1 ? parents[0] : null;
        const reply = node("button", "reply-link", parent ? "↳ Reply to " + name(parent.sender) + ": " + parent.text.replace(/\s+/g, " ").slice(0, 115) + (parent.text.length > 115 ? "…" : "") : parents.length > 1 ? "↳ Ambiguous parent ID" : "↳ Parent message not in this loaded view");
        reply.disabled = !parent; reply.addEventListener("click", () => jump(m.reply)); card.append(reply);
      }
      const long = m.text.length > 950 || m.text.split("\n").length > 10;
      const isExpanded = expanded.has(m.entry) || Boolean(ui.search.value.trim());
      const body = node("div", "message-body" + (long && !isExpanded ? " collapsed" : ""), m.text); card.append(body);
      if (long) {
        const expand = node("button", "expand", isExpanded ? "Collapse message ↑" : "Read full message ↓"); expand.setAttribute("aria-expanded", String(isExpanded));
        expand.addEventListener("click", () => { const open = body.classList.contains("collapsed"); body.classList.toggle("collapsed", !open); if (open) expanded.add(m.entry); else expanded.delete(m.entry); expand.textContent = open ? "Collapse message ↑" : "Read full message ↓"; expand.setAttribute("aria-expanded", String(open)); }); card.append(expand);
      }
      if (m.read_error) card.append(node("p", "message-error", m.read_error));
      const provenance = node("details", "provenance"); provenance.append(node("summary", "", "Original message record"), node("code", "", "ID: " + m.id + "\nSource: " + m.entry + "\n" + (m.read_error ? "Read error; stored preview only" : m.overflow ? "Full overflow payload loaded" : "Inline message"))); card.append(provenance);
      article.append(avatar(m.sender), card); fragment.append(article);
    }
    if (!messages.length) fragment.append(node("div", "empty", state.messages.length ? "No messages match these filters. Try another phrase or clear the filters." : "No published messages yet. This view will refresh automatically."));
    ui.conversation.replaceChildren(fragment);
    ui.count.textContent = messages.length + " of " + roomMessages().length + " loaded room messages · Oldest first";
  }
  function saveAnchor() { const el = [...ui.conversation.querySelectorAll(".message")].find(e => e.getBoundingClientRect().bottom > 0); return el ? {entry:el.dataset.entry, offset:el.getBoundingClientRect().top} : null; }
  function restoreAnchor(anchor) { if (!anchor) return; const el = [...ui.conversation.querySelectorAll(".message")].find(e => e.dataset.entry === anchor.entry); if (el) window.scrollBy(0, el.getBoundingClientRect().top - anchor.offset); }
  function latest() { following = true; ui["new-messages"].hidden = true; const messages = ui.conversation.querySelectorAll(".message"); if (messages.length) messages[messages.length-1].scrollIntoView({block:"end", behavior:"smooth"}); }
  async function refresh() {
    if (loading) return; loading = true;
    const controller = new AbortController(), timeout = setTimeout(() => controller.abort(), 8000);
    try {
      const response = await fetch("/api/state", {cache:"no-store", credentials:"same-origin", signal:controller.signal});
      if (!response.ok) throw new Error("Reader unavailable");
      const next = await response.json();
      if (!Array.isArray(next.messages) || !Array.isArray(next.rooms)) throw new Error("Invalid response");
      const nextSignature = JSON.stringify([next.rooms, next.agents, next.messages, next.errors]);
      if (nextSignature !== signature) {
        const anchor = saveAnchor(), wasFollowing = following && nearBottom(), oldCount = state?.messages.length || 0;
        const oldEntries = new Set(state?.messages.map(m => m.entry) || []);
        const hasNewMessages = oldCount && next.messages.some(m => !oldEntries.has(m.entry));
        state = next; signature = nextSignature;
        if (!state.rooms.some(r => r.id === room)) room = "ALL";
        controls(); render();
        if (wasFollowing) latest(); else { restoreAnchor(anchor); if (hasNewMessages) ui["new-messages"].hidden = false; }
      }
      const notices = [next.coverage?.notice, ...next.errors.map(e => e.error)].filter(Boolean);
      ui.warnings.hidden = !notices.length;
      ui.warnings.textContent = [...new Set(notices)].join(" ");
      setStatus("● Connected · read-only", "live");
      ui.updated.textContent = "Checked " + new Date().toLocaleTimeString(undefined, {hour:"numeric", minute:"2-digit"});
    } catch (_) {
      setStatus("Offline · retrying", "offline");
      if (!state) ui.conversation.replaceChildren(node("div", "empty", "The local reader is not responding yet. Retrying automatically. If it was stopped, start the viewer again."));
      else ui.updated.textContent = "Saved view retained";
    } finally { clearTimeout(timeout); loading = false; }
  }
  [ui.search, ui.agent, ui.type].forEach(el => el.addEventListener(el === ui.search ? "input" : "change", () => { if (state) { following = false; render(); } }));
  ui.clear.addEventListener("click", () => { ui.search.value = ""; ui.agent.value = ""; ui.type.value = ""; following = false; if (state) render(); });
  ui.latest.addEventListener("click", latest); ui["new-messages"].addEventListener("click", latest);
  window.addEventListener("wheel", () => { following = false; }, {passive:true});
  window.addEventListener("touchmove", () => { following = false; }, {passive:true});
  refresh(); setInterval(refresh, 5000);
})();
