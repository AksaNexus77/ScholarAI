// ScholarAI Assistant — content script.
//
// Runs only on ScholarAI-allowed portal origins. It NEVER auto-fills and NEVER
// submits. The student must press an in-page "Assist" control and explicitly
// choose which fields may be filled. No passwords are read, no CAPTCHA/OTP or
// identity verification is bypassed, and no navigation/history is collected.

const ALLOWED_PORTAL_SUFFIX = "scholarai.example";

function isAllowedOrigin() {
  const host = window.location.hostname.toLowerCase();
  return host === ALLOWED_PORTAL_SUFFIX || host.endsWith(`.${ALLOWED_PORTAL_SUFFIX}`);
}

function buildAssistPanel() {
  if (document.getElementById("scholarai-assist-host")) return;
  if (!isAllowedOrigin()) return;

  const host = document.createElement("div");
  host.id = "scholarai-assist-host";
  host.style.position = "fixed";
  host.style.bottom = "16px";
  host.style.right = "16px";
  host.style.zIndex = "2147483647";
  host.style.font = "14px system-ui, sans-serif";

  const panel = document.createElement("div");
  panel.style.background = "#fff";
  panel.style.border = "1px solid #ccc";
  panel.style.borderRadius = "8px";
  panel.style.padding = "10px";
  panel.style.boxShadow = "0 4px 16px rgba(0,0,0,0.15)";

  const title = document.createElement("strong");
  title.textContent = "ScholarAI Assist";
  const hint = document.createElement("p");
  hint.textContent = "Choose which fields to fill. Nothing is submitted automatically.";
  hint.style.fontSize = "12px";
  hint.style.margin = "6px 0";

  const assistBtn = document.createElement("button");
  assistBtn.textContent = "Assist (choose fields)";
  assistBtn.addEventListener("click", () => {
    // Consequential: the student must pick fields. This scaffold opens a simple
    // prompt listing fillable fields; the real build uses a structured picker.
    const fields = Array.from(
      document.querySelectorAll("input, textarea, select")
    ).map((el) => el.name || el.id).filter(Boolean);
    if (fields.length === 0) {
      hint.textContent = "No fillable fields found.";
      return;
    }
    const chosen = window.prompt(
      "Enter field names to auto-fill (comma-separated), or leave empty to cancel:",
      fields.join(", ")
    );
    if (chosen === null) return;
    const selected = chosen.split(",").map((s) => s.trim()).filter(Boolean);
    // Only fill the explicitly selected fields with values the student provides.
    const values = window.prompt("Enter values for the selected fields (name=value pairs):");
    if (!values) return;
    const map = new Map(values.split(";").map((pair) => {
      const idx = pair.indexOf("=");
      return idx === -1 ? [pair.trim(), ""] : [pair.slice(0, idx).trim(), pair.slice(idx + 1)];
    }));
    for (const el of document.querySelectorAll("input, textarea, select")) {
      const key = el.name || el.id;
      if (selected.includes(key) && map.has(key)) {
        // Safety: never fill password fields.
        if (el.type === "password") continue;
        el.value = map.get(key) ?? "";
      }
    }
    hint.textContent = "Review your changes before submitting. Do not rely on auto-fill.";
  });

  const closeBtn = document.createElement("button");
  closeBtn.textContent = "Close";
  closeBtn.addEventListener("click", () => host.remove());

  panel.append(title, hint, assistBtn, closeBtn);
  host.appendChild(panel);
  document.body.appendChild(host);
}

buildAssistPanel();

chrome.runtime.onMessage.addListener((message) => {
  if (message?.type === "DETECT_PORTAL") {
    chrome.runtime.sendMessage({ type: "DETECT_PORTAL", detected: isAllowedOrigin() }).catch(() => {});
  }
});