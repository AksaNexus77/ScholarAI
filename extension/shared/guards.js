// Shared runtime guards for the ScholarAI extension contexts.
// Loaded as a classic script in content scripts and imported by the module
// service worker. Keep this file free of DOM/chrome side effects.

(() => {
  "use strict";

  const API_BASE = "https://api.scholarai.example";
  const ALLOWED_PORTAL_SUFFIX = "scholarai.example";
  const COMMAND_KINDS = Object.freeze([
    "inspect",
    "fill",
    "select",
    "attach",
    "next",
    "readback",
    "submit",
  ]);
  const MAX_URL_LENGTH = 2048;
  const MAX_TOKEN_LENGTH = 4096;
  const MAX_TEXT_LENGTH = 5000;

  function isRecord(value) {
    return typeof value === "object" && value !== null && !Array.isArray(value);
  }

  function isNonEmptyString(value, maxLength = 512) {
    return (
      typeof value === "string" &&
      value.trim().length > 0 &&
      value.length <= maxLength
    );
  }

  function parseHttpsUrl(value) {
    if (
      typeof value !== "string" ||
      value.length === 0 ||
      value.length > MAX_URL_LENGTH
    ) {
      return null;
    }
    try {
      const url = new URL(value);
      return url.protocol === "https:" ? url : null;
    } catch {
      return null;
    }
  }

  function isAllowedPortalUrl(value) {
    const url = parseHttpsUrl(value);
    if (!url) return false;
    const host = url.hostname.toLowerCase();
    return (
      host === ALLOWED_PORTAL_SUFFIX ||
      host.endsWith(`.${ALLOWED_PORTAL_SUFFIX}`)
    );
  }

  function canonicalOrigin(value) {
    if (!isAllowedPortalUrl(value)) return null;
    const url = parseHttpsUrl(value);
    return url ? url.origin : null;
  }

  function isBoundOrigin(pageUrl, expectedOrigin) {
    const page = parseHttpsUrl(pageUrl);
    const expected = parseHttpsUrl(expectedOrigin);
    if (!page || !expected) return false;
    if (
      !isAllowedPortalUrl(page.href) ||
      !isAllowedPortalUrl(expected.href)
    ) {
      return false;
    }
    return page.origin === expected.origin;
  }

  function isExtensionPageSender(sender, extensionId) {
    if (!isRecord(sender) || typeof extensionId !== "string" || !extensionId) {
      return false;
    }
    if (sender.id !== extensionId || sender.tab) return false;
    return (
      typeof sender.url === "string" &&
      sender.url.startsWith(`chrome-extension://${extensionId}/`)
    );
  }

  function isContentScriptSender(sender, extensionId) {
    if (!isRecord(sender) || typeof extensionId !== "string" || !extensionId) {
      return false;
    }
    if (sender.id !== extensionId || !isRecord(sender.tab)) return false;
    return Number.isInteger(sender.tab.id) && sender.tab.id >= 0;
  }

  function normalizePairingCode(value) {
    if (typeof value !== "string") return null;
    const code = value.trim();
    if (!/^[A-Za-z0-9_-]{4,128}$/.test(code)) return null;
    return code;
  }

  function validatePairApiResponse(value) {
    if (!isRecord(value)) return null;
    if (!isNonEmptyString(value.connection_id, 128)) return null;
    if (!isNonEmptyString(value.token, MAX_TOKEN_LENGTH)) return null;
    let tokenExpiresAt = null;
    if (value.token_expires_at !== undefined && value.token_expires_at !== null) {
      if (
        typeof value.token_expires_at !== "string" ||
        Number.isNaN(Date.parse(value.token_expires_at))
      ) {
        return null;
      }
      tokenExpiresAt = value.token_expires_at;
    }
    return {
      connectionId: value.connection_id.trim(),
      token: value.token,
      tokenExpiresAt,
    };
  }

  function validateCommand(raw, nowMs = Date.now()) {
    if (!isRecord(raw)) return null;
    if (!isNonEmptyString(raw.id, 128)) return null;
    if (!isNonEmptyString(raw.application_id, 128)) return null;
    if (!Number.isSafeInteger(raw.seq) || raw.seq <= 0) return null;
    if (!COMMAND_KINDS.includes(raw.kind)) return null;
    if (!isRecord(raw.payload)) return null;
    if (typeof raw.expires_at !== "string") return null;
    const expiresAtMs = Date.parse(raw.expires_at);
    if (Number.isNaN(expiresAtMs) || expiresAtMs <= nowMs) return null;
    const origin = canonicalOrigin(raw.payload.origin);
    if (!origin) return null;
    return {
      id: raw.id,
      seq: raw.seq,
      application_id: raw.application_id,
      kind: raw.kind,
      payload: { ...raw.payload, origin },
      expires_at: raw.expires_at,
      expiresAtMs,
    };
  }

  function validateCommandsResponse(data, nowMs = Date.now()) {
    if (!isRecord(data) || !Array.isArray(data.items)) return null;
    const commands = [];
    for (const item of data.items) {
      const command = validateCommand(item, nowMs);
      if (command) commands.push(command);
    }
    commands.sort((a, b) => a.seq - b.seq);
    return commands;
  }

  function validateCommandResult(value, kind) {
    if (!isRecord(value)) return null;
    if (value.state !== "completed" && value.state !== "failed") return null;
    const result = { state: value.state };
    if (value.readback !== undefined) {
      if (!isRecord(value.readback)) return null;
      result.readback = value.readback;
    }
    if (value.error !== undefined && value.error !== null) {
      if (!isRecord(value.error)) return null;
      if (!isNonEmptyString(value.error.code, 128)) return null;
      if (!isNonEmptyString(value.error.message, 500)) return null;
      result.error = {
        code: value.error.code,
        message: value.error.message,
      };
      if (typeof value.error.field_key === "string") {
        result.error.field_key = value.error.field_key.slice(0, 128);
      }
    }
    if (result.state === "failed" && !result.error) return null;
    if (
      result.state === "completed" &&
      (kind === "inspect" || kind === "readback") &&
      !result.readback
    ) {
      return null;
    }
    return result;
  }

  globalThis.ScholarAIGuards = Object.freeze({
    API_BASE,
    ALLOWED_PORTAL_SUFFIX,
    COMMAND_KINDS,
    MAX_TEXT_LENGTH,
    isRecord,
    isNonEmptyString,
    isAllowedPortalUrl,
    canonicalOrigin,
    isBoundOrigin,
    isExtensionPageSender,
    isContentScriptSender,
    normalizePairingCode,
    validatePairApiResponse,
    validateCommand,
    validateCommandsResponse,
    validateCommandResult,
  });
})();
