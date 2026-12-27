// ScholarAI Assistant — popup logic (MV3).
// Connects/disconnects the session and reports status. No automatic actions.

const statusEl = document.getElementById("status");
const connectBtn = document.getElementById("connect");
const disconnectBtn = document.getElementById("disconnect");

async function refresh() {
  try {
    const res = await chrome.runtime.sendMessage({ type: "GET_STATUS" });
    statusEl.textContent = res?.ok
      ? res.authenticated
        ? "Connected."
        : "Not connected. Connect to use assistance."
      : "Extension error.";
  } catch {
    statusEl.textContent = "Extension error.";
  }
}

connectBtn.addEventListener("click", async () => {
  // In a real build this opens a secure OAuth flow and stores the resulting
  // session token in chrome.storage.session. This scaffold only toggles a
  // placeholder token for demonstration; it does not collect credentials.
  const placeholder = prompt("Paste a session token (development only):");
  if (placeholder) {
    await chrome.runtime.sendMessage({ type: "AUTH_SET", token: placeholder });
  }
  await refresh();
});

disconnectBtn.addEventListener("click", async () => {
  await chrome.runtime.sendMessage({ type: "AUTH_CLEAR" });
  await refresh();
});

refresh();