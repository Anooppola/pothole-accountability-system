"""Ward report as a PDF (ReportLab): one click for officials, printable."""
from __future__ import annotations

import io
from datetime import date, datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src import complaints, insights

NAVY = colors.HexColor("#1E3A8A")
LINE = colors.HexColor("#CBD5E1")


def _month_bounds(month: str):
    start = datetime.strptime(month, "%Y-%m").date().replace(day=1)
    end = start.replace(year=start.year + (start.month == 12), month=start.month % 12 + 1)
    return start.isoformat(), end.isoformat()


def ward_report_pdf(ward: str, month: str = None) -> bytes:
    month = month or date.today().strftime("%Y-%m")
    start, end = _month_bounds(month)
    cs = [c for c in complaints.list_complaints() if insights.ward_for(c["latitude"], c["longitude"]) == ward]
    new = [c for c in cs if start <= c["created_at"][:10] < end]
    hist = insights._history_all()
    closed = [c for c in cs if any(h["new_status"] == "Closed" and start <= h["changed_at"][:10] < end
                                   for h in hist.get(c["complaint_id"], []))]
    card = next((w for w in insights.ward_scorecard() if w["ward"] == ward), None) or {}
    defects = sorted((d for d in insights.open_defects() if d["ward"] == ward),
                     key=lambda d: (-insights.SEV_WEIGHT.get(d["severity"], 2), d["created_at"]))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=f"Ward report {ward} {month}", author="RoadWatch")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=NAVY, alignment=0, fontSize=20, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=NAVY, spaceBefore=10)
    small = ParagraphStyle("s", parent=ss["BodyText"], fontSize=8, textColor=colors.HexColor("#475569"))

    def table(rows, widths=None):
        t = Table(rows, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F5F7FB")]),
        ]))
        return t

    money = lambda v: f"Rs {v:,.0f}"
    rhi = f"{card.get('rhi')} (grade {card.get('grade')})" if card.get("rhi") is not None else "not surveyed by video yet"
    story = [
        Paragraph(f"Ward road report – {ward}", h1),
        Paragraph(f"Month: {datetime.strptime(month, '%Y-%m').strftime('%B %Y')} · generated {datetime.now():%d %b %Y %H:%M} · RoadWatch", small),
        Spacer(1, 6),
        Paragraph("Summary", h2),
        table([["Measure", "Value"],
               ["New complaints this month", str(len(new))],
               ["Complaints closed this month", str(len(closed))],
               ["Open road defects now (AI + citizen)", str(card.get("open", 0))],
               ["  of which Critical", str(card.get("critical_open", 0))],
               ["Average days from complaint to repair", str(card.get("avg_repair_days") or "–")],
               ["Complaints reopened after a failed repair", str(card.get("reopened", 0))],
               ["Road Health Index (0–100, higher is better)", rhi],
               ["Surveyed road length", f"{card.get('surveyed_km', 0)} km"],
               ["Estimated repair budget for open defects", money(card.get("budget", 0))]],
              [110 * mm, 68 * mm]),
        Paragraph("Open defects (most severe first)", h2),
    ]
    rows = [["ID", "Source", "Severity", "Size", "Est. cost", "Since"]]
    for d in defects[:60]:
        rows.append([d["id"], "AI video" if d["kind"] == "ai" else "Citizen", d["severity"],
                     f"{d['area_m2']} m²" if d["area_m2"] else "–", money(d["cost"]), d["created_at"][:10]])
    if len(rows) == 1:
        rows.append(["–", "No open defects", "", "", "", ""])
    story.append(table(rows, [34 * mm, 24 * mm, 24 * mm, 22 * mm, 30 * mm, 26 * mm]))
    if len(defects) > 60:
        story.append(Paragraph(f"… and {len(defects) - 60} more.", small))
    story.append(Paragraph("Contractors (all wards)", h2))
    crow = [["Contractor", "Jobs", "Passed", "Failed", "Overdue", "Pass rate", "Avg days"]]
    for c in insights.contractor_scorecard():
        crow.append([c["contractor"], c["jobs"], c["passed"], c["failed"], c["overdue"],
                     f"{c['pass_rate']}%" if c["pass_rate"] is not None else "–", c["avg_days_to_repair"] or "–"])
    story.append(table(crow))
    story += [Spacer(1, 10), Paragraph(
        "Notes: costs use the rates in config/repair_rates.json (placeholder values until replaced with the official "
        "Schedule of Rates); pothole sizes are image-based estimates. Ward areas come from config/wards.json. "
        "Pass rate = repaired jobs closed without being reopened.", small)]
    doc.build(story)
    return buf.getvalue()
