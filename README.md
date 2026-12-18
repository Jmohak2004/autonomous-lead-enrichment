# Autonomous Lead Enrichment

A Python CLI that turns company domains into evidence-backed lead records. It uses Playwright to render public pages and an LLM to extract the company overview, ideal customer profile (ICP), public contact emails, and key leadership. It records missing information instead of guessing.

## Quick start

Use Python 3.11 or newer.

```sh
python -m venv .venv
source .venv/bin/activate             # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m playwright install chromium
```

On Linux, use `python -m playwright install --with-deps chromium` if system libraries are missing. To use an already installed Google Chrome instead, pass `--browser-channel chrome`.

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

The checked-in [sample output](sample_output.json) comes from live crawls of the three assignment targets. Website content changes, so a new run may produce different findings.

## Tests and deployment

```sh
python -m unittest discover -s tests -v
```

The automated tests run a real headless browser against controlled fixtures, validate evidence and schema behavior, and exercise HTTP/LLM failure handling without a model key. [GitHub Actions](.github/workflows/tests.yml) runs them on pushes and pull requests. To deploy the CLI to another machine or a batch runner, clone this repository, follow the quick start, and run the same command there. No public server is required for this assignment.

The crawler targets public, relevant first-party pages rather than mirroring an entire site. It does not scrape LinkedIn, solve CAPTCHAs, authenticate to sites, or guess missing contacts.
