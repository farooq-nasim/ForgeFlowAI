import { el } from "./dom.js";
import { state } from "./state.js";

export function setProgress(pct, text) {
  const p = Math.max(0, Math.min(100, Number(pct || 0)));
  if (el.runProgressBar) el.runProgressBar.style.width = `${p}%`;
  if (el.runProgressText) el.runProgressText.textContent = text || `Progress ${p}%`;
}

export function switchTab(tabName) {
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-tab") === tabName);
  });
  document.querySelectorAll(".sidebar-link").forEach((btn) => {
    btn.classList.toggle("active", btn.getAttribute("data-tab") === tabName);
  });
  document.querySelectorAll(".panel-grid").forEach((panel) => {
    panel.classList.toggle("active", panel.getAttribute("data-panel") === tabName);
  });
}

export function updateRunMetrics(run) {
  const status = String(run?.status || "idle").toLowerCase();
  const stats = run?.stats || {};
  const stageSeconds = stats?.stage_seconds || {};

  if (el.metricRunId) el.metricRunId.textContent = run?.run_id || state.currentRunId || "-";
  if (el.metricStatus) {
    el.metricStatus.textContent = status;
    el.metricStatus.className = `badge ${status}`;
  }
  if (el.metricObjects) el.metricObjects.textContent = String(stats?.objects_processed || 0);
  if (el.metricWrites) el.metricWrites.textContent = String(stats?.writes || 0);
  if (el.metricProfileTime) {
    const v = Number(stageSeconds?.profile);
    el.metricProfileTime.textContent = Number.isFinite(v) && v > 0 ? `${v.toFixed(1)}s` : "-";
  }
}
