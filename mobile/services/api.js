import AsyncStorage from "@react-native-async-storage/async-storage";

const DEFAULT_BASE_URL = "http://192.168.0.168:8000";

export async function getBaseUrl() {
  const saved = await AsyncStorage.getItem("backend_url");
  return saved || DEFAULT_BASE_URL;
}

export async function setBaseUrl(url) {
  await AsyncStorage.setItem("backend_url", url.replace(/\/$/, ""));
}

export async function setAccessToken(token) {
  const base = await getBaseUrl();
  const res = await fetch(`${base}/auth/token`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ access_token: token }),
  });
  if (!res.ok) throw new Error("Failed to set token");
  return res.json();
}

/** Returns cached results from last background scan — instant */
export async function fetchLatest() {
  const base = await getBaseUrl();
  const res = await fetch(`${base}/latest`);
  if (!res.ok) throw new Error(`Server error: ${res.status}`);
  return res.json();
}

/** Triggers a fresh on-demand scan (takes 30–90 seconds for 200 stocks) */
export async function triggerScan() {
  const base = await getBaseUrl();
  const res = await fetch(`${base}/scan`, { method: "POST" });
  if (!res.ok) throw new Error(`Scan failed: ${res.status}`);
  return res.json();
}

export async function fetchQuote(symbol) {
  const base = await getBaseUrl();
  const res = await fetch(`${base}/quote/${symbol}`);
  if (!res.ok) throw new Error(`Server error: ${res.status}`);
  return res.json();
}

export async function checkHealth() {
  const base = await getBaseUrl();
  const res = await fetch(`${base}/health`, { signal: AbortSignal.timeout(4000) });
  if (!res.ok) throw new Error("Backend not reachable");
  return res.json();
}
