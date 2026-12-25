"""Offline acceptance tests with real browser downloads."""

import csv
import json
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

from lead_enrichment.dashboard import build, SAMPLE


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.page = self.browser.new_page()
        self.addCleanup(self.page.context.close)
        self.page.set_default_timeout(3000)
        self.errors = []
        self.page.on("pageerror", lambda exc: self.errors.append(exc))
        self.target = self.root / "demo.html"
        build(SAMPLE, self.target)
        self.page.goto(self.target.as_uri())

    def tearDown(self):
        self.assertFalse(self.errors)

    def download(self, extension):
        with self.page.expect_download() as event:
            self.page.click("#" + extension)
        return event.value.path().read_text(encoding="utf-8-sig")

    def test_review(self):
        page = self.page
        page.select_option("#sort", "coverage")
        page.locator("nav button").first.press("ArrowDown")
        self.assertEqual(page.inner_text("h2"), "vapi.ai")
        page.click("#save")
        page.select_option("#filter", "saved")
        self.assertEqual([r["domain"] for r in json.loads(self.download("json"))], ["vapi.ai"])
        self.assertEqual(list(csv.reader(self.download("csv").splitlines()))[1][0], "vapi.ai")
        page.select_option("#filter", "")
        page.fill("#query", "Abhijit Kane")
        self.assertEqual(page.inner_text("h2"), "postman.com")
        page.get_by_text("View evidence", exact=True).first.click()
        self.assertTrue(page.locator("blockquote").first.is_visible())
        page.set_viewport_size({"width": 360, "height": 800})
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        page.fill("#query", "absent-company-000")
        self.assertTrue(page.is_disabled("#csv"))

    def test_import(self):
        self.page.set_input_files("#file", str(SAMPLE))
        self.page.wait_for_selector("#label:text('sample_output.json')")
        invalid = self.root / "invalid.json"
        invalid.write_text('[{"domain":"broken"}]')
        self.page.set_input_files("#file", str(invalid))
        self.page.wait_for_selector("#error:not(:empty)")
        self.assertEqual(self.page.locator("nav button").count(), 3)

    def test_report_content_is_inert(self):
        item = json.loads(SAMPLE.read_text(encoding="utf8"))[0]
        item["domain"] = '=1+1'
        claim = item["intelligence"]["company_overview"]
        claim["value"] = "</script><script>window.injected=true</script>"
        claim["evidence"]["url"] = "javascript:alert(1)"
        source = self.root / "input.json"
        source.write_text(json.dumps([item]))
        build(source, self.target)
        self.page.reload()
        self.assertIn(claim["value"], self.page.inner_text("article"))
        self.assertFalse(self.page.evaluate("Boolean(window.injected)"))
        self.assertEqual(self.page.locator('a[href^="javascript:"]').count(), 0)
        self.assertEqual(list(csv.reader(self.download("csv").splitlines()))[1][0], "'=1+1")

    def test_builder_protects_source(self):
        path = self.root / "report.html"
        path.write_text("[]")
        with self.assertRaises(ValueError):
            build(path, path)
        self.assertEqual(path.read_text(), "[]")
