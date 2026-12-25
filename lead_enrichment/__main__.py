"""Command-line entry point for a batch of company domains."""

import argparse
import csv
import logging
import os
from collections.abc import Sequence
from contextlib import ExitStack
from pathlib import Path
from typing import Literal

import httpx
from dotenv import load_dotenv
from openai import OpenAI
from playwright.sync_api import Error, sync_playwright
from pydantic import ValidationError

from .crawl import Crawler, normalize_domain
from .dashboard import build
from .extract import DirectoryExtractor, ExtractionFailure, LeadExtractor, OllamaExtractor, OpenAIExtractor, score
from .inputs import read_domains, unique_domains
from .reports import read_results, summary, write_results
from .models import Issue, Result

LOG = logging.getLogger("lead_enrichment")


def failure(domain: str, issues: list[Issue], urls: list[str] | None = None) -> Result:
    return Result(domain=domain, status="failed", intelligence=None, data_confidence_score=0.0,
                  source_urls=urls or [], issues=issues, usage=None)


def run_batch(domains: Sequence[str], crawler: Crawler, extractor: LeadExtractor,
              *, checkpoint: Path | None = None, previous: Sequence[Result] = (),
              retries: Sequence[Result] = ()) -> list[Result]:
    results = list(previous)
    outstanding = {row.domain: row for row in retries}

    def record(row: Result) -> None:
        results.append(row)
        outstanding.pop(row.domain, None)
        if checkpoint:
            write_results(checkpoint, [*results, *outstanding.values()])

    for raw_domain in domains:
        LOG.info("Processing %s", raw_domain)
        try:
            domain = normalize_domain(raw_domain)
        except ValueError as exc:
            record(failure(raw_domain, [Issue(url=None, code="invalid_domain", detail=str(exc))]))
            continue

        sources, issues = [], []
        try:
            sources, issues = crawler.crawl(domain)
            if not sources:
                raise ExtractionFailure("no_sources", "No usable public pages were retrieved")
            data, usage, verification_issues = extractor.extract(domain, sources)
            issues.extend(verification_issues)
            confidence = score(data)
            completeness = all((data.company_overview, data.target_audience,
                                data.contact_points, data.leadership))
            status: Literal["ok", "partial", "failed"] = "ok" if completeness else "partial"
            if confidence == 0:
                issues.append(Issue(url=None, code="no_verified_claims",
                                    detail="Extraction produced no claims with verifiable evidence"))
                status = "failed"
            result = Result(domain=domain, status=status,
                            intelligence=data, data_confidence_score=confidence,
                            source_urls=[source.url for source in sources], issues=issues, usage=usage)
        except (Error, ExtractionFailure, ValidationError) as exc:
            code = exc.code if isinstance(exc, ExtractionFailure) else type(exc).__name__
            detail = str(exc) if isinstance(exc, ExtractionFailure) else type(exc).__name__
            issues.append(Issue(url=None, code=code, detail=detail))
            result = failure(domain, issues, [source.url for source in sources])

        record(result)
        LOG.info("%s: %s, %d sources, confidence %.2f", domain, result.status,
                 len(result.source_urls), result.data_confidence_score)
        if result.usage:
            usage = result.usage
            estimate = "n/a" if usage.estimated_cost_usd is None else f"${usage.estimated_cost_usd:.6f}"
            LOG.info("%s: %d input / %d output tokens; estimated USD %s", domain,
                     usage.input_tokens, usage.output_tokens, estimate)
        if result.status == "failed":
            LOG.warning("%s: %s", domain, result.issues[-1].detail)
    return results


def main() -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("domains", nargs="*", help="Company domains (without https://)")
    parser.add_argument("-i", "--input", type=Path, help="Text list or CSV with a domain column")
    parser.add_argument("-o", "--output", type=Path, default=Path("output.json"))
    parser.add_argument("--html", type=Path, help="Also generate a portable dashboard")
    parser.add_argument("--resume", action="store_true",
                        help="Reuse successful output rows and retry failures")
    parser.add_argument("--checkpoint", action="store_true", help="Save after each company")
    parser.add_argument("--max-pages", type=int, choices=range(1, 11), default=6,
                        metavar="1–10", help="Maximum page attempts per company (default: 6)")
    parser.add_argument("--timeout-ms", type=int, default=12_000, help="Page navigation timeout")
    parser.add_argument("--provider", choices=["openai", "ollama", "directory"], default="openai")
    parser.add_argument("--model", help="Override the selected provider's default model")
    parser.add_argument("--browser-channel", choices=["chromium", "chrome", "msedge"],
                        help="Use an installed browser channel instead of bundled Chromium")
    args = parser.parse_args()
    if args.html:
        reserved = [path.resolve() for path in (args.input, args.output) if path]
        if args.html.suffix.lower() != ".html" or args.html.resolve() in reserved:
            parser.error("--html needs a separate .html destination")
    if args.input:
        try:
            if args.input.resolve() == args.output.resolve():
                parser.error("Input and output must be different files")
            args.domains.extend(read_domains(args.input))
        except (OSError, ValueError, csv.Error) as exc:
            parser.error(str(exc))
    saved, retries = [], []
    if args.resume:
        try:
            for row in read_results(args.output):
                if row.status == "failed":
                    retries.append(row)
                else:
                    saved.append(row)
        except (OSError, ValueError) as exc:
            parser.error(str(exc))
    args.domains = [row.domain for row in retries] + args.domains
    if not args.domains and not saved:
        parser.error("Provide domains or --input")
    if args.timeout_ms <= 0:
        parser.error("--timeout-ms must be positive")
    completed = [row.domain for row in saved]
    pending = unique_domains(completed + args.domains)[len(unique_domains(completed)):]
    if not pending:
        if args.html:
            try:
                build(args.output, args.html)
            except (ValueError, OSError) as exc:
                parser.error(str(exc))
        print("All companies already processed")
        return 0
    if args.provider == "openai" and not os.getenv("OPENAI_API_KEY"):
        parser.error("Set OPENAI_API_KEY in the environment or .env")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        with ExitStack() as stack:
            extractor: LeadExtractor
            if args.provider == "directory":
                extractor = DirectoryExtractor()
            elif args.provider == "openai":
                client = stack.enter_context(OpenAI(timeout=45.0, max_retries=2))
                extractor = OpenAIExtractor(client, args.model or os.getenv("OPENAI_MODEL", "gpt-4.1-mini"))
            else:
                ollama = stack.enter_context(httpx.Client(base_url="http://127.0.0.1:11434", timeout=240))
                extractor = OllamaExtractor(ollama, args.model or "qwen2.5:7b")
            playwright = stack.enter_context(sync_playwright())
            browser = playwright.chromium.launch(headless=True, channel=args.browser_channel)
            try:
                crawler = Crawler(browser, max_pages=args.max_pages, timeout_ms=args.timeout_ms)
                results = run_batch(pending, crawler, extractor, previous=saved, retries=retries,
                                    checkpoint=args.output if args.checkpoint else None)
            finally:
                browser.close()
        write_results(args.output, results)
        if args.html:
            build(args.output, args.html)
    except (Error, OSError, ValueError) as exc:
        LOG.error("Could not complete batch: %s", exc)
        return 2

    LOG.info("%s", summary(results))
    LOG.info("Wrote %d records to %s", len(results), args.output)
    return 0 if any(result.status != "failed" for result in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
