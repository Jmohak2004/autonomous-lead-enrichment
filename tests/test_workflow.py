from unittest.mock import Mock
import tempfile
import unittest
from pathlib import Path

from lead_enrichment.crawl import Source
from lead_enrichment.extract import DirectoryExtractor
from lead_enrichment.inputs import read_domains, unique_domains


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_input(self):
        path = self.root / "batch.csv"
        path.write_text('\ufeffName, Domain\n"A,B",WWW.Example.com\nC,\n', encoding="utf8")
        other = self.root / "list.txt"
        other.write_text("# Batch\nexample.com. # duplicate\nbad\n")
        self.assertEqual(unique_domains(read_domains(path) + read_domains(other)),
                         ["WWW.Example.com", "bad"])
        path.write_text("Company\nExample")
        with self.assertRaises(ValueError):
            read_domains(path)

    def test_directory(self):
        page = Source("https://example.com/team", "Ada Park\nFounder\nhello@example.com sales@other.com")
        data, usage, _ = DirectoryExtractor().extract("example.com", [page])
        self.assertIsNone(usage)
        self.assertEqual([c.value for c in data.contact_points], ["hello@example.com"])
        self.assertEqual(data.leadership[0].evidence.quote, "Ada Park\nFounder")
        self.assertIsNone(data.company_overview)

    def test_interrupted_retry(self):
        from lead_enrichment.__main__ import failure, run_batch
        from lead_enrichment.reports import read_results, summary

        crawler = Mock()
        crawler.crawl.side_effect = [([], []), KeyboardInterrupt()]
        report = self.root / "results.json"
        domains = ["one.com", "two.com"]
        with self.assertRaises(KeyboardInterrupt):
            run_batch(domains, crawler, DirectoryExtractor(), checkpoint=report,
                      retries=[failure(d, []) for d in domains])
        rows = read_results(report)
        self.assertEqual([r.domain for r in rows], domains)
        self.assertIn("2 failed", summary(rows))
        report.write_text('[{"domain":"missing.com"}]')
        with self.assertRaises(ValueError):
            read_results(report)

    def test_completed_resume_builds_dashboard_without_provider(self):
        from unittest.mock import patch
        from lead_enrichment.__main__ import main
        from lead_enrichment.dashboard import SAMPLE

        target = self.root / "brief.html"
        with patch("sys.argv", ["lead_enrichment", "--resume", "-o", str(SAMPLE),
                                "--html", str(target)]):
            self.assertEqual(main(), 0)
        self.assertIn("postman.com", target.read_text(encoding="utf8"))
