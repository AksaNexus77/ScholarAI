import test from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
await import(pathToFileURL(path.join(repoRoot, "extension/shared/guards.js")).href);
const guards = globalThis.ScholarAIGuards;

const EXT_ID = "test-extension-id";
const POPUP_SENDER = {
  id: EXT_ID,
  url: `chrome-extension://${EXT_ID}/popup.html`,
};
const contentSender = (tabId = 7) => ({
  id: EXT_ID,
  tab: { id: tabId },
  url: "https://portal.scholarai.example/apply",
});

function createChromeMock() {
  const store = {};
  const listeners = { message: null, alarm: null, installed: null, startup: null };
  const createdAlarms = [];
  const clearedAlarms = [];
  const sentTabMessages = [];
  let tabHandler = async () => {
    throw new Error("no content script handler");
  };
  const chrome = {
    runtime: {
      id: EXT_ID,
      onMessage: { addListener: (fn) => (listeners.message = fn) },
      onInstalled: { addListener: (fn) => (listeners.installed = fn) },
      onStartup: { addListener: (fn) => (listeners.startup = fn) },
    },
    storage: {
      session: {
        async get(keys) {
          const list = typeof keys === "string" ? [keys] : keys;
          const out = {};
          for (const key of list) {
            if (Object.hasOwn(store, key)) out[key] = store[key];
          }
          return out;
        },
        async set(values) {
          Object.assign(store, values);
        },
        async remove(keys) {
          for (const key of keys) delete store[key];
        },
        async setAccessLevel() {},
      },
    },
    alarms: {
      create(name, info) {
        createdAlarms.push({ name, info });
        return Promise.resolve();
      },
      clear(name) {
        clearedAlarms.push(name);
        return Promise.resolve(true);
      },
      onAlarm: { addListener: (fn) => (listeners.alarm = fn) },
    },
    tabs: {
      sendMessage(tabId, message) {
        sentTabMessages.push({ tabId, message });
        return tabHandler(tabId, message);
      },
    },
  };
  return {
    chrome,
    store,
    listeners,
    createdAlarms,
    clearedAlarms,
    sentTabMessages,
    setTabHandler(fn) {
      tabHandler = fn;
    },
  };
}

let importCounter = 0;
async function loadBackground() {
  const mock = createChromeMock();
  globalThis.chrome = mock.chrome;
  await import(
    `${pathToFileURL(path.join(repoRoot, "extension/background.js")).href}?test=${++importCounter}`
  );
  await new Promise((resolve) => setTimeout(resolve, 0));
  return mock;
}

function installFetch(handler) {
  const calls = [];
  globalThis.fetch = async (url, options = {}) => {
    const call = {
      url: String(url),
      options,
      body: options.body ? JSON.parse(options.body) : undefined,
    };
    calls.push(call);
    const response = await handler(call);
    return {
      ok: (response.status ?? 200) >= 200 && (response.status ?? 200) < 300,
      status: response.status ?? 200,
      json: async () => response.body,
      text: async () => JSON.stringify(response.body ?? {}),
    };
  };
  return calls;
}

function dispatchMessage(mock, message, sender) {
  return new Promise((resolve) => {
    const keepOpen = mock.listeners.message(message, sender, resolve);
    if (keepOpen === false) resolve(undefined);
  });
}

function command(overrides = {}) {
  return {
    id: "cmd-1",
    seq: 1,
    application_id: "app-1",
    kind: "inspect",
    payload: { origin: "https://portal.scholarai.example" },
    expires_at: new Date(Date.now() + 60_000).toISOString(),
    ...overrides,
  };
}

test("guards enforce HTTPS portal origins and exact bound origins", () => {
  assert.equal(guards.isAllowedPortalUrl("https://scholarai.example/apply"), true);
  assert.equal(guards.isAllowedPortalUrl("https://portal.scholarai.example/apply"), true);
  assert.equal(guards.isAllowedPortalUrl("http://portal.scholarai.example/apply"), false);
  assert.equal(guards.isAllowedPortalUrl("https://scholarai.example.evil.test/apply"), false);
  assert.equal(guards.isAllowedPortalUrl("https://evil-scholarai.example/apply"), false);
  assert.equal(
    guards.isBoundOrigin(
      "https://portal.scholarai.example/apply",
      "https://portal.scholarai.example"
    ),
    true
  );
  assert.equal(
    guards.isBoundOrigin(
      "https://portal.scholarai.example/apply",
      "https://other.scholarai.example"
    ),
    false
  );
  assert.equal(
    guards.isBoundOrigin(
      "https://portal.scholarai.example:8443/apply",
      "https://portal.scholarai.example"
    ),
    false
  );
});

test("guards validate pairing, sender, commands, and results", () => {
  assert.equal(guards.normalizePairingCode("  abcd-1234  "), "abcd-1234");
  assert.equal(guards.normalizePairingCode("bad code\n"), null);
  assert.equal(guards.isExtensionPageSender(POPUP_SENDER, EXT_ID), true);
  assert.equal(guards.isExtensionPageSender(contentSender(), EXT_ID), false);
  assert.equal(
    guards.isExtensionPageSender({ id: EXT_ID, url: "chrome-extension://other/popup.html" }, EXT_ID),
    false
  );
  assert.equal(guards.isContentScriptSender(contentSender(), EXT_ID), true);
  assert.equal(guards.isContentScriptSender(POPUP_SENDER, EXT_ID), false);
  assert.equal(guards.isContentScriptSender({ id: "other", tab: { id: 1 } }, EXT_ID), false);
  assert.equal(
    guards.validatePairApiResponse({ connection_id: "c1", token: "secret-token" }).connectionId,
    "c1"
  );
  assert.equal(guards.validatePairApiResponse({ connection_id: "c1" }), null);
  assert.equal(guards.validatePairApiResponse({ connection_id: "c1", token: "t", token_expires_at: "bad" }), null);
  assert.ok(guards.validateCommand(command()));
  assert.equal(guards.validateCommand(command({ kind: "eval" })), null);
  assert.equal(guards.validateCommand(command({ expires_at: "2020-01-01T00:00:00Z" })), null);
  assert.equal(guards.validateCommand(command({ payload: { origin: "http://portal.scholarai.example" } })), null);
  const parsed = guards.validateCommandsResponse({
    items: [command({ id: "cmd-2", seq: 2 }), command({ id: "bad", kind: "unknown" })],
  });
  assert.deepEqual(parsed.map((item) => item.id), ["cmd-2"]);
  assert.equal(
    guards.validateCommandResult({ state: "failed", error: { code: "x", message: "y" } }).state,
    "failed"
  );
  assert.equal(guards.validateCommandResult({ state: "failed" }), null);
  assert.equal(guards.validateCommandResult({ state: "completed" }, "readback"), null);
});

test("pairing exchanges the code and keeps the token inside background storage", async () => {
  const mock = await loadBackground();
  const calls = installFetch(async () => ({
    status: 200,
    body: {
      connection_id: "conn-1",
      token: "secret-token-value",
      token_expires_at: "2030-01-01T00:00:00Z",
    },
  }));
  const response = await dispatchMessage(
    mock,
    { type: "PAIR", code: " abcd-1234 " },
    POPUP_SENDER
  );
  assert.deepEqual(response, { ok: true, authenticated: true });
  assert.equal(calls.length, 1);
  assert.equal(calls[0].url, "https://api.scholarai.example/api/v1/browser/pair");
  assert.equal(calls[0].options.method, "POST");
  assert.deepEqual(calls[0].body, {
    code: "abcd-1234",
    device: { name: "ScholarAI Assistant", browser: "Chrome" },
  });
  assert.equal(calls[0].options.headers.Authorization, undefined);
  assert.equal(mock.store.token, "secret-token-value");
  assert.equal(mock.store.connectionId, "conn-1");
  assert.equal(JSON.stringify(response).includes("secret-token-value"), false);
  assert.ok(mock.createdAlarms.some((alarm) => alarm.name === "scholarai-poll"));
  const status = await dispatchMessage(mock, { type: "GET_STATUS" }, POPUP_SENDER);
  assert.deepEqual(status, { ok: true, authenticated: true });
});

test("content scripts cannot pair, clear, read status, or spoof portal origins", async () => {
  const mock = await loadBackground();
  installFetch(async () => ({ status: 200, body: {} }));
  for (const message of [
    { type: "PAIR", code: "abcd-1234" },
    { type: "AUTH_CLEAR" },
    { type: "GET_STATUS" },
  ]) {
    const response = await dispatchMessage(mock, message, contentSender());
    assert.deepEqual(response, { ok: false, error: "forbidden_message" });
  }
  const foreign = await dispatchMessage(
    mock,
    { type: "GET_STATUS" },
    { id: "foreign", url: "chrome-extension://foreign/popup.html" }
  );
  assert.deepEqual(foreign, { ok: false, error: "forbidden_sender" });
  const spoof = await dispatchMessage(
    mock,
    { type: "PORTAL_READY", origin: "https://scholarai.example.evil.test" },
    contentSender(9)
  );
  assert.deepEqual(spoof, { ok: false, error: "invalid_origin" });
  const ready = await dispatchMessage(
    mock,
    { type: "PORTAL_READY", origin: "https://portal.scholarai.example" },
    contentSender(9)
  );
  assert.deepEqual(ready, { ok: true });
  assert.deepEqual(mock.store.portalTabs, { "https://portal.scholarai.example": 9 });
});

test("command polling executes once, reports result, and skips duplicates", async () => {
  const mock = await loadBackground();
  const calls = installFetch(async (call) => {
    if (call.url.endsWith("/api/v1/browser/pair")) {
      return { status: 200, body: { connection_id: "conn-1", token: "token-1" } };
    }
    if (call.url.endsWith("/api/v1/browser/commands") && call.options.method !== "POST") {
      return { status: 200, body: { items: [command()] } };
    }
    if (call.url.endsWith("/api/v1/browser/commands/cmd-1/result")) {
      return { status: 200, body: { next_state: "continue" } };
    }
    throw new Error(`unexpected fetch ${call.url}`);
  });
  await dispatchMessage(mock, { type: "PAIR", code: "abcd-1234" }, POPUP_SENDER);
  await dispatchMessage(
    mock,
    { type: "PORTAL_READY", origin: "https://portal.scholarai.example" },
    contentSender(12)
  );
  mock.setTabHandler(async () => ({
    ok: true,
    result: {
      state: "completed",
      readback: {
        url: "https://portal.scholarai.example/apply",
        origin: "https://portal.scholarai.example",
        fields: [],
        files: [],
      },
    },
  }));
  await mock.listeners.alarm({ name: "scholarai-poll" });
  assert.equal(mock.sentTabMessages.length, 1);
  assert.equal(mock.sentTabMessages[0].tabId, 12);
  assert.equal(mock.sentTabMessages[0].message.type, "EXECUTE_COMMAND");
  assert.equal(mock.sentTabMessages[0].message.command.kind, "inspect");
  const resultCall = calls.find((call) => call.url.endsWith("/cmd-1/result"));
  assert.ok(resultCall);
  assert.equal(resultCall.options.headers.Authorization, "Bearer token-1");
  assert.equal(resultCall.body.state, "completed");
  // A second poll returning the same command ID must not execute it again.
  await mock.listeners.alarm({ name: "scholarai-poll" });
  assert.equal(mock.sentTabMessages.length, 1);
});

test("401 response clears token and alarm without reporting a result", async () => {
  const mock = await loadBackground();
  let commandPolls = 0;
  const calls = installFetch(async (call) => {
    if (call.url.endsWith("/api/v1/browser/pair")) {
      return { status: 200, body: { connection_id: "conn-1", token: "token-1" } };
    }
    if (call.url.endsWith("/api/v1/browser/commands")) {
      commandPolls += 1;
      return { status: 401, body: { error: "invalid_or_revoked_token" } };
    }
    throw new Error(`unexpected fetch ${call.url}`);
  });
  await dispatchMessage(mock, { type: "PAIR", code: "abcd-1234" }, POPUP_SENDER);
  await mock.listeners.alarm({ name: "scholarai-poll" });
  assert.equal(commandPolls, 1);
  assert.equal(mock.store.token, undefined);
  assert.equal(mock.store.connectionId, undefined);
  assert.ok(mock.clearedAlarms.includes("scholarai-poll"));
  assert.equal(calls.some((call) => call.url.endsWith("/result")), false);
});

test("submit reports unconfirmed on transport failure and is never retried", async () => {
  const mock = await loadBackground();
  const calls = installFetch(async (call) => {
    if (call.url.endsWith("/api/v1/browser/pair")) {
      return { status: 200, body: { connection_id: "conn-1", token: "token-1" } };
    }
    if (call.url.endsWith("/api/v1/browser/commands") && call.options.method !== "POST") {
      return {
        status: 200,
        body: {
          items: [command({ id: "submit-1", kind: "submit" })],
        },
      };
    }
    if (call.url.endsWith("/api/v1/browser/commands/submit-1/result")) {
      return { status: 200, body: { next_state: "submission_unconfirmed" } };
    }
    throw new Error(`unexpected fetch ${call.url}`);
  });
  await dispatchMessage(mock, { type: "PAIR", code: "abcd-1234" }, POPUP_SENDER);
  await dispatchMessage(
    mock,
    { type: "PORTAL_READY", origin: "https://portal.scholarai.example" },
    contentSender(12)
  );
  mock.setTabHandler(async () => {
    throw new Error("navigation destroyed content script");
  });
  await mock.listeners.alarm({ name: "scholarai-poll" });
  const resultCall = calls.find((call) => call.url.endsWith("/submit-1/result"));
  assert.ok(resultCall);
  assert.equal(resultCall.body.state, "failed");
  assert.equal(resultCall.body.error.code, "submission_unconfirmed");
  await mock.listeners.alarm({ name: "scholarai-poll" });
  assert.equal(mock.sentTabMessages.length, 1);
  const resultCalls = calls.filter((call) => call.url.endsWith("/submit-1/result"));
  assert.equal(resultCalls.length, 1);
});
