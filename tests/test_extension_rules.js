// Run with: node tests/test_extension_rules.js
const assert = require("node:assert/strict");
const { scanText } = require("../extension/rules.js");
function hasType(text, fragment) { return scanText(text).some(f => f.type.toLowerCase().includes(fragment.toLowerCase())); }

const sensitive = [
  ["My password is tiger-123", "password"],
  ["username: alice password: summer123", "credential pair"],
  ["JWT eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c", "JWT token"],
  ["Authorization: Bearer abcdef0123456789ABCDEF", "bearer token"],
  ["session_id=abc12345", "session ID"],
  ["Use key sk-abcdefghijklmnop012345", "API key"],
  ["AWS key AKIA1234567890ABCDEF", "API key"],
  ["-----BEGIN RSA PRIVATE KEY-----", "private key"],
  ["Employee EMP123456 was added", "employee ID"],
  ["Aadhaar 2345 6789 0123", "Aadhaar"],
  ["PAN ABCDE1234F", "PAN"],
  ["Call +91 9876543210", "mobile"],
  ["Contact alex@example.com", "email"],
  ["Call +91 98765 43210", "mobile"],
  ["Call 98765-43210", "mobile"],
  ["The OTP is 482913", "OTP value"],
  ["One time password: 482913", "OTP value"],
  ["pass=welcome7", "credential value"],
  ["pwd: spring!2025", "credential value"],
  ["password Spring!2025", "credential value"],
  ["The secret key used for signing is signKey#2025", "signing secret"]
];
for (const [text, expected] of sensitive) {
  assert.ok(hasType(text, expected), `Expected ${JSON.stringify(text)} to match ${expected}`);
  for (const finding of scanText(text)) assert.equal(typeof finding.masked_value, "string");
}
for (const text of ["write a poem about the sea", "Explain how photosynthesis works", "Plan a weekend trip to Jaipur", "What is the capital of France?", "my passport expired", "how do I reset my email account", "what makes a strong password?"]) assert.deepEqual(scanText(text), [], `Expected ordinary prompt to pass: ${text}`);
for (const text of ["my passqword is Test@123", "p@ssw0rd: abc", "pass word = x", "pwd: Hello@2024"]) {
  assert.ok(scanText(text).length > 0, `Expected sensitive prompt to be blocked: ${text}`);
}
assert.ok(scanText("my passqword is Test@123").some(f => f.type.includes("sensitive keyword (misspelt): passqword")));
assert.deepEqual(scanText("My password is abc and the API key is sk-abcdefghijklmnop").map(f => f.type).sort(), ["API key", "sensitive keyword: api key", "sensitive keyword: password"]);
console.log("All extension rule tests passed.");
