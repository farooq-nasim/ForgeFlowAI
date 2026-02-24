import { $, el } from "../dom.js";
import { api } from "../api.js";
import { log } from "../logger.js";

const CHECK_PRESETS = {
  recommended: ["not_null", "unique", "regex_match", "value_in_set", "identity_consistency"],
  strict: ["not_null", "unique", "regex_match", "value_in_set", "identity_consistency"],
  basic: ["not_null", "unique"],
};

function _checks() {
  const preset = $("qualityChecksPreset")?.value?.trim() || "recommended";
  return CHECK_PRESETS[preset] || CHECK_PRESETS.recommended;
}

async function _latestRunIdForSource(tenantId, sourceId) {
  if (!sourceId) return "";
  try {
    const res = await api(
      `/api/v1/ingest/runs?tenant_id=${encodeURIComponent(tenantId)}&source_id=${encodeURIComponent(sourceId)}&limit=1`
    );
    const item = (res?.data?.items || [])[0] || null;
    return String(item?.run_id || "").trim();
  } catch {
    return "";
  }
}

async function _resolveSourceName(tenantId, sourceId) {
  if (!sourceId) return "";
  try {
    const res = await api(`/api/v1/sources?tenant_id=${encodeURIComponent(tenantId)}`);
    const item = (res?.data?.items || []).find((x) => String(x?.source_id) === String(sourceId));
    return String(item?.name || "").trim();
  } catch {
    return "";
  }
}

async function _datasetsForSource(tenantId, sourceId) {
  const sourceName = await _resolveSourceName(tenantId, sourceId);
  if (!sourceName) return [];
  try {
    const res = await api(`/api/v1/bronze/datasets?tenant_id=${encodeURIComponent(tenantId)}`);
    const prefix = `${sourceName}__`;
    return (res?.data?.items || [])
      .map((x) => String(x?.dataset || ""))
      .filter((d) => d.startsWith(prefix))
      .sort((a, b) => a.localeCompare(b));
  } catch {
    return [];
  }
}

export async function syncQualityDatasetOptions() {
  const tenantId = $("qualityTenantId")?.value?.trim() || "default";
  const sourceId = $("qualitySourceId")?.value?.trim() || "";
  const datasetEl = $("qualityDataset");
  if (!datasetEl) return;
  const current = datasetEl.value;
  const datasets = await _datasetsForSource(tenantId, sourceId);
  datasetEl.innerHTML = [
    `<option value="">Select dataset...</option>`,
    ...datasets.map((d) => `<option value="${d}">${d}</option>`),
  ].join("");
  if (current && datasets.includes(current)) datasetEl.value = current;
  else if (datasets.length) datasetEl.value = datasets[0];
}

export async function validateQuality() {
  const tenantId = $("qualityTenantId")?.value?.trim() || "default";
  const sourceId = $("qualitySourceId")?.value?.trim() || "";
  const runId = await _latestRunIdForSource(tenantId, sourceId);
  const dataset = $("qualityDataset")?.value?.trim() || "";
  if (!runId || !dataset) {
    log("Quality validate blocked", { error: "source with run history and dataset selection are required" });
    return;
  }
  try {
    const data = await api("/api/v1/quality/validate", {
      method: "POST",
      body: JSON.stringify({
        tenant_id: tenantId,
        run_id: runId,
        dataset_name: dataset,
        checks: _checks(),
        block_on: ["critical", "error"],
      }),
    });
    const failed = Number(data?.data?.checks_failed || 0);
    log("Quality validation complete", { source_id: sourceId || null, run_id: runId, dataset, failed });
    await refreshQuality();
  } catch (e) {
    log("Quality validate failed", { error: String(e.message || e) });
  }
}

export async function refreshQuality() {
  const tenantId = $("qualityTenantId")?.value?.trim() || "default";
  const sourceId = $("qualitySourceId")?.value?.trim() || "";
  const runId = await _latestRunIdForSource(tenantId, sourceId);
  const dataset = $("qualityDataset")?.value?.trim() || "";
  try {
    const calls = [api(`/api/v1/approvals?tenant_id=${encodeURIComponent(tenantId)}`)];
    if (runId) {
      const params = new URLSearchParams({ tenant_id: tenantId });
      if (dataset) params.set("dataset_name", dataset);
      calls.push(api(`/api/v1/quality/runs/${encodeURIComponent(runId)}?${params.toString()}`));
    }
    const [approvalsData, qualityData] = await Promise.all(calls);
    const items = qualityData?.data?.items || [];
    const approvals = (approvalsData?.data?.items || []).filter((a) =>
      ["quality_override", "contract_violation_override"].includes(String(a?.reason || "").toLowerCase())
    );
    const approvalsHtml = approvals.length
      ? approvals
          .map((a) => {
            const detail = a?.details?.blocked_items ? `${a.details.blocked_items.length} blocked checks` : a?.details?.violations ? `${a.details.violations.length} violations` : "override requested";
            return `<div class="item"><b>Override</b> / ${a.reason}<br/><span class="muted">approval=${a.approval_id} · ${detail}</span><br/><button class="inline-btn" data-qa-act="approve" data-approval-id="${a.approval_id}">Approve Override</button><button class="inline-btn reject" data-qa-act="reject" data-approval-id="${a.approval_id}">Reject</button></div>`;
          })
          .join("")
      : `<p class="muted">No pending quality/contract overrides.</p>`;
    if (el.qualityList) {
      const resultsHtml = runId
        ? items.length
          ? items
              .map(
                (q) =>
                  `<div class="item"><b>${q.dataset_name}</b> / ${q.check_name}<br/><span class="muted">severity=${q.severity} passed=${q.passed}</span></div>`
              )
              .join("")
          : `<p class="muted">No quality results found.</p>`
        : `<p class="muted">Select a source with run history to load quality checks.</p>`;
      el.qualityList.innerHTML = `<div class="item"><b>Pending Overrides</b></div>${approvalsHtml}<div class="item"><b>Quality Results</b></div>${resultsHtml}`;
    }
    log("Quality results refreshed", {
      source_id: sourceId || null,
      run_id: runId || null,
      count: items.length,
      overrides: approvals.length,
    });
  } catch (e) {
    if (el.qualityList) el.qualityList.innerHTML = `<p class="muted">Load failed: ${String(e.message || e)}</p>`;
    log("Quality refresh failed", { error: String(e.message || e) });
  }
}
