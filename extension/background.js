// ScholarAI Assistant — background service worker (Manifest V3).
//
// Security model:
// - The extension talks only to the ScholarAI API browser endpoints.
// - The connection token never leaves the background service worker; popup and
//   content scripts only exchange validated messages with it.
// - Commands are executed at most once, only on the server-bound HTTPS origin
//   registered by the active content script. Submit is never retried.
// - No passwords, history, cookies, remote code, or LLM calls are used.

import "./shared/guards.js";

const guards = globalThis.ScholarAIGuards;
if (!guards) {
  throw new Error("ScholarAI guards failed to load");
}

const { API_BASE, isRecord, validatePairApiResponse, validateCommandsResponse, validateCommandResult } =
  guards;

const ALARM_NAME = "scholarai-poll";
const POLL_MINUTES = 1;
const REQUEST_TIMEOUT_MS = 15000;
const COMMAND_TIMEOUT_MS = 30000;
const MAX_HANDLED_IDS = 100;
const HANDLED_KEY = "handledCommandIds";
const PORTAL_TABS_KEY = "portalTabs";
const MAX_PORTAL_TABS = 20;

class ExtensionError extends Error {
  constructor(code) {
    super(code);
    this.code = code;
  }
}

function toErrorCode(error) {
  return error instanceof ExtensionError ? error.code : "internal_error";
}

async function fetchWithTimeout(url, options = {}) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  try {
    return await fetch(url, {
      ...options,
      signal: controller.signal,
      credentials: "omit",
      cache: "no-store",
    });
  } finally {
    clearTimeout(timer);
  }
}

async function parseJson(response) {
  try {
    return await response.json();
  } catch {
    throw new ExtensionError("invalid_response");
  }
}

async function getAuth() {
  const data = await chrome.storage.session.get(["token", "connectionId"]);
  return {
    token: typeof data.token === "string" && data.token.length > 0 ? data.token : null,
    connectionId:
      typeof data.connectionId === "string" && data.connectionId.length > 0
        ? data.connectionId
        : null,
  };
}

async function clearAuth() {
  await chrome.storage.session.remove([
    "token",
    "connectionId",
    HANDLED_KEY,
    PORTAL_TABS_KEY,
  ]);
  await Promise.resolve(chrome.alarms.clear(ALARM_NAME));
}

async function ensurePolling() {
  const { token } = await getAuth();
  if (!token) return;
  await Promise.resolve(
    chrome.alarms.create(ALARM_NAME, { periodInMinutes: POLL_MINUTES })
  );
}

// Token-bearing requests are restricted to the browser API namespace.
async function browserFetch(path, options = {}) {
  if (typeof path !== "string" || !path.startsWith("/api/v1/browser/")) {
    throw new ExtensionError("invalid_endpoint");
  }
  const { token } = await getAuth();
  if (!token) throw new ExtensionError("not_authenticated");
  const headers = {
    ...(options.headers ?? {}),
    Authorization: `Bearer ${token}`,
  };
  const response = await fetchWithTimeout(`${API_BASE}${path}`, {
    ...options,
    headers,
  });
  if (response.status === 401) {
    await clearAuth();
    throw new ExtensionError("token_revoked");
  }
  if (response.status === 403) throw new ExtensionError("forbidden");
  if (response.status === 429) throw new ExtensionError("rate_limited");
  if (!response.ok) throw new ExtensionError("api_error");
  return response;
}

async function pairWithCode(rawCode) {
  const code = guards.normalizePairingCode(rawCode);
  if (!code) throw new ExtensionError("pairing_code_invalid");
  let response;
  try {
    response = await fetchWithTimeout(`${API_BASE}/api/v1/browser/pair`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        code,
        device: { name: "ScholarAI Assistant", browser: "Chrome" },
      }),
    });
  } catch {
    throw new ExtensionError("network_error");
  }
  if (
    response.status === 401 ||
    response.status === 409 ||
    response.status === 422
  ) {
    throw new ExtensionError("pairing_code_invalid");
  }
  if (response.status === 429) throw new ExtensionError("rate_limited");
  if (!response.ok) throw new ExtensionError("pair_failed");
  const pair = validatePairApiResponse(await parseJson(response));
  if (!pair) throw new ExtensionError("invalid_response");
  await chrome.storage.session.set({
    token: pair.token,
    connectionId: pair.connectionId,
    [HANDLED_KEY]: [],
  });
  await ensurePolling();
}

async function getHandledIds() {
  const data = await chrome.storage.session.get(HANDLED_KEY);
  const ids = data[HANDLED_KEY];
  return Array.isArray(ids) ? ids.filter((id) => typeof id === "string") : [];
}

// Marking before execution gives at-most-once behavior across worker
// suspension and prevents duplicate submit clicks if a result is lost.
async function markHandled(commandId) {
  const ids = await getHandledIds();
  if (ids.includes(commandId)) return false;
  ids.push(commandId);
  await chrome.storage.session.set({
    [HANDLED_KEY]: ids.slice(-MAX_HANDLED_IDS),
  });
  return true;
}

async function registerPortalTab(origin, tabId) {
  const canonical = guards.canonicalOrigin(origin);
  if (!canonical || !Number.isInteger(tabId)) return false;
  const data = await chrome.storage.session.get(PORTAL_TABS_KEY);
  const tabs = isRecord(data[PORTAL_TABS_KEY])
    ? { ...data[PORTAL_TABS_KEY] }
    : {};
  tabs[canonical] = tabId;
  const keys = Object.keys(tabs);
  while (keys.length > MAX_PORTAL_TABS) {
    delete tabs[keys.shift()];
  }
  await chrome.storage.session.set({ [PORTAL_TABS_KEY]: tabs });
  return true;
}

async function lookupPortalTab(origin) {
  const data = await chrome.storage.session.get(PORTAL_TABS_KEY);
  const tabs = data[PORTAL_TABS_KEY];
  if (!isRecord(tabs)) return null;
  const tabId = tabs[origin];
  return Number.isInteger(tabId) ? tabId : null;
}

function failure(code, message) {
  return { state: "failed", error: { code, message } };
}

async function sendCommandToTab(tabId, command) {
  let timer;
  try {
    return await Promise.race([
      chrome.tabs.sendMessage(tabId, { type: "EXECUTE_COMMAND", command }),
      new Promise((_, reject) => {
        timer = setTimeout(
          () => reject(new ExtensionError("command_timeout")),
          COMMAND_TIMEOUT_MS
        );
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

async function executeCommand(command) {
  const tabId = await lookupPortalTab(command.payload.origin);
  if (tabId === null) {
    return failure(
      "portal_unavailable",
      "Open the bound portal page in Chrome, then retry."
    );
  }
  let response;
  try {
    response = await sendCommandToTab(tabId, command);
  } catch (error) {
    if (command.kind === "submit") {
      return failure(
        "submission_unconfirmed",
        "Submission result could not be confirmed. Verify on the portal."
      );
    }
    if (error instanceof ExtensionError && error.code === "command_timeout") {
      return failure(
        "command_timeout",
        "The portal page did not respond in time."
      );
    }
    return failure(
      "portal_unavailable",
      "The bound portal tab is not available."
    );
  }
  if (!isRecord(response) || response.ok !== true) {
    if (command.kind === "submit") {
      return failure(
        "submission_unconfirmed",
        "Submission result could not be confirmed. Verify on the portal."
      );
    }
    const error = isRecord(response) && isRecord(response.error) ? response.error : null;
    if (error && typeof error.code === "string" && error.code.length <= 128) {
      return failure(
        error.code,
        typeof error.message === "string" && error.message.length <= 500
          ? error.message
          : "The portal page rejected the command."
      );
    }
    return failure("execution_error", "The command could not be executed.");
  }
  const result = validateCommandResult(response.result, command.kind);
  if (!result) {
    if (command.kind === "submit") {
      return failure(
        "submission_unconfirmed",
        "Submission result could not be confirmed. Verify on the portal."
      );
    }
    return failure(
      "invalid_result",
      "The portal page returned an invalid result."
    );
  }
  return result;
}

async function postCommandResult(commandId, result) {
  try {
    const response = await browserFetch(
      `/api/v1/browser/commands/${encodeURIComponent(commandId)}/result`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(result),
      }
    );
    if (typeof response.text === "function") {
      await response.text();
    }
  } catch {
    // Results are not retried automatically; auth revocation is handled in
    // browserFetch and submit safety prefers at-most-once execution.
  }
}

let polling = false;

async function pollCommands() {
  if (polling) return;
  polling = true;
  try {
    const { token } = await getAuth();
    if (!token) return;
    let response;
    try {
      response = await browserFetch("/api/v1/browser/commands");
    } catch {
      return;
    }
    const data = await parseJson(response);
    const commands = validateCommandsResponse(data);
    if (!commands) return;
    for (const command of commands) {
      if (!(await markHandled(command.id))) continue;
      const result = await executeCommand(command);
      await postCommandResult(command.id, result);
    }
  } catch {
    // Keep the worker quiet; the next alarm polls again without logging data.
  } finally {
    polling = false;
  }
}

async function handleMessage(message, sender) {
  if (!isRecord(message) || typeof message.type !== "string") {
    return { ok: false, error: "invalid_message" };
  }
  const extensionId = chrome.runtime.id;
  const fromExtensionPage = guards.isExtensionPageSender(sender, extensionId);
  const fromContentScript = guards.isContentScriptSender(sender, extensionId);
  if (!fromExtensionPage && !fromContentScript) {
    return { ok: false, error: "forbidden_sender" };
  }
  if (fromContentScript) {
    if (message.type === "PING") {
      return { ok: true, name: "scholarai-assistant" };
    }
    if (message.type === "PORTAL_READY") {
      const origin = guards.canonicalOrigin(message.origin);
      if (!origin) return { ok: false, error: "invalid_origin" };
      await registerPortalTab(origin, sender.tab.id);
      return { ok: true };
    }
    return { ok: false, error: "forbidden_message" };
  }
  switch (message.type) {
    case "PING":
      return { ok: true, name: "scholarai-assistant" };
    case "PAIR":
      try {
        await pairWithCode(message.code);
        return { ok: true, authenticated: true };
      } catch (error) {
        return { ok: false, error: toErrorCode(error) };
      }
    case "AUTH_CLEAR":
      await clearAuth();
      return { ok: true };
    case "GET_STATUS": {
      const { token } = await getAuth();
      return { ok: true, authenticated: Boolean(token) };
    }
    default:
      return { ok: false, error: "unknown_message" };
  }
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  handleMessage(message, sender)
    .then((response) => sendResponse(response))
    .catch(() => sendResponse({ ok: false, error: "internal_error" }));
  return true;
});

if (chrome.runtime.onInstalled && chrome.runtime.onInstalled.addListener) {
  chrome.runtime.onInstalled.addListener(() => {
    ensurePolling().catch(() => {});
  });
}

if (chrome.runtime.onStartup && chrome.runtime.onStartup.addListener) {
  chrome.runtime.onStartup.addListener(() => {
    ensurePolling().catch(() => {});
  });
}

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm && alarm.name === ALARM_NAME) return pollCommands();
});

if (
  chrome.storage.session.setAccessLevel &&
  typeof chrome.storage.session.setAccessLevel === "function"
) {
  Promise.resolve(
    chrome.storage.session.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" })
  ).catch(() => {});
}

ensurePolling().catch(() => {});
