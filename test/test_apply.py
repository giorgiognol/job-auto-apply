"""python -m unittest discover test   (needs playwright and its chromium)"""
import json, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import apply as a
from playwright.sync_api import sync_playwright

URL = "https://boards.greenhouse.io/acme/jobs/1"
FORM = """<h1>CRM Manager</h1><button id=open onclick="f.hidden=false;this.remove()">Apply</button><form id=f hidden onsubmit="event.preventDefault();window.sent=(window.sent||0)+1;document.body.innerHTML='<p>%s</p>'">
<div class=field-wrapper><label for=a>First Name*</label><input id=a required></div>
<div class=field-wrapper><label for=b>Last Name*</label><input id=b required></div>
<div class=field-wrapper><label for=c>Email*</label><input id=c type=email required></div>
<div class=field-wrapper><label for=d>Phone</label><input id=d></div>
<div class=field-wrapper><span class=upload-label>Resume/CV*</span><input id=e name=cv type=file required onchange="a.value='Read from the CV'"></div>
<fieldset class=application-question><legend>Are you authorized to work in the US?*</legend><label><input type=radio name=w value=1 required>Yes</label><label><input type=radio name=w value=2>No</label></fieldset>
<div class=field-wrapper><label for=g>Gender*</label><select id=g required><option value=""></option><option>Male</option><option>Female</option><option>Decline to answer</option></select></div>
<div class=field-wrapper><label for=h>Location (City)*</label><input id=h role=combobox required oninput="m.hidden=false"><div id=m hidden><div role=option onclick="h.value=this.textContent;m.hidden=true">Florence, Italy</div><div role=option>Florence, SC, USA</div></div></div>
%s<button>Submit application</button></form>"""
EXTRA = "<div class=field-wrapper><label for=x>Why do you want to work here?*</label><textarea id=x required></textarea></div>"


class Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()
        cls.dir = tempfile.TemporaryDirectory()
        d = Path(cls.dir.name)
        (d / "cv.pdf").write_bytes(b"%PDF-1.4")
        (d / "me.json").write_text((Path(a.__file__).parent / "me.example.json").read_text())
        cls.me = a.load(d / "me.json")

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop(); cls.dir.cleanup()

    def page(self, extra="", reply="Thank you for applying!"):
        page = self.browser.new_page()
        page.route("**/*", lambda r: r.fulfill(content_type="text/html", body=FORM % (reply, extra)))
        a.open_form(page, URL)
        return page

    def test_fills_and_submits(self):
        page = self.page()
        self.assertEqual(a.fill(page, self.me), [])
        shown = {f["question"]: f["value"] for f in page.evaluate(a.FIELDS)}
        self.assertEqual(shown, {"First Name": "Ada", "Last Name": "Rossi", "Email": "ada@example.com", "Phone": "+39 055 0000000", "Resume/CV": "cv.pdf",
                                 "Are you authorized to work in the US?": "No", "Gender": "Decline to answer", "Location (City)": "Florence, Italy"})
        a.submit(page)
        self.assertEqual(page.evaluate("window.sent"), 1)

    def test_reports_what_it_does_not_know(self):
        self.assertEqual(a.fill(self.page(EXTRA), self.me), ["Why do you want to work here?"])

    def test_menu_without_the_answer(self):
        [left] = a.fill(self.page(), {**self.me, "location": "Florence, France"})
        self.assertIn('"Florence, France" is not in the menu: Florence, Italy / Florence, SC, USA', left)

    def test_no_confirmation(self):
        page = self.page(reply="Error")
        page.wait_for_timeout = lambda ms: None
        a.fill(page, self.me)
        with self.assertRaisesRegex(a.Stop, "no confirmation"):
            a.submit(page)

    def test_never_sends_twice(self):
        book = Path(self.dir.name) / "applications.csv"
        self.assertFalse(a.done(book, URL))
        a.log(book, URL, "Not submitted: 1 required questions have no answer")
        self.assertFalse(a.done(book, URL))
        a.log(book, URL, "Submitted, but the site showed no confirmation")
        self.assertTrue(a.done(book, URL))

    def test_does_not_guess(self):
        self.assertIsNone(a.pick(["Yes, with sponsorship", "Yes, without sponsorship", "No"], "Yes"))
        self.assertIsNone(a.answer({"question": "Do you need a visa?", "kind": "radio", "options": ["Yes", "No"], "required": True}, self.me))
        self.assertEqual(a.answer({"question": "Gender", "kind": "select", "options": ["Male"], "required": False}, self.me), "")

    def test_other_sites_are_refused(self):
        for url in ("https://example.com/greenhouse.io/", "https://greenhouse.io.example.com/x", "http://jobs.lever.co/x"):
            with self.assertRaises(a.Stop):
                a.open_form(None, url)


if __name__ == "__main__":
    unittest.main()
