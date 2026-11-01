/* Shared detection rules for Firefox and plain Node tests. */
(function (root) {
  "use strict";

  const RULES = {
    approvedSites: ["claude.ai", "anthropic.com"],
    keywords: ["password", "passwd", "pwd", "passcode", "pin", "secret", "credentials", "session key", "session id", "api key", "private key", "token"],
    patterns: [
      { type: "credential pair", regex: /\b(?:username|user|login)\s*[:=]\s*[^\s,;]+[\s,;]+(?:password|passwd|pwd)\s*[:=]\s*[^\s,;]+/gi },
      { type: "JWT token", regex: /\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b/g },
      { type: "bearer token", regex: /\bBearer\s+[A-Za-z0-9._~+\/-]{12,}={0,2}/gi },
      { type: "session ID", regex: /\bsession_id\s*[=:]\s*[A-Za-z0-9._-]{4,}/gi },
      { type: "API key", regex: /\b(?:sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16})\b/g },
      { type: "API key", regex: /\b(?=[A-Za-z0-9+/=_-]{32,}\b)(?=[A-Za-z0-9+/=_-]*[A-Z])(?=[A-Za-z0-9+/=_-]*[a-z])(?=[A-Za-z0-9+/=_-]*\d)[A-Za-z0-9+/=_-]{32,}\b/g },
      { type: "private key", regex: /-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----/g },
      { type: "employee ID", regex: /\bEMP\d{4,6}\b/gi },
      { type: "Aadhaar number", regex: /\b(?:\d{12}|\d{4}[- ]\d{4}[- ]\d{4})\b/g },
      { type: "PAN number", regex: /\b[A-Z]{5}\d{4}[A-Z]\b/gi },
      { type: "Indian mobile number", regex: /(?<!\d)(?:\+91[- ]?|0)?[6-9]\d{9}(?!\d)/g },
      { type: "email address", regex: /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/gi }
    ]
  };

  function mask(value) {
    const compact = String(value).replace(/\s+/g, "");
    if (compact.length <= 4) return "*".repeat(compact.length);
    return compact.slice(0, 4) + "*".repeat(Math.min(12, compact.length - 4));
  }

  function scanText(text) {
    const source = String(text || "");
    const findings = [];
    const seen = new Set();
    function add(type, value) {
      const key = type + ":" + value;
      if (!seen.has(key)) {
        seen.add(key);
        findings.push({ type: type, masked_value: mask(value) });
      }
    }
    for (const keyword of RULES.keywords) {
      const escaped = keyword.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
      const match = new RegExp("\\b" + escaped + "\\b", "i").exec(source);
      if (match) add("sensitive keyword: " + keyword, match[0]);
    }
    for (const rule of RULES.patterns) {
      rule.regex.lastIndex = 0;
      let match;
      while ((match = rule.regex.exec(source)) !== null) {
        add(rule.type, match[0]);
        if (match[0].length === 0) rule.regex.lastIndex++;
      }
    }
    return findings;
  }

  const api = { RULES: RULES, scanText: scanText };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.ShadowGuardRules = api;
})(typeof globalThis !== "undefined" ? globalThis : this);
