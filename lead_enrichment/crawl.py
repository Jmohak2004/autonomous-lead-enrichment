"""Bounded, link-driven crawl of public company pages with Chromium."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

from playwright.sync_api import Browser, BrowserContext, Error, Page, Route, TimeoutError

from .models import Issue

BOT_NAME = "LeadEnrichment"
LABEL = re.compile(r"(?!-)[a-z0-9-]{1,63}(?<!-)$")
TOPICS = {
    "team": 10, "leadership": 10, "founders": 9, "about": 9, "about-us": 9,
    "company": 8, "contact": 8, "contact-us": 8, "support": 5, "pricing": 5,
    "customers": 3, "solutions": 3,
}
FALLBACK_PATHS = ("/about", "/team", "/company", "/contact", "/pricing")
CHALLENGES = re.compile(
    r"just a moment|attention required|access denied|request blocked|checking your browser|"
    r"verify you are human|security verification|robot check", re.I,
)
CLEAN_DOM = r"""
() => {
  const unique = new Set();
  const extra = [];
  for (const link of document.querySelectorAll("a[href]")) {
    if (!link.checkVisibility({visibilityProperty: true})) continue;
    const label = (link.innerText || link.getAttribute("aria-label") ||
      link.querySelector("img[alt]")?.alt || "").trim();
    const url = link.href;
    if (/^mailto:/i.test(url) || /^https:\/\/(?:[\w-]+\.)?linkedin\.com\/in\//i.test(url)) {
      extra.push([label, url.split("?")[0]].filter(Boolean).join(" — "));
    }
    unique.add(JSON.stringify([url, label.slice(0, 100)]));
    if (unique.size >= 1500) break;
  }
  const root = document.querySelector("main, [role=main], article") || document.body;
  const hidden = "script, style, svg, noscript, template, nav, iframe, " +
    "footer, [role=navigation], [role=banner], [role=contentinfo], [hidden], [aria-hidden=true]";
  // Read rendered text, then restore excluded nodes' inline styles.
  const excluded = [...root.querySelectorAll(hidden)];
  const styles = excluded.map(node => node.getAttribute("style"));
  excluded.forEach(node => node.style.setProperty("display", "none", "important"));
  let body;
  try {
    body = (root.innerText || "").slice(0, 48_000);
  } finally {
    excluded.forEach((node, i) => styles[i] === null
      ? node.removeAttribute("style") : node.setAttribute("style", styles[i]));
  }
  return {body, extra, links: [...unique].map(value => JSON.parse(value))};
}
"""


@dataclass(frozen=True)
class Source:
    url: str
    text: str


@dataclass
class PageContent:
    source: Source
    links: list[tuple[str, str]]


def normalize_domain(value: str) -> str:
    if len(value.strip()) > 254:
        raise ValueError("Expected a public company domain, not a URL or IP address")
    try:
        domain = value.strip().rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise ValueError("Invalid domain name") from exc
    domain = domain.removeprefix("www.")
    parts = domain.split(".")
    if (
        len(parts) < 2 or not all(LABEL.fullmatch(part) for part in parts)
        or not re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]+", parts[-1])
        or parts[-1] in {"localhost", "local", "internal", "test", "invalid"}
    ):
        raise ValueError("Expected a public company domain, not a URL or IP address")
    return domain


def first_party_url(raw: str, domain: str) -> str | None:
    try:
        parts = urlsplit(raw)
        host = parts.hostname or ""
        if (
            parts.scheme != "https" or parts.port or parts.username is not None
            or (host != domain and not host.endswith("." + domain))
        ):
            return None
    except ValueError:
        return None
    return urlunsplit(("https", host, parts.path.rstrip("/") or "/", "", ""))


def rank(url: str, label: str) -> int:
    segments = urlsplit(url).path.lower().strip("/").split("/")
    score = max((TOPICS.get(segment, 0) for segment in segments), default=0)
    if not score and label.lower().strip() in TOPICS:
        score = TOPICS[label.lower().strip()]
    if not score or set(segments) & {"blog", "events", "changelog", "careers", "docs"}:
        return 0
    return max(1, score * 4 - len(segments))


def clean_text(body: str, extra: list[str], limit: int = 4600) -> str:
    # Keep contact links even when the main text exceeds its budget.
    contacts = "\n".join(dict.fromkeys(extra))[:1000]
    lines = (re.sub(r"\s+", " ", line).strip() for line in body.splitlines())
    main = "\n".join(dict.fromkeys(line for line in lines if line))
    budget = limit - len(contacts) - 1
    if len(main) > budget:
        clipped = main[:budget]
        main = clipped.rsplit("\n", 1)[0] if "\n" in clipped else clipped
    return "\n".join(filter(None, (contacts, main)))


def route_public_pages(route: Route, domain: str) -> None:
    request = route.request
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        route.abort()
    elif request.resource_type in {"image", "font", "media"}:
        route.abort()
    elif request.is_navigation_request() and not first_party_url(request.url, domain):
        route.abort()
    else:
        route.continue_()


class Crawler:
    def __init__(
        self, browser: Browser, *, max_pages: int, timeout_ms: int,
        setup_routes: Callable[[BrowserContext], None] | None = None,
    ) -> None:
        self.browser = browser
        self.max_pages = max_pages
        self.timeout_ms = timeout_ms
        self.setup_routes = setup_routes

    def crawl(self, domain: str) -> tuple[list[Source], list[Issue]]:
        issues: list[Issue] = []
        sources: list[Source] = []
        context = self.browser.new_context(
            user_agent=f"{BOT_NAME}/1.0 (public company information)",
            service_workers="block",
            accept_downloads=False,
        )
        try:
            context.route("**/*", lambda route: route_public_pages(route, domain))
            if self.setup_routes:
                self.setup_routes(context)
            page = context.new_page()
            page.set_default_timeout(self.timeout_ms)
            page.set_default_navigation_timeout(self.timeout_ms)
            self._visit_pages(page, domain, sources, issues)
        finally:
            context.close()
        return sources, issues

    def _visit_pages(
        self, page: Page, domain: str, sources: list[Source], issues: list[Issue],
    ) -> None:
        root = f"https://{domain}/"
        queue = {root: 100, **{root.rstrip("/") + path: 1 for path in FALLBACK_PATHS}}
        seen: set[str] = set()
        used_text: set[str] = set()
        paused_hosts: set[str] = set()
        robots: dict[str, RobotFileParser] = {}
        attempts = 0
        while queue and attempts < self.max_pages:
            url = max(queue, key=queue.__getitem__)
            del queue[url]
            if url in seen or urlsplit(url).netloc in paused_hosts:
                continue
            seen.add(url)
            attempts += 1
            if not self._robots_allow(page, url, domain, robots):
                issues.append(Issue(url=url, code="robots_disallowed",
                                    detail="Robots rules unavailable or disallow this page"))
                continue
            try:
                content = self._read_page(page, url, domain)
            except PageFailure as exc:
                issues.append(Issue(url=url, code=exc.code, detail=str(exc)))
                if exc.code in {"blocked", "rate_limited"}:
                    paused_hosts.add(urlsplit(page.url).netloc or urlsplit(url).netloc)
                    if url == root and not exc.was_redirected:
                        return
                continue
            canonical = first_party_url(content.source.url, domain)
            if canonical is not None:
                seen.add(canonical)
            if content.source.text not in used_text:
                sources.append(content.source)
                used_text.add(content.source.text)
            for href, label in content.links:
                candidate = first_party_url(href, domain)
                if candidate and candidate not in seen and urlsplit(candidate).path != "/":
                    priority = rank(candidate, label)
                    if priority:
                        queue[candidate] = max(priority, queue.get(candidate, 0))

    def _robots_allow(
        self, page: Page, url: str, domain: str, cache: dict[str, RobotFileParser],
    ) -> bool:
        origin = urlsplit(url).netloc
        if origin not in cache:
            rules = RobotFileParser()
            try:
                self._read_robots(page, f"https://{origin}/robots.txt", domain, rules)
            except Error:
                rules.disallow_all = True
            cache[origin] = rules
        return cache[origin].can_fetch(BOT_NAME, url)

    def _read_robots(self, page: Page, url: str, domain: str, rules: RobotFileParser) -> None:
        for _ in range(3):
            response = page.request.get(url, timeout=min(5000, self.timeout_ms), max_redirects=0)
            try:
                if response.ok:
                    rules.parse(response.text()[:500_000].splitlines())
                    return
                if response.status in {404, 410}:
                    rules.allow_all = True
                    return
                location = response.headers.get("location")
                if not 300 <= response.status < 400 or not location:
                    break
                candidate = first_party_url(urljoin(url, location), domain)
                if not candidate:
                    break
                url = candidate
            finally:
                response.dispose()
        rules.disallow_all = True

    def _read_page(self, page: Page, url: str, domain: str) -> PageContent:
        try:
            response = page.goto(url, wait_until="domcontentloaded")
            status = response.status if response else 0
            redirected = bool(response and response.request.redirected_from)
            if not first_party_url(page.url, domain):
                raise PageFailure("off_site", "Navigation left the company domain")
            if status == 429:
                raise PageFailure("rate_limited", "HTTP 429; stopped requests to this host", redirected)
            if status in {401, 403, 451}:
                raise PageFailure("blocked", f"HTTP {status}; no bypass attempted", redirected)
            if not 200 <= status < 300:
                raise PageFailure("http_error", f"HTTP {status}")
            if CHALLENGES.search(page.title()):
                raise PageFailure("blocked", "Browser challenge; no bypass attempted", redirected)
            try:
                page.wait_for_function(
                    """() => {
                        const root = document.querySelector('main, [role=main], article') || document.body;
                        return (root?.innerText || '').trim().length >= 120;
                    }""",
                    timeout=min(self.timeout_ms, 4000),
                )
            except TimeoutError:
                pass  # A legitimately short page may still contain useful evidence.
            extracted = page.evaluate(CLEAN_DOM)
        except TimeoutError as exc:
            raise PageFailure("timeout", "Page did not load before the timeout") from exc
        except Error as exc:
            raise PageFailure("browser_error", "Chromium could not read the page") from exc
        if CHALLENGES.search(extracted["body"].strip()[:200]) and len(extracted["body"]) < 600:
            raise PageFailure("blocked", "Browser challenge; no bypass attempted", redirected)
        text = clean_text(extracted["body"], extracted["extra"])
        if not text:
            raise PageFailure("no_content", "No rendered text or contact links")
        return PageContent(Source(page.url, text), extracted["links"])


class PageFailure(Exception):
    def __init__(self, code: str, detail: str, was_redirected: bool = False) -> None:
        super().__init__(detail)
        self.code = code
        self.was_redirected = was_redirected
