/* Page-side guard: capture events before site handlers can submit a prompt. */
(function () {
  "use strict";
  const rules = globalThis.ShadowGuardRules;
  if (!rules) return;
  const host = location.hostname.toLowerCase();
  const approvedHost = host === "claude.ai" || host.endsWith(".claude.ai") ||
    host === "anthropic.com" || host.endsWith(".anthropic.com");
  const authPath = /^\/(login|signin|signup|auth|oauth|magic-link)/i.test(location.pathname);
  if (!approvedHost || authPath) return;
  const UI_ROOT_ID = "shadowguard-ui";
  // Set to true while troubleshooting browser event handling.
  const DEBUG_EVENTS = false;
  let pending = false;
  let replaying = false;
  let skipNextSubmit = false;

  function eventIsInsideUi(event) {
    const target = event.target && event.target.nodeType === 1 ? event.target : event.target && event.target.parentElement;
    return !!(target && target.closest && target.closest("#" + UI_ROOT_ID));
  }

  function mountUi(element) {
    let root = document.getElementById(UI_ROOT_ID);
    if (!root) {
      root = document.createElement("div");
      root.id = UI_ROOT_ID;
      Object.assign(root.style, { position: "fixed", inset: "0", zIndex: "2147483647", pointerEvents: "none" });
      root.addEventListener("keydown", event => {
        if (event.key === "Escape") {
          const warning = root.querySelector("#shadowguard-warning");
          if (warning) warning.remove();
        }
      });
      (document.body || document.documentElement).appendChild(root);
    }
    element.style.pointerEvents = "auto";
    if (element.id === "shadowguard-prompt-warning") {
      element.title = "Click to close";
      element.style.cursor = "pointer";
      element.addEventListener("click", () => element.remove());
    }
    root.appendChild(element);
  }

  function editorFrom(target) {
    const element = target && target.nodeType === 1 ? target : target && target.parentElement;
    if (!element) return null;
    const editor = element.closest("textarea, [contenteditable='true']");
    if (!editor || editor.disabled || editor.readOnly || editor.getAttribute("aria-disabled") === "true") return null;
    // Avoid treating ordinary form fields as prompts; contenteditable and multiline fields are likely editors.
    if (editor.tagName === "TEXTAREA" || editor.isContentEditable) return editor;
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
      mountUi(banner);
    }
    banner.textContent = "ShadowGuard stopped this prompt. Remove sensitive data before sending. Found: " + findings.map(f => f.type + " (" + f.masked_value + ")").join(", ");
    clearTimeout(banner._hideTimer);
    banner._hideTimer = setTimeout(() => banner.remove(), 10000);
  }

  // Local rules block only exposed VALUES (passwords, keys, IDs...). A bare
  // keyword such as "password" or "secret" is just a topic mention, so it is
  // sent to the gateway where the ML model and LLM decide.
  function valueFindings(text) {
    return rules.scanText(text).filter(f => !/^sensitive keyword/.test(f.type));
  }

  function block(event, text) {
    const findings = valueFindings(text);
    if (!findings.length) return false;
    event.preventDefault();
    event.stopImmediatePropagation();
    showWarning(findings);
    browser.storage.local.get({ blockedAttempts: 0, decisions: { ALLOW: 0, WARN: 0, BLOCK: 0 } }).then(data => {
      data.decisions.BLOCK++;
      return browser.storage.local.set({ blockedAttempts: data.blockedAttempts + 1, decisions: data.decisions });
    }).catch(() => {});
    return true;
  }

  function siteName() { return location.hostname; }

  function clearMessages() {
    for (const id of ["shadowguard-prompt-warning", "shadowguard-warning"]) {
      const old = document.getElementById(id);
      if (old) old.remove();
    }
  }

  function gatewayCheck(text) {
    return browser.runtime.sendMessage({ type: "check-prompt", text: text, site: siteName() });
  }

  function showGatewayBlock(result) {
    let banner = document.getElementById("shadowguard-prompt-warning");
    if (!banner) {
      banner = document.createElement("div");
      banner.id = "shadowguard-prompt-warning";
      Object.assign(banner.style, { position: "fixed", top: "12px", left: "50%", transform: "translateX(-50%)", zIndex: "2147483647", maxWidth: "min(700px, 90vw)", padding: "14px 18px", border: "2px solid #991b1b", borderRadius: "8px", background: "#fee2e2", color: "#7f1d1d", font: "600 14px/1.45 sans-serif", boxShadow: "0 4px 18px #0004" });
      mountUi(banner);
    }
    banner.textContent = "ShadowGuard stopped this prompt (" + (result.layer || "gateway") + "): " + (result.reason || "Sensitive content detected");
    clearTimeout(banner._hideTimer);
    banner._hideTimer = setTimeout(() => banner.remove(), 8000);
    browser.storage.local.get({ decisions: { ALLOW: 0, WARN: 0, BLOCK: 0 } }).then(data => {
      const counts = data.decisions; counts.BLOCK++;
      return browser.storage.local.set({ decisions: counts });
    }).catch(() => {});
  }

  function warningChoice(result, onSend) {
    const box = document.createElement("div");
    box.id = "shadowguard-warning";
    box.setAttribute("role", "dialog");
    Object.assign(box.style, { position: "fixed", top: "12px", left: "50%", transform: "translateX(-50%)", zIndex: "2147483647", maxWidth: "min(700px, 90vw)", padding: "14px 18px", border: "2px solid #b45309", borderRadius: "8px", background: "#fffbeb", color: "#78350f", font: "600 14px/1.45 sans-serif", boxShadow: "0 4px 18px #0004" });
    const label = document.createElement("span");
    label.textContent = "This prompt may contain sensitive information" +
      (result && result.reason ? " (" + result.reason + ")" : "") + ". ";
    const send = document.createElement("button"); send.textContent = "Send anyway";
    const cancel = document.createElement("button"); cancel.textContent = "Cancel";
    box.append(label, send, document.createTextNode(" "), cancel);
    mountUi(box);
    send.addEventListener("click", () => { box.remove(); onSend(); });
    cancel.addEventListener("click", () => box.remove());
    browser.storage.local.get({ decisions: { ALLOW: 0, WARN: 0, BLOCK: 0 } }).then(data => {
      const counts = data.decisions; counts.WARN++;
      return browser.storage.local.set({ decisions: counts });
    }).catch(() => {});
  }

  function recordAllow() {
    browser.storage.local.get({ decisions: { ALLOW: 0, WARN: 0, BLOCK: 0 } }).then(data => {
      const counts = data.decisions; counts.ALLOW++;
      return browser.storage.local.set({ decisions: counts });
    }).catch(() => {});
  }

  function proceed(button, editor, keyEvent, originalText) {
    if (editor && editorText(editor) !== originalText) {
      if (editor.value !== undefined) editor.value = originalText;
      else editor.innerText = originalText;
      editor.dispatchEvent(new Event("input", { bubbles: true }));
    }
    replaying = true;
    setTimeout(() => { replaying = false; }, 1000);
    skipNextSubmit = true;
    setTimeout(() => { skipNextSubmit = false; }, 0);
    const sendButton = button || findSendButton(editor);
    log("sending approved prompt via", sendButton ? "send button" : "Enter key");
    if (sendButton) sendButton.click();
    else if (editor && editor.form && editor.form.requestSubmit) editor.form.requestSubmit();
    else if (editor) {
      editor.focus();
      editor.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", code: "Enter", keyCode: 13, which: 13, bubbles: true, cancelable: true }));
    }
  }

  function findSendButton(editor) {
    let container = editor && editor.parentElement;
    while (container && container !== document.documentElement) {
      if (container.matches && container.matches("body, main, [role='main']")) return null;
      const buttons = container.querySelectorAll ? container.querySelectorAll("button, [role='button']") : [];
      for (const candidate of buttons) {
        const label = [candidate.getAttribute("aria-label"), candidate.getAttribute("title")].filter(Boolean).join(" ");
        if (/send/i.test(label) || candidate.getAttribute("type") === "submit") return candidate;
      }
      container = container.parentElement;
    }
    return null;
  }

  function log(...parts) {
    console.log("[ShadowGuard]", ...parts);
  }

  function gate(event, button, editor, text, keyEvent) {
    if (replaying) { replaying = false; return; }
    if (!text || !text.trim()) return;
    if (pending) { event.preventDefault(); event.stopImmediatePropagation(); return; }
    clearMessages();
    const findings = valueFindings(text);
    if (findings.length) { log("blocked by local rule"); block(event, text); return; }
    event.preventDefault();
    event.stopImmediatePropagation();
    pending = true;
    const note = document.createElement("div");
    note.textContent = "Checking with ShadowGuard…";
    Object.assign(note.style, { position: "fixed", top: "8px", right: "8px", zIndex: "2147483647", padding: "6px 10px", background: "#e0f2fe", borderRadius: "6px", font: "13px sans-serif" });
    mountUi(note);
    log("checking prompt with gateway (" + text.length + " chars)");
    gatewayCheck(text).then(result => {
      note.remove(); pending = false;
      log("gateway decision:", result.decision, result.layer || "", result.reason || "");
      if (result.decision === "ALLOW") { recordAllow(); proceed(button, editor, keyEvent, text); }
      else if (result.decision === "BLOCK") showGatewayBlock(result);
      else warningChoice(result, () => proceed(button, editor, keyEvent, text));
    }).catch(error => {
      note.remove(); pending = false;
      log("could not reach background script:", String(error));
      warningChoice({ decision: "WARN", reason: "extension error: " + String(error) }, () => proceed(button, editor, keyEvent, text));
    });
  }

  function debugEvent(event, button, decision) {
    if (DEBUG_EVENTS) console.debug("[ShadowGuard] prompt send check", { event: event.type, clicked: event.target, button: button, decision: decision });
  }

  function editorInComposer(button) {
    const buttonForm = button.closest("form");
    if (buttonForm) {
      const editor = buttonForm.querySelector("textarea, [contenteditable='true']");
      return editor && editorFrom(editor) ? { container: buttonForm, editor: editor } : null;
    }
    // Sites without a form still put the editor and its send button in a
    // nearby composer wrapper. Stop before broad page containers.
    let container = button;
    while (container && container !== document.documentElement) {
      if (container.matches && container.matches("body, main, [role='main']")) return null;
      const editor = container.querySelector && container.querySelector("textarea, [contenteditable='true']");
      if (editor && editorFrom(editor)) return { container: container, editor: editor };
      container = container.parentElement;
    }
    return null;
  }

  function checkSend(event) {
    if (eventIsInsideUi(event)) return;
    if (replaying) { replaying = false; return; }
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
    const isSend = !!composer && (/send/i.test(label) || button.getAttribute("type") === "submit");
    if (!isSend) {
      debugEvent(event, button, "not a send button");
      return;
    }
    const editor = composer && composer.editor;
    const text = editorFrom(editor) ? editorText(editor) : "";
    if (event.type !== "click") {
      // pointerdown/mousedown/touchstart: keep the site from sending early,
      // but let the browser still produce the click that runs the check.
      if (text.trim()) event.stopImmediatePropagation();
      return;
    }
    debugEvent(event, button, "gateway check");
    gate(event, button, editor, text, false);
  }

  document.addEventListener("keydown", event => {
    if (eventIsInsideUi(event)) return;
    if (event.key === "Escape") {
      const warning = document.getElementById("shadowguard-warning");
      if (warning) warning.remove();
      return;
    }
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    const editor = editorFrom(event.target);
    if (editor) gate(event, null, editor, editorText(editor), true);
  }, true);

  // Register at document scope during document_start so the guard runs before
  // handlers installed later by the site. Checking multiple input phases also
  // protects pages that submit on pointer or touch rather than click.
  for (const eventName of ["pointerdown", "mousedown", "click", "touchstart"]) {
    document.addEventListener(eventName, checkSend, true);
  }
  document.addEventListener("submit", event => {
    if (eventIsInsideUi(event)) return;
    if (skipNextSubmit) { skipNextSubmit = false; return; }
    const form = event.target;
    if (!form || !form.querySelector) return;
    const editor = form.querySelector("textarea, [contenteditable='true'], [role='textbox']");
    if (!editorFrom(editor)) return;
    const findings = valueFindings(editorText(editor));
    if (!findings.length) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    showWarning(findings);
    browser.storage.local.get({ blockedAttempts: 0 }).then(data => browser.storage.local.set({ blockedAttempts: data.blockedAttempts + 1 })).catch(() => {});
  }, true);

  document.addEventListener("paste", event => {
    if (eventIsInsideUi(event)) return;
    const editor = editorFrom(event.target);
    if (!editor) return;
    const pasted = event.clipboardData && event.clipboardData.getData("text/plain");
    // Paste: stop exposed values before they reach the box. Everything else is
    // checked once by the gateway when the user actually sends the prompt.
    if (pasted && pasted.trim()) block(event, pasted);
  }, true);
})();
