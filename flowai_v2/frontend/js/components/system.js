import { api } from "../api.js";
import { el, $ } from "../dom.js";
import { log } from "../logger.js";

let _domainCatalog = [{ domain_id: "default", domain_name: "Default Domain" }];
let _tenantCatalog = [{ tenant_id: "default", tenant_name: "Default Tenant" }];
const ACTIVE_TENANT_STORAGE_KEY = "flowai_v2.active_tenant_id";

export async function refreshHealth() {
  try {
    const data = await api("/health");
    if (el.healthBox) el.healthBox.textContent = JSON.stringify(data, null, 2);
    if (el.topRailModel) {
      const provider = data?.llm_provider || "ollama";
      const model = data?.llm_model || "unknown";
      el.topRailModel.textContent = `${provider}:${model}`;
    }
    log("Health refreshed", data);
  } catch (e) {
    if (el.healthBox) el.healthBox.textContent = String(e.message || e);
    log("Health refresh failed", { error: String(e.message || e) });
  }
}

export async function bootstrapTenant() {
  const newTenantId = String($("tenantId")?.value || "").trim();
  const selectedTenantId = String($("tenantSelect")?.value || "").trim();
  const tenantId = newTenantId || selectedTenantId || "default";
  const body = {
    tenant_id: tenantId,
    tenant_name: $("tenantName")?.value.trim() || "Default Tenant",
  };
  try {
    const data = await api("/api/v1/setup/bootstrap", { method: "POST", body: JSON.stringify(body) });
    _persistActiveTenant(body.tenant_id);
    _upsertTenantEntry(body.tenant_id, body.tenant_name);
    await loadTenants();
    if ($("tenantSelect")) $("tenantSelect").value = body.tenant_id;
    if ($("tenantId")) $("tenantId").value = "";
    log("Bootstrap completed", data);
    await loadSetupConfig();
  } catch (e) {
    log("Bootstrap failed", { error: String(e.message || e) });
  }
}

function _tenantId() {
  const selected = $("tenantSelect")?.value?.trim();
  if (selected) return selected;
  const typed = $("tenantId")?.value?.trim();
  if (typed) return typed;
  try {
    const stored = localStorage.getItem(ACTIVE_TENANT_STORAGE_KEY);
    if (stored && stored.trim()) return stored.trim();
  } catch (_) {
    // no-op
  }
  return "default";
}

function _persistActiveTenant(tenantId) {
  const t = String(tenantId || "").trim();
  if (!t) return;
  try {
    localStorage.setItem(ACTIVE_TENANT_STORAGE_KEY, t);
  } catch (_) {
    // no-op
  }
}

function _restoreTenantInputFromStorage() {
  const selected = $("tenantSelect")?.value?.trim();
  if (selected) return;
  const current = $("tenantId")?.value?.trim();
  if (current) return;
  try {
    const stored = localStorage.getItem(ACTIVE_TENANT_STORAGE_KEY);
    if (stored && $("tenantSelect")) $("tenantSelect").value = stored;
  } catch (_) {
    // no-op
  }
}

function _normalizeTenants(tenants) {
  const out = [];
  const seen = new Set();
  const arr = Array.isArray(tenants) ? tenants : [];
  for (const item of arr) {
    const tenantId = String(item?.tenant_id || "").trim();
    if (!tenantId || seen.has(tenantId)) continue;
    seen.add(tenantId);
    out.push({
      tenant_id: tenantId,
      tenant_name: String(item?.tenant_name || item?.name || tenantId).trim() || tenantId,
    });
  }
  if (!out.length) out.push({ tenant_id: "default", tenant_name: "Default Tenant" });
  return out;
}

function _tenantNameById(tenantId) {
  const id = String(tenantId || "").trim();
  const found = _tenantCatalog.find((t) => t.tenant_id === id);
  return String(found?.tenant_name || id || "Default Tenant");
}

function _upsertTenantEntry(tenantId, tenantName) {
  const id = String(tenantId || "").trim();
  if (!id) return;
  const name = String(tenantName || "").trim() || id;
  const existing = _tenantCatalog.find((t) => t.tenant_id === id);
  if (existing) {
    existing.tenant_name = name;
  } else {
    _tenantCatalog.push({ tenant_id: id, tenant_name: name });
  }
  _tenantCatalog = _normalizeTenants(_tenantCatalog);
}

function _renderTenantOptions(selectId, selectedId) {
  const sel = $(selectId);
  if (!sel) return;
  const options = _tenantCatalog.map((t) => `<option value="${t.tenant_id}">${t.tenant_name}</option>`);
  sel.innerHTML = options.join("");
  const effective = _tenantCatalog.some((t) => t.tenant_id === selectedId) ? selectedId : _tenantCatalog[0].tenant_id;
  sel.value = effective;
}

export async function loadTenants() {
  try {
    const data = await api("/api/v1/setup/tenants");
    _tenantCatalog = _normalizeTenants(data?.data?.items || []);
    const selected = _tenantId();
    const tenantSelectIds = [
      "tenantSelect",
      "srcTenantId",
      "ingTenantId",
      "mapTenantId",
      "listTenantId",
      "uploadTenantId",
      "apTenantId",
      "bronzeTenantId",
      "qualityTenantId",
      "contractTenantId",
    ];
    for (const id of tenantSelectIds) _renderTenantOptions(id, selected);
  } catch (e) {
    log("Load tenants failed", { error: String(e.message || e) });
  }
}

function _syncSetupSummary() {
  const provider = $("llmProvider")?.value || "ollama";
  const model = $("llmModel")?.value || "-";
  const mode = $("lakehouseMode")?.value || "on_prem";
  if ($("setupSummaryProvider")) $("setupSummaryProvider").textContent = provider;
  if ($("setupSummaryModel")) $("setupSummaryModel").textContent = model;
  if ($("setupSummaryMode")) $("setupSummaryMode").textContent = mode;
}

function _applyProviderVisibility() {
  const provider = $("llmProvider")?.value || "ollama";
  const showOllama = provider === "ollama";
  const showOpenAI = provider === "openai";
  const showCompatible = provider === "openai_compatible";

  const map = [
    ["ollamaBaseUrl", showOllama],
    ["openaiApiKey", showOpenAI],
    ["openaiBaseUrl", showOpenAI],
    ["openaiCompatibleApiKey", showCompatible],
    ["openaiCompatibleBaseUrl", showCompatible],
  ];
  for (const [id, visible] of map) {
    const field = $(id)?.closest(".field");
    if (field) field.style.display = visible ? "" : "none";
  }
}

function _applyLakehouseVisibility() {
  const mode = $("lakehouseMode")?.value || "on_prem";
  const onPrem = $("onPremFields");
  const cloud = $("cloudFields");
  if (onPrem) onPrem.style.display = mode === "on_prem" ? "" : "none";
  if (cloud) cloud.style.display = mode === "cloud" ? "" : "none";
  _applyQueryEngineVisibility();
}

function _applyQueryEngineVisibility() {
  const mode = $("lakehouseMode")?.value || "on_prem";
  const engine = $("queryEngine")?.value || "duckdb";
  const trinoFields = $("trinoFields");
  const duckdbField = $("duckdbDatabasePath")?.closest(".field");
  if (trinoFields) trinoFields.style.display = mode === "on_prem" && engine === "trino" ? "" : "none";
  if (duckdbField) duckdbField.style.display = mode === "on_prem" && engine === "duckdb" ? "" : "none";
}

function _normalizeDomains(domains) {
  const out = [];
  const seen = new Set();
  const arr = Array.isArray(domains) ? domains : [];
  for (const item of arr) {
    const domainId = String(item?.domain_id || "").trim();
    if (!domainId || seen.has(domainId)) continue;
    seen.add(domainId);
    out.push({
      domain_id: domainId,
      domain_name: String(item?.domain_name || domainId).trim() || domainId,
    });
  }
  if (!out.length) out.push({ domain_id: "default", domain_name: "Default Domain" });
  return out;
}

function _selectedDomainId() {
  return $("domainSelect")?.value?.trim() || $("domainId")?.value?.trim() || "default";
}

function _domainNameById(domainId) {
  const id = String(domainId || "").trim();
  const found = _domainCatalog.find((d) => d.domain_id === id);
  return String(found?.domain_name || id || "Default Domain");
}

function _upsertDomainEntry(domainId, domainName) {
  const id = String(domainId || "").trim();
  if (!id) return;
  const name = String(domainName || "").trim() || id;
  const existing = _domainCatalog.find((d) => d.domain_id === id);
  if (existing) {
    existing.domain_name = name;
  } else {
    _domainCatalog.push({ domain_id: id, domain_name: name });
  }
  _domainCatalog = _normalizeDomains(_domainCatalog);
}

function _renderDomainOptions(selectId, selectedId) {
  const sel = $(selectId);
  if (!sel) return;
  const options = _domainCatalog.map((d) => `<option value="${d.domain_id}">${d.domain_name}</option>`);
  sel.innerHTML = options.join("");
  const effective = _domainCatalog.some((d) => d.domain_id === selectedId) ? selectedId : _domainCatalog[0].domain_id;
  sel.value = effective;
}

function _setupPayload() {
  const provider = $("llmProvider")?.value || "ollama";
  const model = $("llmModel")?.value || "qwen2.5:7b";
  const mode = $("lakehouseMode")?.value || "on_prem";
  const typedDomainId = String($("domainId")?.value || "").trim();
  const typedDomainName = String($("domainName")?.value || "").trim();
  if (typedDomainId) {
    _upsertDomainEntry(typedDomainId, typedDomainName || typedDomainId);
  }
  const activeDomainId = typedDomainId || _selectedDomainId();
  const activeDomainName = typedDomainName || _domainNameById(activeDomainId);
  return {
    scope: {
      domain_id: activeDomainId,
      domain_name: activeDomainName,
      active_domain_id: activeDomainId,
      domains: _domainCatalog,
    },
    llm: {
      provider,
      model,
      temperature: Number($("llmTemperature")?.value || "0.1"),
      ollama_base_url: $("ollamaBaseUrl")?.value || "http://localhost:11434",
      openai_api_key: $("openaiApiKey")?.value || "",
      openai_base_url: $("openaiBaseUrl")?.value || "https://api.openai.com/v1",
      openai_compatible_api_key: $("openaiCompatibleApiKey")?.value || "",
      openai_compatible_base_url: $("openaiCompatibleBaseUrl")?.value || "",
    },
    lakehouse: {
      mode,
      query_engine: $("queryEngine")?.value || "duckdb",
      warehouse_path: $("warehousePath")?.value || "",
      catalog_path: $("catalogPath")?.value || "",
      catalog_name: $("catalogName")?.value || "default",
      object_store: $("objectStore")?.value || "local",
      s3_bucket: $("s3Bucket")?.value || "",
      s3_region: $("s3Region")?.value || "",
      s3_endpoint: $("s3Endpoint")?.value || "",
      trino_host: $("trinoHost")?.value || "",
      trino_port: Number($("trinoPort")?.value || "8080"),
      trino_catalog: $("trinoCatalog")?.value || "",
      trino_schema: $("trinoSchema")?.value || "",
      trino_user: $("trinoUser")?.value || "",
      duckdb_database_path: $("duckdbDatabasePath")?.value || "",
    },
    agent_models: {
      ingest: { provider: provider, model: $("agentIngestModel")?.value || "" },
      quality: { provider: provider, model: $("agentQualityModel")?.value || "" },
      transform: { provider: provider, model: $("agentTransformModel")?.value || "" },
      gold: { provider: provider, model: $("agentGoldModel")?.value || "" },
    },
    privacy: {
      bronze_pii_phi_mode: $("bronzePrivacyMode")?.value || "off",
      mask_strategy: $("bronzeMaskStrategy")?.value || "partial",
      detect_with_llm: Boolean($("bronzeDetectWithLlm")?.checked),
      pii_confidence_threshold: Number($("bronzePiiThreshold")?.value || "0.85"),
    },
  };
}

function _renderSingleOptionSelect(selectId, value, label) {
  const sel = $(selectId);
  if (!sel) return;
  const v = String(value || "").trim() || "default";
  const text = String(label || "").trim() || v;
  sel.innerHTML = `<option value="${v}">${text}</option>`;
  sel.value = v;
}

function _syncScopeControls(tenantId, tenantName, domainId, domainName) {
  _upsertTenantEntry(tenantId, tenantName);
  const tenantSelectIds = [
    "tenantSelect",
    "srcTenantId",
    "ingTenantId",
    "mapTenantId",
    "listTenantId",
    "uploadTenantId",
    "apTenantId",
    "bronzeTenantId",
    "qualityTenantId",
    "contractTenantId",
  ];
  for (const id of tenantSelectIds) _renderTenantOptions(id, tenantId);

  _renderDomainOptions("domainSelect", domainId);
  _renderDomainOptions("srcDomainId", domainId);
  _renderDomainOptions("uploadDomainId", domainId);
  _renderDomainOptions("ingDomainId", domainId);
  _renderDomainOptions("mapDomainId", domainId);
  _renderDomainOptions("bronzeDomainId", domainId);
  if ($("domainId")) $("domainId").value = domainId;
  if ($("domainName")) $("domainName").value = domainName;
  if ($("tenantName")) $("tenantName").value = tenantName;
}

function _applyConfig(config, tenantMeta = {}) {
  const llm = config?.llm || {};
  const lakehouse = config?.lakehouse || {};
  const agentModels = config?.agent_models || {};
  const privacy = config?.privacy || {};
  const scope = config?.scope || {};
  const tenantId = String(tenantMeta.tenant_id || $("tenantSelect")?.value?.trim() || "default");
  const tenantName = tenantMeta.tenant_name || $("tenantName")?.value?.trim() || "Default Tenant";
  const domainsFromScope = _normalizeDomains(
    scope.domains || (scope.domain_id ? [{ domain_id: scope.domain_id, domain_name: scope.domain_name || scope.domain_id }] : [])
  );
  _domainCatalog = domainsFromScope;
  const domainId = String(scope.active_domain_id || scope.domain_id || domainsFromScope[0].domain_id || "default");
  const domainName = _domainNameById(domainId);

  if ($("llmProvider")) $("llmProvider").value = llm.provider || "ollama";
  if ($("llmModel")) $("llmModel").value = llm.model || "qwen2.5:7b";
  if ($("ollamaBaseUrl")) $("ollamaBaseUrl").value = llm.ollama_base_url || "http://localhost:11434";
  if ($("openaiApiKey")) $("openaiApiKey").value = llm.openai_api_key || "";
  if ($("openaiBaseUrl")) $("openaiBaseUrl").value = llm.openai_base_url || "https://api.openai.com/v1";
  if ($("openaiCompatibleApiKey")) $("openaiCompatibleApiKey").value = llm.openai_compatible_api_key || "";
  if ($("openaiCompatibleBaseUrl")) $("openaiCompatibleBaseUrl").value = llm.openai_compatible_base_url || "";
  if ($("llmTemperature")) $("llmTemperature").value = String(llm.temperature ?? 0.1);

  if ($("lakehouseMode")) $("lakehouseMode").value = lakehouse.mode || "on_prem";
  if ($("queryEngine")) $("queryEngine").value = lakehouse.query_engine || "duckdb";
  if ($("warehousePath")) $("warehousePath").value = lakehouse.warehouse_path || "";
  if ($("catalogPath")) $("catalogPath").value = lakehouse.catalog_path || "";
  if ($("catalogName")) $("catalogName").value = lakehouse.catalog_name || "default";
  if ($("objectStore")) $("objectStore").value = lakehouse.object_store || "local";
  if ($("s3Bucket")) $("s3Bucket").value = lakehouse.s3_bucket || "";
  if ($("s3Region")) $("s3Region").value = lakehouse.s3_region || "";
  if ($("s3Endpoint")) $("s3Endpoint").value = lakehouse.s3_endpoint || "";
  if ($("trinoHost")) $("trinoHost").value = lakehouse.trino_host || "";
  if ($("trinoPort")) $("trinoPort").value = String(lakehouse.trino_port || 8080);
  if ($("trinoCatalog")) $("trinoCatalog").value = lakehouse.trino_catalog || "";
  if ($("trinoSchema")) $("trinoSchema").value = lakehouse.trino_schema || "";
  if ($("trinoUser")) $("trinoUser").value = lakehouse.trino_user || "";
  if ($("duckdbDatabasePath")) $("duckdbDatabasePath").value = lakehouse.duckdb_database_path || "/tmp/flowai_v2/lakehouse/duckdb/flowforge.duckdb";

  if ($("agentIngestModel")) $("agentIngestModel").value = agentModels?.ingest?.model || "";
  if ($("agentQualityModel")) $("agentQualityModel").value = agentModels?.quality?.model || "";
  if ($("agentTransformModel")) $("agentTransformModel").value = agentModels?.transform?.model || "";
  if ($("agentGoldModel")) $("agentGoldModel").value = agentModels?.gold?.model || "";
  if ($("bronzePrivacyMode")) $("bronzePrivacyMode").value = privacy.bronze_pii_phi_mode || "off";
  if ($("bronzeMaskStrategy")) $("bronzeMaskStrategy").value = privacy.mask_strategy || "partial";
  if ($("bronzeDetectWithLlm")) $("bronzeDetectWithLlm").checked = Boolean(privacy.detect_with_llm);
  if ($("bronzePiiThreshold")) $("bronzePiiThreshold").value = String(privacy.pii_confidence_threshold ?? 0.85);
  if ($("tenantName")) $("tenantName").value = tenantName;

  _syncScopeControls(tenantId, tenantName, domainId, domainName);

  _applyProviderVisibility();
  _applyLakehouseVisibility();
  _syncSetupSummary();
}

export function addOrUpdateDomain() {
  const domainId = String($("domainId")?.value || "").trim();
  const domainName = String($("domainName")?.value || "").trim();
  if (!domainId) {
    log("Domain add/update blocked", { error: "domain id is required" });
    return;
  }
  _upsertDomainEntry(domainId, domainName || domainId);
  _syncScopeControls(_tenantId(), $("tenantName")?.value?.trim() || "Default Tenant", domainId, domainName || domainId);
  log("Domain catalog updated", { count: _domainCatalog.length, selected_domain_id: domainId });
  void saveSetupConfig();
}

export function removeSelectedDomain() {
  const selected = _selectedDomainId();
  _domainCatalog = _normalizeDomains(_domainCatalog.filter((d) => d.domain_id !== selected));
  const fallback = _domainCatalog[0];
  _syncScopeControls(
    _tenantId(),
    $("tenantName")?.value?.trim() || "Default Tenant",
    fallback.domain_id,
    fallback.domain_name
  );
  log("Domain removed", { removed: selected, remaining: _domainCatalog.length });
  void saveSetupConfig();
}

export async function loadSetupConfig() {
  _restoreTenantInputFromStorage();
  await loadSetupConfigForTenant(_tenantId());
}

export async function loadSetupConfigForTenant(tenantIdInput) {
  const requestedTenant = String(tenantIdInput || "").trim() || "default";
  try {
    await loadTenants();
    const data = await api(`/api/v1/setup/config?tenant_id=${encodeURIComponent(requestedTenant)}`);
    const tenantId = String(data?.data?.tenant_id || requestedTenant);
    const tenantName = String(data?.data?.tenant_name || $("tenantName")?.value || tenantId);
    if ($("tenantSelect")) $("tenantSelect").value = tenantId;
    if ($("tenantId")) $("tenantId").value = "";
    if ($("tenantName")) $("tenantName").value = tenantName;
    _persistActiveTenant(tenantId);
    _applyConfig(data?.data?.config || {}, { tenant_id: tenantId, tenant_name: tenantName });
    log("Setup loaded", { tenant_id: tenantId });
  } catch (e) {
    log("Load setup failed", { error: String(e.message || e) });
  }
}

export async function saveSetupConfig() {
  const payload = _setupPayload();
  try {
    _persistActiveTenant(_tenantId());
    const data = await api("/api/v1/setup/config", {
      method: "POST",
      body: JSON.stringify({ tenant_id: _tenantId(), config: payload }),
    });
    log("Setup saved", { tenant_id: _tenantId(), provider: payload.llm.provider, model: payload.llm.model });
    _applyConfig(data?.data?.config || payload, { tenant_id: _tenantId(), tenant_name: $("tenantName")?.value || _tenantId() });
  } catch (e) {
    log("Save setup failed", { error: String(e.message || e) });
  }
}

export async function validateSetupConfig() {
  const payload = _setupPayload();
  try {
    const data = await api("/api/v1/setup/validate", {
      method: "POST",
      body: JSON.stringify({ tenant_id: _tenantId(), config: payload }),
    });
    log("Setup validation", data?.data || data);
  } catch (e) {
    log("Validate setup failed", { error: String(e.message || e) });
  }
}

export function bindSetupLiveSync() {
  ["llmProvider", "llmModel", "lakehouseMode", "queryEngine"].forEach((id) => {
    $(id)?.addEventListener("change", () => {
      _applyProviderVisibility();
      _applyLakehouseVisibility();
      _syncSetupSummary();
    });
    $(id)?.addEventListener("input", () => {
      _applyProviderVisibility();
      _applyLakehouseVisibility();
      _syncSetupSummary();
    });
  });
  $("domainSelect")?.addEventListener("change", () => {
    const selected = _selectedDomainId();
    if ($("domainId")) $("domainId").value = selected;
    if ($("domainName")) $("domainName").value = _domainNameById(selected);
    _renderDomainOptions("srcDomainId", selected);
    _renderDomainOptions("uploadDomainId", selected);
    _renderDomainOptions("ingDomainId", selected);
    _renderDomainOptions("mapDomainId", selected);
    _renderDomainOptions("bronzeDomainId", selected);
  });
  $("tenantId")?.addEventListener("change", () => {
    // Keep this input for creating new tenants; do not auto-switch context on edit.
    const typed = String($("tenantId")?.value || "").trim();
    if (typed && $("tenantName") && !$("tenantName")?.value?.trim()) $("tenantName").value = typed;
  });
  $("tenantSelect")?.addEventListener("change", () => {
    _persistActiveTenant(_tenantId());
    if ($("tenantName")) $("tenantName").value = _tenantNameById(_tenantId());
    void loadSetupConfig();
  });
  _applyProviderVisibility();
  _applyLakehouseVisibility();
  _syncSetupSummary();
}
