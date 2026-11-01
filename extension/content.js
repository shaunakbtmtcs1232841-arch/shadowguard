/* Page-side guard: capture events before site handlers can submit a prompt. */
(function () {
  "use strict";
  const rules = globalThis.ShadowGuardRules;
  if (!rules) return;
  // Set to true while troubleshooting browser event handling.
  const DEBUG_EVENTS = false;

  function editorFrom(target) {
    const element = target && target.nodeType === 1 ? target : target && target.parentElement;
    if (!element) return null;
    const editor = element.closest("textarea, [contenteditable='true'], [role='textbox']");
    if (!editor || editor.disabled || editor.readOnly || editor.getAttribute("aria-disabled") === "true") return null;
    // Avoid treating ordinary form fields as prompts; contenteditable and multiline fields are likely editors.
    if (editor.tagName === "TEXTAREA" || editor.isContentEditable || editor.getAttribute("role") === "textbox") return editor;
    return null;
  }

  function editorText(editor) {
    return editor ? (editor.value !== undefined ? editor.value : editor.innerText || editor.textContent || "") : "";
  }

  function showWarning(findings) {
    let banner = document.getElementById("shadowguard-prompt-warning");
    if (!banner) {
      banner = document.createElement("div");
      banner.id = "shadowguard-prompt-warning";
      banner.setAttribute("role", "alert");
      Object.assign(banner.style, { position: "fixed", top: "12px", left: "50%", transform: "translateX(-50%)", zIndex: "2147483647", maxWidth: "min(700px, 90vw)", padding: "14px 18px", border: "2px solid #991b1b", borderRadius: "8px", background: "#fee2e2", color: "#7f1d1d", font: "600 14px/1.45 sans-serif", boxShadow: "0 4px 18px #0004" });
      (document.body || document.documentElement).appendChild(banner);
    }
    banner.textContent = "ShadowGuard stopped this prompt. Remove sensitive data before sending. Found: " + findings.map(f => f.type + " (" + f.masked_value + ")").join(", ");
    clearTimeout(banner._hideTimer);
    banner._hideTimer = setTimeout(() => banner.remove(), 10000);
  }

  function block(event, text) {
    const findings = rules.scanText(text);
    if (!findings.length) return false;
    event.preventDefault();
    event.stopImmediatePropagation();
    showWarning(findings);
    browser.storage.local.get({ blockedAttempts: 0 }).then(data => browser.storage.local.set({ blockedAttempts: data.blockedAttempts + 1 })).catch(() => {});
    return true;
  }

  function debugEvent(event, button, decision) {
    if (DEBUG_EVENTS) console.debug("[ShadowGuard] prompt send check", { event: event.type, clicked: event.target, button: button, decision: decision });
  }

  function editorInComposer(button) {
    // Walk outward from the button; the nearest ancestor containing an editor
    // is the shared composer container, even when the icon is the click target.
    let container = button;
    while (container && container !== document.documentElement) {
      const editor = container.querySelector && container.querySelector("textarea, [contenteditable='true'], [role='textbox']");
      if (editor && editorFrom(editor)) return { container: container, editor: editor };
      container = container.parentElement;
    }
    return null;
  }

  function checkSend(event) {
    const target = event.target && event.target.nodeType === 1 ? event.target : event.target && event.target.parentElement;
    if (!target) return;
    // Always resolve nested icon/span targets to their actual button first.
    const button = target.closest("button, [role='button']");
    if (!button) {
      debugEvent(event, null, "no button");
      return;
    }
    const label = [button.getAttribute("aria-label"), button.getAttribute("title")].filter(Boolean).join(" ");
    const composer = editorInComposer(button);
    const isSend = /send/i.test(label) || button.getAttribute("type") === "submit" || !!composer;
    if (!isSend) {
      debugEvent(event, button, "not a send button");
      return;
    }
    const editor = composer ? composer.editor : button.closest("form") && button.closest("form").querySelector("textarea, [contenteditable='true'], [role='textbox']");
    const text = editorFrom(editor) ? editorText(editor) : "";
    const findings = rules.scanText(text);
    debugEvent(event, button, findings.length ? "blocked" : "allowed");
    if (findings.length) {
      event.preventDefault();
      event.stopImmediatePropagation();
      showWarning(findings);
      browser.storage.local.get({ blockedAttempts: 0 }).then(data => browser.storage.local.set({ blockedAttempts: data.blockedAttempts + 1 })).catch(() => {});
    }
  }

  document.addEventListener("keydown", event => {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    const editor = editorFrom(event.target);
    if (editor) block(event, editorText(editor));
  }, true);

  // Register at document scope during document_start so the guard runs before
  // handlers installed later by the site. Checking multiple input phases also
  // protects pages that submit on pointer or touch rather than click.
  for (const eventName of ["pointerdown", "mousedown", "click", "touchstart"]) {
    document.addEventListener(eventName, checkSend, true);
  }
  document.addEventListener("submit", event => {
    const form = event.target;
    if (!form || !form.querySelector) return;
    const editor = form.querySelector("textarea, [contenteditable='true'], [role='textbox']");
    if (!editorFrom(editor)) return;
    const findings = rules.scanText(editorText(editor));
    if (!findings.length) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    showWarning(findings);
    browser.storage.local.get({ blockedAttempts: 0 }).then(data => browser.storage.local.set({ blockedAttempts: data.blockedAttempts + 1 })).catch(() => {});
  }, true);

  document.addEventListener("paste", event => {
    const editor = editorFrom(event.target);
    if (!editor) return;
    const pasted = event.clipboardData && event.clipboardData.getData("text/plain");
    if (pasted) block(event, pasted);
  }, true);
})();
