"use strict";

// The only network calls the extension makes: to the ShadowGuard gateway.
const API = "http://192.168.50.1:5000";

function log(...parts) {
  console.log("[ShadowGuard]", ...parts);
}

async function request(path, options, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(API + path, Object.assign({ signal: controller.signal, cache: "no-store" }, options));
    if (!response.ok) throw new Error("gateway returned HTTP " + response.status);
    return await response.json();
  } finally {
    clearTimeout(timer);
  }
}

async function checkPrompt(text, site) {
  const started = Date.now();
  try {
    // text/plain keeps this a "simple" request, so no CORS preflight is needed.
    const result = await request("/check", {
      method: "POST",
      headers: { "Content-Type": "text/plain;charset=UTF-8" },
      body: JSON.stringify({ text: text, site: site })
    }, 8000);
    log("check:", result.decision, "layer=" + result.layer, (Date.now() - started) + " ms");
    return result;
  } catch (error) {
    const why = error && error.name === "AbortError" ? "no answer within 8 s" : String((error && error.message) || error);
    log("check failed:", why);
    // Fail closed: an unreachable gateway is never treated as ALLOW.
    return { decision: "WARN", layer: "gateway", reason: "Gateway unreachable (" + why + ")", error: true };
  }
}

async function health() {
  try {
    await request("/health", {}, 3000);
    return { online: true };
  } catch (error) {
    log("health check failed:", String((error && error.message) || error));
    return { online: false };
  }
}

// Firefox MV3: returning a Promise from the listener sends its result back.
browser.runtime.onMessage.addListener(message => {
  if (!message) return undefined;
  if (message.type === "check-prompt") return checkPrompt(String(message.text || ""), String(message.site || ""));
  if (message.type === "gateway-health") return health();
  return undefined;
});

log("background started; gateway =", API);
