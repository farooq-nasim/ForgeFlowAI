import { api, base } from "../api.js";
import { $, el } from "../dom.js";
import { log } from "../logger.js";
import { pollRun } from "./run.js";
import { state } from "../state.js";
import { confirmAction } from "./confirm.js";

let sourceCache = [];

function _selectedDomainId(selectId) {
  return $(selectId)?.value?.trim() || $("domainSelect")?.value?.trim() || $("domainId")?.value?.trim() || "default";
}

function _selectedDomainName(selectId) {
  const sel = $(selectId);
  if (sel?.selectedOptions?.length) {
    return String(sel.selectedOptions[0].textContent || "").trim() || "Default Domain";
  }
  return $("domainName")?.value?.trim() || "Default Domain";
}

export function bindSourceFormBehavior() {
  const typeEl = $("srcDbType");
  if (!typeEl) return;
  const applyDefaults = () => {
    const v = typeEl.value;
    if (v === "postgres") {
      if ($("srcPort")) $("srcPort").value = "5432";
      if ($("srcUsername") && !$("srcUsername").value.trim()) $("srcUsername").value = "postgres";
    } else if (v === "mysql") {
      if ($("srcPort")) $("srcPort").value = "3306";
      if ($("srcUsername") && !$("srcUsername").value.trim()) $("srcUsername").value = "root";
    } else if (v === "sqlserver") {
      if ($("srcPort")) $("srcPort").value = "1433";
      if ($("srcUsername") && !$("srcUsername").value.trim()) $("srcUsername").value = "sa";
    }
  };
  typeEl.addEventListener("change", applyDefaults);

  const uploadInput = $("uploadFiles");
  const uploadLabel = $("uploadFilesLabel");
  if (uploadInput && uploadLabel) {
    const syncUploadLabel = () => {
      const files = uploadInput.files ? Array.from(uploadInput.files) : [];
      if (!files.length) {
        uploadLabel.textContent = "No files selected";
      } else if (files.length === 1) {
        uploadLabel.textContent = files[0].name;
      } else {
        uploadLabel.textContent = `${files.length} files selected`;
      }
    };
    uploadInput.addEventListener("change", syncUploadLabel);
    syncUploadLabel();
  }
}

function renderIngestSourceOptions(items) {
  if (!el.ingSourceSelect) return;
  sourceCache = items.slice();
  const options = [
    '<option value="">Select a source...</option>',
    ...items.map((s) => `<option value="${s.source_id}">${s.name}</option>`),
  ];
  el.ingSourceSelect.innerHTML = options.join("");

  if (items.length && !el.ingSourceSelect.value) {
    el.ingSourceSelect.value = items[0].source_id;
  }
  updateIngestSourceMeta();
}

function _renderSourceDropdown(selectEl, items, emptyLabel = "Select source...") {
  if (!selectEl) return false;
  const current = selectEl.value;
  const options = [
    `<option value="">${emptyLabel}</option>`,
    ...items.map((s) => `<option value="${s.source_id}">${s.name}</option>`),
  ];
  selectEl.innerHTML = options.join("");
  if (current && items.some((s) => s.source_id === current)) {
    selectEl.value = current;
  } else if (items.length) {
    selectEl.value = items[0].source_id;
  }
  return current !== selectEl.value;
}

function renderAuxSourceOptions(items) {
  const mapChanged = _renderSourceDropdown(el.mapSourceId, items, "Select source...");
  const qualityChanged = _renderSourceDropdown(el.qualitySourceId, items, "Select source...");
  const contractChanged = _renderSourceDropdown(el.contractSourceId, items, "Select source...");
  if (mapChanged && el.mapSourceId) el.mapSourceId.dispatchEvent(new Event("change"));
  if (qualityChanged && el.qualitySourceId) el.qualitySourceId.dispatchEvent(new Event("change"));
  if (contractChanged && el.contractSourceId) el.contractSourceId.dispatchEvent(new Event("change"));
}

export function updateIngestSourceMeta() {
  if (!el.ingSourceMeta || !el.ingSourceSelect) return;
  const selected = sourceCache.find((x) => x.source_id === el.ingSourceSelect.value);
  if (!selected) {
    el.ingSourceMeta.textContent = "No source selected";
    return;
  }
  el.ingSourceMeta.textContent = `${selected.name} (${selected.source_type})`;
}

export async function listSources() {
  const tenantId = $("listTenantId")?.value.trim() || "default";
  const domainId = _selectedDomainId("srcDomainId");
  try {
    const data = await api(
      `/api/v1/sources?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}`
    );
    const items = data?.data?.items || [];
    if (!items.length) {
      if (el.sourcesList) {
        el.sourcesList.innerHTML = `<p class="muted">No sources for tenant <b>${tenantId}</b>.</p>`;
      }
      renderIngestSourceOptions([]);
      renderAuxSourceOptions([]);
      log("Sources refreshed", { count: 0, tenant_id: tenantId });
      return items;
    }

    if (el.sourcesList) {
      el.sourcesList.innerHTML = items
        .map(
          (s) =>
            `<div class="item"><b>${s.name}</b> <span class="muted">(${s.source_type})</span><br/><span class="muted">domain=${s.domain_name || _activeDomainName()}</span><br/><button class="inline-btn" data-src-act="test" data-src-id="${s.source_id}">Test</button><button class="inline-btn reject" data-src-act="delete" data-src-id="${s.source_id}">Delete</button></div>`
        )
        .join("");
    }

    renderIngestSourceOptions(items);
    renderAuxSourceOptions(items);
    log("Sources refreshed", { count: items.length, tenant_id: tenantId });
    return items;
  } catch (e) {
    if (el.sourcesList) {
      el.sourcesList.innerHTML = `<p class="muted">Load failed: ${String(e.message || e)}</p>`;
    }
    renderIngestSourceOptions([]);
    renderAuxSourceOptions([]);
    log("List sources failed", { error: String(e.message || e) });
    return [];
  }
}

export async function refreshIngestSources() {
  const tenantId = $("ingTenantId")?.value.trim() || "default";
  const domainId = _selectedDomainId("ingDomainId");
  try {
    const data = await api(
      `/api/v1/sources?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}`
    );
    const items = data?.data?.items || [];
    renderIngestSourceOptions(items);
    renderAuxSourceOptions(items);
    return items;
  } catch {
    renderIngestSourceOptions([]);
    renderAuxSourceOptions([]);
    return [];
  }
}

export async function testSource(sourceId) {
  try {
    const data = await api(`/api/v1/sources/${sourceId}/test`, { method: "POST" });
    if (data?.success) {
      log("Source connection passed", { source_id: sourceId });
    } else {
      log("Source connection failed", data?.data || data);
    }
  } catch (e) {
    log("Source test failed", { source_id: sourceId, error: String(e.message || e) });
  }
}

export async function createSource() {
  const sourceType = $("srcDbType")?.value || "postgres";
  const host = $("srcHost")?.value?.trim() || "localhost";
  const portRaw = $("srcPort")?.value?.trim() || (sourceType === "postgres" ? "5432" : "3306");
  const port = Number(portRaw) || (sourceType === "postgres" ? 5432 : 3306);
  const database = $("srcDatabase")?.value?.trim() || "";
  const username = $("srcUsername")?.value?.trim() || "";
  const password = $("srcPassword")?.value?.trim() || "";
  const schema = $("srcSchema")?.value?.trim() || "public";

  const body = {
    tenant_id: $("srcTenantId")?.value.trim() || "default",
    domain_id: _selectedDomainId("srcDomainId"),
    domain_name: _selectedDomainName("srcDomainId"),
    name: $("srcDisplayName")?.value?.trim() || database || `${sourceType}_source`,
    source_type: sourceType,
    config: {},
    credentials_ref: null,
  };
  if (!database || !username) {
    log("Create source blocked", { error: "Database and username are required" });
    return;
  }
  if (!body.name) {
    log("Create source blocked", { error: "Source name is required" });
    return;
  }
  body.config = {
    host,
    port,
    database,
    username,
    password,
    schema,
    url:
      sourceType === "postgres"
        ? `postgresql://${username}${password ? `:${password}` : ""}@${host}:${port}/${database}`
        : `${sourceType}://${username}${password ? `:${password}` : ""}@${host}:${port}/${database}`,
  };

  try {
    const data = await api("/api/v1/sources", { method: "POST", body: JSON.stringify(body) });
    log("Source created", data);
    await listSources();
    await refreshIngestSources();
    if (el.ingSourceSelect && data?.data?.source_id) {
      el.ingSourceSelect.value = data.data.source_id;
    }
  } catch (e) {
    log("Create source failed", { error: String(e.message || e) });
  }
}

export async function deleteSource(sourceId) {
  const ok = await confirmAction("Delete this source? This action cannot be undone.", "Delete Source");
  if (!ok) {
    log("Delete source canceled", { source_id: sourceId });
    return;
  }
  try {
    const data = await api(`/api/v1/sources/${encodeURIComponent(sourceId)}`, { method: "DELETE" });
    log("Source deleted", data?.data || { source_id: sourceId });
    await listSources();
    await refreshIngestSources();
  } catch (e) {
    log("Delete source failed", { source_id: sourceId, error: String(e.message || e) });
  }
}

export async function deleteAllSources() {
  const tenantId = $("listTenantId")?.value.trim() || "default";
  const domainId = _selectedDomainId("srcDomainId");
  const ok = await confirmAction(
    `Delete ALL sources for tenant '${tenantId}'? This action cannot be undone.`,
    "Delete All Sources"
  );
  if (!ok) {
    log("Delete all sources canceled", { tenant_id: tenantId });
    return;
  }
  try {
    const data = await api(
      `/api/v1/sources?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}`,
      { method: "DELETE" }
    );
    log("All sources deleted", data?.data || { tenant_id: tenantId });
    await listSources();
    await refreshIngestSources();
  } catch (e) {
    log("Delete all sources failed", { tenant_id: tenantId, error: String(e.message || e) });
  }
}

export async function uploadFilesAndIngest() {
  const filesEl = $("uploadFiles");
  const files = filesEl?.files ? Array.from(filesEl.files) : [];
  if (!files.length) {
    log("Upload blocked", { error: "Select at least one file" });
    return;
  }

  const form = new FormData();
  form.append("tenant_id", $("uploadTenantId")?.value?.trim() || "default");
  form.append("domain_id", _selectedDomainId("uploadDomainId"));
  form.append("domain_name", _selectedDomainName("uploadDomainId"));
  form.append("source_name", $("uploadSourceName")?.value?.trim() || "file_upload");
  const prompt = $("uploadPrompt")?.value?.trim();
  if (prompt) form.append("user_prompt", prompt);
  for (const f of files) form.append("files", f);

  const btn = $("uploadFilesBtn");
  if (btn) btn.disabled = true;
  try {
    const res = await fetch(`${base()}/api/v1/ingest/upload`, { method: "POST", body: form });
    const text = await res.text();
    const data = text ? JSON.parse(text) : {};
    if (!res.ok) throw new Error(data.detail || data.message || `HTTP ${res.status}`);
    log("File upload ingest accepted", data?.data || data);
    const runId = data?.data?.run_id;
    if (runId) {
      state.currentRunId = runId;
      await pollRun(runId);
    }
    if (filesEl) filesEl.value = "";
    const uploadLabel = $("uploadFilesLabel");
    if (uploadLabel) uploadLabel.textContent = "No files selected";
    await listSources();
    await refreshIngestSources();
  } catch (e) {
    log("Upload ingest failed", { error: String(e.message || e) });
  } finally {
    if (btn) btn.disabled = false;
  }
}
