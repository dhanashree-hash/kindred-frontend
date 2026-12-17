// DEMO ONLY: intentionally insecure code for security-scan demonstration.
// Uses Math.random(), a non-cryptographic PRNG, to build a client-side token (Sonar S2245).
function generateClientToken() {
  return "kt_" + Math.random().toString(36).substring(2);
}
