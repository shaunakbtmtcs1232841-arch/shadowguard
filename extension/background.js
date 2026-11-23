"use strict";

const API = "http://192.168.50.1:5000";

browser.runtime.onMessage.addListener(message => {
  if (message && message.type === "check-prompt") {
    return checkPrompt(message.text, message.site);
  }
  if (message && message.type === "gateway-health") {
    return fetch(API + "/health", { signal: AbortSignal.timeout(8000) })
      .then(response => response.ok ? response.json() : Promise.reject(new Error("offline")))
      .then(() => ({ online: true })).catch(() => ({ online: false }));
  }
});

async function checkPrompt(text, site) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(API + "/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, site }),
      signal: controller.signal
    });
    if (!response.ok) throw new Error("gateway returned " + response.status);
    return await response.json();
  } catch (_error) {
    return { decision: "WARN", layer: "gateway", reason: "Gateway did not respond; review before sending" };
  } finally {
    clearTimeout(timeout);
  }
}
