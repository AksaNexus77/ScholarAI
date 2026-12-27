// ScholarAI Assistant — background service worker (Manifest V3).
//
// Security model:
// - Only the ScholarAI API origin is reachable (host_permissions).
// - No passwords, no challenge/response bypass, identity-verification bypass,
//   or browsing history collection. The extension never reads page form values
//   on its own.
// - Form assistance is user-initiated and limited to fields the student explicitly
//   allows. Consequential actions (submission) require an in-page student
//   confirmation and are NEVER performed automatically.
// - All API calls carry the student's session token stored in chrome.storage
   // (never in the page context).

const API_BASE = "https://api.scholarai.example";

// Minimum permissions only; no "history", "cookies", "webRequest", or
// "tabs" permissions are requested.

async function getToken() {
  const { token } = await chrome.storage.session.get("token");
  return token ?? null;
}

async function apiFetch(path, options = {}) {
  const token = await getToken();
  if (!token) {
    throw new Error("NOT_AUTHENTICATED");
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${token}`,
      ...(options.headers ?? {}),
    },
  });
  if (response.status === 401) {
    throw new Error("SESSION_EXPIRED");
  }
  return response;
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  (async () => {
    try {
      switch (message?.type) {
        case "PING":
          sendResponse({ ok: true, name: "scholarai-assistant" });
          break;
        case "AUTH_SET":
          await chrome.storage.session.set({ token: message.token });
          sendResponse({ ok: true });
          break;
        case "AUTH_CLEAR":
          await chrome.storage.session.remove("token");
          sendResponse({ ok: true });
          break;
        case "GET_STATUS": {
          const token = await getToken();
          sendResponse({ ok: true, authenticated: Boolean(token) });
          break;
        }
        case "DETECT_PORTAL":
          // The content script reports the detected portal; the worker does not
          // act on it without an explicit user request.
          sendResponse({ ok: true, detected: message.detected ?? null });
          break;
        default:
          sendResponse({ ok: false, error: "unknown_message" });
      }
    } catch (error) {
      sendResponse({ ok: false, error: error?.message ?? "error" });
    }
  })();
  return true; // keep the message channel open for async responses
});

// Do NOT auto-submit forms. The content script only fills fields after the
// student presses an in-page "Assist" button and chooses which fields to fill.
export {};