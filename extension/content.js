/* Page-side guard: capture events before site handlers can submit a prompt. */
(function () {
  "use strict";
  const rules = globalThis.ShadowGuardRules;
  if (!rules) return;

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

  document.addEventListener("keydown", event => {
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    const editor = editorFrom(event.target);
    if (editor) block(event, editorText(editor));
  }, true);

  document.addEventListener("click", event => {
    const target = event.target && event.target.nodeType === 1 ? event.target : event.target && event.target.parentElement;
    if (!target) return;
    const button = target.closest("button, [role='button'], input[type='submit']");
    if (!button) return;
    const label = [button.getAttribute("aria-label"), button.getAttribute("title"), button.innerText, button.value].filter(Boolean).join(" ").toLowerCase();
    const isSend = /send|submit|message/.test(label) || button.getAttribute("type") === "submit" || button.hasAttribute("data-testid") && /send/i.test(button.getAttribute("data-testid"));
    if (!isSend) return;
    const container = button.closest("form") || button.parentElement && button.parentElement.parentElement || document;
    const editor = container.querySelector("textarea, [contenteditable='true'], [role='textbox']") || document.activeElement;
    if (editorFrom(editor)) block(event, editorText(editor));
  }, true);

  document.addEventListener("paste", event => {
    const editor = editorFrom(event.target);
    if (!editor) return;
    const pasted = event.clipboardData && event.clipboardData.getData("text/plain");
    if (pasted) block(event, pasted);
  }, true);
})();
