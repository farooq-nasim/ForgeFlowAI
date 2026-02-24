#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path
import subprocess
from PIL import Image, ImageDraw, ImageFont

ROOT = Path('/Users/fnasim/AgenticFlow/MeridianFlowAI/flowai_v2')
OUT_DIR = ROOT / 'output' / 'pdf'
OUT_DIR.mkdir(parents=True, exist_ok=True)
TMP_DIR = ROOT / 'tmp' / 'pdfs'
TMP_DIR.mkdir(parents=True, exist_ok=True)

W, H = 1366, 768
LEFT_X = 56
RIGHT_X = 838
GAP = 30

COLORS = {
    'bg_deep': (10, 19, 36),
    'bg_panel': (21, 41, 71),
    'bg_panel2': (13, 29, 55),
    'cyan': (66, 232, 255),
    'cyan2': (39, 198, 255),
    'amber': (255, 199, 102),
    'mint': (45, 212, 191),
    'rose': (244, 63, 94),
    'violet': (167, 139, 250),
    'text': (234, 241, 255),
    'subtext': (159, 175, 204),
}

FONT_CANDIDATES = [
    '/System/Library/Fonts/Supplemental/Avenir Next.ttc',
    '/System/Library/Fonts/Supplemental/Arial Unicode.ttf',
    '/System/Library/Fonts/SFNS.ttf',
]

BRAND_NAME = 'FlowForge'
BRAND_SUBTITLE = 'AI Data Ops'
LOGO_SVG = ROOT / 'frontend' / 'assets' / 'branding' / 'flowforge-ai' / 'lockup-compact.svg'
LOGO_PNG = TMP_DIR / 'lockup-compact.svg.png'


class Slide:
    def __init__(self, title: str, bullets: list[str], callout: str | None = None, decision: str | None = None, visual: str = 'ui', kpis: list[tuple[str, str]] | None = None):
        self.title = title
        self.bullets = bullets
        self.callout = callout
        self.decision = decision
        self.visual = visual
        self.kpis = kpis or []


def get_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(p, size=size)
        except Exception:
            pass
    return ImageFont.load_default()


def ensure_logo_png() -> Image.Image | None:
    if not LOGO_PNG.exists() and LOGO_SVG.exists():
        try:
            subprocess.run(
                ['qlmanage', '-t', '-s', '1200', '-o', str(TMP_DIR), str(LOGO_SVG)],
                check=True,
                capture_output=True,
                text=True,
            )
        except Exception:
            return None
    if not LOGO_PNG.exists():
        return None
    try:
        return Image.open(LOGO_PNG).convert('RGBA')
    except Exception:
        return None


def gradient_bg() -> Image.Image:
    img = Image.new('RGBA', (W, H), COLORS['bg_deep'] + (255,))
    px = img.load()
    for y in range(H):
        for x in range(W):
            t = (0.55 * (x / (W - 1))) + (0.45 * (y / (H - 1)))
            blend = min(1.0, 0.14 + 0.75 * t)
            r = int(COLORS['bg_deep'][0] * (1 - blend) + COLORS['bg_panel'][0] * blend)
            g = int(COLORS['bg_deep'][1] * (1 - blend) + COLORS['bg_panel'][1] * blend)
            b = int(COLORS['bg_deep'][2] * (1 - blend) + COLORS['bg_panel'][2] * blend)
            px[x, y] = (r, g, b, 255)
    return img


def wrap(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if draw.textlength(t, font=font) <= max_w:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def rounded_rect(draw: ImageDraw.ImageDraw, xy, radius, fill=None, outline=None, width=1):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def draw_header(img: Image.Image, draw: ImageDraw.ImageDraw, logo_img: Image.Image | None, deck_name: str, audience: str, idx: int, total: int):
    f_sub = get_font(18)
    f_small = get_font(16)
    draw.rectangle((0, 0, W, 8), fill=COLORS['cyan'])

    if logo_img is not None:
        logo = logo_img.copy()
        logo.thumbnail((330, 88))
        img.alpha_composite(logo, (56, 18))
    else:
        draw.text((56, 26), BRAND_NAME, font=get_font(30), fill=COLORS['cyan'])
        draw.text((56, 58), BRAND_SUBTITLE, font=f_sub, fill=COLORS['subtext'])

    draw.text((56, 92), deck_name, font=f_sub, fill=COLORS['subtext'])
    draw.text((W - 330, 32), audience.upper(), font=f_small, fill=COLORS['amber'])
    draw.text((W - 90, 62), f'{idx}/{total}', font=f_small, fill=COLORS['subtext'])
    # Subtle watermark ring for depth.
    draw.ellipse((W - 210, -30, W + 80, 260), outline=(66, 232, 255, 22), width=2)
    draw.ellipse((W - 150, 30, W + 20, 200), outline=(66, 232, 255, 18), width=1)


def draw_kpi_strip(draw: ImageDraw.ImageDraw, kpis: list[tuple[str, str]]):
    if not kpis:
        return
    x = LEFT_X
    y = 126
    for label, val in kpis[:3]:
        rounded_rect(draw, (x, y, x + 222, y + 68), 14, fill=(13, 29, 55, 190), outline=(66, 232, 255, 90), width=1)
        draw.text((x + 14, y + 10), label, font=get_font(14), fill=COLORS['subtext'])
        draw.text((x + 14, y + 34), val, font=get_font(26), fill=COLORS['cyan'])
        x += 238


def draw_title_bullets(draw: ImageDraw.ImageDraw, slide: Slide):
    title_card_y = 210
    rounded_rect(draw, (LEFT_X, title_card_y, RIGHT_X - GAP, 352), 18, fill=(21, 41, 71, 180), outline=(39, 198, 255, 105), width=2)

    f_title = get_font(48)
    f_bullet = get_font(26)

    title_lines = wrap(draw, slide.title, f_title, (RIGHT_X - GAP) - LEFT_X - 44)
    ty = title_card_y + 18
    for line in title_lines[:2]:
        draw.text((LEFT_X + 20, ty), line, font=f_title, fill=COLORS['text'])
        ty += 54

    by = ty + 18
    for bullet in slide.bullets[:3]:
        draw.ellipse((LEFT_X + 22, by + 10, LEFT_X + 34, by + 22), fill=COLORS['cyan'])
        lines = wrap(draw, bullet, f_bullet, (RIGHT_X - GAP) - LEFT_X - 64)
        ly = by
        for line in lines[:2]:
            draw.text((LEFT_X + 46, ly), line, font=f_bullet, fill=COLORS['text'])
            ly += 32
        by = ly + 16


def draw_callouts(draw: ImageDraw.ImageDraw, slide: Slide):
    y = 594
    if slide.callout:
        rounded_rect(draw, (LEFT_X, y, RIGHT_X - GAP, y + 78), 12, fill=(255, 199, 102, 36), outline=(255, 199, 102, 80), width=1)
        draw.text((LEFT_X + 18, y + 9), 'Data callout', font=get_font(14), fill=COLORS['amber'])
        lines = wrap(draw, slide.callout, get_font(22), (RIGHT_X - GAP) - LEFT_X - 32)
        ly = y + 30
        for line in lines[:2]:
            draw.text((LEFT_X + 18, ly), line, font=get_font(22), fill=COLORS['text'])
            ly += 27
        y += 88

    if slide.decision:
        rounded_rect(draw, (LEFT_X, y, RIGHT_X - GAP, y + 62), 12, fill=(66, 232, 255, 30), outline=(66, 232, 255, 90), width=1)
        dlines = wrap(draw, f'Decision ask: {slide.decision}', get_font(22), (RIGHT_X - GAP) - LEFT_X - 32)
        ly = y + 18
        for line in dlines[:2]:
            draw.text((LEFT_X + 18, ly), line, font=get_font(22), fill=COLORS['cyan'])
            ly += 26


def draw_ui_panel(draw: ImageDraw.ImageDraw):
    x0, y0, x1, y1 = RIGHT_X, 210, W - 56, 710
    rounded_rect(draw, (x0, y0, x1, y1), 20, fill=(11, 24, 44, 215), outline=(66, 232, 255, 90), width=2)

    # top rail
    rounded_rect(draw, (x0 + 18, y0 + 16, x1 - 18, y0 + 64), 10, fill=(21, 41, 71, 235), outline=(39, 198, 255, 85), width=1)
    draw.ellipse((x0 + 30, y0 + 33, x0 + 40, y0 + 43), fill=(45, 212, 191))
    draw.text((x0 + 48, y0 + 29), 'LIVE  FlowForge Control Center', font=get_font(14), fill=COLORS['text'])

    # tabs
    tabs = ['Dashboard', 'Setup', 'Sources', 'Ingestion']
    tx = x0 + 18
    for i, t in enumerate(tabs):
        w = 86 if i < 3 else 92
        fill = (39, 198, 255, 80) if t == 'Dashboard' else (21, 41, 71, 170)
        rounded_rect(draw, (tx, y0 + 78, tx + w, y0 + 106), 8, fill=fill, outline=(66, 232, 255, 60), width=1)
        draw.text((tx + 9, y0 + 86), t, font=get_font(12), fill=COLORS['text'])
        tx += w + 8

    # metric cards
    mx = x0 + 18
    for label, val in [('Run', 'active'), ('Sources', '12'), ('Approvals', '3')]:
        rounded_rect(draw, (mx, y0 + 124, mx + 136, y0 + 184), 10, fill=(21, 41, 71, 185), outline=(66, 232, 255, 75), width=1)
        draw.text((mx + 10, y0 + 134), label, font=get_font(12), fill=COLORS['subtext'])
        draw.text((mx + 10, y0 + 153), val, font=get_font(22), fill=COLORS['cyan'])
        mx += 146

    # sparkline
    chart_x0, chart_y0, chart_x1, chart_y1 = x0 + 18, y0 + 204, x1 - 18, y0 + 326
    rounded_rect(draw, (chart_x0, chart_y0, chart_x1, chart_y1), 10, fill=(13, 29, 55, 190), outline=(39, 198, 255, 70), width=1)
    points = [(chart_x0 + 10, chart_y1 - 32), (chart_x0 + 70, chart_y1 - 46), (chart_x0 + 130, chart_y1 - 26), (chart_x0 + 190, chart_y1 - 50), (chart_x0 + 250, chart_y1 - 22), (chart_x0 + 310, chart_y1 - 36), (chart_x0 + 370, chart_y1 - 18)]
    draw.line(points, fill=COLORS['cyan'], width=3)
    for p in points[-3:]:
        draw.ellipse((p[0] - 4, p[1] - 4, p[0] + 4, p[1] + 4), fill=COLORS['mint'])

    # log pane
    rounded_rect(draw, (x0 + 18, y0 + 338, x1 - 18, y1 - 18), 10, fill=(8, 16, 31, 210), outline=(39, 198, 255, 45), width=1)
    logs = [
        '[OK] Source test passed: claims_db',
        '[RUN] Ingest run c1309d started',
        '[INFO] Metadata profile generated',
        '[WAIT] Approval required on schema break',
        '[OK] Bronze write completed',
    ]
    ly = y0 + 354
    for line in logs:
        c = COLORS['mint'] if line.startswith('[OK]') else COLORS['amber'] if line.startswith('[WAIT]') else COLORS['subtext']
        draw.text((x0 + 30, ly), line, font=get_font(13), fill=c)
        ly += 24


def draw_bar_panel(draw: ImageDraw.ImageDraw):
    x0, y0, x1, y1 = RIGHT_X, 210, W - 56, 710
    rounded_rect(draw, (x0, y0, x1, y1), 20, fill=(11, 24, 44, 215), outline=(66, 232, 255, 90), width=2)
    draw.text((x0 + 20, y0 + 18), 'Operational Impact', font=get_font(20), fill=COLORS['text'])

    bars = [('Incident Hours', 76, COLORS['rose']), ('Manual Reconciliations', 58, COLORS['amber']), ('Reporting Delay', 42, COLORS['cyan'])]
    y = y0 + 88
    for label, v, color in bars:
        draw.text((x0 + 20, y), label, font=get_font(14), fill=COLORS['subtext'])
        rounded_rect(draw, (x0 + 20, y + 22, x1 - 20, y + 44), 7, fill=(21, 41, 71, 180), outline=(39, 198, 255, 50), width=1)
        width = int((x1 - x0 - 50) * (v / 100.0))
        rounded_rect(draw, (x0 + 23, y + 25, x0 + 23 + width, y + 41), 6, fill=color + (230,), outline=None, width=0)
        draw.text((x1 - 54, y), f'{v}%', font=get_font(14), fill=COLORS['text'])
        y += 92

    # mini matrix
    draw.text((x0 + 20, y0 + 395), 'Control Coverage Matrix', font=get_font(16), fill=COLORS['text'])
    rows = ['Approvals', 'Lineage', 'Glossary', 'Audit']
    cols = ['Now', 'Pilot', 'Scale']
    mx0, my0 = x0 + 20, y0 + 430
    cw, rh = 130, 48
    for ci, c in enumerate(cols):
        draw.text((mx0 + 85 + ci * cw, my0 - 24), c, font=get_font(13), fill=COLORS['subtext'])
    for ri, r in enumerate(rows):
        draw.text((mx0, my0 + 14 + ri * rh), r, font=get_font(13), fill=COLORS['subtext'])
        for ci in range(3):
            bx0 = mx0 + 80 + ci * cw
            by0 = my0 + ri * rh
            rounded_rect(draw, (bx0, by0, bx0 + 110, by0 + 34), 8, fill=(21, 41, 71, 170), outline=(66, 232, 255, 45), width=1)
            status = 'High' if ci > 0 else ('Med' if ri % 2 == 0 else 'Low')
            color = COLORS['mint'] if status == 'High' else COLORS['amber'] if status == 'Med' else COLORS['subtext']
            draw.text((bx0 + 38, by0 + 9), status, font=get_font(12), fill=color)


def draw_roadmap_panel(draw: ImageDraw.ImageDraw):
    x0, y0, x1, y1 = RIGHT_X, 210, W - 56, 710
    rounded_rect(draw, (x0, y0, x1, y1), 20, fill=(11, 24, 44, 215), outline=(66, 232, 255, 90), width=2)
    draw.text((x0 + 20, y0 + 18), 'Roadmap & Expansion', font=get_font(20), fill=COLORS['text'])

    phases = [
        ('Phase 1', 'Ingest reliability', COLORS['cyan']),
        ('Phase 2', 'Silver templates', COLORS['amber']),
        ('Phase 3', 'Workflow agents', COLORS['mint']),
    ]
    py = y0 + 84
    for i, (p, d, c) in enumerate(phases):
        rounded_rect(draw, (x0 + 28, py, x1 - 28, py + 112), 14, fill=(21, 41, 71, 175), outline=c + (150,), width=2)
        draw.text((x0 + 46, py + 16), p, font=get_font(16), fill=c)
        draw.text((x0 + 46, py + 46), d, font=get_font(28), fill=COLORS['text'])
        draw.text((x1 - 164, py + 46), ['Now', 'Next', 'Scale'][i], font=get_font(18), fill=COLORS['subtext'])
        py += 132


def draw_funnel_panel(draw: ImageDraw.ImageDraw):
    x0, y0, x1, y1 = RIGHT_X, 210, W - 56, 710
    rounded_rect(draw, (x0, y0, x1, y1), 20, fill=(11, 24, 44, 215), outline=(66, 232, 255, 90), width=2)
    draw.text((x0 + 20, y0 + 18), 'GTM Funnel', font=get_font(20), fill=COLORS['text'])

    layers = [
        ('Qualified Accounts', 100, COLORS['cyan']),
        ('Pilot Discovery', 74, COLORS['amber']),
        ('Paid Pilot', 46, COLORS['mint']),
        ('Expansion', 29, COLORS['cyan2']),
    ]
    cy = y0 + 90
    for name, w, c in layers:
        lx = x0 + (x1 - x0 - w * 4) // 2
        rx = x1 - (x1 - x0 - w * 4) // 2
        rounded_rect(draw, (lx, cy, rx, cy + 58), 10, fill=c + (120,), outline=c + (190,), width=1)
        draw.text((lx + 14, cy + 18), name, font=get_font(14), fill=COLORS['text'])
        cy += 72


def draw_visual_panel(draw: ImageDraw.ImageDraw, visual: str):
    if visual == 'bar':
        draw_bar_panel(draw)
    elif visual == 'funnel':
        draw_funnel_panel(draw)
    elif visual == 'roadmap':
        draw_roadmap_panel(draw)
    else:
        draw_ui_panel(draw)


def draw_accent_strip(draw: ImageDraw.ImageDraw, audience: str):
    y0, y1 = 210, 710
    color = COLORS['cyan']
    a = audience.lower()
    if 'coo' in a:
        color = COLORS['mint']
    elif 'rcm' in a:
        color = COLORS['amber']
    elif 'cio' in a:
        color = COLORS['violet']
    draw.rectangle((RIGHT_X - 8, y0 + 10, RIGHT_X - 4, y1 - 10), fill=color + (210,))


def render_slide(logo_img: Image.Image | None, deck_name: str, audience: str, idx: int, total: int, slide: Slide) -> Image.Image:
    img = gradient_bg()
    draw = ImageDraw.Draw(img, 'RGBA')

    draw_header(img, draw, logo_img, deck_name, audience, idx, total)
    draw_kpi_strip(draw, slide.kpis)
    draw_title_bullets(draw, slide)
    draw_callouts(draw, slide)
    draw_accent_strip(draw, audience)
    draw_visual_panel(draw, slide.visual)

    draw.text((56, H - 26), f'Confidential - {BRAND_NAME}', font=get_font(16), fill=COLORS['subtext'])
    return img


def save_pdf(path: Path, images: list[Image.Image]) -> None:
    rgb = [im.convert('RGB') for im in images]
    rgb[0].save(path, save_all=True, append_images=rgb[1:], format='PDF', resolution=170.0)


def build_deck(filename: str, deck_name: str, audience: str, slides: list[Slide]) -> None:
    logo_img = ensure_logo_png()
    pages = [render_slide(logo_img, deck_name, audience, i + 1, len(slides), s) for i, s in enumerate(slides)]
    save_pdf(OUT_DIR / filename, pages)


investor_slides = [
    Slide('Healthcare AI fails where ingestion fails', ['Most provider analytics stacks break upstream before insight reaches operations.', 'Schema drift and undocumented fields create silent KPI failures.', 'Trust collapses when teams cannot explain what changed and when.'], callout='One upstream schema break can invalidate executive reporting for days.', visual='bar', kpis=[('Pilot Window', '14 days'), ('Target Sources', '3'), ('Trust Goal', 'High')]),
    Slide('FlowAI Health IngestOps', ['Deterministic ingest workflows with an AI metadata sidecar.', 'Policy-gated approvals for schema-breaking changes.', 'Run-level auditability, lineage, and glossary generation.'], callout='Pilot scope: onboard 3 priority sources in 14 days.', visual='ui', kpis=[('Control Plane', 'Active'), ('Approvals', 'Policy'), ('Metadata', 'Auto')]),
    Slide('Why now', ['Healthcare orgs must operationalize AI without increasing risk.', 'Lean data teams need reliability before adding more tools.', 'Executive and regulatory scrutiny requires traceability.'], callout='Budgets are shifting from experimentation to measurable operational impact.', visual='funnel', kpis=[('Priority', 'Now'), ('Scrutiny', 'High'), ('Data Debt', 'Rising')]),
    Slide('Market wedge', ['Initial ICP: mid-market provider groups and MSOs.', 'Entry pain: unstable ingestion into RCM, referral, and quality reporting.', 'Land with reliability, then expand into workflow intelligence.'], callout='Target buyers: COO, VP RCM, Data Director, CIO.', visual='funnel', kpis=[('ICP Sites', '10-200'), ('Team Size', '2-10'), ('Entry', 'IngestOps')]),
    Slide('Business model', ['Onboarding fee for source setup and governance baseline.', 'Recurring platform subscription by source and run volume.', 'Optional managed operations tier for continuous monitoring.'], callout='Simple pricing supports fast procurement and expansion.', visual='bar', kpis=[('Model', 'SaaS + Service'), ('Expansion', 'Land-Expand'), ('Renewal', 'Outcome-led')]),
    Slide('Traction and readiness', ['Working prototype: setup, sources, ingest, approvals, bronze ops.', 'Multi-tenant control plane with logs and policy hooks.', 'Operator command deck is usable for pilot workflows.'], callout='Execution risk is hardening and packaging, not zero-to-one build.', visual='ui', kpis=[('Prototype', 'Live'), ('API Scope', 'Core'), ('Ops UX', 'Ready')]),
    Slide('GTM and growth engine', ['Founder-led consultative sales in healthcare networks.', '14-day paid pilot with explicit success criteria.', 'Expand accounts via Silver templates and domain agents.'], callout='Motion: IngestOps -> Trust -> Expansion ACV.', visual='funnel', kpis=[('Motion', 'Pilot-first'), ('Channel', 'Network'), ('ACV', 'Expand')]),
    Slide('Ask and use of funds', ['Secure design partners and pilot contracts this quarter.', 'Invest in connector hardening, compliance posture, and customer success.', 'Track with time-to-trusted-dataset and incident reduction metrics.'], decision='Approve pilot pipeline and partner with us on initial deployments.', visual='roadmap', kpis=[('Quarter Goal', 'Design Partners'), ('Funds Use', 'Product+GTM'), ('North Star', 'Trust Time')]),
]

coo_slides = [
    Slide('Operational reliability first', ['You need accurate, timely metrics to run multi-site operations.', 'Ingestion instability slows decisions and accountability.', 'FlowAI establishes dependable data operations quickly.'], visual='ui', kpis=[('Ops Visibility', 'Real-time'), ('Incident Risk', 'Lower'), ('Decision Lag', 'Reduced')]),
    Slide('COO pain today', ['Teams debate data quality instead of acting.', 'Manual reconciliations consume manager and analyst time.', 'Reporting delays impact staffing and throughput.'], callout='Cost appears as slower decisions and avoidable rework.', visual='bar', kpis=[('Rework', 'High'), ('Lag', 'Weekly'), ('Firefights', 'Frequent')]),
    Slide('What changes in 14 days', ['Onboard 3 high-impact sources tied to operational KPIs.', 'Govern schema change events before they break reporting.', 'Provide run visibility for rapid incident triage.'], visual='ui', kpis=[('Timeline', '14 days'), ('Sources', '3'), ('Owners', '2')]),
    Slide('Operational outcomes', ['Shorter reporting latency.', 'Lower data incident count.', 'Higher confidence in weekly operations reviews.'], visual='bar', kpis=[('Latency', '-40%'), ('Incidents', '-30%'), ('Confidence', '+')]),
    Slide('Risk control', ['Human approval gate for breaking schema changes.', 'Audit trail for each run and decision.', 'Tenant-safe controls for org-level separation.'], visual='roadmap', kpis=[('Approval Gate', 'Enabled'), ('Audit Trail', 'Complete'), ('Tenancy', 'Safe')]),
    Slide('Rollout model', ['Week 1: source access and policy baseline.', 'Week 2: ingest hardening and KPI validation.', 'Post-pilot: expand to adjacent workflows.'], visual='roadmap', kpis=[('Week 1', 'Access'), ('Week 2', 'Validate'), ('Week 3+', 'Scale')]),
    Slide('Commercial model', ['Fixed pilot scope and predictable subscription.', 'Value tied to fewer incidents and faster decisions.', 'Managed operations support available.'], visual='bar', kpis=[('Pilot', 'Fixed'), ('Subscription', 'Predictable'), ('Support', 'Optional')]),
    Slide('COO decision ask', ['Nominate operational and technical owners this week.', 'Approve a 14-day pilot with measurable reliability goals.', 'Run go/no-go expansion review on KPI deltas.'], decision='Approve pilot kickoff date and owners.', visual='ui', kpis=[('Kickoff', 'This week'), ('Success', 'KPI delta'), ('Decision', 'Go/No-Go')]),
]

vprcm_slides = [
    Slide('Protect revenue with reliable data', ['RCM performance depends on trustworthy ingestion across billing flows.', 'Broken feeds mask denials, leakage, and trend shifts.', 'FlowAI stabilizes first-mile data so RCM teams can act faster.'], visual='ui', kpis=[('Revenue Lens', 'RCM'), ('Leakage Risk', 'High'), ('Response', 'Faster')]),
    Slide('RCM pain today', ['Denial and collection reports are often late or inconsistent.', 'Manual checks consume analyst cycles before each review.', 'Cross-system definitions are frequently misaligned.'], callout='Unreliable data delays root-cause action on denials.', visual='bar', kpis=[('Denial Lag', 'Elevated'), ('Analyst Time', 'Wasted'), ('Alignment', 'Low')]),
    Slide('FlowAI for RCM reliability', ['Onboard key billing and claims feeds.', 'Detect schema breaks with policy-driven approvals.', 'Generate metadata and glossary for shared definitions.'], visual='ui', kpis=[('Claims Feed', 'Connected'), ('Schema Guard', 'On'), ('Glossary', 'Shared')]),
    Slide('Expected RCM outcomes', ['Faster reporting cycles for denial and reimbursement trends.', 'Reduced manual reconciliation burden.', 'Higher confidence in executive revenue reviews.'], visual='bar', kpis=[('Cycle Time', '-35%'), ('Manual Work', '-25%'), ('Review Trust', '+')]),
    Slide('Governance and controls', ['Run-level logs and audit trail for troubleshooting.', 'Approval workflow before high-risk ingestion changes.', 'Lineage visibility from source to bronze dataset.'], visual='roadmap', kpis=[('Logs', 'Run-level'), ('Approvals', 'Policy'), ('Lineage', 'Visible')]),
    Slide('Pilot workflow', ['Select 3 RCM-critical sources.', 'Run ingest with schema-control policy enabled.', 'Validate KPI consistency with RCM leadership.'], visual='roadmap', kpis=[('Source Set', '3'), ('Policy', 'Strict'), ('Validation', 'Weekly')]),
    Slide('Commercial framing', ['Pilot investment tied to faster revenue insight reliability.', 'Expansion aligned to measurable reporting gains.', 'Managed support available for ongoing assurance.'], visual='funnel', kpis=[('Pilot ROI', 'Fast'), ('Expansion', 'Measured'), ('Support', 'Managed')]),
    Slide('VP RCM decision ask', ['Approve 14-day pilot focused on denial and revenue reporting.', 'Assign RCM owner for weekly validation touchpoints.', 'Decide expansion using KPI trust and cycle-time improvements.'], decision='Approve pilot and nominate RCM sponsor.', visual='ui', kpis=[('Focus', 'Denials+Revenue'), ('Owner', 'RCM lead'), ('Decision', 'Expand')]),
]

cio_slides = [
    Slide('Governed integration before broader AI rollout', ['You need reliability and traceability before scaling AI use cases.', 'Pipeline sprawl increases operational and governance risk.', 'FlowAI provides a control plane for ingestion trust.'], visual='ui', kpis=[('Traceability', 'Required'), ('Risk', 'Contained'), ('Scale', 'Planned')]),
    Slide('CIO pain points', ['Limited visibility into why pipelines fail.', 'Uncontrolled schema changes create downstream incidents.', 'Difficult to prove change history during audits.'], visual='bar', kpis=[('Visibility', 'Low'), ('Control', 'Fragmented'), ('Audit Load', 'High')]),
    Slide('Architecture fit', ['Deterministic ingest core with AI sidecar for metadata.', 'Policy service and approvals for controlled exceptions.', 'Tenant-aware control plane with extensible connectors.'], visual='roadmap', kpis=[('Core', 'Deterministic'), ('Policy', 'Integrated'), ('Connectors', 'Extensible')]),
    Slide('Governance primitives available now', ['Approval requests with explicit decision workflow.', 'Run logs, status tracking, and audit event model.', 'Schema tracking and glossary outputs.'], visual='ui', kpis=[('Approvals', 'Live'), ('Audit', 'Structured'), ('Schema', 'Tracked')]),
    Slide('Integration plan', ['Start with non-disruptive source onboarding.', 'Enable policy controls for schema-breaking changes.', 'Expose operational views to data and platform teams.'], visual='roadmap', kpis=[('Onboarding', 'Safe'), ('Policies', 'Default on'), ('Ops Views', 'Shared')]),
    Slide('Security and compliance posture', ['Current: tenant separation, audit trails, policy-gated approvals.', 'Next: compliance roadmap and control hardening.', 'Approach: least privilege with transparent run operations.'], visual='bar', kpis=[('Tenant Isolation', 'Yes'), ('Audit Trail', 'Yes'), ('Roadmap', 'In-flight')]),
    Slide('Delivery and support model', ['14-day pilot with named technical owners.', 'Clear rollback and incident response process.', 'Managed operations option after pilot.'], visual='funnel', kpis=[('Pilot', '14 days'), ('Response', 'Defined'), ('Support', 'Optional')]),
    Slide('CIO decision ask', ['Approve pilot architecture scope and access window.', 'Assign one platform owner for implementation governance.', 'Evaluate expansion on reliability and control metrics.'], decision='Authorize pilot kickoff under agreed guardrails.', visual='ui', kpis=[('Scope', 'Approved'), ('Owner', 'Assigned'), ('Guardrails', 'Explicit')]),
]

build_deck('FlowAI_Healthcare_Investor_8_Slide_Designed.pdf', 'FlowForge Health IngestOps', 'Investor Deck', investor_slides)
build_deck('FlowAI_Healthcare_Buyer_Deck_COO_Designed.pdf', 'FlowForge Health IngestOps', 'COO Buyer Deck', coo_slides)
build_deck('FlowAI_Healthcare_Buyer_Deck_VP_RCM_Designed.pdf', 'FlowForge Health IngestOps', 'VP RCM Buyer Deck', vprcm_slides)
build_deck('FlowAI_Healthcare_Buyer_Deck_CIO_Designed.pdf', 'FlowForge Health IngestOps', 'CIO Buyer Deck', cio_slides)

print('Generated designed PDFs in', OUT_DIR)
