// ScholarAI Assistant — popup logic (MV3).
// Pairs with a one-time code, disconnects the local connection, and reports
// status. The connection token is never handled or displayed here.

const statusEl = document.getElementById("status");
const codeInput = document.getElementById("pairing-code");
const connectBtn = document.getElementById("connect");
const disconnectBtn = document.getElementById("disconnect");

const ERROR_MESSAGES = {
  pairing_code_invalid: "Pairing code is invalid or expired. Generate a new code.",
  rate_limited: "Too many attempts. Wait a minute and try again.",
  network_error: "Cannot reach ScholarAI. Check your connection and try again.",
  invalid_message: "Extension request was rejected.",
  forbidden_sender: "Extension request was rejected.",
  internal_error: "Extension error. Try again.",
};

let busy = false;
let connected = false;

function render() {
  codeInput.disabled = busy || connected;
  connectBtn.disabled = busy || connected;
  disconnectBtn.disabled = busy || !connected;
}

function setStatus(message) {
  statusEl.textContent = message;
}

async function refresh() {
  render();
  try {
    const res = await chrome.runtime.sendMessage({ type: "GET_STATUS" });
    if (!res?.ok) {
      connected = false;
      setStatus("Extension error.");
      return;
    }
    connected = Boolean(res.authenticated);
    setStatus(
      connected
        ? "Connected."
        : "Not connected. Generate a pairing code in ScholarAI to connect."
    );
  } catch {
    connected = false;
    setStatus("Extension error.");
  } finally {
    render();
  }
}

connectBtn.addEventListener("click", async () => {
  const code = codeInput.value.trim();
  if (!code) {
    setStatus("Enter the pairing code from ScholarAI.");
    codeInput.focus();
    return;
  }
  busy = true;
  render();
  setStatus("Connecting…");
  try {
    const res = await chrome.runtime.sendMessage({ type: "PAIR", code });
    if (res?.ok) {
      connected = true;
      codeInput.value = "";
      setStatus("Connected.");
    } else {
      connected = false;
      setStatus(
        ERROR_MESSAGES[res?.error] ??
          "Could not connect. Generate a new pairing code and try again."
      );
    }
  } catch {
    connected = false;
    setStatus("Extension error. Try again.");
  } finally {
    busy = false;
    render();
  }
});

disconnectBtn.addEventListener("click", async () => {
  busy = true;
  render();
  try {
    await chrome.runtime.sendMessage({ type: "AUTH_CLEAR" });
  } catch {
    // Local state still refreshes below.
  }
  busy = false;
  connected = false;
  await refresh();
});

refresh();
