"""Browser test: public page, me-too, alerts, deadlines/escalation, analytics + PDF, cost, Road Health Index.

    python tests_ui/features.py <output folder> <test data folder>     (test server on :8010)
"""
import re
import sqlite3
import sys
from datetime import date, timedelta

from PIL import Image
import numpy as np

_n = [0]


def fresh_photo(out):
    _n[0] += 1
    rng = np.random.default_rng(1000 + _n[0])
    arr = np.clip(rng.normal(110, 30, (480, 640, 3)), 0, 255).astype("uint8")
    for _ in range(4):                                  # dark / light patches in different places -> different photos
        y, x = int(rng.integers(0, 380)), int(rng.integers(0, 520))
        h, w = int(rng.integers(60, 200)), int(rng.integers(80, 260))
        arr[y:y + h, x:x + w] = arr[y:y + h, x:x + w] // 3 if rng.random() < 0.5 else 230
    path = f"{out}/photo_{_n[0]}.jpg"
    Image.fromarray(arr).save(path, "JPEG")
    return path
from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8010"
OUT, DATA = sys.argv[1], sys.argv[2]
results, errors = [], []


def check(name, fn):
    try:
        fn()
        results.append(("PASS", name))
    except Exception as e:
        results.append(("FAIL", f"{name}: {str(e).splitlines()[0][:220]}"))


PHOTO = f"{OUT}/p.jpg"
Image.new("RGB", (640, 480), (90, 80, 70)).save(PHOTO, "JPEG")


def page(b, w=1440):
    p = b.new_context(viewport={"width": w, "height": 900}).new_page()
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda m: m.type == "error" and "openstreetmap" not in m.text and errors.append(m.text))
    return p


def staff_login(p, emp, pw):
    p.goto(f"{BASE}/login")
    p.get_by_role("tab", name="BBMP Staff").click()
    p.get_by_label("Employee ID").fill(emp)
    p.get_by_label("Password", exact=True).fill(pw)
    p.get_by_role("button", name="Sign in").click()
    p.wait_for_url(re.compile(r"/s"))


def citizen_login(p, phone, name):
    p.goto(f"{BASE}/login")
    p.get_by_label("Mobile number").fill(phone)
    p.get_by_role("button", name="Send OTP").click()
    p.get_by_label("OTP", exact=True).fill(p.locator(".notice b").inner_text())
    p.get_by_label("Your name").fill(name)
    p.get_by_role("button", name="Verify & continue").click()
    p.wait_for_url(re.compile(r"/c$"))


def fill_report(p, lat, lon, sev="Critical"):
    p.goto(f"{BASE}/c/report")
    p.locator("#photo").set_input_files(fresh_photo(OUT))
    p.get_by_role("radio", name=sev).click()
    p.get_by_label("Latitude", exact=True).fill(lat)
    p.get_by_label("Longitude", exact=True).fill(lon)


def submit_report(p):
    p.get_by_role("button", name="Submit complaint").click()
    expect(p.locator(".success")).to_contain_text("Complaint registered")
    return re.search(r"CMP-\d+-\d+", p.locator(".success").inner_text()).group(0)


with sync_playwright() as pw:
    b = pw.chromium.launch()
    anon, a, bb, eng, sen = page(b), page(b), page(b), page(b), page(b)
    ids = {}

    # ---------- 7 + 1 + 3: public page ----------
    def public_page():
        anon.goto(f"{BASE}/public")
        expect(anon.get_by_text("Public road report")).to_be_visible()
        expect(anon.locator(".kpi").first).to_be_visible()
        expect(anon.locator(".leaflet-container")).to_be_visible()
        row = anon.get_by_role("row", name=re.compile("Jayanagar"))
        expect(row).to_contain_text("km")
        expect(row.locator(".grade")).to_have_text(re.compile("^[A-E]$"))        # Road Health Index grade
        expect(anon.get_by_text("Estimated repair budget").first).to_be_visible()
        expect(anon.locator(".kpi").filter(has_text="Estimated repair budget")).to_contain_text("₹")
        anon.screenshot(path=f"{OUT}/shots/1_public.png", full_page=True)
    check("public page works without login: KPIs, map, ward RHI grade, budget", public_page)

    # ---------- 12: me too ----------
    check("citizen A signs in", lambda: citizen_login(a, "9876500011", "Asha"))
    check("citizen A reports pothole", lambda: (fill_report(a, "12.9301", "77.5801"), ids.__setitem__("A", submit_report(a))))
    check("citizen B signs in", lambda: citizen_login(bb, "9876500012", "Bharath"))
    def me_too():
        fill_report(bb, "12.93012", "77.58012")
        box = bb.locator(".card").filter(has_text="Already reported here?")
        expect(box).to_contain_text(ids["A"])
        bb.screenshot(path=f"{OUT}/shots/2_me_too_on_report.png", full_page=True)
        box.get_by_role("button", name="Me too").click()
        bb.wait_for_url(re.compile(ids["A"]))
        bb.goto(f"{BASE}/c")
        expect(bb.get_by_role("link", name=re.compile(ids["A"]))).to_be_visible()
    check("citizen B sees the nearby report and presses Me too (no duplicate filed)", me_too)
    def me_too_count():
        staff_login(eng, "ENG-T", "engineer-pass")
        eng.goto(f"{BASE}/s/complaints")
        eng.get_by_role("tab", name=re.compile("^All")).click()
        expect(eng.locator("table.clickable tbody tr")).to_have_count(1)
        eng.get_by_role("row", name=re.compile(ids["A"])).click()
        expect(eng.locator("aside.panel .kv").filter(has_text="Citizen reports")).to_contain_text("2")
    check("engineer sees one complaint with 2 citizen reports", me_too_count)

    # ---------- 3 + 10: cost, default due date ----------
    def assign_default_due():
        expect(eng.locator("aside.panel .kv").filter(has_text="Estimated cost")).to_contain_text("₹")
        expect(eng.locator("aside.panel .kv").filter(has_text="Ward")).to_contain_text("Jayanagar")
        eng.get_by_label("Contractor", exact=True).select_option(label="Test Contractor (CTR-T)")
        eng.get_by_role("button", name="Assign", exact=True).click()
        expect(eng.locator("aside.panel .success")).to_contain_text("Contractor assigned")
        due = (date.today() + timedelta(days=3)).isoformat()
        expect(eng.locator("aside.panel .kv").filter(has_text="Contractor")).to_contain_text(due)
    check("assign without a due date -> 3-day deadline for Critical; cost and ward shown", assign_default_due)

    # ---------- 11: alerts ----------
    def alerts():
        for p in (a, bb):
            p.goto(f"{BASE}/c")
            bell = p.get_by_role("button", name=re.compile("^Notifications"))
            expect(bell.locator(".badge")).to_have_text("1")
            bell.click()
            expect(p.locator(".menu")).to_contain_text("assigned to a contractor")
            expect(p.locator(".menu")).to_contain_text("ನಿಮ್ಮ ದೂರು")
        a.screenshot(path=f"{OUT}/shots/3_citizen_alert.png")
        a.keyboard.press("Escape")
        a.reload()
        expect(a.get_by_role("button", name=re.compile("^Notifications")).locator(".badge")).to_have_count(0)
    check("reporter AND me-too citizen get the alert (EN + ಕನ್ನಡ); read clears the badge", alerts)
    def telegram_section():
        a.goto(f"{BASE}/c/profile")
        expect(a.get_by_text("Telegram alerts", exact=True)).to_be_visible()
        expect(a.get_by_text("Telegram is not set up on this server")).to_be_visible()
    check("profile shows Telegram alerts section (server has no bot token -> clear notice)", telegram_section)

    # ---------- 10: escalation ----------
    def escalation():
        fill_report(a, "12.9500", "77.6000", "Moderate")
        ids["C"] = submit_report(a)
        old = (date.today() - timedelta(days=5)).isoformat() + "T09:00:00"
        con = sqlite3.connect(f"{DATA}/potholes.db")
        con.execute("UPDATE complaints SET created_at = ? WHERE complaint_id = ?", (old, ids["C"]))
        con.execute("UPDATE complaint_status_history SET changed_at = ? WHERE complaint_id = ?", (old, ids["C"]))
        con.commit(); con.close()
        eng.goto(f"{BASE}/s/complaints")                  # opening the list runs the deadline check
        eng.wait_for_timeout(6000)
        eng.reload()
        tab = eng.get_by_role("tab", name=re.compile("^Escalated"))
        expect(tab).to_contain_text("1")
        tab.click()
        row = eng.get_by_role("row", name=re.compile(ids["C"]))
        expect(row).to_contain_text("Senior Officer")
        row.click()
        expect(eng.locator("aside.panel .esc")).to_contain_text("Not assigned within 2 days")
        eng.screenshot(path=f"{OUT}/shots/4_escalated.png")
    check("unassigned for 5 days -> auto-escalated to Senior Officer, shown in tab, badge and panel", escalation)
    def senior():
        staff_login(sen, "SEN-T", "senior-pass")
        bell = sen.get_by_role("button", name=re.compile("^Notifications"))
        expect(bell.locator(".badge")).to_have_text("1")
        bell.click()
        expect(sen.locator(".menu")).to_contain_text(f"Escalated to you: complaint {ids['C']}")
        sen.locator(".menu").get_by_role("link").first.click()
        expect(sen.locator("aside.panel")).to_contain_text(ids["C"])
        sen.get_by_label("Contractor", exact=True).select_option(label="Test Contractor (CTR-T)")
        sen.get_by_role("button", name="Assign", exact=True).click()
        expect(sen.locator("aside.panel .success")).to_contain_text("Contractor assigned")
        sen.reload()
        expect(sen.locator("aside.panel .esc")).to_have_count(0)            # cleared once assigned
    check("senior officer gets the alert, opens it from the bell and assigns -> escalation cleared", senior)

    # ---------- 8 + 9: analytics + PDF ----------
    def analytics():
        eng.goto(f"{BASE}/s/analytics")
        expect(eng.locator("figure.chart")).to_have_count(6)
        first = eng.locator("figure.chart svg").first
        box = first.bounding_box()
        eng.mouse.move(box["x"] + box["width"] - 30, box["y"] + box["height"] / 2)
        expect(eng.locator(".chart-tip").first).to_be_visible()             # hover tooltip
        eng.locator("figure.chart").first.get_by_role("button", name="Table").click()
        expect(eng.locator("figure.chart").first.locator("table")).to_be_visible()
        eng.locator("figure.chart").first.get_by_role("button", name="Chart").click()
        expect(eng.get_by_role("row", name=re.compile("Jayanagar")).first.locator(".grade")).to_have_text(re.compile("^[A-E]$"))
        eng.screenshot(path=f"{OUT}/shots/5_analytics.png", full_page=True)
    check("analytics: 6 charts, hover tooltip, table view, ward RHI", analytics)
    def pdf():
        eng.get_by_label("Ward", exact=True).select_option("Jayanagar")
        with eng.expect_download() as dl:
            eng.get_by_role("link", name="Download PDF").click()
        path = dl.value.path()
        data = open(path, "rb").read()
        assert data[:4] == b"%PDF" and len(data) > 1500, len(data)
        assert dl.value.suggested_filename.startswith("ward-report-Jayanagar")
    check("ward report PDF downloads and is a real PDF", pdf)
    def dashboard():
        eng.goto(f"{BASE}/s")
        expect(eng.locator(".kpi").filter(has_text="Estimated repair budget")).to_contain_text("₹")
        expect(eng.locator(".kpi").filter(has_text="Escalated")).to_be_visible()
        expect(eng.locator(".queue-row").first).to_contain_text("₹")
    check("dashboard shows budget and escalated KPIs, cost per pothole", dashboard)
    def kannada():
        eng.goto(f"{BASE}/s/analytics")
        eng.get_by_role("button", name="ಕನ್ನಡ").first.click()
        expect(eng.get_by_role("heading", name="ವಿಶ್ಲೇಷಣೆ")).to_be_visible()
        eng.get_by_role("button", name="EN").first.click()
    check("analytics page switches to Kannada", kannada)
    def mobile_public():
        m = page(b, 390)
        m.goto(f"{BASE}/public")
        expect(m.locator(".leaflet-container")).to_be_visible()
        assert m.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "page scrolls sideways on a phone"
        m.screenshot(path=f"{OUT}/shots/6_public_phone.png", full_page=True)
    check("public page fits a phone screen (no sideways scrolling)", mobile_public)
    b.close()

for s, n in results:
    print(f"{s}  {n}")
print(f"\n{sum(s == 'PASS' for s, _ in results)}/{len(results)} passed")
print("browser errors:", errors or "none")
