const element = (id) => document.getElementById(id);
let token = "";
let cursor = null;
let lastCommand = null;

async function request(path, options = {}) {
  const headers = new Headers(options.headers);
  if (token) headers.set("Authorization", "Bearer " + token);
  const response = await fetch("/api/ops/v1/" + path, { ...options, headers, cache: "no-store" });
  if (response.status === 401) element("credentials").hidden = false;
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}));
    throw new Error(payload.error || "Operations request failed");
  }
  return path.endsWith(".csv") ? response.blob() : response.json();
}

async function state() {
  const payload = await request("state");
  element("credentials").hidden = true;
  element("dashboard").hidden = false;
  element("controls").hidden = payload.role !== "operator";
  const current = payload.state;
  const now = Date.now();
  const heartbeat = current?.heartbeat ? Date.parse(current.heartbeat) : 0;
  const rows = {
    Mode: payload.mode,
    Version: payload.version,
    "Confirmed mode": current?.mode ?? "Starting",
    "Runner status": now - heartbeat < 90_000 ? current.status : "Heartbeat stale",
    "Cash (EUR)": current?.cash,
    Position: current?.quantity,
    "Last closed candle": current?.last_close,
    "Last feed observation": current?.quote_at,
    "Next-open observation (ms)": current?.next_open_delay_ms,
    "Last reconciliation": current?.last_reconciled,
    "Queued commands": payload.pending_commands,
  };
  const details = element("state");
  details.replaceChildren();
  for (const [name, value] of Object.entries(rows)) {
    const title = document.createElement("dt");
    const definition = document.createElement("dd");
    title.textContent = name;
    definition.textContent = value ?? "—";
    details.append(title, definition);
  }
  if (lastCommand) {
    const command = await request("commands/" + lastCommand);
    element("command-status").textContent =
      command.action + " · " + command.status + (command.outcome ? " · " + command.outcome : "");
  }
}

async function journal(reset) {
  const query = new URLSearchParams({ limit: "50", reference: element("reference").value.trim() });
  if (!reset && cursor !== null) query.set("after", String(cursor));
  const page = await request("journal?" + query);
  if (reset) element("journal").replaceChildren();
  for (const event of page.items) {
    const row = element("journal").insertRow();
    for (const value of [event.time, event.kind, event.reference, JSON.stringify(event.payload)]) {
      row.insertCell().textContent = value;
    }
  }
  cursor = page.next_cursor;
  element("more").hidden = cursor === null;
}

function attempt(task) {
  return task().then(() => { element("error").textContent = ""; }).catch((error) => {
    element("error").textContent = error.message;
  });
}

element("credentials").addEventListener("submit", (event) => {
  event.preventDefault();
  token = element("access-token").value;
  element("access-token").value = "";
  void attempt(async () => { await state(); await journal(true); });
});
element("refresh-journal").addEventListener("click", () => void attempt(() => journal(true)));
element("more").addEventListener("click", () => void attempt(() => journal(false)));
element("export").addEventListener("click", () => void attempt(async () => {
  const url = URL.createObjectURL(await request("fills.csv"));
  const link = document.createElement("a");
  link.href = url;
  link.download = "paper-fills.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}));
document.querySelectorAll("[data-action]").forEach((button) => button.addEventListener("click", () => {
  const action = button.dataset.action;
  if (action === "close_position" && !window.confirm("Close the current simulated position?")) return;
  if (action === "cancel_pending" && !window.confirm("Cancel pending simulated orders?")) return;
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  const id = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  void attempt(async () => {
    await request("commands", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id, action }),
    });
    lastCommand = id;
    await state();
  });
}));
void attempt(async () => { await state(); await journal(true); });
setInterval(() => {
  if (!element("dashboard").hidden) void attempt(state);
}, 5000);
