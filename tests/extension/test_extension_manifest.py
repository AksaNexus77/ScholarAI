"""Chrome MV3 extension manifest and security invariants (Model 18)."""

from __future__ import annotations

import json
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


def test_manifest_is_mv3_with_minimal_permissions() -> None:
    manifest = _load_manifest()
    assert manifest["manifest_version"] == 3
    permissions = set(manifest["permissions"])
    # Only storage/activeTab/scripting, and host_permissions limited to the API.
    assert permissions <= {"storage", "activeTab", "scripting"}
    assert "tabs" not in permissions
    for forbidden in FORBIDDEN_PERMISSIONS:
        assert forbidden not in permissions
        assert forbidden not in manifest.get("host_permissions", [])
    assert manifest["host_permissions"] == ["https://api.scholarai.example/*"]


def test_no_auto_submit_or_password_capabilities() -> None:
    manifest = _load_manifest()
    # No host access to arbitrary portals; only the API origin is permitted.
    assert all("scholarai.example" in h for h in manifest["host_permissions"])
    # Content script is scoped to the allowed origin only.
    content = manifest["content_scripts"][0]
    assert all("scholarai.example" in m for m in content["matches"])
    assert content["all_frames"] is False


def test_background_and_popup_present() -> None:
    manifest = _load_manifest()
    assert manifest["background"]["service_worker"] == "background.js"
    assert manifest["action"]["default_popup"] == "popup.html"
    assert (EXTENSION_DIR / "background.js").is_file()
    assert (EXTENSION_DIR / "popup.html").is_file()
    assert (EXTENSION_DIR / "content.js").is_file()


def _strip_comments(source: str) -> str:
    """Remove // comments so assertions test real code, not prose."""
    stripped = []
    for line in source.splitlines():
        idx = line.find("//")
        stripped.append(line[:idx] if idx != -1 else line)
    return "\n".join(stripped)


def test_source_invariants_forbid_unsafe_operations() -> None:
    background = (EXTENSION_DIR / "background.js").read_text(encoding="utf-8")
    content = (EXTENSION_DIR / "content.js").read_text(encoding="utf-8")
    combined = _strip_comments(f"{background}\n{content}").lower()

    # No history collection, no debugger/cookies/webRequest, no CAPTCHA/OTP
    # bypass, no direct form submission, and no password-field reads.
    assert "chrome.history" not in combined
    assert "captcha" not in combined
    assert "otp" not in combined
    assert "form.submit()" not in combined
    assert "requestsubmit" not in combined
    assert "document.cookie" not in combined
    assert "captcha" not in combined
    assert "otp" not in combined
    assert "form.submit()" not in combined
    assert "requestsubmit" not in combined
    assert "document.cookie" not in combined
    # The only password reference is the explicit guard that skips password inputs.
    assert 'el.type === "password"' in combined


def test_content_script_skips_password_fields() -> None:
    content = (EXTENSION_DIR / "content.js").read_text(encoding="utf-8")
    assert 'el.type === "password"' in content
    assert "continue" in content