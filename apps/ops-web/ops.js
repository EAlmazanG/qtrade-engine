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
        <button>Refresh journal</button>
      </form>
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
  return typeof value === "string" ? value.replaceAll("_", " ") : "—";
}

function timestamp(value) {
  return typeof value === "string" ? value.replace("T", " ").replace(/(\.\d+)?(Z|\+00:00)$/, "") : "—";
}

function renderValues(target, rows) {
  const values = rows.map(([name, value]) => {
    const group = document.createElement("div");
    const title = document.createElement("dt");
    const detail = document.createElement("dd");
    title.textContent = name;
    detail.textContent = value ?? "—";
    group.append(title, detail);
    return group;
  });
  target.replaceChildren(...values);
}

class BotPanel extends HTMLElement {
  connectedCallback() {
    this.innerHTML = panel;
    const element = (name) => this.querySelector(`[data-ui="${name}"]`);
    const life = new AbortController();
    this.stop = () => life.abort();
    let token = "";
    let cursor = null;
    let lastCommand = null;
    let retry = null;
    let busy = false;
    let connected = false;
    let session = new AbortController();
    let poll;

    const showError = (error) => {
      element("error").hidden = !error;
      element("error").textContent = error?.message ?? "";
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
      element("role").textContent = payload.role === "operator" ? "Operator access" : "Auditor access";
      const current = payload.state;
      const age = Date.now() - Date.parse(current?.heartbeat ?? "");
      const stateCode = !current || current.status === "starting" ? "starting"
        : age >= 0 && age < 90_000 ? current.status : "heartbeat_stale";
      const notice = warnings.get(stateCode) ?? "";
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

    async function journal(reset) {
      const params = new URLSearchParams({ limit: "50" });
      const reference = element("reference").value.trim();
      if (reference) params.set("reference", reference);
      if (!reset && cursor !== null) params.set("after", String(cursor));
      const page = await request("journal?" + params);
      const fragment = document.createDocumentFragment();
      for (const event of page.items) {
        const row = document.createElement("tr");
        for (const value of [timestamp(event.time), label(event.kind), event.reference]) {
          row.insertCell().textContent = value;
        }
        const details = document.createElement("details");
        const summary = document.createElement("summary");
        const payload = document.createElement("pre");
        summary.textContent = "Details";
        payload.textContent = JSON.stringify(event.payload, null, 2);
        details.append(summary, payload);
        row.insertCell().append(details);
        fragment.append(row);
      }
      if (!page.items.length && reset) {
        const row = document.createElement("tr");
        const cell = row.insertCell();
        cell.colSpan = 4;
        cell.textContent = "No events match this view.";
        fragment.append(row);
      }
      if (reset) element("journal").replaceChildren(fragment);
      else element("journal").append(fragment);
      cursor = page.next_cursor;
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
        element("command").textContent = "Command received";
        await state();
        await journal(true);
      });
      busy = false;
      buttons.forEach((button) => { button.disabled = false; });
    }

    const on = (target, event, task) => target.addEventListener(event, task, { signal: life.signal });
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
        if (action === "close_position" && !window.confirm("Close the current simulated position?")) return;
        if (action === "cancel_pending" && !window.confirm("Cancel pending simulated orders?")) return;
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
