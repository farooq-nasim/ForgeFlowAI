import { $, el } from "./dom.js";
import { log } from "./logger.js";
import { setProgress, switchTab, updateRunMetrics } from "./ui.js";
import {
  addOrUpdateDomain,
  bindSetupLiveSync,
  bootstrapTenant,
  loadSetupConfig,
  loadSetupConfigForTenant,
  removeSelectedDomain,
  refreshHealth,
  saveSetupConfig,
  validateSetupConfig,
} from "./components/system.js";
import {
  bindSourceFormBehavior,
  createSource,
  deleteAllSources,
  deleteSource,
  listSources,
  refreshIngestSources,
  testSource,
  uploadFilesAndIngest,
  updateIngestSourceMeta,
} from "./components/sources.js";
import { runIngest, refreshCurrentRun, clearConsoleLogs, closeApprovalModal, continueIngestFromModal, focusApprovalsFromModal, approveAndResumeFromModal } from "./components/run.js";
import { decideApproval, listApprovals } from "./components/approvals.js";
import {
  clearSelectedProfileCache,
  clearBronzeFilters,
  deleteAllBronzeDatasets,
  deleteSelectedBronzeDataset,
  filterBronzeDatasets,
  listBronzeDatasets,
  previewSelectedBronzeDataset,
} from "./components/bronze.js";
import { refreshDashboard } from "./components/dashboard.js";
import { proposeMapping, refreshMappings, syncMappingColumnOptions, syncMappingDatasetOptions, syncMappingTargetColumns } from "./components/mappings.js";
import { loadContract, saveContract, syncContractDatasetOptions } from "./components/contracts.js";
import { refreshQuality, syncQualityDatasetOptions, validateQuality } from "./components/quality.js";
import { initThemedSelects } from "./components/themed-select.js";

window.addEventListener("error", (evt) => {
  log("Frontend runtime error", { error: evt?.message || "unknown" });
});

$("refreshHealth")?.addEventListener("click", refreshHealth);
$("toggleControlPanelBtn")?.addEventListener("click", () => {
  const hero = document.querySelector("header.hero");
  const btn = $("toggleControlPanelBtn");
  if (!hero || !btn) return;
  const nextCollapsed = !hero.classList.contains("collapsed");
  hero.classList.toggle("collapsed", nextCollapsed);
  btn.textContent = nextCollapsed ? "Expand" : "Collapse";
  btn.setAttribute("aria-expanded", String(!nextCollapsed));
});
$("bootstrapBtn")?.addEventListener("click", bootstrapTenant);
$("saveSetupBtn")?.addEventListener("click", saveSetupConfig);
$("validateSetupBtn")?.addEventListener("click", validateSetupConfig);
$("loadSetupBtn")?.addEventListener("click", loadSetupConfig);
$("domainAddUpdateBtn")?.addEventListener("click", addOrUpdateDomain);
$("domainRemoveBtn")?.addEventListener("click", removeSelectedDomain);
$("createSourceBtn")?.addEventListener("click", createSource);
$("uploadFilesBtn")?.addEventListener("click", uploadFilesAndIngest);
$("listSourcesBtn")?.addEventListener("click", listSources);
$("deleteAllSourcesBtn")?.addEventListener("click", deleteAllSources);
$("runIngestBtn")?.addEventListener("click", runIngest);
$("listApprovalsBtn")?.addEventListener("click", listApprovals);
$("refreshRunBtn")?.addEventListener("click", () => refreshCurrentRun(true));
$("refreshLogsBtn")?.addEventListener("click", () => refreshCurrentRun(true));
$("clearLogsBtn")?.addEventListener("click", clearConsoleLogs);
$("refreshBronzeBtn")?.addEventListener("click", listBronzeDatasets);
$("deleteAllBronzeBtn")?.addEventListener("click", deleteAllBronzeDatasets);
$("deleteBronzeSelectedBtn")?.addEventListener("click", deleteSelectedBronzeDataset);
$("clearProfileCacheBtn")?.addEventListener("click", clearSelectedProfileCache);
$("clearBronzeFiltersBtn")?.addEventListener("click", clearBronzeFilters);
$("previewBronzeDatasetBtn")?.addEventListener("click", previewSelectedBronzeDataset);
$("refreshDashboardBtn")?.addEventListener("click", refreshDashboard);
$("refreshMappingsBtn")?.addEventListener("click", refreshMappings);
$("proposeMappingBtn")?.addEventListener("click", proposeMapping);
$("qualityValidateBtn")?.addEventListener("click", validateQuality);
$("qualityRefreshBtn")?.addEventListener("click", refreshQuality);
$("contractSaveBtn")?.addEventListener("click", saveContract);
$("contractLoadBtn")?.addEventListener("click", loadContract);
$("ingTenantId")?.addEventListener("change", async () => {
  const tenantId = $("ingTenantId")?.value?.trim() || "default";
  await loadSetupConfigForTenant(tenantId);
  await refreshIngestSources();
});
$("mapTenantId")?.addEventListener("change", async () => {
  const tenantId = $("mapTenantId")?.value?.trim() || "default";
  await loadSetupConfigForTenant(tenantId);
  if ($("ingTenantId") && $("mapTenantId")) $("ingTenantId").value = $("mapTenantId").value.trim();
  await refreshIngestSources();
  await syncMappingDatasetOptions();
  syncMappingTargetColumns();
  await refreshMappings();
});
$("mapDomainId")?.addEventListener("change", async () => {
  await syncMappingDatasetOptions();
  syncMappingTargetColumns();
  await refreshMappings();
});
$("domainId")?.addEventListener("change", async () => {
  await refreshIngestSources();
  await listSources();
  await syncMappingDatasetOptions();
  await refreshMappings();
});
$("srcDomainId")?.addEventListener("change", async () => {
  await listSources();
});
$("ingDomainId")?.addEventListener("change", async () => {
  await refreshIngestSources();
});
$("qualityTenantId")?.addEventListener("change", async () => {
  const tenantId = $("qualityTenantId")?.value?.trim() || "default";
  await loadSetupConfigForTenant(tenantId);
  if ($("ingTenantId") && $("qualityTenantId")) $("ingTenantId").value = $("qualityTenantId").value.trim();
  await refreshIngestSources();
  await syncQualityDatasetOptions();
  await refreshQuality();
});
$("contractTenantId")?.addEventListener("change", async () => {
  const tenantId = $("contractTenantId")?.value?.trim() || "default";
  await loadSetupConfigForTenant(tenantId);
  if ($("ingTenantId") && $("contractTenantId")) $("ingTenantId").value = $("contractTenantId").value.trim();
  await refreshIngestSources();
  await syncContractDatasetOptions();
  await loadContract();
});
$("mapSourceId")?.addEventListener("change", async () => {
  await syncMappingDatasetOptions();
  await refreshMappings();
});
$("mapDataset")?.addEventListener("change", async () => {
  await syncMappingColumnOptions();
  await refreshMappings();
});
$("mapTargetEntity")?.addEventListener("change", syncMappingTargetColumns);
$("qualitySourceId")?.addEventListener("change", async () => {
  await syncQualityDatasetOptions();
  await refreshQuality();
});
$("qualityDataset")?.addEventListener("change", refreshQuality);
$("contractSourceId")?.addEventListener("change", async () => {
  await syncContractDatasetOptions();
  await loadContract();
});
$("contractDatasetName")?.addEventListener("change", loadContract);
$("bronzeSourceFilter")?.addEventListener("change", filterBronzeDatasets);
$("bronzeDatasetFilter")?.addEventListener("change", previewSelectedBronzeDataset);
$("bronzeTenantId")?.addEventListener("change", async () => {
  const tenantId = $("bronzeTenantId")?.value?.trim() || "default";
  await loadSetupConfigForTenant(tenantId);
  await listBronzeDatasets();
});
$("bronzeDomainId")?.addEventListener("change", listBronzeDatasets);
el.ingSourceSelect?.addEventListener("change", () => updateIngestSourceMeta());

document.querySelectorAll(".tab, .sidebar-link").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.getAttribute("data-tab") || "setup"));
});

document.querySelectorAll(".dashboard-action").forEach((btn) => {
  btn.addEventListener("click", () => {
    const tab = btn.getAttribute("data-tab-target");
    if (tab) switchTab(tab);
  });
});

el.approvalsList?.addEventListener("click", (evt) => {
  const t = evt.target;
  if (!(t instanceof HTMLElement)) return;
  const id = t.getAttribute("data-id");
  const act = t.getAttribute("data-act");
  if (!id || !act) return;
  if (act === "approve") decideApproval(id, true);
  if (act === "reject") decideApproval(id, false);
});

el.approvalModalClose?.addEventListener("click", closeApprovalModal);
el.approvalModalBackdrop?.addEventListener("click", closeApprovalModal);
el.approvalModalApproveResume?.addEventListener("click", approveAndResumeFromModal);
el.approvalModalGoApprovals?.addEventListener("click", focusApprovalsFromModal);
el.approvalModalGoIngest?.addEventListener("click", continueIngestFromModal);

el.qualityList?.addEventListener("click", async (evt) => {
  const t = evt.target;
  if (!(t instanceof HTMLElement)) return;
  const id = t.getAttribute("data-approval-id");
  const act = t.getAttribute("data-qa-act");
  if (!id || !act) return;
  if (act === "approve") await decideApproval(id, true);
  if (act === "reject") await decideApproval(id, false);
  await refreshQuality();
});

el.sourcesList?.addEventListener("click", (evt) => {
  const t = evt.target;
  if (!(t instanceof HTMLElement)) return;
  const act = t.getAttribute("data-src-act");
  const sourceId = t.getAttribute("data-src-id");
  if (!act || !sourceId) return;
  if (act === "test") testSource(sourceId);
  if (act === "delete") deleteSource(sourceId);
});

(async function init() {
  initThemedSelects();
  bindSetupLiveSync();
  bindSourceFormBehavior();
  await refreshHealth();
  await loadSetupConfig();
  await listSources();
  await refreshIngestSources();
  await syncMappingDatasetOptions();
  syncMappingTargetColumns();
  await syncQualityDatasetOptions();
  await syncContractDatasetOptions();
  await listApprovals();
  await listBronzeDatasets();
  await refreshMappings();
  await refreshQuality();
  await loadContract();
  await refreshDashboard();
  setProgress(0, "Idle");
  updateRunMetrics(null);
  switchTab("dashboard");
})();
