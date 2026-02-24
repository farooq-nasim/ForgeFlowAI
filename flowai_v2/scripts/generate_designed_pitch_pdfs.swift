import Foundation
import AppKit

struct Slide {
    let title: String
    let bullets: [String]
    let callout: String?
    let decision: String?
}

struct Deck {
    let filename: String
    let audience: String
    let slides: [Slide]
}

let outDir = URL(fileURLWithPath: "/Users/fnasim/AgenticFlow/MeridianFlowAI/flowai_v2/output/pdf", isDirectory: true)
try? FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)

let pageWidth: CGFloat = 1366
let pageHeight: CGFloat = 768

let cBgDeep = NSColor(calibratedRed: 0x0A/255.0, green: 0x13/255.0, blue: 0x24/255.0, alpha: 1)
let cBgPanel = NSColor(calibratedRed: 0x15/255.0, green: 0x29/255.0, blue: 0x47/255.0, alpha: 1)
let cCyan = NSColor(calibratedRed: 0x42/255.0, green: 0xE8/255.0, blue: 0xFF/255.0, alpha: 1)
let cCyan2 = NSColor(calibratedRed: 0x27/255.0, green: 0xC6/255.0, blue: 0xFF/255.0, alpha: 1)
let cAmber = NSColor(calibratedRed: 0xFF/255.0, green: 0xC7/255.0, blue: 0x66/255.0, alpha: 1)
let cTextPrimary = NSColor(calibratedRed: 0xEA/255.0, green: 0xF1/255.0, blue: 0xFF/255.0, alpha: 1)
let cTextSecondary = NSColor(calibratedRed: 0x9F/255.0, green: 0xAF/255.0, blue: 0xCC/255.0, alpha: 1)

func font(_ size: CGFloat, weight: NSFont.Weight = .regular) -> NSFont {
    if let f = NSFont.systemFont(ofSize: size, weight: weight) as NSFont? { return f }
    return NSFont(name: "Helvetica", size: size) ?? NSFont.systemFont(ofSize: size)
}

func topRect(x: CGFloat, top: CGFloat, width: CGFloat, height: CGFloat) -> CGRect {
    CGRect(x: x, y: pageHeight - top - height, width: width, height: height)
}

func drawText(_ text: String, in rect: CGRect, color: NSColor, size: CGFloat, weight: NSFont.Weight = .regular, lineSpacing: CGFloat = 2) {
    let p = NSMutableParagraphStyle()
    p.lineBreakMode = .byWordWrapping
    p.lineSpacing = lineSpacing
    let attrs: [NSAttributedString.Key: Any] = [
        .font: font(size, weight: weight),
        .foregroundColor: color,
        .paragraphStyle: p
    ]
    (text as NSString).draw(in: rect, withAttributes: attrs)
}

func drawBullet(_ text: String, x: CGFloat, top: CGFloat, width: CGFloat) {
    let dotRect = topRect(x: x, top: top + 7, width: 8, height: 8)
    cCyan.setFill()
    NSBezierPath(ovalIn: dotRect).fill()
    let textRect = topRect(x: x + 18, top: top, width: width - 18, height: 62)
    drawText(text, in: textRect, color: cTextPrimary, size: 24, weight: .regular, lineSpacing: 4)
}

func drawBackground(_ context: CGContext) {
    let colors = [cBgDeep.cgColor, cBgPanel.cgColor] as CFArray
    let space = CGColorSpaceCreateDeviceRGB()
    if let grad = CGGradient(colorsSpace: space, colors: colors, locations: [0.0, 1.0]) {
        context.drawLinearGradient(grad, start: CGPoint(x: 0, y: pageHeight), end: CGPoint(x: pageWidth, y: 0), options: [])
    }
    let gridColor = NSColor(calibratedWhite: 1.0, alpha: 0.05)
    context.setStrokeColor(gridColor.cgColor)
    context.setLineWidth(1)
    stride(from: CGFloat(0), through: pageWidth, by: 72).forEach { x in
        context.move(to: CGPoint(x: x, y: 0))
        context.addLine(to: CGPoint(x: x, y: pageHeight))
        context.strokePath()
    }
}

func renderDeck(_ deck: Deck) {
    let url = outDir.appendingPathComponent(deck.filename)
    var mediaBox = CGRect(x: 0, y: 0, width: pageWidth, height: pageHeight)
    guard let consumer = CGDataConsumer(url: url as CFURL), let ctx = CGContext(consumer: consumer, mediaBox: &mediaBox, nil) else {
        print("Failed to create context for \(deck.filename)")
        return
    }

    for (index, slide) in deck.slides.enumerated() {
        ctx.beginPDFPage(nil)
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(cgContext: ctx, flipped: false)

        drawBackground(ctx)

        cCyan.setFill()
        NSBezierPath(rect: topRect(x: 0, top: 0, width: pageWidth, height: 6)).fill()

        drawText("MeridianFlowAI", in: topRect(x: 64, top: 22, width: 360, height: 36), color: cCyan, size: 20, weight: .semibold)
        drawText("FlowForge Health IngestOps", in: topRect(x: 64, top: 50, width: 500, height: 28), color: cTextSecondary, size: 16)
        drawText(deck.audience.uppercased(), in: topRect(x: pageWidth - 380, top: 28, width: 320, height: 28), color: cAmber, size: 14, weight: .medium)

        drawText("\(index + 1)/\(deck.slides.count)", in: topRect(x: pageWidth - 120, top: 58, width: 60, height: 24), color: cTextSecondary, size: 13)

        let titleCard = topRect(x: 64, top: 96, width: pageWidth - 128, height: 132)
        cBgPanel.withAlphaComponent(0.68).setFill()
        NSBezierPath(roundedRect: titleCard, xRadius: 16, yRadius: 16).fill()
        cCyan2.withAlphaComponent(0.35).setStroke()
        let titleBorder = NSBezierPath(roundedRect: titleCard, xRadius: 16, yRadius: 16)
        titleBorder.lineWidth = 1
        titleBorder.stroke()
        drawText(slide.title, in: topRect(x: 88, top: 126, width: pageWidth - 176, height: 90), color: cTextPrimary, size: 44, weight: .bold, lineSpacing: 6)

        var top: CGFloat = 260
        for b in slide.bullets {
            drawBullet(b, x: 88, top: top, width: pageWidth - 176)
            top += 74
        }

        if let callout = slide.callout, !callout.isEmpty {
            let callRect = topRect(x: 64, top: 594, width: pageWidth - 128, height: 68)
            cAmber.withAlphaComponent(0.14).setFill()
            NSBezierPath(roundedRect: callRect, xRadius: 12, yRadius: 12).fill()
            drawText("Data callout", in: topRect(x: 86, top: 606, width: 180, height: 22), color: cAmber, size: 14, weight: .semibold)
            drawText(callout, in: topRect(x: 86, top: 626, width: pageWidth - 180, height: 26), color: cTextPrimary, size: 20, weight: .medium)
        }

        if let decision = slide.decision, !decision.isEmpty {
            let askRect = topRect(x: 64, top: 670, width: pageWidth - 128, height: 58)
            cCyan.withAlphaComponent(0.12).setFill()
            NSBezierPath(roundedRect: askRect, xRadius: 12, yRadius: 12).fill()
            drawText("Decision ask: \(decision)", in: topRect(x: 86, top: 688, width: pageWidth - 172, height: 26), color: cCyan, size: 20, weight: .semibold)
        }

        drawText("Confidential - MeridianFlowAI", in: topRect(x: 64, top: 742, width: 320, height: 20), color: cTextSecondary.withAlphaComponent(0.9), size: 12)

        NSGraphicsContext.restoreGraphicsState()
        ctx.endPDFPage()
    }

    ctx.closePDF()
    print("Generated \(url.path)")
}

let investor = Deck(
    filename: "FlowAI_Healthcare_Investor_8_Slide_Designed.pdf",
    audience: "Investor Deck",
    slides: [
        Slide(title: "Healthcare AI fails where ingestion fails", bullets: ["Most provider analytics stacks break upstream before insight reaches operations.", "Schema drift and undocumented fields create silent KPI failures.", "Trust collapses when teams cannot explain what changed and when."], callout: "One upstream schema break can invalidate executive reporting for days.", decision: nil),
        Slide(title: "FlowAI Health IngestOps", bullets: ["Deterministic ingest workflows with an AI metadata sidecar.", "Policy-gated approvals for schema breaking changes.", "Run-level auditability, lineage, and glossary generation."], callout: "Pilot scope: onboard 3 priority sources in 14 days.", decision: nil),
        Slide(title: "Why now", bullets: ["Healthcare orgs must operationalize AI without increasing risk.", "Lean data teams need reliability before adding more tools.", "Executive and regulatory scrutiny requires traceability."], callout: "Budgets are shifting from experimentation to measurable operations impact.", decision: nil),
        Slide(title: "Market wedge", bullets: ["Initial ICP: mid-market provider groups and MSOs.", "Entry pain: unstable ingestion into RCM, referral, and quality reporting.", "Land with reliability, then expand into workflow intelligence."], callout: "Target buyers: COO, VP RCM, Data Director, CIO.", decision: nil),
        Slide(title: "Business model", bullets: ["Onboarding fee for source setup and governance baseline.", "Recurring platform subscription by source and run volume.", "Optional managed operations tier for continuous monitoring."], callout: "Simple pricing supports fast procurement and expansion.", decision: nil),
        Slide(title: "Traction and readiness", bullets: ["Working prototype: setup, sources, ingest, approvals, bronze ops.", "Multi-tenant control plane with logs and policy hooks.", "Operator command deck is usable for pilot workflows."], callout: "Execution risk is hardening and packaging, not zero-to-one build.", decision: nil),
        Slide(title: "GTM and growth engine", bullets: ["Founder-led consultative sales in healthcare networks.", "14-day paid pilot with explicit success criteria.", "Expand accounts via Silver templates and domain agents."], callout: "Motion: IngestOps -> Trust -> Expansion ACV.", decision: nil),
        Slide(title: "Ask and use of funds", bullets: ["Secure design partners and pilot contracts this quarter.", "Invest in connector hardening, compliance posture, and CS.", "Track with time-to-trusted-dataset and incident reduction metrics."], callout: nil, decision: "Approve pilot pipeline and partner with us on initial deployments.")
    ]
)

let coo = Deck(
    filename: "FlowAI_Healthcare_Buyer_Deck_COO_Designed.pdf",
    audience: "COO Buyer Deck",
    slides: [
        Slide(title: "Operational reliability first", bullets: ["You need accurate, timely metrics to run multi-site operations.", "Ingestion instability slows decisions and accountability.", "FlowAI establishes dependable data operations quickly."], callout: nil, decision: nil),
        Slide(title: "COO pain today", bullets: ["Teams debate data quality instead of acting.", "Manual reconciliations consume manager and analyst time.", "Reporting delays impact staffing and throughput."], callout: "Cost appears as slower decisions and avoidable rework.", decision: nil),
        Slide(title: "What changes in 14 days", bullets: ["Onboard 3 high-impact sources tied to operational KPIs.", "Govern schema change events before they break reporting.", "Provide run visibility for rapid incident triage."], callout: nil, decision: nil),
        Slide(title: "Operational outcomes", bullets: ["Shorter reporting latency.", "Lower data incident count.", "Higher confidence in weekly operations reviews."], callout: nil, decision: nil),
        Slide(title: "Risk control", bullets: ["Human approval gate for breaking schema changes.", "Audit trail for each run and decision.", "Tenant-safe controls for org-level separation."], callout: nil, decision: nil),
        Slide(title: "Rollout model", bullets: ["Week 1: source access and policy baseline.", "Week 2: ingest hardening and KPI validation.", "Post-pilot: expand to adjacent workflows."], callout: nil, decision: nil),
        Slide(title: "Commercial model", bullets: ["Fixed pilot scope and predictable subscription.", "Value tied to fewer incidents and faster decisions.", "Managed operations support available."], callout: nil, decision: nil),
        Slide(title: "COO decision ask", bullets: ["Nominate operational and technical owners this week.", "Approve a 14-day pilot with measurable reliability goals.", "Run go/no-go expansion review on KPI deltas."], callout: nil, decision: "Approve pilot kickoff date and owners.")
    ]
)

let vprcm = Deck(
    filename: "FlowAI_Healthcare_Buyer_Deck_VP_RCM_Designed.pdf",
    audience: "VP RCM Buyer Deck",
    slides: [
        Slide(title: "Protect revenue with reliable data", bullets: ["RCM performance depends on trustworthy ingestion across billing flows.", "Broken feeds mask denials, leakage, and trend shifts.", "FlowAI stabilizes first-mile data so RCM teams can act faster."], callout: nil, decision: nil),
        Slide(title: "RCM pain today", bullets: ["Denial and collection reports are often late or inconsistent.", "Manual checks consume analyst cycles before each review.", "Cross-system definitions are frequently misaligned."], callout: "Unreliable data delays root-cause action on denials.", decision: nil),
        Slide(title: "FlowAI for RCM reliability", bullets: ["Onboard key billing and claims feeds.", "Detect schema breaks with policy-driven approvals.", "Generate metadata and glossary for shared definitions."], callout: nil, decision: nil),
        Slide(title: "Expected RCM outcomes", bullets: ["Faster reporting cycles for denial and reimbursement trends.", "Reduced manual reconciliation burden.", "Higher confidence in executive revenue reviews."], callout: nil, decision: nil),
        Slide(title: "Governance and controls", bullets: ["Run-level logs and audit trail for troubleshooting.", "Approval workflow before high-risk ingestion changes.", "Lineage visibility from source to bronze dataset."], callout: nil, decision: nil),
        Slide(title: "Pilot workflow", bullets: ["Select 3 RCM-critical sources.", "Run ingest with schema-control policy enabled.", "Validate KPI consistency with RCM leadership."], callout: nil, decision: nil),
        Slide(title: "Commercial framing", bullets: ["Pilot investment tied to faster revenue insight reliability.", "Expansion aligned to measurable reporting gains.", "Managed support available for ongoing assurance."], callout: nil, decision: nil),
        Slide(title: "VP RCM decision ask", bullets: ["Approve 14-day pilot focused on denial and revenue reporting.", "Assign RCM owner for weekly validation touchpoints.", "Decide expansion using KPI trust and cycle-time improvements."], callout: nil, decision: "Approve pilot and nominate RCM sponsor.")
    ]
)

let cio = Deck(
    filename: "FlowAI_Healthcare_Buyer_Deck_CIO_Designed.pdf",
    audience: "CIO Buyer Deck",
    slides: [
        Slide(title: "Governed integration before broader AI rollout", bullets: ["You need reliability and traceability before scaling AI use cases.", "Pipeline sprawl increases operational and governance risk.", "FlowAI provides a control plane for ingestion trust."], callout: nil, decision: nil),
        Slide(title: "CIO pain points", bullets: ["Limited visibility into why pipelines fail.", "Uncontrolled schema changes create downstream incidents.", "Difficult to prove change history during audits."], callout: nil, decision: nil),
        Slide(title: "Architecture fit", bullets: ["Deterministic ingest core with AI sidecar for metadata.", "Policy service and approvals for controlled exceptions.", "Tenant-aware control plane with extensible connectors."], callout: nil, decision: nil),
        Slide(title: "Governance primitives available now", bullets: ["Approval requests with explicit decision workflow.", "Run logs, status tracking, and audit event model.", "Schema tracking and glossary outputs."], callout: nil, decision: nil),
        Slide(title: "Integration plan", bullets: ["Start with non-disruptive source onboarding.", "Enable policy controls for schema-breaking changes.", "Expose operational views to data/platform teams."], callout: nil, decision: nil),
        Slide(title: "Security and compliance posture", bullets: ["Current: tenant separation, audit trails, policy-gated approvals.", "Next: compliance roadmap and control hardening.", "Approach: least privilege with transparent run operations."], callout: nil, decision: nil),
        Slide(title: "Delivery and support model", bullets: ["14-day pilot with named technical owners.", "Clear rollback and incident response process.", "Managed operations option after pilot."], callout: nil, decision: nil),
        Slide(title: "CIO decision ask", bullets: ["Approve pilot architecture scope and access window.", "Assign one platform owner for implementation governance.", "Evaluate expansion on reliability and control metrics."], callout: nil, decision: "Authorize pilot kickoff under agreed guardrails.")
    ]
)

[investor, coo, vprcm, cio].forEach(renderDeck)
