import { $, el } from "../dom.js";
import { api } from "../api.js";
import { log } from "../logger.js";

function _parseJson(text, fallback) {
  const raw = String(text || "").trim();
  if (!raw) return fallback;
  try {
    return JSON.parse(raw);
  } catch {
    return fallback;
  }
}

function _selectedRequiredCols() {
  const sel = $("contractRequiredCols");
  if (!sel) return [];
  return Array.from(sel.selectedOptions || [])
    .map((o) => String(o.value || "").trim())
    .filter(Boolean);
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

export async function syncContractDatasetOptions() {
  const tenantId = $("contractTenantId")?.value?.trim() || "default";
  const sourceId = $("contractSourceId")?.value?.trim() || "";
  const datasetEl = $("contractDatasetName");
  if (!datasetEl) return;
  const current = datasetEl.value;
  const datasets = await _datasetsForSource(tenantId, sourceId);
  datasetEl.innerHTML = [
    `<option value="">Select dataset...</option>`,
    ...datasets.map((d) => `<option value="${d}">${d}</option>`),
  ].join("");
  if (current && datasets.includes(current)) datasetEl.value = current;
  else if (datasets.length) datasetEl.value = datasets[0];
  await syncContractRequiredColumnOptions();
}

export async function syncContractRequiredColumnOptions() {
  const tenantId = $("contractTenantId")?.value?.trim() || "default";
  const dataset = $("contractDatasetName")?.value?.trim() || "";
  const sel = $("contractRequiredCols");
  if (!sel) return;

  const previouslySelected = new Set(
    Array.from(sel.selectedOptions || []).map((o) => String(o.value || "").trim()).filter(Boolean)
  );

  if (!dataset) {
    sel.innerHTML = `<option value="">Select required columns...</option>`;
    return;
  }

  try {
    const res = await api(
      `/api/v1/bronze/datasets/${encodeURIComponent(dataset)}/preview?tenant_id=${encodeURIComponent(tenantId)}&limit=1`
    );
    const cols = (res?.data?.columns || []).map((c) => String(c));
    sel.innerHTML = cols.map((c) => `<option value="${c}">${c}</option>`).join("");
    for (const option of Array.from(sel.options || [])) {
      option.selected = previouslySelected.has(option.value);
    }
  } catch {
    sel.innerHTML = `<option value="">Select required columns...</option>`;
  }
}

export async function saveContract() {
  const tenantId = $("contractTenantId")?.value?.trim() || "default";
  const dataset = $("contractDatasetName")?.value?.trim() || "";
  if (!dataset) {
    log("Save contract blocked", { error: "dataset selection is required" });
    return;
  }
  const body = {
    tenant_id: tenantId,
    dataset_name: dataset,
    version: Number($("contractVersion")?.value || 1),
    schema_contract: _parseJson($("contractSchema")?.value, {}),
    required_columns: _selectedRequiredCols(),
    freshness_sla_minutes: $("contractFreshness")?.value ? Number($("contractFreshness")?.value) : null,
    dq_policy: _parseJson($("contractDqPolicy")?.value, {}),
    active: Boolean($("contractActive")?.checked ?? true),
    updated_by: "ui_user",
  };
  try {
    await api(`/api/v1/contracts/${encodeURIComponent(dataset)}`, { method: "PUT", body: JSON.stringify(body) });
    log("Contract saved", { dataset, tenant_id: tenantId, required_columns: body.required_columns.length });
    if (el.contractResult) {
      el.contractResult.innerHTML = `<p class="muted">Saved v${body.version} (${body.active ? "active" : "inactive"})</p>`;
    }
    await loadContract();
  } catch (e) {
    log("Save contract failed", { error: String(e.message || e) });
  }
}

export async function loadContract() {
  const tenantId = $("contractTenantId")?.value?.trim() || "default";
  const dataset = $("contractDatasetName")?.value?.trim() || "";
  if (!dataset) {
    if (el.contractResult) el.contractResult.innerHTML = `<p class="muted">Select a dataset to load contract.</p>`;
    return;
  }
  try {
    const data = await api(`/api/v1/contracts/${encodeURIComponent(dataset)}?tenant_id=${encodeURIComponent(tenantId)}`);
    const c = data?.data?.contract;
    if (!c) {
      if (el.contractResult) el.contractResult.innerHTML = `<p class="muted">No contract found.</p>`;
      if ($("contractActive")) $("contractActive").checked = true;
      return;
    }
    if ($("contractVersion")) $("contractVersion").value = String(c.version ?? 1);
    if ($("contractFreshness")) $("contractFreshness").value = c.freshness_sla_minutes == null ? "" : String(c.freshness_sla_minutes);
    if ($("contractSchema")) $("contractSchema").value = JSON.stringify(c.schema_contract || {}, null, 2);
    if ($("contractDqPolicy")) $("contractDqPolicy").value = JSON.stringify(c.dq_policy || {}, null, 2);
    if ($("contractActive")) $("contractActive").checked = Boolean(c.active);

    await syncContractRequiredColumnOptions();
    const required = new Set((c.required_columns || []).map((x) => String(x)));
    const sel = $("contractRequiredCols");
    if (sel) {
      for (const option of Array.from(sel.options || [])) {
        option.selected = required.has(option.value);
      }
    }

    if (el.contractResult) {
      el.contractResult.innerHTML = `<p class="muted">Loaded contract v${c.version} (${Boolean(c.active) ? "active" : "inactive"}).</p>`;
    }
    log("Contract loaded", { dataset, version: c.version });
  } catch (e) {
    if (el.contractResult) el.contractResult.innerHTML = `<p class="muted">Load failed: ${String(e.message || e)}</p>`;
    log("Load contract failed", { error: String(e.message || e) });
  }
}
