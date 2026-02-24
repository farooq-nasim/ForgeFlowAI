import { el } from "./dom.js";

export function base() {
  return (el.apiBase?.value || "").replace(/\/$/, "");
}

export async function api(path, options = {}) {
  let res;
  try {
    res = await fetch(`${base()}${path}`, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
  } catch (err) {
    const b = base();
    const msg = err instanceof Error ? err.message : String(err || "network error");
    throw new Error(`Network error calling ${b}${path}: ${msg}. Check backend URL/port and restart services.`);
  }
  const text = await res.text();
  let data;
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { raw: text };
  }
  if (!res.ok) {
    throw new Error(data.detail || data.message || `HTTP ${res.status}`);
  }
  return data;
}
