"""Browser test of the complaint workflow (citizen -> engineer -> contractor -> engineer -> citizen)."""
import io
import re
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
OUT = sys.argv[1]
results = []


def check(name, fn):
    try:
        fn()
        results.append(("PASS", name))
    except Exception as e:  # keep going, report everything
        results.append(("FAIL", f"{name}: {(str(e).splitlines() or [repr(e)])[0][:200]}"))


def jpg(path, color):
    Image.new("RGB", (640, 480), color).save(path, "JPEG")
    return path


PHOTO = jpg(f"{OUT}/pothole.jpg", (80, 70, 60))
AFTER = jpg(f"{OUT}/after.jpg", (40, 40, 40))
DUE = (date.today() + timedelta(days=5)).isoformat()
errors = []


def new_page(browser):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    p = ctx.new_page()
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda m: m.type == "error" and "tile.openstreetmap" not in m.text and errors.append(m.text))
    return p


def staff_login(p, emp, pw):
    p.goto(f"{BASE}/login")
    p.get_by_role("tab", name="BBMP Staff").click()
    p.get_by_label("Employee ID").fill(emp)
    p.get_by_label("Password", exact=True).fill(pw + " ")          # trailing space like a copy-paste
    p.get_by_role("button", name="Sign in").click()
    p.wait_for_url(re.compile(r"/s"))


def citizen_login(p, phone, name):
    p.goto(f"{BASE}/login")
    p.get_by_label("Mobile number").fill(phone)
    p.get_by_role("button", name="Send OTP").click()
    code = p.locator(".notice b").inner_text()
    p.get_by_label("OTP", exact=True).fill(code)
    p.get_by_label("Your name").fill(name)
    p.get_by_role("button", name="Verify & continue").click()
    p.wait_for_url(re.compile(r"/c$"))


def report(p, lat, lon, sev="Critical"):
    p.goto(f"{BASE}/c/report")
    p.locator("#photo").set_input_files(fresh_photo(OUT))
    p.get_by_role("radio", name=sev).click()
    p.get_by_label("Latitude", exact=True).fill(lat)
    p.get_by_label("Longitude", exact=True).fill(lon)
    p.get_by_role("button", name="Submit complaint").click()
    expect(p.locator(".success")).to_contain_text("Complaint registered")
    return re.search(r"CMP-\d+-\d+", p.locator(".success").inner_text()).group(0)


def open_row(p, cid, tab):
    p.goto(f"{BASE}/s/complaints")
    p.get_by_role("tab", name=re.compile(f"^{tab}")).click()
    p.get_by_role("row", name=re.compile("^" + cid)).click()
    expect(p.locator("aside.panel")).to_contain_text(cid)


def panel_status(p, text):
    expect(p.locator("aside.panel .row .chip").first).to_have_text(text)


def toast(p, text):
    expect(p.locator("aside.panel .success")).to_contain_text(text)


def tab_count(p, tab):
    return int(p.get_by_role("tab", name=re.compile(f"^{tab}")).locator(".count").inner_text())


with sync_playwright() as pw:
    b = pw.chromium.launch()
    cit, eng, ctr, oth = new_page(b), new_page(b), new_page(b), new_page(b)

    check("citizen signs in with OTP", lambda: citizen_login(cit, "9876500001", "Priya"))
    ids = {}
    check("citizen reports pothole A (typed coordinates)", lambda: ids.__setitem__("A", report(cit, "12.9300", "77.5800")))
    check("citizen reports pothole B", lambda: ids.__setitem__("B", report(cit, "12.9400", "77.5900", "Minor")))
    check("citizen reports pothole C", lambda: ids.__setitem__("C", report(cit, "12.9500", "77.6000", "Moderate")))
    A, B, C = ids.get("A"), ids.get("B"), ids.get("C")

    check("engineer signs in (password pasted with a space)", lambda: staff_login(eng, "ENG-T", "engineer-pass"))
    def new_tab():
        eng.goto(f"{BASE}/s/complaints")
        expect(eng.get_by_role("tab", name=re.compile("^New"))).to_contain_text("3")
    check("New tab shows 3 complaints", new_tab)
    def detail():
        open_row(eng, A, "New")
        panel_status(eng, "Registered")
        expect(eng.locator("aside.panel")).to_contain_text("Next step")
        expect(eng.locator("aside.panel img").first).to_be_visible()
        expect(eng.get_by_role("button", name="Verify repair & close")).to_have_count(0)    # not possible yet
        expect(eng.get_by_role("button", name="Start work")).to_have_count(0)
        eng.screenshot(path=f"{OUT}/shots/1_engineer_new.png")
    check("panel shows evidence and only valid actions", detail)
    def assign():
        eng.get_by_label("Contractor", exact=True).select_option(label="Test Contractor (CTR-T)")
        eng.get_by_label("Due date").fill(DUE)
        eng.get_by_role("button", name="Assign", exact=True).click()
        toast(eng, "Contractor assigned")
        panel_status(eng, "Assigned")
        assert tab_count(eng, "With contractor") == 1 and tab_count(eng, "New") == 2
        eng.get_by_role("tab", name=re.compile("^With contractor")).click()
        expect(eng.get_by_role("row", name=re.compile(A))).to_contain_text("Test Contractor")
        panel_status(eng, "Assigned")                      # panel stays open on the same complaint
    check("engineer assigns contractor -> status + list + counts update at once", assign)

    check("contractor signs in", lambda: staff_login(ctr, "CTR-T", "contractor-pass"))
    def ctr_job():
        ctr.wait_for_url(re.compile("/s/complaints"))
        expect(ctr.get_by_role("tab", name=re.compile("^To do"))).to_contain_text("1")
        expect(ctr.get_by_role("row", name=re.compile(B))).to_have_count(0)               # not their job
        open_row(ctr, A, "To do")
        ctr.get_by_role("button", name="Start work").click()
        toast(ctr, "Work started")
        panel_status(ctr, "In repair")
    check("contractor sees only their job and starts work", ctr_job)
    def ctr_repair():
        ctr.get_by_label("After-repair photo").set_input_files(AFTER)
        ctr.get_by_label("What was done").fill("Filled with hot mix and compacted")
        ctr.get_by_role("button", name="Report repair done").click()
        toast(ctr, "Repair reported")
        panel_status(ctr, "Repaired – awaiting check")
        expect(ctr.get_by_role("button", name="Report repair done")).to_have_count(0)
        ctr.screenshot(path=f"{OUT}/shots/2_contractor_done.png")
    check("contractor uploads after-photo -> Repaired – awaiting check", ctr_repair)

    check("other contractor sees no jobs", lambda: (staff_login(oth, "CTR-U", "contractor-pass"),
          oth.goto(f"{BASE}/s/complaints"), oth.get_by_role("tab", name=re.compile("^All")).click(),
          expect(oth.get_by_text("Nothing here yet.")).to_be_visible()))

    def verify():
        open_row(eng, A, "Awaiting check")          # fresh load: the status is really saved
        panel_status(eng, "Repaired – awaiting check")
        expect(eng.locator("aside.panel .photo-pair img")).to_have_count(2)
        eng.screenshot(path=f"{OUT}/shots/3_engineer_verify.png")
        eng.get_by_role("button", name="Verify repair & close").click()
        toast(eng, "Verified and closed")
        panel_status(eng, "Closed")
    check("engineer compares photos and verifies -> Closed", verify)
    def reopen():
        eng.get_by_role("button", name="Reopen").click()
        expect(eng.locator("aside.panel form").get_by_role("button", name="Reopen")).to_be_disabled()   # reason required
        eng.get_by_label("Reason (required)").fill("Patch broke after rain")
        eng.locator("aside.panel form").get_by_role("button", name="Reopen").click()
        toast(eng, "Complaint reopened")
        panel_status(eng, "Reopened")
        expect(eng.locator("aside.panel")).to_contain_text("Patch broke after rain")
    check("reopen needs a reason, then Reopened with note in timeline", reopen)
    def reassign():
        eng.get_by_label("Contractor", exact=True).select_option(label="Other Contractor (CTR-U)")
        eng.get_by_role("button", name=re.compile("^(Assign|Reassign)$")).click()
        toast(eng, "Contractor assigned")
        panel_status(eng, "Assigned")
    check("reopened job is assigned to another contractor", reassign)

    def dup():
        open_row(eng, B, "New")
        eng.get_by_role("button", name="Mark duplicate").click()
        eng.get_by_label("Duplicate of (complaint ID, optional)").fill(C)
        eng.locator("aside.panel form").get_by_role("button", name="Mark duplicate").click()
        toast(eng, "Marked as duplicate")
        panel_status(eng, "Duplicate")
        eng.get_by_role("button", name="Not a duplicate – restore").click()
        toast(eng, "Restored")
        panel_status(eng, "Registered")
    check("duplicate and restore", dup)
    def reject():
        open_row(eng, B, "New")
        eng.get_by_role("button", name="Reject").click()
        eng.get_by_label("Reason (required)").fill("Speed bump, not a pothole")
        eng.locator("aside.panel form").get_by_role("button", name="Reject").click()
        toast(eng, "Complaint rejected")
        panel_status(eng, "Closed")
        assert tab_count(eng, "Closed") == 1
    check("reject with reason -> Closed", reject)
    def review():
        open_row(eng, C, "New")
        eng.get_by_role("button", name="Mark under review").click()
        toast(eng, "Marked under review")
        panel_status(eng, "Under review")
    check("mark under review", review)
    def search():
        eng.goto(f"{BASE}/s/complaints")
        eng.get_by_role("tab", name=re.compile("^All")).click()
        eng.get_by_role("searchbox").fill(C)
        expect(eng.locator("table.clickable tbody tr")).to_have_count(1)
        eng.get_by_role("searchbox").fill("no-such-thing")
        expect(eng.get_by_text("Nothing here yet.")).to_be_visible()
    check("search filters the list", search)
    def no_dropdown():
        open_row(eng, C, "New")
        expect(eng.locator("aside.panel select[name=status]")).to_have_count(0)
    check("no free status dropdown left (the cause of the old bug)", no_dropdown)

    # citizen confirmation path: other contractor repairs A, citizen confirms
    def citizen_confirm():
        open_row(oth, A, "To do")
        oth.get_by_label("After-repair photo").set_input_files(AFTER)
        oth.get_by_label("What was done").fill("Re-done with cold mix")
        oth.get_by_role("button", name="Report repair done").click()
        toast(oth, "Repair reported")
        cit.goto(f"{BASE}/c/complaint/{A}")
        expect(cit.get_by_text("The contractor says this pothole is repaired")).to_be_visible()
        cit.screenshot(path=f"{OUT}/shots/4_citizen_confirm.png")
        cit.get_by_role("button", name="Yes, it's fixed").click()
        expect(cit.get_by_text("Thank you for your feedback.")).to_be_visible()
        cit.goto(f"{BASE}/c")
        expect(cit.get_by_role("link", name=re.compile(A))).to_contain_text("Verified")
    check("citizen confirms repair -> Closed (Verified on citizen side)", citizen_confirm)
    def final_engineer_view():
        open_row(eng, A, "Closed")
        panel_status(eng, "Closed")
        eng.screenshot(path=f"{OUT}/shots/5_engineer_closed_timeline.png", full_page=True)
    check("engineer sees it Closed after reload", final_engineer_view)
    def narrow():
        eng.set_viewport_size({"width": 800, "height": 900})
        open_row(eng, C, "All")
        eng.screenshot(path=f"{OUT}/shots/6_narrow_screen.png", full_page=True)
    check("works on a narrow screen", narrow)
    b.close()

for s, n in results:
    print(f"{s}  {n}")
print(f"\n{sum(s == 'PASS' for s, _ in results)}/{len(results)} passed")
print("browser errors:", errors or "none")
