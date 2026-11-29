/** Floating Ask Saans drawer, staggered reply animation, and chat submission. */
import { h, $, byId } from "./dom.js";
import { I18N } from "./i18n.js";

/** Create the Ask Saans drawer and chat thread controller. */
export function createChatController({ state, post, readProfile }) {
  function addMsg(q) {
    const emptyHint = byId("chat-empty-hint");
    if (emptyHint) emptyHint.hidden = true;
    const a = h("p", { class: "a muted", text: "Thinking…" });
    const li = h("li", {}, h("p", { class: "q", text: q }), a);
    byId("thread").append(li);
    const body = $(".chat-drawer-body");
    if (body) body.scrollTop = body.scrollHeight;
    return a;
  }

  function typeReply(el, text) {
    const full = String(text || "");
    el.className = "a is-typing";
    el.textContent = "";
    const body = $(".chat-drawer-body");
    const total = full.length;
    if (!total) {
      el.className = "a";
      return;
    }
    const step = Math.max(1, Math.ceil(total / 75));
    let idx = 0;
    const tick = () => {
      idx = Math.min(total, idx + step);
      el.textContent = full.slice(0, idx);
      if (body) body.scrollTop = body.scrollHeight;
      if (idx < total) setTimeout(tick, 18);
      else el.className = "a";
    };
    setTimeout(tick, 18);
  }

  async function ask(q) {
    q = q.trim();
    if (!q || !state.plan) return;
    const drawer = byId("chat-drawer");
    const fab = byId("chat-fab");
    if (drawer && drawer.hidden) {
      drawer.hidden = false;
      fab?.setAttribute("aria-expanded", "true");
    }
    const a = addMsg(q), send = byId("chat-send");
    send.disabled = true;
    byId("chat-q").value = "";
    try {
      const r = await post("/api/chat", { location: state.loc, profile: readProfile(), question: q });
      typeReply(a, r.answer || r.detail || (I18N[state.lang]?.geminiFailed || I18N.en.geminiFailed));
    } catch (e) {
      typeReply(a, e.message || "Could not get an answer right now.");
    } finally {
      send.disabled = false;
    }
  }

  function initChatUI() {
    const chatDrawer = byId("chat-drawer");
    const chatFab = byId("chat-fab");
    const chatClose = byId("chat-close");
    const toggleChatDrawer = (open) => {
      if (!chatDrawer || !chatFab) return;
      chatDrawer.hidden = !open;
      chatFab.setAttribute("aria-expanded", String(open));
      if (open) setTimeout(() => byId("chat-q")?.focus(), 40);
    };
    chatFab?.addEventListener("click", () => toggleChatDrawer(Boolean(chatDrawer?.hidden)));
    chatClose?.addEventListener("click", () => toggleChatDrawer(false));
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape" && chatDrawer && !chatDrawer.hidden) toggleChatDrawer(false);
    });
    byId("chat-form")?.addEventListener("submit", (e) => {
      e.preventDefault();
      ask(byId("chat-q").value);
    });
  }

  return { ask, initChatUI };
}
