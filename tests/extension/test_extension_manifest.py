"""Chrome MV3 extension manifest, security invariants, and source guards."""

from __future__ import annotations

import json
import re
from pathlib import Path

EXTENSION_DIR = Path(__file__).resolve().parents[2] / "extension"

# Permissions that are never allowed in this extension.
FORBIDDEN_PERMISSIONS = {
    "history",
    "cookies",
    "webRequest",
    "webRequestBlocking",
    "tabs",
    "debugger",
    "management",
    "proxy",
    "nativeMessaging",
    "clipboardRead",
}


def _load_manifest() -> dict:
    return json.loads((EXTENSION_DIR / "manifest.json").read_text(encoding="utf-8"))


def _source(name: str) -> str:
    return (EXTENSION_DIR / name).read_text(encoding="utf-8")


def test_manifest_is_mv3_with_minimal_permissions() -> None:
    manifest = _load_manifest()
    assert manifest["manifest_version"] == 3
    permissions = set(manifest["permissions"])
    assert permissions <= {"storage", "activeTab", "scripting", "alarms"}
    assert {"storage", "alarms"} <= permissions
    assert "tabs" not in permissions
    for forbidden in FORBIDDEN_PERMISSIONS:
        assert forbidden not in permissions
        assert forbidden not in manifest.get("host_permissions", [])
    assert manifest["host_permissions"] == ["https://api.scholarai.example/*"]
    assert "externally_connectable" not in manifest
    assert "web_accessible_resources" not in manifest


def test_manifest_has_safe_csp_and_extension_scripts() -> None:
    manifest = _load_manifest()
    assert (
        manifest["content_security_policy"]["extension_pages"]
        == "script-src 'self'; object-src 'self'"
    )
    serialized = json.dumps(manifest).lower()
    for unsafe in ("unsafe-eval", "unsafe-inline", "http://", "<all_urls>"):
        assert unsafe not in serialized
    assert manifest["background"]["type"] == "module"


def test_no_auto_submit_or_password_capabilities() -> None:
    manifest = _load_manifest()
    assert all("scholarai.example" in h for h in manifest["host_permissions"])
    content = manifest["content_scripts"][0]
    assert all("scholarai.example" in m for m in content["matches"])
    assert content["all_frames"] is False
    assert content["js"] == ["shared/guards.js", "content.js"]


def test_background_popup_and_shared_files_present() -> None:
    manifest = _load_manifest()
    assert manifest["background"]["service_worker"] == "background.js"
    assert manifest["action"]["default_popup"] == "popup.html"
    for name in (
        "background.js",
        "content.js",
        "shared/guards.js",
        "popup.html",
        "popup.js",
    ):
        assert (EXTENSION_DIR / name).is_file(), name
    package = json.loads(_source("package.json"))
    assert package["type"] == "module"


def test_popup_uses_pairing_code_not_token_prompts() -> None:
    html = _source("popup.html").lower()
    js = _source("popup.js")
    assert 'id="pairing-code"' in html
    assert "prompt(" not in js
    assert "AUTH_SET" not in js
    assert "PAIR" in js
    assert "AUTH_CLEAR" in js
    assert "session token" not in js.lower()
    # No inline script bodies or inline event handlers in the extension page.
    scripts = re.findall(r"<script([^>]*)>(.*?)</script>", _source("popup.html"), re.S)
    assert scripts
    for attrs, body in scripts:
        assert 'src="popup.js"' in attrs
        assert body.strip() == ""
    assert not re.search(r"\son[a-z]+\s*=", html)


def test_background_enforces_sender_and_token_boundaries() -> None:
    source = _source("background.js")
    assert 'import "./shared/guards.js"' in source
    assert "isExtensionPageSender" in source
    assert "isContentScriptSender" in source
    assert "browserFetch" in source
    assert "pairWithCode" in source
    assert "pollCommands" in source
    assert "submission_unconfirmed" in source
    assert "AUTH_SET" not in source
    assert "chrome.history" not in source
    assert "document.cookie" not in source
    assert "eval(" not in source
    assert "new Function" not in source


def test_content_script_enforces_origin_and_student_actions() -> None:
    source = _source("content.js")
    assert "guards.isBoundOrigin" in source
    assert "detectStudentAction" in source
    assert "isPasswordField" in source
    assert "student_action_required" in source
    assert "submission_unconfirmed" in source
    assert "manual_attachment_required" in source
    for forbidden in (
        "form.submit()",
        "requestSubmit",
        "document.cookie",
        "chrome.history",
        "eval(",
        "new Function",
        "innerHTML",
        "chrome.storage",
    ):
        assert forbidden not in source


def test_shared_guards_are_pure_and_validate_trust_boundaries() -> None:
    source = _source("shared/guards.js")
    for forbidden in ("chrome.", "document.", "window.", "fetch("):
        assert forbidden not in source
    for guard in (
        "isAllowedPortalUrl",
        "isBoundOrigin",
        "isExtensionPageSender",
        "isContentScriptSender",
        "normalizePairingCode",
        "validatePairApiResponse",
        "validateCommand",
        "validateCommandsResponse",
        "validateCommandResult",
    ):
        assert guard in source


def test_extension_sources_have_no_remote_code_or_secret_logging() -> None:
    for name in ("background.js", "content.js", "popup.js", "shared/guards.js"):
        source = _source(name)
        for forbidden in (
            "console.log",
            "console.debug",
            "http://",
            "//cdn.",
            "api_key=",
        ):
            assert forbidden not in source, (name, forbidden)
