#!/usr/bin/env python3
from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path('/Users/fnasim/AgenticFlow/MeridianFlowAI/flowai_v2')
TMP_DIR = ROOT / 'tmp' / 'pdfs'
OUT_DIR = ROOT / 'output' / 'pdf'
TMP_DIR.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)


def slide(title: str, bullets: list[str], callout: str = '', ask: str = '') -> str:
    lines = [
        'FLOWAI HEALTH INGESTOPS',
        '=' * 72,
        f'SLIDE: {title}',
        '-' * 72,
    ]
    for b in bullets:
        lines.append(f'- {b}')
    if callout:
        lines.extend(['', f'Data callout: {callout}'])
    if ask:
        lines.extend(['', f'Decision focus: {ask}'])
    lines.extend(['', '[Speaker note cue] Keep this to 60-90 seconds and end with next action.'])
    return '\n'.join(lines)


def build_deck(filename_stem: str, slides: list[str]) -> Path:
    txt_path = TMP_DIR / f'{filename_stem}.txt'
    pdf_path = OUT_DIR / f'{filename_stem}.pdf'
    txt_path.write_text('\n\f\n'.join(slides) + '\n', encoding='utf-8')

    cmd = ['cupsfilter', '-m', 'application/pdf', str(txt_path)]
    result = subprocess.run(cmd, check=True, capture_output=True)
    pdf_path.write_bytes(result.stdout)
    return pdf_path


investor_slides = [
    slide(
        '1) Problem: Healthcare AI fails where ingestion fails',
        [
            'Most provider analytics stacks break upstream before insight reaches operations.',
            'Schema drift and undocumented fields create silent KPI failures.',
            'Trust collapses when teams cannot explain what changed and when.',
        ],
        callout='One upstream schema break can invalidate executive reporting for days.',
    ),
    slide(
        '2) Solution: FlowAI Health IngestOps',
        [
            'Deterministic ingest workflows with AI metadata sidecar.',
            'Policy-gated approvals on schema breaks.',
            'Run-level auditability, lineage, and glossary generation.',
        ],
        callout='Pilot scope: onboard 3 priority sources in 14 days.',
    ),
    slide(
        '3) Why now',
        [
            'Healthcare orgs are under pressure to operationalize AI without increasing risk.',
            'Lean data teams need reliability before adding more tools.',
            'Regulatory and executive scrutiny makes auditability mandatory.',
        ],
        callout='Budgets are shifting from experimentation to measurable operational impact.',
    ),
    slide(
        '4) Market wedge',
        [
            'Initial ICP: mid-market provider groups and MSOs with 2-10 data staff.',
            'Entry pain: unstable ingestion into RCM, referral, and quality reporting.',
            'Land with reliability; expand into workflow intelligence.',
        ],
        callout='Target buyers: COO, VP RCM, Director Data/Analytics, CIO.',
    ),
    slide(
        '5) Business model',
        [
            'Onboarding fee for source setup and governance baseline.',
            'Recurring platform subscription by source and run volume.',
            'Optional managed operations tier for continuous monitoring.',
        ],
        callout='Simple pricing supports fast procurement and expansion.',
    ),
    slide(
        '6) Traction/readiness',
        [
            'Working prototype: setup, sources, ingest runs, approvals, bronze operations.',
            'Multi-tenant control plane with logs and policy hooks.',
            'Operator command deck already usable for pilot workflows.',
        ],
        callout='Execution risk is now hardening and packaging, not zero-to-one build.',
    ),
    slide(
        '7) GTM and growth engine',
        [
            'Founder-led consultative sales in healthcare network.',
            '14-day paid pilot with clear success criteria.',
            'Expand accounts via Silver templates and domain-specific agents.',
        ],
        callout='Motion: IngestOps -> Trust -> Expansion ACV.',
    ),
    slide(
        '8) Ask and use of funds',
        [
            'Secure design partners and pilot contracts this quarter.',
            'Use capital to harden connectors, compliance posture, and customer success.',
            'Track success with time-to-trusted-dataset and incident reduction metrics.',
        ],
        ask='Approve pilot pipeline and partner with us on initial deployments.',
    ),
]

coo_slides = [
    slide(
        '1) COO lens: operational reliability first',
        [
            'You need accurate, timely metrics to run multi-site operations.',
            'Current data ingestion instability slows decisions and accountability.',
            'FlowAI creates a dependable data operations baseline quickly.',
        ],
    ),
    slide(
        '2) Core COO pain',
        [
            'Teams debate data quality instead of acting on outcomes.',
            'Manual reconciliations consume manager and analyst time.',
            'Reporting delays impact staffing, throughput, and service quality.',
        ],
        callout='Cost appears as slower decisions and avoidable rework.',
    ),
    slide(
        '3) What FlowAI changes in 14 days',
        [
            'Onboard 3 high-impact sources tied to operational KPIs.',
            'Detect and govern schema change events before they break reporting.',
            'Provide run visibility for quick incident triage.',
        ],
    ),
    slide(
        '4) Operational outcomes',
        [
            'Shorter reporting latency.',
            'Lower data incident count.',
            'Higher confidence in weekly ops reviews.',
        ],
    ),
    slide(
        '5) Risk control',
        [
            'Human approval gate for breaking schema changes.',
            'Audit trail for each run and decision.',
            'Tenant-safe controls for org-level separation.',
        ],
    ),
    slide(
        '6) Rollout model',
        [
            'Week 1: source access and governance policy baseline.',
            'Week 2: run hardening and KPI validation with your ops team.',
            'Post-pilot: expand to adjacent workflows.',
        ],
    ),
    slide(
        '7) Commercial model for COO',
        [
            'Clear pilot scope, fixed onboarding, predictable subscription.',
            'Value tied to reduced incident firefighting and faster decision cycles.',
            'Optional managed operations support.',
        ],
    ),
    slide(
        '8) COO decision ask',
        [
            'Nominate an operations owner and technical owner this week.',
            'Approve a 14-day pilot focused on measurable reliability gains.',
            'Review go/no-go expansion with agreed KPI deltas.',
        ],
        ask='Approve pilot kickoff date and owners.',
    ),
]

vprcm_slides = [
    slide(
        '1) VP RCM lens: protect revenue with reliable data',
        [
            'RCM performance depends on trustworthy ingestion across billing data flows.',
            'Broken feeds mask denials, leakage, and trend shifts.',
            'FlowAI stabilizes first-mile data so RCM teams can act faster.',
        ],
    ),
    slide(
        '2) RCM pain today',
        [
            'Denial and collection reports can be late or inconsistent.',
            'Manual checks consume analyst cycles before every review.',
            'Cross-system definitions are often misaligned.',
        ],
        callout='Unreliable data delays root-cause action on denials.',
    ),
    slide(
        '3) FlowAI for RCM reliability',
        [
            'Source onboarding for key billing and claims feeds.',
            'Schema break detection with policy-driven approvals.',
            'Metadata and glossary outputs for shared metric definitions.',
        ],
    ),
    slide(
        '4) Expected RCM outcomes',
        [
            'Faster reporting cycles for denial and reimbursement trends.',
            'Reduced manual reconciliation burden.',
            'Higher confidence in executive revenue reviews.',
        ],
    ),
    slide(
        '5) Governance and controls',
        [
            'Run-level logs and audit trail for troubleshooting and compliance.',
            'Approval workflow before high-risk ingestion changes.',
            'Clear lineage from source to bronze dataset.',
        ],
    ),
    slide(
        '6) Pilot workflow',
        [
            'Select 3 RCM-critical sources.',
            'Run ingest with schema-control policy enabled.',
            'Validate KPI consistency with RCM leadership.',
        ],
    ),
    slide(
        '7) Commercial framing for RCM',
        [
            'Pilot investment tied to accelerated revenue insight reliability.',
            'Expansion aligned to measurable reporting and process gains.',
            'Managed support available for ongoing assurance.',
        ],
    ),
    slide(
        '8) VP RCM decision ask',
        [
            'Approve 14-day pilot focused on denial and revenue reporting reliability.',
            'Assign RCM owner for weekly validation touchpoints.',
            'Decide expansion based on KPI trust and cycle-time improvements.',
        ],
        ask='Approve pilot and nominate RCM sponsor.',
    ),
]

cio_slides = [
    slide(
        '1) CIO lens: governed integration before broader AI rollout',
        [
            'You need data reliability and traceability before scaling AI use cases.',
            'Current pipeline sprawl increases operational and governance risk.',
            'FlowAI provides a control plane for ingestion trust.',
        ],
    ),
    slide(
        '2) CIO pain points',
        [
            'Limited visibility into why data pipelines fail.',
            'Uncontrolled schema changes create downstream incidents.',
            'Hard to prove change history during audits and reviews.',
        ],
    ),
    slide(
        '3) Architecture fit',
        [
            'Deterministic ingest core with AI sidecar for metadata tasks.',
            'Policy service and approval APIs for controlled exceptions.',
            'Tenant-aware control plane with extensible connectors.',
        ],
    ),
    slide(
        '4) Governance primitives available now',
        [
            'Approval requests and explicit decision workflow.',
            'Run logs, status tracking, and audit event model.',
            'Schema tracking, glossary entries, and lineage-ready outputs.',
        ],
    ),
    slide(
        '5) Integration plan',
        [
            'Start with non-disruptive source onboarding and test connectivity.',
            'Enable policy controls for schema-breaking changes.',
            'Expose operational views to data and platform teams.',
        ],
    ),
    slide(
        '6) Security and compliance posture (current + next)',
        [
            'Current: tenant separation, audit trails, policy-gated approvals.',
            'Next: formal compliance roadmap documentation and controls hardening.',
            'Approach: least privilege and transparent run operations.',
        ],
    ),
    slide(
        '7) Delivery and support model',
        [
            '14-day pilot with named technical owners and check-ins.',
            'Clear rollback and issue response process.',
            'Option for managed operations after pilot.',
        ],
    ),
    slide(
        '8) CIO decision ask',
        [
            'Approve pilot architecture scope and source access window.',
            'Assign one platform owner for implementation governance.',
            'Evaluate expansion on reliability and control metrics.',
        ],
        ask='Authorize pilot kickoff under agreed guardrails.',
    ),
]

outputs = [
    build_deck('FlowAI_Healthcare_Investor_8_Slide', investor_slides),
    build_deck('FlowAI_Healthcare_Buyer_Deck_COO', coo_slides),
    build_deck('FlowAI_Healthcare_Buyer_Deck_VP_RCM', vprcm_slides),
    build_deck('FlowAI_Healthcare_Buyer_Deck_CIO', cio_slides),
]

print('Generated PDFs:')
for p in outputs:
    print(p)
