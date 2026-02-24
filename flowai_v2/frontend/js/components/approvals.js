import { api } from "../api.js";
import { $, el } from "../dom.js";
import { log } from "../logger.js";

export async function decideApproval(approvalId, approved) {
  const body = {
    approved,
    decided_by: "ui-user",
    note: approved ? "approved from flowai_v2 frontend" : "rejected from flowai_v2 frontend",
  };
  try {
    const data = await api(`/api/v1/approvals/${approvalId}/decision`, {
      method: "POST",
      body: JSON.stringify(body),
    });
    log(`Approval ${approved ? "approved" : "rejected"}`, data);
    await listApprovals();
  } catch (e) {
    log("Approval decision failed", { error: String(e.message || e), approval_id: approvalId });
  }
}

export async function listApprovals() {
  const tenantId = $("apTenantId")?.value.trim() || "default";
  try {
    const data = await api(`/api/v1/approvals?tenant_id=${encodeURIComponent(tenantId)}`);
    const items = data?.data?.items || [];
    if (!items.length) {
      if (el.approvalsList) el.approvalsList.innerHTML = `<p class="muted">No pending approvals for <b>${tenantId}</b>.</p>`;
      log("Approvals refreshed", { count: 0 });
      return;
    }
    if (el.approvalsList) {
      el.approvalsList.innerHTML = items
        .map(
          (a) =>
            `<div class="item"><b>${a.approval_id}</b> <span class="muted">(${a.status})</span><br/>${a.reason || "n/a"}<br/><button class="inline-btn" data-act="approve" data-id="${a.approval_id}">Approve</button><button class="inline-btn reject" data-act="reject" data-id="${a.approval_id}">Reject</button></div>`
        )
        .join("");
    }
    log("Approvals refreshed", { count: items.length, tenant_id: tenantId });
  } catch (e) {
    if (el.approvalsList) el.approvalsList.innerHTML = `<p class="muted">Load failed: ${String(e.message || e)}</p>`;
    log("List approvals failed", { error: String(e.message || e) });
  }
}
