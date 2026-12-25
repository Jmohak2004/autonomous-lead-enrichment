# Trace · Autonomous Lead Enrichment

Trace turns public company pages into a reviewable shortlist. Inspect the source passage behind each finding, see what is missing and export the companies you want to research further.

**Open [demo.html](demo.html) locally** after cloning or downloading the file. It contains a saved snapshot of Postman, Supabase and Vapi. No installation, API key or network connection is needed to review the snapshot. External citations open online. See the [90-second presentation guide](PITCH.md).

## Review a report

Use **Open JSON** to replace the snapshot with a CLI report. Search includes people, inboxes, domains, source URLs and quotes. Sort by coverage, select a company and expand **View evidence**. Arrow keys, Home and End work in the company list. Summary cards describe the whole batch.

Click **Shortlist** on each pick, choose **Shortlist** in the filter and clear search to export all picks. CSV and JSON export the visible rows in display order. JSON keeps the full evidence. **Print profile** includes the selected company's citations. Picks clear on reload or report replacement. Files stay in the browser during review. Shared HTML and JSON contain the underlying records, including contact data.

Rebuild a portable report with Python 3.11+ using only the standard library.

```sh
python -m lead_enrichment.dashboard
python -m lead_enrichment.dashboard output.json -o review.html
```

## Live enrichment

Use Python 3.11 or newer.

```sh
python -m venv .venv
source .venv/bin/activate             # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
```

On Linux, use `python -m playwright install --with-deps chromium` if system libraries are missing. To use an already installed Google Chrome instead, pass `--browser-channel chrome`.

**Without a model**, scan public pages for literal role inboxes and explicit founder or executive cards. This mode leaves summaries and audiences blank, so successful results are partial. A live crawl requires internet access.

```sh
python -m lead_enrichment postman.com --provider directory --html dashboard.html
```

**Batch workflow** accepts a UTF-8 list with one domain per line and optional # comments, or a CSV with a domain column. Combine files with positional domains. Equivalent domain spellings are processed once.

```sh
python -m lead_enrichment -i examples/companies.csv --provider directory --checkpoint -o output.json --html dashboard.html
python -m lead_enrichment -i examples/companies.csv --provider directory --resume --checkpoint -o output.json --html dashboard.html
```

Checkpoints replace the JSON after each company. Resume retains complete and partial rows and retries failures. Pass the original input again to include companies never reached. Use a new output path for a fresh run or a provider change. HTML is generated at completion. Use trusted public domains and review quotes before acting on any finding.

**Local inference with Ollama (no API key):** install [Ollama](https://ollama.com/download) and start it (`ollama serve` if it is not already running).

```sh
ollama pull qwen2.5:7b
python -m lead_enrichment postman.com supabase.com vapi.ai --provider ollama -o output.json
```

**Hosted inference with OpenAI:** copy `.env.example` to `.env` and set `OPENAI_API_KEY`. Shell variables take precedence over `.env`.

```sh
cp .env.example .env
# Set OPENAI_API_KEY in .env before running:
python -m lead_enrichment postman.com supabase.com vapi.ai --provider openai -o output.json
```

`--model` overrides the provider default. `--max-pages 8` increases the per-company page budget; `--timeout-ms 15000` sets the per-page navigation timeout. Domains are positional arguments so the same CLI accepts one company or a batch.

## How it works

1. **Discover and render.** The crawler starts at the homepage and ranks first-party links to team, company, contact, support, pricing, and related pages. It updates the queue as links are discovered and tries conventional paths when no suitable links are found. Chromium handles JavaScript; the crawler waits briefly for substantial rendered text rather than waiting for background network traffic to stop.
2. **Prepare evidence.** Scripts, styles, navigation, hidden text, and other boilerplate are removed. Visible mailto and LinkedIn profile links are collected separately so they don't disappear with the surrounding footer or navigation. Duplicate lines and duplicate page text are discarded. Each page is clipped, then the available pages share an 18,000-character context budget so that contact and leadership pages are not crowded out by homepages.
3. **Extract and verify.** Both backends receive strict Pydantic-derived schemas and cite numbered passages. Ollama handles the product profile separately from the contact and leadership directory. Valid IDs resolve to original URLs and verbatim text; unknown IDs are rejected. Emails and leadership names/titles must appear in their cited passages. Leadership is checked against first-party role and page signals. Literal-match fallbacks preserve published first-party role inboxes and explicit founder cards the model missed. LinkedIn profiles must be published on the page and tied to the named leader. Citation checks prevent fabricated references but do not prove every summary or ICP interpretation is correct.
4. **Report.** Each domain returns a record. The crawler records HTTP errors, timeouts, robots restrictions, and challenges rather than bypassing them. OpenAI transient errors use the SDK’s bounded retries. A failed company does not prevent the rest of the batch from running. The final report is written atomically.

## Reading the JSON

| Field | Meaning |
| --- | --- |
| `status` | `ok`: overview, ICP, a contact and a leader; `partial`: at least one supported finding with some fields missing; `failed`: no supported findings. |
| `intelligence` | Two-sentence company overview; audience; public email addresses; leadership names, titles and LinkedIn URLs (when linked to the person). Claims include a URL and quote. Unknown scalar fields are `null`; unknown lists are empty. |
| `data_confidence_score` | Evidence coverage, not a calibrated probability: overview 0.35, ICP 0.25, a contact 0.15, a leader 0.20, and a verified LinkedIn link 0.05. |
| `source_urls` / `issues` | Usable crawled pages and page/model/evidence errors, respectively. |
| `usage` | Provider model identifier and token counts. Estimated API cost uses standard GPT‑4.1 mini rates when applicable; other models and local inference report `null` rather than guessing. |

Exit code `0` means at least one company produced structured output; `1` means every company failed; `2` indicates a setup or output error. Inspect individual statuses to distinguish complete and partial findings.

The checked-in [sample output](sample_output.json) comes from live crawls of the three demo companies. Website content changes, so a new run may produce different findings.

## Tests and deployment

```sh
python -m unittest discover -s tests -v
```

The automated tests run a real headless browser against controlled fixtures, validate evidence and schema behavior, and exercise HTTP/LLM failure handling without a model key. [GitHub Actions](.github/workflows/tests.yml) runs them on pushes and pull requests. To deploy the CLI to another machine or a batch runner, clone this repository, follow the quick start, and run the same command there. No public server is required for the dashboard.

The crawler targets public, relevant first-party pages rather than mirroring an entire site. It does not scrape LinkedIn, solve CAPTCHAs, authenticate to sites, or guess missing contacts.
