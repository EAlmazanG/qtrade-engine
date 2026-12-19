const translations = new Map(Object.entries({
  "Operations": "Operaciones",
  "Paper operations": "Operaciones simuladas",
  "Monitor the simulated account, control the bot and trace each execution.": "Cuenta simulada y registro de operaciones.",
  "Connect to operations": "Acceso al panel",
  "Enter an operator or auditor token.": "Introduce el token de operador o auditor.",
  "Operations access token": "Token de acceso",
  "Connect": "Conectar",
  "Account overview": "Resumen de cuenta",
  "Disconnect": "Desconectar",
  "Feed and runtime details": "Datos y estado del servicio",
  "Bot controls": "Controles del bot",
  "Commands are confirmed by the runner.": "El motor confirma las órdenes.",
  "Resume": "Reanudar",
  "Pause": "Pausar",
  "Cancel pending orders": "Cancelar órdenes pendientes",
  "Close paper position": "Cerrar posición simulada",
  "Retry last command": "Reintentar última acción",
  "Audit journal": "Registro de actividad",
  "Signals, orders, fills and operator commands.": "Señales, órdenes, ejecuciones y acciones.",
  "Download fills CSV": "Descargar ejecuciones CSV",
  "Order or command reference": "Referencia de orden o acción",
  "All references": "Todas las referencias",
  "Event type": "Tipo de evento",
  "All events": "Todos los eventos",
  "Order intents": "Intenciones de orden",
  "Fills": "Ejecuciones",
  "Partial fills": "Ejecuciones parciales",
  "Rejections": "Rechazos",
  "Blocked orders": "Órdenes bloqueadas",
  "Cancellations": "Cancelaciones",
  "Unknown outcomes": "Resultado desconocido",
  "Refresh journal": "Actualizar",
  "Clear filters": "Quitar filtros",
  "Journal events": "Eventos registrados",
  "Time (UTC)": "Hora (UTC)",
  "Event": "Evento",
  "Reference": "Referencia",
  "Details": "Detalles",
  "Load more": "Cargar más",
  "Runner heartbeat is stale. Confirm the runner is active before resuming.": "El motor no responde. Confirma su estado antes de reanudar.",
  "Automatic orders are on hold while market observations are stale.": "Órdenes automáticas suspendidas por datos desactualizados.",
  "Automatic orders are on hold until enough closed candles are available.": "Órdenes automáticas suspendidas hasta tener suficientes velas cerradas.",
  "Automatic orders are on hold until balances and orders reconcile.": "Órdenes automáticas suspendidas hasta conciliar saldos y órdenes.",
  "A paper risk limit is active. Review the account and recent journal events.": "Límite de riesgo activo. Revisa la cuenta y el registro.",
  "Enter a valid operations token to connect.": "Introduce un token válido.",
  "Paper service is offline. Start it to connect.": "El servicio de simulación está apagado. Inícialo para conectar.",
  "Operations request failed": "Error de solicitud",
  "Operator access": "Operador",
  "Auditor access": "Auditor",
  "Mode": "Modo",
  "Runner": "Motor",
  "Starting": "Iniciando",
  "Heartbeat stale": "Sin respuesta",
  "Cash · EUR": "Saldo · EUR",
  "Position": "Posición",
  "Last closed candle (UTC)": "Última vela cerrada (UTC)",
  "Last observation (UTC)": "Última observación (UTC)",
  "Reconciled (UTC)": "Conciliación (UTC)",
  "Next-open lag (ms)": "Retraso de apertura (ms)",
  "Queued commands": "Acciones en cola",
  "Runtime version": "Versión del motor",
  "Show all events with this reference": "Ver eventos relacionados",
  "Raw event": "Evento original",
  "No events match this view.": "Sin eventos.",
  "events loaded": "eventos cargados",
  "among loaded events": "entre los eventos cargados",
  "Command received": "Acción recibida",
  "Close the current simulated position?": "¿Cerrar la posición simulada actual?",
  "Cancel pending simulated orders?": "¿Cancelar las órdenes simuladas pendientes?",
  "paper": "simulación",
  "running": "activo",
  "paused": "en pausa",
  "warming up": "preparando",
  "risk limit": "límite de riesgo",
  "reconciliation required": "conciliación necesaria",
  "stale feed": "datos desactualizados",
  "queued": "en cola",
  "executed": "ejecutada",
  "rejected": "rechazada",
  "completed": "completada",
  "order intent": "intención de orden",
  "order filled": "orden ejecutada",
  "order rejected": "orden rechazada",
  "order blocked": "orden bloqueada",
  "order cancelled": "orden cancelada",
  "order unknown": "estado desconocido",
  "order partial": "ejecución parcial",
  "order unsubmitted": "orden sin enviar",
  "buy": "compra",
  "sell": "venta",
  "side": "lado",
  "quantity": "cantidad",
  "price": "precio",
  "fee": "comisión",
  "fee currency": "moneda de comisión",
  "cash": "saldo",
  "instrument": "activo",
  "venue": "mercado",
  "position": "posición",
  "event at": "fecha del evento",
  "signal": "señal",
  "reason": "motivo",
  "status": "estado",
  "pause": "pausar",
  "resume": "reanudar",
  "close position": "cerrar posición",
  "cancel pending": "cancelar pendientes"
}));

function translate(text) {
  return document.documentElement.lang === "es" ? translations.get(text) ?? text : text;
}

function bindLabels(root) {
  const bindings = [];
  for (const element of root.querySelectorAll("*")) {
    for (const node of element.childNodes) {
      if (node.nodeType !== Node.TEXT_NODE) continue;
      const text = node.textContent.trim();
      if (translations.has(text)) bindings.push(() => { node.textContent = translate(text); });
    }
    for (const name of ["aria-label", "placeholder"]) {
      const text = element.getAttribute(name);
      if (text) bindings.push(() => element.setAttribute(name, translate(text)));
    }
  }
  return () => bindings.forEach(render => render());
}

const language = document.querySelector(".ops-language");
if (language) {
  const header = bindLabels(document.querySelector(".ops-masthead"));
  const hero = bindLabels(document.querySelector(".ops-hero"));
  function update() {
    document.documentElement.lang = language.value;
    language.setAttribute("aria-label", language.value === "es" ? "Idioma" : "Language");
    document.title = translate("Paper operations") + " | qtrade-engine";
    header();
    hero();
    window.dispatchEvent(new Event("qtrade-translated"));
  }
  try {
    if (localStorage.getItem("qtrade-language") === "es") language.value = "es";
  } catch {}
  language.addEventListener("change", () => {
    update();
    try { localStorage.setItem("qtrade-language", language.value); } catch {}
  });
  update();
}

const panel = `
  <p data-ui="error" class="ops-error" role="alert" hidden></p>
  <form data-ui="connect" class="ops-card ops-connect">
    <div><h2>Connect to operations</h2><p>Enter an operator or auditor token.</p></div>
    <label>Operations access token
      <input data-ui="token" type="password" maxlength="512" autocomplete="off" required>
    </label>
    <button class="ops-primary">Connect</button>
  </form>
  <div data-ui="dashboard" hidden>
    <section class="ops-card" aria-label="Account overview">
      <div class="ops-section"><div><h2>Account overview</h2><p data-ui="role"></p></div>
        <button data-ui="disconnect" type="button" hidden>Disconnect</button>
      </div>
      <dl class="ops-metrics" data-ui="state"></dl>
      <p class="ops-warning" data-ui="warning" role="status" hidden></p>
      <details class="ops-diagnostics"><summary>Feed and runtime details</summary>
        <dl data-ui="diagnostics"></dl>
      </details>
    </section>
    <section data-ui="controls" class="ops-card" hidden>
      <div class="ops-section"><div><h2>Bot controls</h2><p>Commands are confirmed by the runner.</p></div></div>
      <div class="ops-actions">
        <button class="ops-primary" data-action="resume">Resume</button>
        <button data-action="pause">Pause</button>
        <button data-action="cancel_pending">Cancel pending orders</button>
        <button class="ops-danger" data-action="close_position">Close paper position</button>
        <button data-ui="retry" hidden>Retry last command</button>
      </div>
      <p data-ui="command" role="status" class="ops-feedback"></p>
    </section>
    <section class="ops-card" aria-label="Audit journal">
      <div class="ops-section"><div><h2>Audit journal</h2><p>Signals, orders, fills and operator commands.</p></div>
        <button data-ui="export" type="button">Download fills CSV</button>
      </div>
      <form data-ui="journal-filter" class="ops-actions">
        <label>Order or command reference
          <input data-ui="reference" maxlength="64" placeholder="All references">
        </label>
        <label>Event type
          <select data-ui="kind">
            <option value="">All events</option>
            <option value="order_intent">Order intents</option>
            <option value="order_filled">Fills</option>
            <option value="order_partial">Partial fills</option>
            <option value="order_rejected">Rejections</option>
            <option value="order_blocked">Blocked orders</option>
            <option value="order_cancelled">Cancellations</option>
            <option value="order_unknown">Unknown outcomes</option>
          </select>
        </label>
        <button>Refresh journal</button>
        <button type="button" data-ui="clear">Clear filters</button>
      </form>
      <p data-ui="scope"></p>
      <div class="ops-volume" data-ui="volume"></div>
      <div class="ops-table" tabindex="0" role="region" aria-label="Journal events">
        <table>
          <thead><tr><th>Time (UTC)</th><th>Event</th><th>Reference</th><th>Details</th></tr></thead>
          <tbody data-ui="journal"></tbody>
        </table>
      </div>
      <button data-ui="more" hidden>Load more</button>
    </section>
  </div>`;

class RequestFailure extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const warnings = new Map([
  ["heartbeat_stale", "Runner heartbeat is stale. Confirm the runner is active before resuming."],
  ["stale_feed", "Automatic orders are on hold while market observations are stale."],
  ["warming_up", "Automatic orders are on hold until enough closed candles are available."],
  ["reconciliation_required", "Automatic orders are on hold until balances and orders reconcile."],
  ["risk_limit", "A paper risk limit is active. Review the account and recent journal events."],
]);

function label(value) {
  return typeof value === "string" ? translate(value.replaceAll("_", " ")) : "—";
}

function timestamp(value) {
  return typeof value === "string" ? value.replace("T", " ").replace(/(\.\d+)?(Z|\+00:00)$/, "") : "—";
}

function renderValues(target, rows) {
  const values = rows.map(([name, value]) => {
    const group = document.createElement("div");
    const title = document.createElement("dt");
    const detail = document.createElement("dd");
    title.textContent = translate(name);
    detail.textContent = translate(value ?? "—");
    group.append(title, detail);
    return group;
  });
  target.replaceChildren(...values);
}

class BotPanel extends HTMLElement {
  connectedCallback() {
    this.innerHTML = panel;
    const renderLabels = bindLabels(this);
    renderLabels();
    const element = (name) => this.querySelector(`[data-ui="${name}"]`);
    const life = new AbortController();
    this.stop = () => life.abort();
    let token = "";
    let cursor = null;
    let query = "";
    let revision = 0;
    const counts = new Map();
    let lastCommand = null;
    let retry = null;
    let busy = false;
    let connected = false;
    let session = new AbortController();
    let poll;

    const showError = (error) => {
      element("error").hidden = !error;
      element("error").textContent = translate(error?.message ?? "");
    };

    const showLogin = () => {
      session.abort();
      session = new AbortController();
      token = "";
      connected = false;
      lastCommand = null;
      retry = null;
      element("connect").hidden = false;
      element("dashboard").hidden = true;
      element("command").textContent = "";
      element("retry").hidden = true;
      revision++;
      events = [];
      element("journal-filter").reset();
      element("volume").replaceChildren();
      element("scope").textContent = "";
      element("journal").replaceChildren();
    };

    async function request(path, options = {}) {
      const currentSession = session.signal;
      const headers = new Headers(options.headers);
      if (token) headers.set("Authorization", "Bearer " + token);
      const response = await fetch("/api/ops/v1/" + path, {
        ...options,
        headers,
        cache: "no-store",
        signal: AbortSignal.any([life.signal, currentSession, AbortSignal.timeout(6000)]),
      });
      currentSession.throwIfAborted();
      if (response.status === 401) {
        showLogin();
        throw new RequestFailure(401, "Enter a valid operations token to connect.");
      }
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new RequestFailure(response.status,
          response.status === 503 ? "Paper service is offline. Start it to connect."
            : typeof payload.error === "string" ? label(payload.error) : "Operations request failed");
      }
      const body = await (path === "fills.csv" ? response.blob() : response.json());
      currentSession.throwIfAborted();
      return body;
    }

    async function state() {
      const payload = await request("state");
      connected = true;
      element("connect").hidden = true;
      element("dashboard").hidden = false;
      element("controls").hidden = payload.role !== "operator";
      element("disconnect").hidden = !token;
      element("role").textContent = translate(payload.role === "operator" ? "Operator access" : "Auditor access");
      const current = payload.state;
      const age = Date.now() - Date.parse(current?.heartbeat ?? "");
      const stateCode = !current || current.status === "starting" ? "starting"
        : age >= 0 && age < 90_000 ? current.status : "heartbeat_stale";
      const notice = translate(warnings.get(stateCode) ?? "");
      const warning = element("warning");
      if (warning.textContent !== notice) warning.textContent = notice;
      warning.hidden = !notice;
      renderValues(element("state"), [
        ["Mode", label(current?.mode)], ["Runner", stateCode === "starting" ? "Starting"
          : stateCode === "heartbeat_stale" ? "Heartbeat stale" : label(stateCode)],
        ["Cash · EUR", current?.cash], ["Position", current?.quantity],
      ]);
      renderValues(element("diagnostics"), [
        ["Last closed candle (UTC)", timestamp(current?.last_close)],
        ["Last observation (UTC)", timestamp(current?.quote_at)],
        ["Reconciled (UTC)", timestamp(current?.last_reconciled)],
        ["Next-open lag (ms)", current?.next_open_delay_ms],
        ["Queued commands", payload.pending_commands], ["Runtime version", payload.version],
      ]);
      if (lastCommand) {
        const command = await request("commands/" + lastCommand);
        element("command").textContent = [command.action, command.status, command.outcome]
          .filter(Boolean).map(label).join(" · ");
        if (command.status !== "queued") lastCommand = null;
      }
    }

    let events = [];
    async function journal(reset) {
      const params = new URLSearchParams({ limit: "50" });
      const reference = element("reference").value.trim();
      if (reference) params.set("reference", reference);
      const kind = element("kind").value;
      if (kind) params.set("kind", kind);
      const filter = params.toString();
      if (filter !== query) reset = true;
      const version = ++revision;
      if (!reset && cursor !== null) params.set("after", String(cursor));
      const page = await request("journal?" + params);
      if (version !== revision) return;
      query = filter;
      events = reset ? page.items : events.concat(page.items);
      cursor = page.next_cursor;
      renderJournal(page.items, reset);
    }

    function renderJournal(items, reset) {
      if (reset) counts.clear();
      const fragment = document.createDocumentFragment();
      for (const event of items) {
        const row = document.createElement("tr");
        counts.set(event.kind, (counts.get(event.kind) ?? 0) + 1);
        row.insertCell().textContent = timestamp(event.time);
        row.insertCell().textContent = label(event.kind);
        const link = document.createElement("button");
        link.textContent = event.reference;
        link.dataset.reference = event.reference;
        link.title = translate("Show all events with this reference");
        row.insertCell().append(link);
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        const data = event.payload;
        summary.textContent = event.kind === "order_filled"
          ? [label(data.side), data.quantity, data.instrument, "@", data.price, data.fee_currency].join(" ")
          : label(data.reason ?? data.status ?? "Details");
        details.append(summary);
        details.addEventListener("toggle", () => {
          const values = document.createElement("dl");
          renderValues(values, Object.entries(data).map(([key, value]) => [
            label(key), typeof value === "object" ? JSON.stringify(value) : value,
          ]));
          const raw = document.createElement("details");
          const title = document.createElement("summary");
          title.textContent = translate("Raw event");
          const payload = document.createElement("pre");
          payload.textContent = JSON.stringify(event, null, 2);
          raw.append(title, payload);
          details.append(values, raw);
        }, { once: true });
        row.insertCell().append(details);
        fragment.append(row);
      }
      if (!items.length && reset) {
        const row = document.createElement("tr");
        const cell = row.insertCell();
        cell.colSpan = 4;
        cell.textContent = translate("No events match this view.");
        fragment.append(row);
      }
      if (reset) element("journal").replaceChildren(fragment);
      else element("journal").append(fragment);
      const total = [...counts.values()].reduce((sum, n) => sum + n, 0);
      element("scope").textContent = total
        ? total + " " + translate("events loaded") : "";
      element("volume").replaceChildren(...Array.from(counts, ([name, n]) => {
        const group = document.createElement("span");
        group.textContent = label(name) + " · " + n;
        const bar = document.createElement("meter");
        bar.max = total;
        bar.value = n;
        bar.setAttribute("aria-label", label(name) + " " + translate("among loaded events"));
        group.append(bar);
        return group;
      }));
      element("more").hidden = cursor === null;
    }

    async function attempt(task, silentUnauthorized = false) {
      try {
        await task();
        showError(null);
      } catch (error) {
        if (!life.signal.aborted && error.name !== "AbortError" &&
            !(silentUnauthorized && error.status === 401)) showError(error);
      }
    }

    async function submit(command) {
      if (busy) return;
      busy = true;
      const buttons = Array.from(element("controls").querySelectorAll("button"));
      buttons.forEach((button) => { button.disabled = true; });
      await attempt(async () => {
        try {
          await request("commands", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(command),
          });
        } catch (error) {
          retry = error.name === "AbortError" || (error.status >= 400 && error.status < 500)
            ? null : command;
          element("retry").hidden = !retry;
          throw error;
        }
        retry = null;
        element("retry").hidden = true;
        lastCommand = command.id;
        element("command").textContent = translate("Command received");
        await state();
        await journal(true);
      });
      busy = false;
      buttons.forEach((button) => { button.disabled = false; });
    }

    const on = (target, event, task) => target.addEventListener(event, task, { signal: life.signal });
    on(window, "qtrade-translated", () => {
      renderLabels();
      if (connected) {
        renderJournal(events, true);
        void attempt(state);
      }
    });
    on(element("connect"), "submit", (event) => {
      event.preventDefault();
      session.abort();
      session = new AbortController();
      token = element("token").value.trim();
      element("token").value = "";
      void attempt(async () => { await state(); await journal(true); });
    });
    on(element("disconnect"), "click", () => { showLogin(); showError(null); element("token").focus(); });
    on(element("journal-filter"), "submit", (event) => {
      event.preventDefault();
      void attempt(() => journal(true));
    });
    on(element("journal"), "click", (event) => {
      const reference = event.target.dataset.reference;
      if (!reference) return;
      element("kind").value = "";
      element("reference").value = reference;
      void attempt(() => journal(true));
    });
    on(element("clear"), "click", () => {
      element("journal-filter").reset();
      void attempt(() => journal(true));
    });
    on(element("kind"), "change", () => void attempt(() => journal(true)));
    on(element("more"), "click", () => void attempt(() => journal(false)));
    on(element("export"), "click", () => void attempt(async () => {
      const url = URL.createObjectURL(await request("fills.csv"));
      const link = document.createElement("a");
      link.href = url;
      link.download = "paper-fills.csv";
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }));
    on(element("retry"), "click", () => { if (retry) void submit(retry); });
    for (const button of this.querySelectorAll("[data-action]")) {
      on(button, "click", () => {
        const action = button.dataset.action;
        if (action === "close_position" && !window.confirm(translate("Close the current simulated position?"))) return;
        if (action === "cancel_pending" && !window.confirm(translate("Cancel pending simulated orders?"))) return;
        const id = Array.from(crypto.getRandomValues(new Uint8Array(32)),
          (value) => value.toString(16).padStart(2, "0")).join("");
        void submit({ id, action });
      });
    }
    const tick = async () => {
      if (!life.signal.aborted && !document.hidden && connected && !busy) await attempt(state);
      if (!life.signal.aborted) poll = setTimeout(tick, 5000);
    };
    life.signal.addEventListener("abort", () => clearTimeout(poll));
    if (!this.hasAttribute("data-token-required")) {
      void attempt(async () => { await state(); await journal(true); }, true);
    }
    poll = setTimeout(tick, 5000);
  }

  disconnectedCallback() {
    this.stop?.();
  }
}

if (!customElements.get("qtrade-bot-panel")) customElements.define("qtrade-bot-panel", BotPanel);
