"use strict";
const categories = ["Sensitive keywords", ...new Set(ShadowGuardRules.RULES.patterns.map(rule => rule.type))];
const list = document.getElementById("categories");
categories.forEach(category => { const item = document.createElement("li"); item.textContent = category; list.appendChild(item); });
browser.storage.local.get({ blockedAttempts: 0 }).then(data => { document.getElementById("count").textContent = data.blockedAttempts; });
browser.storage.onChanged.addListener((changes, area) => { if (area === "local" && changes.blockedAttempts) document.getElementById("count").textContent = changes.blockedAttempts.newValue; });
