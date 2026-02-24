import { $, el } from "../dom.js";
import { api } from "../api.js";
import { log } from "../logger.js";

const TARGET_COLUMNS_BY_ENTITY = {
  patient: ["patient_id", "first_name", "last_name", "dob", "email", "phone", "status"],
  encounter: ["encounter_id", "patient_id", "provider_id", "encounter_date", "status"],
  provider: ["provider_id", "npi", "provider_name", "specialty", "status"],
  organization: ["organization_id", "organization_name", "status"],
  claim: ["claim_id", "patient_id", "provider_id", "amount", "status", "claim_date"],
  transaction: ["transaction_id", "account_id", "amount", "timestamp", "status"],
};

async function _latestRunIdForSource(tenantId, domainId, sourceId) {
  if (!sourceId) return "";
  try {
    const res = await api(
      `/api/v1/ingest/runs?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}&source_id=${encodeURIComponent(sourceId)}&limit=1`
    );
    const item = (res?.data?.items || [])[0] || null;
    return String(item?.run_id || "").trim();
  } catch {
    return "";
  }
}

async function _resolveSourceName(tenantId, domainId, sourceId) {
  if (!sourceId) return "";
  try {
    const res = await api(
      `/api/v1/sources?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}`
    );
    const item = (res?.data?.items || []).find((x) => String(x?.source_id) === String(sourceId));
    return String(item?.name || "").trim();
  } catch {
    return "";
  }
}

async function _datasetsForSource(tenantId, domainId, sourceId) {
  const sourceName = await _resolveSourceName(tenantId, domainId, sourceId);
  if (!sourceName) return [];
  try {
    const res = await api(
      `/api/v1/bronze/datasets?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}`
    );
    const prefix = `${sourceName}__`;
    return (res?.data?.items || [])
      .map((x) => String(x?.dataset || ""))
      .filter((d) => d.startsWith(prefix))
      .sort((a, b) => a.localeCompare(b));
  } catch {
    return [];
  }
}

export function syncMappingTargetColumns() {
  const targetEntity = $("mapTargetEntity")?.value?.trim() || "";
  const targetCol = $("mapTargetColumn");
  if (!targetCol) return;
  const current = targetCol.value;
  const options = TARGET_COLUMNS_BY_ENTITY[targetEntity] || [];
  targetCol.innerHTML = [
    `<option value="">Select target column...</option>`,
    ...options.map((c) => `<option value="${c}">${c}</option>`),
  ].join("");
  if (current && options.includes(current)) targetCol.value = current;
}

export async function syncMappingDatasetOptions() {
  const tenantId = $("mapTenantId")?.value?.trim() || "default";
  const domainId = $("mapDomainId")?.value?.trim() || "default";
  const sourceId = $("mapSourceId")?.value?.trim() || "";
  const datasetEl = $("mapDataset");
  if (!datasetEl) return;
  const current = datasetEl.value;
  const datasets = await _datasetsForSource(tenantId, domainId, sourceId);
  datasetEl.innerHTML = [
    `<option value="">Select dataset...</option>`,
    ...datasets.map((d) => `<option value="${d}">${d}</option>`),
  ].join("");
  if (current && datasets.includes(current)) datasetEl.value = current;
  else if (datasets.length) datasetEl.value = datasets[0];
  await syncMappingColumnOptions();
}

export async function syncMappingColumnOptions() {
  const tenantId = $("mapTenantId")?.value?.trim() || "default";
  const domainId = $("mapDomainId")?.value?.trim() || "default";
  const dataset = $("mapDataset")?.value?.trim() || "";
  const sourceColEl = $("mapSourceColumn");
  if (!sourceColEl) return;
  const current = sourceColEl.value;
  if (!dataset) {
    sourceColEl.innerHTML = `<option value="">Select source column...</option>`;
    return;
  }
  try {
    const res = await api(
      `/api/v1/bronze/datasets/${encodeURIComponent(dataset)}/preview?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}&limit=1`
    );
    const cols = (res?.data?.columns || []).map((c) => String(c));
    sourceColEl.innerHTML = [
      `<option value="">Select source column...</option>`,
      ...cols.map((c) => `<option value="${c}">${c}</option>`),
    ].join("");
    if (current && cols.includes(current)) sourceColEl.value = current;
  } catch {
    sourceColEl.innerHTML = `<option value="">Select source column...</option>`;
  }
}

export async function refreshMappings() {
  const tenantId = $("mapTenantId")?.value?.trim() || "default";
  const domainId = $("mapDomainId")?.value?.trim() || "default";
  const sourceId = $("mapSourceId")?.value?.trim() || "";
  const dataset = $("mapDataset")?.value?.trim() || "";
  const runId = await _latestRunIdForSource(tenantId, domainId, sourceId);
  const params = new URLSearchParams({ tenant_id: tenantId, domain_id: domainId });
  if (dataset) params.set("dataset", dataset);
  if (runId) params.set("run_id", runId);
  try {
    const data = await api(`/api/v1/mappings?${params.toString()}`);
    const items = data?.data?.items || [];
    if (el.mappingsList) {
      el.mappingsList.innerHTML = items.length
        ? items
            .map(
              (m) =>
                `<div class="item"><b>${m.source_dataset}.${m.source_column}</b> → ${m.target_entity}.${m.target_column}<br/><span class="muted">confidence=${Number(m.confidence || 0).toFixed(2)} status=${m.status}</span></div>`
            )
            .join("")
        : `<p class="muted">No mapping rules found.</p>`;
    }
    log("Mappings refreshed", { tenant_id: tenantId, source_id: sourceId || null, run_id: runId || null, count: items.length });
  } catch (e) {
    if (el.mappingsList) el.mappingsList.innerHTML = `<p class="muted">Load failed: ${String(e.message || e)}</p>`;
    log("Mappings refresh failed", { error: String(e.message || e) });
  }
}

export async function proposeMapping() {
  const tenantId = $("mapTenantId")?.value?.trim() || "default";
  const domainId = $("mapDomainId")?.value?.trim() || "default";
  const sourceId = $("mapSourceId")?.value?.trim() || "";
  const runId = await _latestRunIdForSource(tenantId, domainId, sourceId);
  const body = {
    tenant_id: tenantId,
    domain_id: domainId,
    run_id: runId,
    source_dataset: $("mapDataset")?.value?.trim() || "",
    source_column: $("mapSourceColumn")?.value?.trim() || "",
    target_entity: $("mapTargetEntity")?.value?.trim() || "",
    target_column: $("mapTargetColumn")?.value?.trim() || "",
    transform_expr: $("mapTransformExpr")?.value?.trim() || null,
    confidence: Number($("mapConfidence")?.value || 0),
    reason: $("mapReason")?.value?.trim() || null,
  };
  if (!body.run_id || !body.source_dataset || !body.source_column || !body.target_entity || !body.target_column) {
    log("Propose mapping blocked", { error: "source with run history, dataset, source/target columns are required" });
    return;
  }
  try {
    await api("/api/v1/mappings/propose", { method: "POST", body: JSON.stringify(body) });
    log("Mapping proposed", { dataset: body.source_dataset, source_column: body.source_column, target_column: body.target_column });
    await refreshMappings();
  } catch (e) {
    log("Propose mapping failed", { error: String(e.message || e) });
  }
}
