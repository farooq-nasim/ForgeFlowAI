import { api } from "../api.js";
import { $, el } from "../dom.js";
import { state } from "../state.js";

function _tenant() {
  return $("tenantId")?.value?.trim() || $("listTenantId")?.value?.trim() || "default";
}

function _appendActivity(items) {
  if (!el.dashRecentActivity) return;
  if (!items.length) {
    el.dashRecentActivity.innerHTML = `<p class="muted">No recent activity yet.</p>`;
    return;
  }
  el.dashRecentActivity.innerHTML = items
    .map(
      (it) =>
        `<div class="dash-activity-row"><span class="dash-activity-key">${it.key}</span><span class="dash-activity-val">${it.value}</span></div>`
    )
    .join("");
}

export async function refreshDashboard() {
  const tenantId = _tenant();
  const activity = [];

  let sourceCount = 0;
  let bronzeCount = 0;
  let approvalCount = 0;
  let healthText = "Checking";

  try {
    const h = await api("/health");
    const healthy = String(h?.status || "").toLowerCase() === "ok";
    healthText = healthy ? "Healthy" : String(h?.status || "Unknown");
    activity.push({ key: "Backend status", value: String(h?.status || "unknown") });
  } catch {
    healthText = "Unavailable";
  }

  try {
    const s = await api(`/api/v1/sources?tenant_id=${encodeURIComponent(tenantId)}`);
    sourceCount = Number(s?.data?.items?.length || 0);
    activity.push({ key: "Sources registered", value: String(sourceCount) });
  } catch {
    sourceCount = 0;
  }

  try {
    const b = await api(`/api/v1/bronze/datasets?tenant_id=${encodeURIComponent(tenantId)}`);
    bronzeCount = Number(b?.data?.items?.length || 0);
    activity.push({ key: "Bronze datasets", value: String(bronzeCount) });
  } catch {
    bronzeCount = 0;
  }

  try {
    const a = await api(`/api/v1/approvals?tenant_id=${encodeURIComponent(tenantId)}`);
    approvalCount = Number(a?.data?.items?.length || 0);
    activity.push({ key: "Pending approvals", value: String(approvalCount) });
  } catch {
    approvalCount = 0;
  }

  let runStatus = "idle";
  if (state.currentRunId) {
    try {
      const run = await api(`/api/v1/ingest/runs/${encodeURIComponent(state.currentRunId)}`);
      runStatus = String(run?.data?.status || "idle");
      activity.unshift({ key: `Latest run ${state.currentRunId}`, value: runStatus });
    } catch {
      runStatus = "unknown";
    }
  }

  if (el.dashHealth) el.dashHealth.textContent = healthText;
  if (el.dashSourcesCount) el.dashSourcesCount.textContent = String(sourceCount);
  if (el.dashBronzeCount) el.dashBronzeCount.textContent = String(bronzeCount);
  if (el.dashApprovalsCount) el.dashApprovalsCount.textContent = String(approvalCount);
  if (el.dashFootprint) el.dashFootprint.textContent = String(sourceCount + bronzeCount);
  if (el.dashRunStatus) el.dashRunStatus.textContent = runStatus;

  _appendActivity(activity);
}
