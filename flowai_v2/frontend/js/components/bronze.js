import { api } from "../api.js";
import { $, el } from "../dom.js";
import { log } from "../logger.js";
import { confirmAction } from "./confirm.js";

let _bronzeItems = [];
let _selectedSource = "";
let _selectedDataset = "";
const _OPTION_METADATA = "__metadata__";
const _OPTION_PROFILE = "__profile__";
const _OPTION_GLOSSARY = "__glossary__";
const _SPECIAL_OPTIONS = new Set([_OPTION_METADATA, _OPTION_PROFILE, _OPTION_GLOSSARY]);

function _escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

function _renderRowsTable(columns, rows) {
  if (!Array.isArray(columns) || !columns.length) {
    return `<p class="muted">No columns in preview.</p>`;
  }
  const head = columns.map((c) => `<th>${_escapeHtml(c)}</th>`).join("");
  const body = (rows || [])
    .map((row) => `<tr>${columns.map((c) => `<td>${_escapeHtml(row?.[c])}</td>`).join("")}</tr>`)
    .join("");
  return `<div class="table-wrap"><table class="sql-table"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>`;
}

function _sourceFromItem(item) {
  if (item?.source_name) return String(item.source_name);
  const dataset = String(item?.dataset || "");
  if (dataset.includes("__")) return dataset.split("__")[0];
  return "Unknown";
}

function _normalizeSource(value) {
  return String(value || "")
    .trim()
    .toLowerCase()
    .replace(/\s+/g, "_");
}

function _matchesSelectedSource(item, selectedSource) {
  const selected = _normalizeSource(selectedSource);
  if (!selected) return true;
  return _normalizeSource(_sourceFromItem(item)) === selected;
}

function _filteredBySource(items, source) {
  if (!source) return items;
  return items.filter((d) => _matchesSelectedSource(d, source));
}

function _renderSourceOptions(items) {
  const sourceSel = $("bronzeSourceFilter");
  if (!sourceSel) return;
  const uniqueSources = [...new Set(items.map((d) => _sourceFromItem(d)))].sort();
  const current = _selectedSource && uniqueSources.includes(_selectedSource) ? _selectedSource : "";
  _selectedSource = current;
  sourceSel.innerHTML = `
    <option value="">All sources</option>
    ${uniqueSources.map((s) => `<option value="${_escapeHtml(s)}">${_escapeHtml(s)}</option>`).join("")}
  `;
  sourceSel.value = current;
}

function _renderDatasetOptions(items) {
  const datasetSel = $("bronzeDatasetFilter");
  if (!datasetSel) return;
  const filtered = _filteredBySource(items, _selectedSource);
  const current = _selectedDataset && (_SPECIAL_OPTIONS.has(_selectedDataset) || filtered.some((d) => d.dataset === _selectedDataset))
    ? _selectedDataset
    : "";
  _selectedDataset = current;
  datasetSel.innerHTML = `
    <option value="">Select dataset...</option>
    <option value="${_OPTION_METADATA}">Metadata</option>
    <option value="${_OPTION_PROFILE}">Profile</option>
    <option value="${_OPTION_GLOSSARY}">Glossary</option>
    ${filtered.map((d) => `<option value="${_escapeHtml(d.dataset)}">${_escapeHtml(d.dataset)}</option>`).join("")}
  `;
  datasetSel.value = current;
  const countBadge = $("bronzeCountBadge");
  if (countBadge) countBadge.textContent = `${filtered.length} datasets`;
}

async function _fetchDatasetItems(tenantId, domainId) {
  const data = await api(
    `/api/v1/bronze/datasets?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}`
  );
  return data?.data?.items || [];
}

export async function listBronzeDatasets() {
  const tenantId = $("bronzeTenantId")?.value?.trim() || "default";
  const domainId = $("bronzeDomainId")?.value?.trim() || $("domainSelect")?.value?.trim() || "default";
  try {
    let activeDomainId = domainId;
    let items = await _fetchDatasetItems(tenantId, activeDomainId);
    if (!items.length) {
      const domainSel = $("bronzeDomainId");
      const domainCandidates = domainSel
        ? Array.from(domainSel.options).map((o) => String(o.value || "").trim()).filter((v) => v && v !== activeDomainId)
        : [];
      for (const candidate of domainCandidates) {
        const probeItems = await _fetchDatasetItems(tenantId, candidate);
        if (probeItems.length) {
          activeDomainId = candidate;
          items = probeItems;
          if (domainSel) domainSel.value = candidate;
          log("Bronze domain auto-switched", { tenant_id: tenantId, from_domain_id: domainId, to_domain_id: candidate });
          break;
        }
      }
    }
    _bronzeItems = items;
    if (!items.length) {
      const sourceSel = $("bronzeSourceFilter");
      const datasetSel = $("bronzeDatasetFilter");
      if (sourceSel) sourceSel.innerHTML = `<option value="">All sources</option>`;
      if (datasetSel) datasetSel.innerHTML = `<option value="">Select dataset...</option>`;
      if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">No bronze datasets for <b>${tenantId}</b> / <b>${domainId}</b>.</p>`;
      const selectedLabel = $("bronzeSelectedLabel");
      if (selectedLabel) selectedLabel.textContent = "Dataset Preview";
      const countBadge = $("bronzeCountBadge");
      if (countBadge) countBadge.textContent = "0 datasets";
      return;
    }
    _renderSourceOptions(items);
    _renderDatasetOptions(items);
    if (!_selectedDataset || _SPECIAL_OPTIONS.has(_selectedDataset)) {
      const filtered = _filteredBySource(items, _selectedSource);
      _selectedDataset = filtered[0]?.dataset || "";
      const datasetSel = $("bronzeDatasetFilter");
      if (datasetSel) datasetSel.value = _selectedDataset;
    }
    if (_selectedDataset) {
      await previewSelectedBronzeDataset();
    } else if (el.bronzePreview) {
      el.bronzePreview.innerHTML = `<p class="muted">Select a source and dataset to preview rows. You can also choose Metadata or Profile.</p>`;
    }
    log("Bronze datasets refreshed", { tenant_id: tenantId, domain_id: activeDomainId, count: items.length });
  } catch (e) {
    if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">Load failed: ${String(e.message || e)}</p>`;
    log("Bronze datasets failed", { error: String(e.message || e) });
  }
}

export async function previewBronzeDataset(dataset) {
  const tenantId = $("bronzeTenantId")?.value?.trim() || "default";
  const domainId = $("bronzeDomainId")?.value?.trim() || $("domainSelect")?.value?.trim() || "default";
  try {
    _selectedDataset = dataset;
    const data = await api(
      `/api/v1/bronze/datasets/${encodeURIComponent(dataset)}/preview?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}&limit=20`
    );
    const rows = data?.data?.rows || [];
    const columns = data?.data?.columns || [];
    const count = data?.data?.count || 0;
    const selectedLabel = $("bronzeSelectedLabel");
    if (selectedLabel) selectedLabel.textContent = `${dataset} (${count} rows shown)`;
    if (el.bronzePreview) el.bronzePreview.innerHTML = _renderRowsTable(columns, rows);
    const datasetSel = $("bronzeDatasetFilter");
    if (datasetSel) datasetSel.value = dataset;
    log("Bronze preview loaded", { dataset, count: rows.length });
  } catch (e) {
    if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">Preview failed: ${_escapeHtml(String(e.message || e))}</p>`;
    log("Bronze preview failed", { dataset, error: String(e.message || e) });
  }
}

async function _fetchBronzeMetadataItems() {
  const tenantId = $("bronzeTenantId")?.value?.trim() || "default";
  const domainId = $("bronzeDomainId")?.value?.trim() || $("domainSelect")?.value?.trim() || "default";
  const sourceName = $("bronzeSourceFilter")?.value?.trim() || "";
  const data = await api(
    `/api/v1/bronze/metadata?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}&source_name=${encodeURIComponent(sourceName)}`
  );
  const items = data?.data?.items || [];
  if (!_selectedSource) return items;
  return items.filter((x) => _matchesSelectedSource(x, _selectedSource));
}

export async function previewBronzeMetadata() {
  try {
    const items = await _fetchBronzeMetadataItems();
    const selectedLabel = $("bronzeSelectedLabel");
    if (selectedLabel) selectedLabel.textContent = "Metadata";
    if (!items.length) {
      if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">No metadata found for selected source.</p>`;
      return;
    }
    const rows = items
      .map(
        (m) => `<tr>
          <td>${_escapeHtml(m.dataset || "-")}</td>
          <td>${_escapeHtml(m.asset_class || "-")}</td>
          <td>${_escapeHtml(m.glossary_entries || 0)}</td>
          <td>${_escapeHtml(Array.isArray(m.inferred_keys) ? m.inferred_keys.join(", ") : "")}</td>
          <td>${_escapeHtml(Array.isArray(m.pii_flags) ? m.pii_flags.join(", ") : "")}</td>
          <td>${_escapeHtml(m.summary ? String(m.summary).slice(0, 120) : "")}</td>
        </tr>`
      )
      .join("");
    if (el.bronzePreview) {
      el.bronzePreview.innerHTML = `<table class="meta-table"><thead><tr><th>Dataset</th><th>Class</th><th>Glossary</th><th>Keys</th><th>PII</th><th>Summary</th></tr></thead><tbody>${rows}</tbody></table>`;
    }
    log("Bronze metadata preview loaded", { count: items.length });
  } catch (e) {
    if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">Metadata load failed: ${_escapeHtml(String(e.message || e))}</p>`;
    log("Bronze metadata preview failed", { error: String(e.message || e) });
  }
}

export async function previewBronzeProfile() {
  try {
    const items = await _fetchBronzeMetadataItems();
    const selectedLabel = $("bronzeSelectedLabel");
    if (selectedLabel) selectedLabel.textContent = "Profile";
    if (!items.length) {
      if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">No profile data found for selected source.</p>`;
      return;
    }
    const rows = items
      .map(
        (m) => `<tr>
          <td>${_escapeHtml(m.dataset || "-")}</td>
          <td>${_escapeHtml(m.asset_class || "-")}</td>
          <td>${_escapeHtml(Array.isArray(m.inferred_keys) ? m.inferred_keys.length : 0)}</td>
          <td>${_escapeHtml(Array.isArray(m.pii_flags) ? m.pii_flags.length : 0)}</td>
          <td>${_escapeHtml(m.summary ? String(m.summary).slice(0, 120) : "")}</td>
        </tr>`
      )
      .join("");
    if (el.bronzePreview) {
      el.bronzePreview.innerHTML = `<table class="meta-table"><thead><tr><th>Dataset</th><th>Class</th><th>Inferred Keys</th><th>PII Flags</th><th>Profile Summary</th></tr></thead><tbody>${rows}</tbody></table>`;
    }
    log("Bronze profile preview loaded", { count: items.length });
  } catch (e) {
    if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">Profile load failed: ${_escapeHtml(String(e.message || e))}</p>`;
    log("Bronze profile preview failed", { error: String(e.message || e) });
  }
}

export async function previewBronzeGlossary() {
  const tenantId = $("bronzeTenantId")?.value?.trim() || "default";
  const domainId = $("bronzeDomainId")?.value?.trim() || $("domainSelect")?.value?.trim() || "default";
  const sourceName = $("bronzeSourceFilter")?.value?.trim() || "";
  try {
    const selectedLabel = $("bronzeSelectedLabel");
    if (selectedLabel) selectedLabel.textContent = "Glossary";
    const data = await api(
      `/api/v1/bronze/glossary?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}&source_name=${encodeURIComponent(sourceName)}`
    );
    const itemsRaw = data?.data?.items || [];
    const items = _selectedSource ? itemsRaw.filter((x) => _matchesSelectedSource(x, _selectedSource)) : itemsRaw;
    if (!items.length) {
      if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">No glossary entries found for selected source.</p>`;
      return;
    }
    const rows = items
      .map(
        (g) => `<tr>
          <td>${_escapeHtml(g.dataset || "-")}</td>
          <td>${_escapeHtml(g.column_name || "-")}</td>
          <td>${_escapeHtml(g.term || "-")}</td>
          <td>${_escapeHtml(g.definition || "-")}</td>
        </tr>`
      )
      .join("");
    if (el.bronzePreview) {
      el.bronzePreview.innerHTML =
        `<table class="meta-table"><thead><tr><th>Dataset</th><th>Column</th><th>Term</th><th>Definition</th></tr></thead><tbody>${rows}</tbody></table>`;
    }
    log("Bronze glossary preview loaded", { tenant_id: tenantId, domain_id: domainId, count: items.length });
  } catch (e) {
    if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">Glossary load failed: ${_escapeHtml(String(e.message || e))}</p>`;
    log("Bronze glossary preview failed", { error: String(e.message || e) });
  }
}

export async function deleteBronzeDataset(dataset) {
  const tenantId = $("bronzeTenantId")?.value?.trim() || "default";
  const domainId = $("bronzeDomainId")?.value?.trim() || $("domainSelect")?.value?.trim() || "default";
  const ok = await confirmAction(
    `Delete bronze dataset '${dataset}' for tenant '${tenantId}' / domain '${domainId}'?`,
    "Delete Bronze Dataset"
  );
  if (!ok) {
    log("Delete bronze dataset canceled", { dataset, tenant_id: tenantId });
    return;
  }
  try {
    const data = await api(
      `/api/v1/bronze/datasets/${encodeURIComponent(dataset)}?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}`,
      {
      method: "DELETE",
      }
    );
    log("Bronze dataset deleted", data?.data || { dataset, tenant_id: tenantId });
    if (_selectedDataset === dataset) {
      _selectedDataset = "";
      const selectedLabel = $("bronzeSelectedLabel");
      if (selectedLabel) selectedLabel.textContent = "Dataset Preview";
      if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">Select a source and dataset to preview rows.</p>`;
    }
    await listBronzeDatasets();
  } catch (e) {
    log("Delete bronze dataset failed", { dataset, tenant_id: tenantId, error: String(e.message || e) });
  }
}

export async function deleteAllBronzeDatasets() {
  const tenantId = $("bronzeTenantId")?.value?.trim() || "default";
  const domainId = $("bronzeDomainId")?.value?.trim() || $("domainSelect")?.value?.trim() || "default";
  const ok = await confirmAction(
    `Delete ALL bronze datasets for tenant '${tenantId}' / domain '${domainId}'? This cannot be undone.`,
    "Delete All Bronze Datasets"
  );
  if (!ok) {
    log("Delete all bronze datasets canceled", { tenant_id: tenantId });
    return;
  }
  try {
    const data = await api(
      `/api/v1/bronze/datasets?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}`,
      { method: "DELETE" }
    );
    log("All bronze datasets deleted", data?.data || { tenant_id: tenantId });
    _selectedSource = "";
    _selectedDataset = "";
    const selectedLabel = $("bronzeSelectedLabel");
    if (selectedLabel) selectedLabel.textContent = "Dataset Preview";
    if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">Select a source and dataset to preview rows.</p>`;
    await listBronzeDatasets();
  } catch (e) {
    log("Delete all bronze datasets failed", { tenant_id: tenantId, error: String(e.message || e) });
  }
}

export function filterBronzeDatasets() {
  _selectedSource = $("bronzeSourceFilter")?.value || "";
  if (_SPECIAL_OPTIONS.has(_selectedDataset)) _selectedDataset = "";
  _renderDatasetOptions(_bronzeItems || []);
  if (_selectedSource) {
    const filtered = _filteredBySource(_bronzeItems || [], _selectedSource);
    _selectedDataset = filtered[0]?.dataset || "";
    const datasetSel = $("bronzeDatasetFilter");
    if (datasetSel) datasetSel.value = _selectedDataset;
    if (_selectedDataset) {
      void previewBronzeDataset(_selectedDataset);
      return;
    }
  }
  if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">Select a source and dataset to preview rows. You can also choose Metadata or Profile.</p>`;
}

export async function previewSelectedBronzeDataset() {
  const selected = $("bronzeDatasetFilter")?.value || "";
  if (!selected) {
    if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">Select a dataset, Metadata, or Profile.</p>`;
    return;
  }
  if (selected === _OPTION_METADATA) {
    _selectedDataset = selected;
    await previewBronzeMetadata();
    return;
  }
  if (selected === _OPTION_PROFILE) {
    _selectedDataset = selected;
    await previewBronzeProfile();
    return;
  }
  if (selected === _OPTION_GLOSSARY) {
    _selectedDataset = selected;
    await previewBronzeGlossary();
    return;
  }
  await previewBronzeDataset(selected);
}

export async function deleteSelectedBronzeDataset() {
  const dataset = $("bronzeDatasetFilter")?.value || "";
  if (!dataset || dataset === _OPTION_METADATA || dataset === _OPTION_PROFILE || dataset === _OPTION_GLOSSARY) {
    log("Delete bronze dataset blocked", { error: "No dataset selected" });
    return;
  }
  await deleteBronzeDataset(dataset);
}

export async function clearSelectedProfileCache() {
  const tenantId = $("bronzeTenantId")?.value?.trim() || "default";
  const domainId = $("bronzeDomainId")?.value?.trim() || $("domainSelect")?.value?.trim() || "default";
  const dataset = $("bronzeDatasetFilter")?.value || "";
  if (!dataset || dataset === _OPTION_METADATA || dataset === _OPTION_PROFILE || dataset === _OPTION_GLOSSARY) {
    log("Clear profile cache blocked", { error: "Select a concrete dataset first" });
    return;
  }
  const ok = await confirmAction(
    `Clear metadata/profile cache for dataset '${dataset}'?`,
    "Clear Profile Cache"
  );
  if (!ok) {
    log("Clear profile cache canceled", { tenant_id: tenantId, dataset_name: dataset });
    return;
  }
  try {
    const data = await api(
      `/api/v1/bronze/metadata/cache?tenant_id=${encodeURIComponent(tenantId)}&domain_id=${encodeURIComponent(domainId)}&dataset_name=${encodeURIComponent(dataset)}`,
      { method: "DELETE" }
    );
    log("Profile cache cleared", data?.data || { tenant_id: tenantId, dataset_name: dataset });
    if ($("bronzeDatasetFilter")?.value === _OPTION_METADATA) {
      await previewBronzeMetadata();
    } else if ($("bronzeDatasetFilter")?.value === _OPTION_PROFILE) {
      await previewBronzeProfile();
    } else if ($("bronzeDatasetFilter")?.value === _OPTION_GLOSSARY) {
      await previewBronzeGlossary();
    }
  } catch (e) {
    log("Clear profile cache failed", { tenant_id: tenantId, dataset_name: dataset, error: String(e.message || e) });
  }
}

export function clearBronzeFilters() {
  _selectedSource = "";
  _selectedDataset = "";
  const sourceSel = $("bronzeSourceFilter");
  const datasetSel = $("bronzeDatasetFilter");
  if (sourceSel) sourceSel.value = "";
  _renderDatasetOptions(_bronzeItems || []);
  if (datasetSel) datasetSel.value = "";
  const selectedLabel = $("bronzeSelectedLabel");
  if (selectedLabel) selectedLabel.textContent = "Dataset Preview";
  if (el.bronzePreview) el.bronzePreview.innerHTML = `<p class="muted">Select a source and dataset to preview rows. You can also choose Metadata or Profile.</p>`;
}
