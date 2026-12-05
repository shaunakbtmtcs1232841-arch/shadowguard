"use strict";
const categories = ["Sensitive keywords", ...new Set(ShadowGuardRules.RULES.patterns.map(rule => rule.type))];
const list = document.getElementById("categories");
categories.forEach(category => { const item = document.createElement("li"); item.textContent = category; list.appendChild(item); });
function showCounts(counts) {
  document.getElementById("allow").textContent = counts.ALLOW || 0;
  document.getElementById("warn").textContent = counts.WARN || 0;
  document.getElementById("block").textContent = counts.BLOCK || 0;
}
browser.storage.local.get({ decisions: { ALLOW: 0, WARN: 0, BLOCK: 0 } }).then(data => showCounts(data.decisions));
browser.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes.decisions) showCounts(changes.decisions.newValue);
});
browser.runtime.sendMessage({ type: "gateway-health" }).then(result => {
  const status = document.getElementById("gateway");
  status.textContent = result.online ? "online" : "offline";
  status.style.color = result.online ? "#166534" : "#991b1b";
}).catch(() => { document.getElementById("gateway").textContent = "offline"; });

// Start a demo or test run from zero.
document.getElementById("reset").addEventListener("click", () => {
  const zero = { ALLOW: 0, WARN: 0, BLOCK: 0 };
  browser.storage.local.set({ decisions: zero, blockedAttempts: 0 }).then(() => showCounts(zero));
});
