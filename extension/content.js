// ScholarAI Assistant — content script.
//
// Runs only on ScholarAI-allowed portal origins. It never reads passwords,
// writes hidden/file inputs, bypasses CAPTCHA/OTP/identity checks, or submits
// automatically. Server commands are re-validated against the bound HTTPS
// origin; low-confidence DOM changes stop the command and ask the student.

(() => {
  "use strict";

  const guards = globalThis.ScholarAIGuards;
  if (!guards) return;

  const MAX_FIELDS = 200;
  const MAX_VALUE_LENGTH = 20000;

  function isAllowedOrigin() {
    return guards.isAllowedPortalUrl(window.location.href);
  }

  function failure(code, message, fieldKey) {
    const error = { code, message };
    if (fieldKey) error.field_key = fieldKey;
    return { state: "failed", error };
  }

  function controlType(el) {
    if (el.tagName === "INPUT") {
      return (el.getAttribute("type") || "text").toLowerCase();
    }
    return el.tagName.toLowerCase();
  }

  function isPasswordField(el) {
    const type = (el.type || "").toLowerCase();
    return el.tagName === "INPUT" && type === "password";
  }

  function fieldKey(el) {
    const key = el.getAttribute("name") || el.getAttribute("id") || "";
    return key.trim();
  }

  function allControls() {
    return Array.from(document.querySelectorAll("input, textarea, select"));
  }

  function isHiddenControl(el) {
    if (
      Boolean(el.disabled) ||
      Boolean(el.hidden) ||
      controlType(el) === "hidden" ||
      el.getAttribute("aria-hidden") === "true" ||
      (el.closest && Boolean(el.closest("[hidden]"))) ||
      (typeof el.getClientRects === "function" && el.getClientRects().length === 0)
    ) {
      return true;
    }
    return false;
  }

  function hasVisibleMatch(selector) {
    return Array.from(document.querySelectorAll(selector)).some(
      (el) => !isHiddenControl(el)
    );
  }

  function detectStudentAction() {
    if (allControls().some((el) => isPasswordField(el) && !isHiddenControl(el))) {
      return "sign-in";
    }
    const selectors = [
      "[data-sitekey]",
      'iframe[src*="captcha" i]',
      'iframe[title*="captcha" i]',
      'iframe[title*="identity" i]',
      'input[name*="captcha" i]',
      'input[id*="captcha" i]',
      'textarea[name*="captcha" i]',
      'input[autocomplete="one-time-code"]',
      'input[name*="otp" i]',
      'input[id*="otp" i]',
      'input[name*="verification_code" i]',
      'input[type="checkbox"][name*="declaration" i]:not(:checked)',
      'input[type="checkbox"][id*="declaration" i]:not(:checked)',
      'input[type="checkbox"][name*="terms" i]:not(:checked)',
      'input[type="checkbox"][id*="terms" i]:not(:checked)',
      "[data-identity-verification]",
    ];
    for (const selector of selectors) {
      if (hasVisibleMatch(selector)) {
        return "verification or declaration";
      }
    }
    return null;
  }

  function findLabel(el) {
    const aria = el.getAttribute("aria-label");
    if (aria && aria.trim()) return aria.trim();
    if (el.labels && el.labels.length > 0) {
      const text = Array.from(el.labels)
        .map((label) => label.textContent || "")
        .join(" ")
        .trim();
      if (text) return text;
    }
    const placeholder = el.getAttribute("placeholder");
    return placeholder ? placeholder.trim() : "";
  }

  function isFillable(el) {
    if (!["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)) return false;
    if (isHiddenControl(el) || el.readOnly) return false;
    const type = controlType(el);
    if (
      [
        "password",
        "hidden",
        "file",
        "checkbox",
        "radio",
        "submit",
        "button",
        "reset",
        "image",
      ].includes(type)
    ) {
      return false;
    }
    return true;
  }

  function isReadable(el) {
    if (!["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)) return false;
    if (isPasswordField(el) || controlType(el) === "hidden") return false;
    if (
      ["submit", "button", "reset", "image"].includes(controlType(el)) &&
      el.tagName === "INPUT"
    ) {
      return false;
    }
    return true;
  }

  function setControlValue(el, value) {
    let proto = HTMLInputElement.prototype;
    if (el.tagName === "TEXTAREA") proto = HTMLTextAreaElement.prototype;
    else if (el.tagName === "SELECT") proto = HTMLSelectElement.prototype;
    const setter = Object.getOwnPropertyDescriptor(proto, "value")?.set;
    if (setter) setter.call(el, value);
    else el.value = value;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function findControlsByKey(key) {
    return allControls().filter((el) => fieldKey(el) === key);
  }

  function inspectPage() {
    const fields = [];
    for (const el of allControls()) {
      if (fields.length >= MAX_FIELDS) break;
      if (isPasswordField(el) || controlType(el) === "hidden") continue;
      const key = fieldKey(el);
      if (!key) continue;
      const field = {
        key: key.slice(0, 128),
        tag: el.tagName.toLowerCase(),
        type: controlType(el),
        required: Boolean(el.required),
      };
      const label = findLabel(el);
      if (label) field.label = label.slice(0, 200);
      if (el.tagName === "SELECT") {
        field.options = Array.from(el.options)
          .slice(0, 100)
          .map((option) => ({
            value: String(option.value).slice(0, 200),
            text: String(option.text).slice(0, 200),
          }));
      }
      fields.push(field);
    }
    return {
      url: window.location.href,
      origin: window.location.origin,
      fields,
      files: [],
    };
  }

  function fillFields(payload) {
    const entries = payload.fields;
    if (
      !Array.isArray(entries) ||
      entries.length === 0 ||
      entries.length > MAX_FIELDS
    ) {
      return failure("invalid_payload", "The fill command payload was invalid.");
    }
    const targets = [];
    for (const entry of entries) {
      if (
        !guards.isRecord(entry) ||
        typeof entry.key !== "string" ||
        entry.key.length === 0 ||
        entry.key.length > 128 ||
        typeof entry.value !== "string" ||
        entry.value.length > MAX_VALUE_LENGTH
      ) {
        return failure("invalid_payload", "A fill field entry was invalid.");
      }
      const matches = findControlsByKey(entry.key);
      if (matches.length === 0) {
        return failure(
          "field_not_found",
          "A requested field was not found on the page.",
          entry.key
        );
      }
      if (matches.length > 1) {
        return failure(
          "ambiguous_field",
          "A requested field matched more than one control.",
          entry.key
        );
      }
      const el = matches[0];
      if (
        isPasswordField(el) ||
        controlType(el) === "password" ||
        controlType(el) === "file"
      ) {
        return failure(
          "protected_field",
          "Protected fields cannot be filled automatically.",
          entry.key
        );
      }
      if (!isFillable(el)) {
        return failure(
          "unsupported_field",
          "A requested field cannot be filled automatically.",
          entry.key
        );
      }
      if (
        el.tagName === "SELECT" &&
        !Array.from(el.options).some((option) => option.value === entry.value)
      ) {
        return failure(
          "option_not_found",
          "The requested option was not found on the page.",
          entry.key
        );
      }
      targets.push([el, entry.value]);
    }
    for (const [el, value] of targets) {
      setControlValue(el, value);
    }
    return { state: "completed" };
  }

  function selectField(payload) {
    if (
      !guards.isRecord(payload) ||
      typeof payload.key !== "string" ||
      payload.key.length === 0 ||
      payload.key.length > 128 ||
      typeof payload.value !== "string" ||
      payload.value.length > MAX_VALUE_LENGTH
    ) {
      return failure("invalid_payload", "The select command payload was invalid.");
    }
    const matches = findControlsByKey(payload.key).filter(
      (el) => el.tagName === "SELECT"
    );
    if (matches.length === 0) {
      return failure(
        "field_not_found",
        "The requested select control was not found.",
        payload.key
      );
    }
    if (matches.length > 1) {
      return failure(
        "ambiguous_field",
        "The requested select control matched more than once.",
        payload.key
      );
    }
    const el = matches[0];
    if (isHiddenControl(el)) {
      return failure(
        "unsupported_field",
        "The requested select control is disabled or hidden.",
        payload.key
      );
    }
    const hasOption = Array.from(el.options).some(
      (option) => option.value === payload.value
    );
    if (!hasOption) {
      return failure(
        "option_not_found",
        "The requested option was not found on the page.",
        payload.key
      );
    }
    setControlValue(el, payload.value);
    return { state: "completed" };
  }

  function readbackForValue(el) {
    const type = controlType(el);
    if (type === "checkbox" || type === "radio") {
      return String(Boolean(el.checked));
    }
    const value = el.value == null ? "" : String(el.value);
    return value.slice(0, MAX_VALUE_LENGTH);
  }

  function fileReadback(el, key) {
    const file = el.files && el.files.length > 0 ? el.files[0] : null;
    return {
      requirement_id: key.slice(0, 128),
      filename:
        file && typeof file.name === "string" ? file.name.slice(0, 255) : null,
      attached: Boolean(file),
    };
  }

  function readbackPage(payload) {
    const fields = [];
    const files = [];
    const requestedKeys =
      Array.isArray(payload.keys) && payload.keys.length > 0
        ? payload.keys.filter(
            (key) =>
              typeof key === "string" && key.length > 0 && key.length <= 128
          )
        : null;
    if (requestedKeys && requestedKeys.length !== payload.keys.length) {
      return { error: failure("invalid_payload", "The readback keys were invalid.") };
    }
    if (requestedKeys) {
      for (const key of requestedKeys) {
        const matches = findControlsByKey(key).filter((el) => isReadable(el) || controlType(el) === "file");
        if (matches.length === 0) {
          return {
            error: failure(
              "field_not_found",
              "A requested readback field was not found.",
              key
            ),
          };
        }
        const nonGroup = matches.filter(
          (el) => !["checkbox", "radio"].includes(controlType(el))
        );
        if (nonGroup.length > 1) {
          return {
            error: failure(
              "ambiguous_field",
              "A requested readback field matched more than once.",
              key
            ),
          };
        }
        const fileControl = matches.find(
          (el) => controlType(el) === "file"
        );
        if (fileControl) {
          files.push(fileReadback(fileControl, key));
          continue;
        }
        if (["checkbox", "radio"].includes(controlType(matches[0]))) {
          const checked = matches.find((el) => el.checked) || matches[0];
          fields.push({ key, value: readbackForValue(checked) });
        } else {
          fields.push({ key, value: readbackForValue(matches[0]) });
        }
      }
    } else {
      for (const el of allControls()) {
        if (fields.length + files.length >= MAX_FIELDS) break;
        const key = fieldKey(el);
        if (!key) continue;
        if (controlType(el) === "file") {
          files.push(fileReadback(el, key));
          continue;
        }
        if (!isReadable(el)) continue;
        fields.push({ key: key.slice(0, 128), value: readbackForValue(el) });
      }
    }
    return {
      readback: {
        url: window.location.href,
        origin: window.location.origin,
        fields,
        files,
      },
    };
  }

  function isVisibleEnabled(el) {
    return !isHiddenControl(el) && el.getAttribute("aria-disabled") !== "true";
  }

  function controlLabel(el) {
    return (
      el.getAttribute("aria-label") ||
      el.textContent ||
      (el.tagName === "INPUT" ? el.value : "") ||
      ""
    )
      .trim()
      .replace(/\s+/g, " ");
  }

  function querySelectorControls(selector) {
    if (typeof selector !== "string" || selector.length === 0 || selector.length > 256) {
      return { error: failure("invalid_payload", "The selector payload was invalid.") };
    }
    try {
      return { elements: Array.from(document.querySelectorAll(selector)) };
    } catch {
      return { error: failure("invalid_selector", "The selector could not be used.") };
    }
  }

  function clickNavigationControl(payload) {
    let candidates;
    if (payload.selector !== undefined) {
      const result = querySelectorControls(payload.selector);
      if (result.error) return result.error;
      candidates = result.elements.filter(isVisibleEnabled);
    } else {
      candidates = Array.from(document.querySelectorAll("button, a")).filter(
        (el) =>
          isVisibleEnabled(el) &&
          /^(next|continue|back|previous)$/i.test(controlLabel(el))
      );
    }
    if (candidates.length === 0) {
      return failure("control_not_found", "No matching navigation control was found.");
    }
    if (candidates.length > 1) {
      return failure("ambiguous_control", "The navigation control is ambiguous.");
    }
    const control = candidates[0];
    if (!["BUTTON", "A"].includes(control.tagName)) {
      return failure("control_not_found", "The selected control is not a navigation button or link.");
    }
    if (!/(next|continue|back|previous)/i.test(controlLabel(control))) {
      return failure("control_not_allowed", "The selected control is not an allowed navigation action.");
    }
    control.click();
    return { state: "completed" };
  }

  function isSubmitControl(el) {
    if (el.tagName === "INPUT") {
      return controlType(el) === "submit";
    }
    if (el.tagName !== "BUTTON") return false;
    if ((el.getAttribute("type") || "").toLowerCase() === "reset") {
      return false;
    }
    return /submit|apply|finish application|send application/i.test(
      controlLabel(el)
    );
  }

  function clickSubmitControl(payload) {
    let candidates;
    if (payload.selector !== undefined) {
      const result = querySelectorControls(payload.selector);
      if (result.error) return result.error;
      candidates = result.elements.filter(
        (el) => isVisibleEnabled(el) && isSubmitControl(el)
      );
    } else {
      candidates = Array.from(document.querySelectorAll("button, input[type='submit']")).filter(
        (el) => isVisibleEnabled(el) && isSubmitControl(el)
      );
    }
    if (candidates.length === 0) {
      return failure("submit_control_not_found", "No unambiguous submit control was found.");
    }
    if (candidates.length > 1) {
      return failure("ambiguous_submit_control", "More than one submit control was found.");
    }
    try {
      candidates[0].click();
    } catch {
      return failure(
        "submit_not_triggered",
        "The submit control could not be activated. Verify on the portal."
      );
    }
    // The page has no trusted confirmation receipt here. Report unconfirmed
    // rather than claiming success; the background never retries submit.
    return failure(
      "submission_unconfirmed",
      "Submission was triggered. Verify the result on the portal."
    );
  }

  async function executeCommand(command) {
    if (!guards.isBoundOrigin(window.location.href, command.payload.origin)) {
      return failure("origin_not_allowed", "This page is not the bound destination origin.");
    }
    const blocked = detectStudentAction();
    if (blocked) {
      return failure(
        "student_action_required",
        `Complete ${blocked} manually in the portal before assistance can continue.`
      );
    }
    switch (command.kind) {
      case "inspect":
        return { state: "completed", readback: inspectPage() };
      case "fill":
        return fillFields(command.payload);
      case "select":
        return selectField(command.payload);
      case "readback": {
        const result = readbackPage(command.payload);
        return result.error || { state: "completed", readback: result.readback };
      }
      case "attach":
        return failure(
          "manual_attachment_required",
          "Attach the approved file manually in the portal."
        );
      case "next":
        return clickNavigationControl(command.payload);
      case "submit":
        return clickSubmitControl(command.payload);
      default:
        return failure("unsupported_command", "The command kind is not supported.");
    }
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
    const blocked = detectStudentAction();
    hint.textContent = blocked
      ? "Complete sign-in, verification, or declarations manually before using assistance."
      : "Choose which fields to fill. Nothing is submitted automatically.";
    hint.style.fontSize = "12px";
    hint.style.margin = "6px 0";

    const assistBtn = document.createElement("button");
    assistBtn.textContent = "Assist (choose fields)";
    assistBtn.disabled = Boolean(blocked);
    assistBtn.addEventListener("click", () => {
      if (!isAllowedOrigin() || detectStudentAction()) {
        hint.textContent = "Assistance is not available on this page state.";
        return;
      }
      const fields = allControls()
        .filter((el) => isFillable(el))
        .map((el) => fieldKey(el))
        .filter(Boolean);
      if (fields.length === 0) {
        hint.textContent = "No fillable fields found.";
        return;
      }
      const chosen = window.prompt(
        "Enter field names to fill (comma-separated), or leave empty to cancel:",
        fields.join(", ")
      );
      if (chosen === null) return;
      const selected = chosen
        .split(",")
        .map((value) => value.trim())
        .filter(Boolean);
      const values = window.prompt("Enter values for the selected fields (name=value pairs):");
      if (!values) return;
      const map = new Map(
        values.split(";").map((pair) => {
          const idx = pair.indexOf("=");
          return idx === -1
            ? [pair.trim(), ""]
            : [pair.slice(0, idx).trim(), pair.slice(idx + 1)];
        })
      );
      for (const el of allControls()) {
        const key = fieldKey(el);
        if (
          !selected.includes(key) ||
          !map.has(key) ||
          !isFillable(el) ||
          isPasswordField(el)
        ) {
          continue;
        }
        setControlValue(el, map.get(key) ?? "");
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

  if (isAllowedOrigin()) {
    buildAssistPanel();
    chrome.runtime
      .sendMessage({ type: "PORTAL_READY", origin: window.location.origin })
      .catch(() => {});
  }

  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (!sender || sender.id !== chrome.runtime.id) return false;
    if (!guards.isRecord(message) || message.type !== "EXECUTE_COMMAND") return false;
    (async () => {
      try {
        const command = guards.validateCommand(message.command);
        if (!command) {
          sendResponse({
            ok: false,
            error: {
              code: "invalid_command",
              message: "The command was invalid or expired.",
            },
          });
          return;
        }
        const result = await executeCommand(command);
        sendResponse({ ok: true, result });
      } catch {
        sendResponse({
          ok: false,
          error: {
            code: "execution_error",
            message: "The command could not be executed.",
          },
        });
      }
    })();
    return true;
  });
})();
