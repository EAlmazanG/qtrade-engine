const marketNames = new Map();
fetch("/market-names.json")
  .then(response => response.json())
  .then(names => {
    for (const [symbol, name] of Object.entries(names)) {
      if (typeof name === "string") marketNames.set(symbol, name);
    }
  })
  .catch(() => {});

function marketLabel(symbol) {
  const name = marketNames.get(symbol);
  return name ? symbol + " · " + name : symbol;
}

const translations = new Map(Object.entries({
  "Asset": "Activo",
  "Signal": "Señal",
  "Observation": "Observación",
  "Feed gap": "Hueco en los datos",
  "missed open": "apertura omitida",
  "order id": "ID de orden",
  "config id": "ID de configuración",
  "strategy": "estrategia",
  "strategy version": "versión de estrategia",
  "cost model version": "versión de costes",
  "close at": "cierre",
  "closed at": "cierre",
  "open at": "apertura",
  "opening": "precio de apertura",
  "observed at": "observación",
  "closing prices": "precios de cierre",
  "previous close": "cierre anterior",
  "next close": "cierre siguiente",
  "notional limit": "límite de exposición",
  "ready": "listo",
  "applied": "aplicada",
  "runner status": "estado del motor",
  "paper observation": "observación simulada",
  "feed gap": "hueco en los datos",
  "command queued": "acción en cola",
  "command applied": "acción aplicada",
  "command rejected": "acción rechazada",
  "action": "acción",
  "outcome": "resultado",
  "actor": "usuario",
  "command id": "ID de acción",
  "decision": "decisión",
  "operator required": "se requiere acceso de operador",
  "command conflict": "conflicto de referencia",
  "Latest events first": "Más recientes primero",
  "Last update (UTC)": "Actualización (UTC)",
  "Last heartbeat (UTC)": "Última respuesta del motor (UTC)",
  "State unavailable. Showing the last confirmed values.": "Estado sin actualizar. Se muestran los últimos datos confirmados.",
  "Refresh state": "Actualizar estado",
  "Waiting for confirmation": "Pendiente de confirmación",
  "Receipt unknown. Retry with the same reference.": "Recepción sin confirmar. Reintenta con la misma referencia.",
  "Command status unavailable. Checking again shortly.": "No se pudo confirmar la acción. Se volverá a consultar en breve.",
  "Pause stops new decisions. It keeps existing orders and positions.": "Pausar detiene las nuevas decisiones y mantiene las órdenes y posiciones.",
  "Cancel orders not yet submitted? The position stays open.": "¿Cancelar las órdenes aún sin enviar? La posición se mantiene.",
  "Sell the simulated position? The bot will keep its current mode.": "¿Vender la posición simulada? El bot mantendrá su modo actual.",
  "Command queued": "Acción en cola",
  "Command applied": "Acción aplicada",
  "Command rejected": "Acción rechazada",
  "Runner status": "Estado del motor",
  "Loading events…": "Cargando eventos…",
  "Journal unavailable. Refresh to try again.": "Registro no disponible. Pulsa Actualizar para reintentar.",
  "Connecting…": "Conectando…",
  "Download all fills CSV": "Descargar todas las ejecuciones (CSV)",
  "Operations": "Operaciones",
  "Paper operations": "Operaciones simuladas",
  "Monitor the simulated account, control the bot and trace each execution.": "Cuenta simulada y registro de operaciones.",
  "Paper bots": "Bots simulados",
  "Access ends when you reload or leave panel access and paper bots.": "La sesión termina al recargar o salir de Acceso al panel y Bots simulados.",
  "Connect to operations": "Acceso al panel",
  "Enter an operator or auditor token.": "Introduce el token de operador o auditor.",
  "Operations access token": "Token de acceso",
  "Connect": "Conectar",
  "Account overview": "Resumen de cuenta",
  "Disconnect": "Desconectar",
  "Feed and runtime details": "Datos y estado del servicio",
  "Bot controls": "Controles del bot",
  "Resume": "Reanudar",
  "Pause": "Pausar",
  "Cancel pending orders": "Cancelar órdenes pendientes",
  "Close paper position": "Cerrar posición simulada",
  "Retry last command": "Reintentar última acción",
  "Audit journal": "Registro de actividad",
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
    <button data-ui="login" class="ops-primary">Connect</button>
  </form>
  <section class="ops-card ops-session" data-ui="session" hidden>
    <div><h2 data-ui="session-role" aria-live="polite"></h2>
      <p>Access ends when you reload or leave panel access and paper bots.</p>
    </div>
  </section>
  <div data-ui="dashboard" hidden>
    <section class="ops-card" aria-label="Account overview">
      <div class="ops-section"><div><h2>Account overview</h2><p data-ui="role"></p></div>
        <div class="ops-refresh"><button data-ui="refresh" type="button">Refresh state</button>
          <button data-ui="disconnect" type="button" hidden>Disconnect</button></div>
      </div>
      <p data-ui="stale" class="ops-warning" role="alert" hidden>State unavailable. Showing the last confirmed values.</p>
      <dl class="ops-metrics" data-ui="state"></dl>
      <p data-ui="updated"></p>
      <p class="ops-warning" data-ui="warning" role="status" hidden></p>
      <details class="ops-diagnostics"><summary>Feed and runtime details</summary>
        <dl data-ui="diagnostics"></dl>
      </details>
    </section>
    <section data-ui="controls" class="ops-card" hidden>
      <div class="ops-section"><div><h2>Bot controls</h2><p>Pause stops new decisions. It keeps existing orders and positions.</p></div></div>
      <div class="ops-actions">
        <button class="ops-primary" data-action="resume">Resume</button>
        <button data-action="pause">Pause</button>
        <button data-action="cancel_pending">Cancel pending orders</button>
        <button class="ops-danger" data-action="close_position">Close paper position</button>
        <button data-ui="retry" hidden>Retry last command</button>
      </div>
      <p data-ui="command" role="status" class="ops-feedback"></p>
      <button data-ui="receipt" type="button" hidden></button>
    </section>
    <section class="ops-card" aria-label="Audit journal">
      <div class="ops-section"><div><h2>Audit journal</h2><p>Latest events first</p></div>
        <button data-ui="export" type="button">Download all fills CSV</button>
      </div>
      <form data-ui="journal-filter" class="ops-actions">
        <label>Order or command reference
          <input data-ui="reference" maxlength="64" placeholder="All references">
        </label>
        <label>Event type
          <select data-ui="kind">
            <option value="">All events</option>
            <option value="command_queued">Command queued</option>
            <option value="command_applied">Command applied</option>
            <option value="command_rejected">Command rejected</option>
            <option value="signal">Signal</option>
            <option value="paper_observation">Observation</option>
            <option value="feed_gap">Feed gap</option>
            <option value="runner_status">Runner status</option>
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
      <p data-ui="journal-error" class="ops-error" role="alert" hidden>Journal unavailable. Refresh to try again.</p>
      <p data-ui="scope" role="status"></p>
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

function decimal(value) {
  return typeof value === "string" && document.documentElement.lang === "es"
    ? value.replace(".", ",") : value;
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
  static observedAttributes = ["data-view"];

  attributeChangedCallback() {
    this.changeView?.();
  }

  connectedCallback() {
    this.innerHTML = panel;
    const element = (name) => this.querySelector(`[data-ui="${name}"]`);
    const local = this.hasAttribute("data-view");
    const accessView = () => this.dataset.view === "access";
    if (local) {
      this.querySelector(".ops-connect h2").textContent = "Paper bots";
      element("session").append(element("disconnect"));
    }
    const renderLabels = bindLabels(this);
    renderLabels();
    const life = new AbortController();
    this.stop = () => life.abort();
    let token = "";
    let cursor = null;
    let query = "";
    let revision = 0;
    const counts = new Map();
    let lastCommand = null;
    let snapshot = null;
    let checked = "";
    let stateVersion = 0;
    let commandNote = "";
    let lastError = "";
    let retry = null;
    let busy = false;
    let connected = false;
    let session = new AbortController();
    let poll;

    const showError = (error) => {
      lastError = error ? (error instanceof RequestFailure ? error.message : "Operations request failed") : "";
      element("error").hidden = !lastError;
      element("error").textContent = translate(lastError);
    };

    function setConnecting(pending) {
      const login = element("login");
      login.disabled = pending;
      login.textContent = translate(pending ? "Connecting…" : "Connect");
    }

    const renderView = () => {
      this.toggleAttribute("data-connected", connected);
      element("connect").hidden = connected || (local && !accessView());
      element("dashboard").hidden = !connected || accessView();
      if (local) {
        element("session").hidden = !connected || !accessView();
        element("session-role").textContent = connected ? element("role").textContent : "";
      }
    };

    const showLogin = () => {
      session.abort();
      session = new AbortController();
      token = "";
      connected = false;
      lastCommand = null;
      stateVersion++;
      snapshot = null;
      checked = "";
      commandNote = "";
      retry = null;
      busy = false;
      element("stale").hidden = true;
      element("journal-error").hidden = true;
      element("more").hidden = true;
      element("receipt").hidden = true;
      element("receipt").textContent = "";
      element("receipt").title = "";
      setConnecting(false);
      element("refresh").disabled = false;
      element("token").value = "";
      element("state").replaceChildren();
      element("diagnostics").replaceChildren();
      element("updated").textContent = "";
      cursor = null;
      query = "";
      renderView();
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
      life.signal.throwIfAborted();
      if (response.status === 401) {
        showLogin();
        throw new RequestFailure(401, "Enter a valid operations token to connect.");
      }
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        currentSession.throwIfAborted();
        throw new RequestFailure(response.status,
          response.status === 503 ? "Paper service is offline. Start it to connect."
            : typeof payload.error === "string" ? label(payload.error) : "Operations request failed");
      }
      const body = await (path === "fills.csv" ? response.blob() : response.json());
      currentSession.throwIfAborted();
      life.signal.throwIfAborted();
      return body;
    }

    function renderState() {
      const payload = snapshot;
      if (!payload) return;
      connected = true;
      element("controls").hidden = payload.role !== "operator";
      element("disconnect").hidden = !token;
      element("role").textContent = translate(payload.role === "operator" ? "Operator access" : "Auditor access");
      renderView();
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
        ["Cash · EUR", decimal(current?.cash)],
        ["Position", current?.instrument ? decimal(current.quantity) + " " + current.instrument.split("/")[0]
          : decimal(current?.quantity)],
      ]);
      element("updated").textContent = [
        current?.instrument ? marketLabel(current.instrument) : null,
        translate("Last update (UTC)") + " · " + checked,
        translate("Queued commands") + " · " + payload.pending_commands,
      ].filter(Boolean).join(" · ");
      renderValues(element("diagnostics"), [
        ["Last heartbeat (UTC)", timestamp(current?.heartbeat)],
        ["Last closed candle (UTC)", timestamp(current?.last_close)],
        ["Last observation (UTC)", timestamp(current?.quote_at)],
        ["Reconciled (UTC)", timestamp(current?.last_reconciled)],
        ["Next-open lag (ms)", current?.next_open_delay_ms],
        ["Runtime version", payload.version],
      ]);
      const pending = busy || !!retry || lastCommand?.status === "queued";
      const unavailable = !element("stale").hidden || payload.role !== "operator";
      for (const button of element("controls").querySelectorAll("[data-action]")) {
        const action = button.dataset.action;
        button.disabled = unavailable || pending ||
          (action !== "pause" && payload.pending_commands > 0) ||
          (action === "resume" && (stateCode !== "ready" || current?.mode !== "paused")) ||
          (action === "pause" && current?.mode === "paused") ||
          (action === "close_position" && !(Number(current?.quantity) > 0));
      }
      if (busy) element("refresh").disabled = true;
      element("retry").hidden = !retry;
      element("retry").disabled = unavailable || busy;
      const receipt = retry ?? lastCommand;
      element("receipt").hidden = !receipt;
      element("receipt").textContent = receipt ? translate("Reference") + " · " + receipt.id.slice(0, 12) + "…" : "";
      element("receipt").title = receipt?.id ?? "";
      element("receipt").disabled = busy;
      const result = commandNote ? [translate(commandNote)] :
        [label(lastCommand?.status), lastCommand?.outcome && lastCommand.outcome !== lastCommand.status && label(lastCommand.outcome)];
      element("command").textContent = receipt
        ? [label(receipt.action), ...result].filter(Boolean).join(" · ") : "";
      element("command").classList.toggle("ops-rejected", lastCommand?.status === "rejected" && !retry);
    }

    async function state() {
      const version = ++stateVersion;
      element("refresh").disabled = true;
      try {
        const payload = await request("state");
        if (version !== stateVersion) return;
        if (payload?.mode !== "paper" || !["operator", "auditor"].includes(payload.role) ||
            (payload.state?.instrument != null && typeof payload.state.instrument !== "string") ||
            !Number.isSafeInteger(payload.pending_commands) || payload.pending_commands < 0 ||
            !(payload.state === null || ["paused", "running"].includes(payload.state?.mode))) {
          throw new Error();
        }
        snapshot = payload;
        checked = timestamp(new Date().toISOString());
        element("stale").hidden = true;
        renderState();
        if (lastCommand?.status === "queued") {
          const id = lastCommand.id;
          try {
            const result = await request("commands/" + id);
            if (version !== stateVersion || id !== lastCommand?.id) return;
            if (result.id !== id || !["queued", "applied", "rejected"].includes(result.status)) throw new Error();
            lastCommand = result;
            commandNote = "";
          } catch (error) {
            if (error.status === 401) throw error;
            if (version !== stateVersion || id !== lastCommand?.id) return;
            commandNote = "Command status unavailable. Checking again shortly.";
          }
          renderState();
        }
      } catch (error) {
        if (error.status === 401) throw error;
        if (version !== stateVersion) return;
        if (!snapshot) throw error;
        element("stale").hidden = false;
        renderState();
      } finally {
        if (version === stateVersion) element("refresh").disabled = false;
      }
    }

    let events = [];
    async function journal(reset) {
      const params = new URLSearchParams({ limit: "50", order: "desc" });
      const reference = element("reference").value.trim();
      if (reference) params.set("reference", reference);
      const kind = element("kind").value;
      if (kind) params.set("kind", kind);
      const filter = params.toString();
      if (filter !== query) reset = true;
      const version = ++revision;
      if (!reset && cursor !== null) params.set("after", String(cursor));
      element("journal-error").hidden = true;
      element("more").disabled = true;
      element("scope").textContent = translate("Loading events…");
      if (reset) {
        events = [];
        counts.clear();
        element("journal").replaceChildren();
        element("volume").replaceChildren();
        element("more").hidden = true;
      }
      let page;
      try {
        page = await request("journal?" + params);
        if (!Array.isArray(page.items) ||
            !page.items.every(item => item && typeof item.reference === "string" &&
              typeof item.kind === "string" && item.payload && typeof item.payload === "object") ||
            !(page.next_cursor === null || Number.isSafeInteger(page.next_cursor))) throw new Error();
      } catch (error) {
        if (error.status === 401) throw error;
        if (version === revision) {
          element("journal-error").hidden = false;
          element("scope").textContent = "";
        }
        return;
      } finally {
        if (version === revision) element("more").disabled = false;
      }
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
        link.textContent = event.reference.length > 18 ? event.reference.slice(0, 12) + "…" : event.reference;
        link.dataset.reference = event.reference;
        link.title = translate("Show all events with this reference") + " · " + event.reference;
        row.insertCell().append(link);
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        const data = event.payload;
        summary.textContent = event.kind === "order_filled"
          ? [label(data.side), decimal(data.quantity), marketLabel(data.instrument), "@", decimal(data.price), data.fee_currency].join(" ")
          : label(data.reason ?? data.outcome ?? data.action ?? data.status ?? data.decision ?? "Details");
        details.append(summary);
        details.addEventListener("toggle", () => {
          const values = document.createElement("dl");
          renderValues(values, Object.entries(data).map(([key, value]) => [
            label(key), key === "instrument" ? marketLabel(value) : typeof value === "object" ? JSON.stringify(value) : value,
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
      } catch (error) {
        if (!life.signal.aborted && error.name !== "AbortError" &&
            !(silentUnauthorized && error.status === 401)) showError(error);
      }
    }

    async function submit(command) {
      if (busy || !connected || snapshot.role !== "operator" || !element("stale").hidden) return;
      const active = session.signal;
      busy = true;
      stateVersion++;
      showError(null);
      retry = null;
      lastCommand = { ...command, status: "queued" };
      commandNote = "Waiting for confirmation";
      renderState();
      try {
        const receipt = await request("commands", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(command),
        });
        if (receipt.id !== command.id || receipt.action !== command.action ||
            !["queued", "applied", "rejected"].includes(receipt.status)) throw new Error();
        lastCommand = receipt;
        commandNote = "";
      } catch (error) {
        if (active.aborted || life.signal.aborted) {
          if (error.status === 401) showError(error);
          return;
        }
        if (error.status >= 400 && error.status < 500 && error.status !== 408) {
          lastCommand = { ...command, status: "rejected" };
          commandNote = "";
          showError(error);
        } else {
          retry = command;
          lastCommand = null;
          commandNote = "Receipt unknown. Retry with the same reference.";
        }
        return;
      } finally {
        if (!active.aborted) {
          busy = false;
          element("refresh").disabled = false;
          renderState();
        }
      }
      await attempt(state);
      if (!active.aborted) await attempt(() => journal(true));
    }

    const on = (target, event, task) => target.addEventListener(event, task, { signal: life.signal });
    on(window, "qtrade-translated", () => {
      renderLabels();
      setConnecting(element("login").disabled);
      element("error").textContent = translate(lastError);
      if (connected) {
        renderJournal(events, true);
        renderState();
      }
    });
    async function connect(silent) {
      const active = session.signal;
      showError(null);
      setConnecting(true);
      await attempt(async () => {
        await state();
        if (connected && !active.aborted && !accessView()) await journal(true);
      }, silent);
      if (active.aborted) return;
      if (!connected) token = "";
      setConnecting(false);
    }
    on(element("connect"), "submit", (event) => {
      event.preventDefault();
      if (element("login").disabled || element("connect").hidden) return;
      token = element("token").value.trim();
      element("token").value = "";
      if (!token) {
        showError(new RequestFailure(401, "Enter a valid operations token to connect."));
        return;
      }
      void connect(false);
    });
    on(element("refresh"), "click", () => void attempt(state));
    on(element("receipt"), "click", () => {
      const receipt = retry ?? lastCommand;
      if (receipt) filterReference(receipt.id);
    });
    on(element("disconnect"), "click", () => { showLogin(); showError(null); element("token").focus(); });
    on(element("journal-filter"), "submit", (event) => {
      event.preventDefault();
      void attempt(() => journal(true));
    });
    on(element("journal"), "click", (event) => {
      const reference = event.target.dataset.reference;
      if (!reference) return;
      filterReference(reference);
    });
    function filterReference(reference) {
      element("kind").value = "";
      element("reference").value = reference;
      element("reference").focus();
      void attempt(() => journal(true));
    }
    on(element("clear"), "click", () => {
      element("journal-filter").reset();
      void attempt(() => journal(true));
    });
    on(element("kind"), "change", () => void attempt(() => journal(true)));
    on(element("more"), "click", () => void attempt(() => journal(false)));
    on(element("export"), "click", () => void attempt(async () => {
      showError(null);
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
        if (action === "close_position" && !window.confirm(translate("Sell the simulated position? The bot will keep its current mode."))) return;
        if (action === "cancel_pending" && !window.confirm(translate("Cancel orders not yet submitted? The position stays open."))) return;
        const id = Array.from(crypto.getRandomValues(new Uint8Array(32)),
          (value) => value.toString(16).padStart(2, "0")).join("");
        void submit({ id, action });
      });
    }
    const tick = async () => {
      if (!life.signal.aborted && !document.hidden && connected && !busy && !element("refresh").disabled) await attempt(state);
      if (!life.signal.aborted) poll = setTimeout(tick, 5000);
    };
    on(document, "visibilitychange", () => {
      if (!connected) return;
      if (document.hidden) {
        element("stale").hidden = false;
        renderState();
      } else if (!busy) void attempt(state);
    });
    life.signal.addEventListener("abort", () => {
      clearTimeout(poll);
      showLogin();
    });
    this.changeView = () => {
      element("token").value = "";
      renderView();
      if (connected && !accessView()) void attempt(() => journal(true));
    };
    renderView();
    if (!this.hasAttribute("data-token-required")) {
      void connect(true);
    }
    poll = setTimeout(tick, 5000);
  }

  disconnectedCallback() {
    this.stop?.();
    this.changeView = null;
  }
}

if (!customElements.get("qtrade-bot-panel")) customElements.define("qtrade-bot-panel", BotPanel);
