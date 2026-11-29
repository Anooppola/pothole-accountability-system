"""Browser test: duplicate pothole detection (the case from 29 Nov: same photo, GPS 32 m apart).

    python tests_ui/duplicates.py <output folder> <test data folder>     (test server on :8010)
"""
import re
import sys

import numpy as np
from PIL import Image
from playwright.sync_api import expect, sync_playwright

BASE = "http://127.0.0.1:8010"
OUT = sys.argv[1]
results, errors = [], []


def check(name, fn):
    try:
        fn()
        results.append(("PASS", name))
    except Exception as e:
        results.append(("FAIL", f"{name}: {str(e).splitlines()[0][:220]}"))


def photo(seed, name, quality=92, scale=1.0, base=None):
    rng = np.random.default_rng(seed)
    if base is None:
        arr = np.clip(rng.normal(115, 25, (720, 960, 3)), 0, 255).astype("uint8")
        y, x = rng.integers(200, 500), rng.integers(200, 700)
        arr[y:y + 160, x:x + 240] //= 4                   # dark pothole patch
        arr[:150, : rng.integers(200, 900)] = 210          # building / sky band
    else:
        arr = base
    im = Image.fromarray(arr)
    if scale != 1.0:
        im = im.resize((int(im.width * scale), int(im.height * scale)))
    path = f"{OUT}/{name}"
    im.save(path, "JPEG", quality=quality)
    return path, arr


A_PATH, A_ARR = photo(1, "pothole_A.jpg")
A_RESAVED, _ = photo(0, "pothole_A_whatsapp.jpg", quality=45, scale=0.5, base=A_ARR)   # like a WhatsApp-forwarded copy
B_PATH, _ = photo(2, "pothole_B.jpg")


def page(b):
    p = b.new_context(viewport={"width": 1440, "height": 900}).new_page()
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("console", lambda m: m.type == "error" and "openstreetmap" not in m.text and errors.append(m.text))
    return p


def citizen_login(p, phone, name):
    p.goto(f"{BASE}/login")
    p.get_by_label("Mobile number").fill(phone)
    p.get_by_role("button", name="Send OTP").click()
    p.get_by_label("OTP", exact=True).fill(p.locator(".notice b").inner_text())
    p.get_by_label("Your name").fill(name)
    p.get_by_role("button", name="Verify & continue").click()
    p.wait_for_url(re.compile(r"/c$"))


def fill(p, path, lat, lon, sev="Critical"):
    p.goto(f"{BASE}/c/report")
    p.locator("#photo").set_input_files(path)
    p.get_by_role("radio", name=sev).click()
    p.get_by_label("Latitude", exact=True).fill(lat)
    p.get_by_label("Longitude", exact=True).fill(lon)


with sync_playwright() as pw:
    b = pw.chromium.launch()
    anoop, bhavya, eng = page(b), page(b), page(b)
    ids = {}

    check("Anoop signs in", lambda: citizen_login(anoop, "9876500031", "Anoop"))
    def first():
        fill(anoop, A_PATH, "12.901303", "77.516545")
        expect(anoop.locator(".dup-warn")).to_have_count(0)          # nothing similar yet
        anoop.get_by_role("button", name="Submit complaint").click()
        expect(anoop.locator(".toast")).to_contain_text("Complaint registered")
        ids["A"] = re.search(r"CMP-\d+-\d+", anoop.locator(".success").inner_text()).group(0)
    check("first report of pothole A is registered (green toast)", first)

    def warn_before():
        fill(anoop, A_PATH, "12.901273", "77.516254", "Moderate")      # same photo, GPS 31.7 m away
        w = anoop.locator(".dup-warn.strong")
        expect(w).to_contain_text("This pothole is already reported")
        expect(w).to_contain_text(ids["A"])
        expect(w).to_contain_text("same photo")
        expect(w).to_contain_text("32 m away")
        expect(w.get_by_role("button", name="Open my complaint")).to_be_visible()   # it is Anoop's own complaint
        anoop.screenshot(path=f"{OUT}/shots/dup_1_warning_before_submit.png", full_page=True)
    check("same photo again (32 m GPS difference) -> red warning BEFORE submitting", warn_before)

    def submit_anyway():
        anoop.get_by_role("button", name="Submit complaint").click()
        t = anoop.locator(".toast.warn")
        expect(t).to_contain_text("Duplicate detected")
        expect(t).to_contain_text(ids["A"])
        expect(anoop.locator(".dup-warn.strong")).to_contain_text("same photo")
        anoop.screenshot(path=f"{OUT}/shots/dup_2_toast_after_submit.png")
    check("submitting anyway -> 'Duplicate detected' toast + card; added to the original", submit_anyway)

    check("Bhavya signs in", lambda: citizen_login(bhavya, "9876500032", "Bhavya"))
    def forwarded_copy():
        fill(bhavya, A_RESAVED, "12.9100", "77.5300")                # resized/compressed copy, GPS 1.8 km off
        w = bhavya.locator(".dup-warn")                              # far away -> "possibly the same", not auto-merged
        expect(w).to_contain_text("Possibly the same pothole")
        expect(w).to_contain_text(ids["A"])
        expect(w).to_contain_text("photo")
        w.get_by_role("button", name=re.compile("Me too")).click()
        bhavya.wait_for_url(re.compile(ids["A"]))
    check("a re-compressed copy with GPS 1.8 km off -> 'possibly the same' warning -> Me too", forwarded_copy)

    def possible():
        fill(bhavya, B_PATH, "12.901573", "77.516545")               # different photo, 30 m from A
        w = bhavya.locator(".dup-warn")
        expect(w).to_contain_text("Possibly the same pothole")
        expect(w).to_contain_text("30 m away")
        bhavya.get_by_role("button", name="Submit complaint").click()
        expect(bhavya.locator(".toast.warn")).to_contain_text("Possibly the same pothole")
        ids["B"] = re.search(r"CMP-\d+-\d+", bhavya.locator(".toast").inner_text()).group(0)
        assert ids["B"] != ids["A"]
    check("different photo 30 m away -> registered but flagged as possible duplicate", possible)

    def staff():
        eng.goto(f"{BASE}/login")
        eng.get_by_role("tab", name="BBMP Staff").click()
        eng.get_by_label("Employee ID").fill("ENG-T")
        eng.get_by_label("Password", exact=True).fill("engineer-pass")
        eng.get_by_role("button", name="Sign in").click()
        eng.wait_for_url(re.compile(r"/s"))
        eng.goto(f"{BASE}/s/complaints")
        eng.get_by_role("tab", name=re.compile("^All")).click()
        expect(eng.locator("table.clickable tbody tr")).to_have_count(2)   # 4 uploads -> only 2 complaints
        expect(eng.get_by_role("row", name=re.compile("^" + ids["A"]))).to_contain_text("+2 more reports")
        tab = eng.get_by_role("tab", name=re.compile("^Possible duplicates"))
        expect(tab).to_contain_text("1")
        tab.click()
        eng.get_by_role("row", name=re.compile("^" + ids["B"])).click()
        flag = eng.locator("aside.panel .dup-warn")
        expect(flag).to_contain_text(f"Possible duplicate of {ids['A']}")
        eng.screenshot(path=f"{OUT}/shots/dup_3_staff_flag.png")
        flag.get_by_role("button", name=f"Merge into {ids['A']}").click()
        expect(eng.locator("aside.panel .success")).to_contain_text("Marked as duplicate")
        expect(eng.locator("aside.panel .row .chip").first).to_have_text("Duplicate")
        eng.get_by_role("tab", name=re.compile("^All")).click()
        expect(eng.get_by_role("row", name=re.compile("^" + ids["A"]))).to_contain_text("+3 more reports")
    check("staff: only 2 complaints, flag shown, 'Merge into' merges B into A (+3 reports)", staff)
    b.close()

for s, n in results:
    print(f"{s}  {n}")
print(f"\n{sum(s == 'PASS' for s, _ in results)}/{len(results)} passed")
print("browser errors:", errors or "none")
