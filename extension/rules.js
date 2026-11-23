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
      { type: "Indian mobile number", regex: /(?<!\d)(?:\+91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)/g },
      { type: "email address", regex: /\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/gi },
      { type: "OTP value", regex: /\b(?:otp|one[ -]+time[ -]+password)\b[\s\S]{0,30}\b\d{4,8}\b|\b\d{4,8}\b[\s\S]{0,30}\b(?:otp|one[ -]+time[ -]+password)\b/gi },
      { type: "credential value", regex: /\b(?:password|passwd|pass|pwd)\b\s*(?:[:=]\s*|\s+)(?=[^\s,;!?]{6,}(?:[\s,;!?]|$))(?=[^\s,;!?]*[\d\W])[^\s,;!?]{6,}/gi },
      { type: "signing secret", regex: /\bsecret\s+key\b[\s\S]{0,50}?\bis\s+[^\s,;!?]{6,}/gi }
    ]
  };

  function mask(value) {
    const compact = String(value).replace(/\s+/g, "");
    if (compact.length <= 4) return "*".repeat(compact.length);
    return compact.slice(0, 4) + "*".repeat(Math.min(12, compact.length - 4));
  }

  function normalizeWord(value) {
    return String(value).toLowerCase()
      .replace(/[@]/g, "a").replace(/[0]/g, "o").replace(/[1]/g, "i")
      .replace(/[3]/g, "e").replace(/[4]/g, "a").replace(/[5$]/g, "s")
      .replace(/[ ._-]/g, "");
  }

  function editDistanceAtMostOne(left, right) {
    if (Math.abs(left.length - right.length) > 1) return false;
    let i = 0;
    let j = 0;
    let edits = 0;
    while (i < left.length && j < right.length) {
      if (left[i] === right[j]) { i++; j++; continue; }
      if (++edits > 1) return false;
      if (left.length > right.length) i++;
      else if (right.length > left.length) j++;
      else { i++; j++; }
    }
    if (i < left.length || j < right.length) edits++;
    return edits <= 1;
  }

  function keywordFindings(source, add) {
    // Keep original offsets so the warning can show a masked version of the
    // exact word, while matching a normalized copy of it.
    const words = [];
    const wordPattern = /[A-Za-z0-9@$]+/g;
    let match;
    while ((match = wordPattern.exec(source)) !== null) {
      words.push({ value: match[0], start: match.index, end: match.index + match[0].length });
    }
    const keywordForms = RULES.keywords.map(keyword => ({ original: keyword, normalized: normalizeWord(keyword) }));
    for (let start = 0; start < words.length; start++) {
      let candidate = "";
      for (let end = start; end < words.length && end - start <= 15; end++) {
        if (end > start && !/^[ ._-]*$/.test(source.slice(words[end - 1].end, words[end].start))) break;
        candidate += words[end].value;
        const normalized = normalizeWord(candidate);
        if (!normalized) continue;
        for (const keyword of keywordForms) {
          const exact = normalized === keyword.normalized;
          const fuzzy = !exact && keyword.normalized.length >= 6 && editDistanceAtMostOne(normalized, keyword.normalized);
          if (!exact && !fuzzy) continue;
          const original = source.slice(words[start].start, words[end].end);
          const type = fuzzy ? "sensitive keyword (misspelt): " + original : "sensitive keyword: " + keyword.original;
          add(type, original);
        }
      }
    }
  }

  function isPasswordLike(value) {
    return value.length >= 8 && /[A-Z]/.test(value) && /[a-z]/.test(value) && /\d/.test(value) && /[^A-Za-z0-9]/.test(value);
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
    // Bare keyword questions are topic mentions; structured value patterns below
    // still detect an exposed value even when the prompt ends with a question.
    if (!source.trim().endsWith("?")) keywordFindings(source, add);
    // Mixed-case, digit, and symbol tokens are suspicious even without a
    // nearby keyword; nearby credential words make their context clearer.
    const valuePattern = /[^\s,;]+/g;
    let valueMatch;
    while ((valueMatch = valuePattern.exec(source)) !== null) {
      const value = valueMatch[0].replace(/^[([{]+|[)\]}.,!?]+$/g, "");
      if (!isPasswordLike(value)) continue;
      const before = source.slice(Math.max(0, valueMatch.index - 80), valueMatch.index);
      const nearCredential = /(?:\bis\b|[:=])\s*(?:[\s\S]{0,50})$/i.test(before) && RULES.keywords.some(keyword => {
        const normalizedBefore = normalizeWord(before);
        return normalizedBefore.includes(normalizeWord(keyword));
      });
      if (nearCredential || isPasswordLike(value)) add("password-like value", value);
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
