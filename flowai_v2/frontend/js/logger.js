import { el } from "./dom.js";

export function log(msg, data) {
  const ts = new Date().toLocaleTimeString();
  const line = `[${ts}] ${msg}`;
  const payload = data ? `\n${JSON.stringify(data, null, 2)}` : "";
  if (el.logBox) {
    el.logBox.textContent = `${line}${payload}\n\n${el.logBox.textContent}`;
  }
}
