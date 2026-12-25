# Trace in 90 seconds

Before presenting, open `demo.html` locally in a browser. Reset with a reload. Leave the network off for a reproducible walkthrough. Tell judges these are saved crawl results.

| Time | Action and talking point |
| --- | --- |
| 0–15 s | Show the batch. “A spreadsheet can tell me who to contact. I also need to know where that information came from. Here are three companies and 18 collected pages.” |
| 15–35 s | Open Postman's coverage breakdown. “This record has 75 of 100 available points. We have no supported target audience, which costs 25 points. This score measures completeness.” |
| 35–55 s | Search for Abhijit Kane. Scroll to Leadership and expand his evidence. Read the passage. Point out that a reviewer can question whether a quote supports the entire title. |
| 55–75 s | Shortlist Postman. Clear search, select Vapi and shortlist it. Filter to Shortlist. Export CSV for a spreadsheet or JSON for the evidence trail. |
| 75–90 s | “The crawler prioritizes relevant company pages. A model proposes claims against numbered excerpts. Code checks references and literal details. A reviewer makes the final call.” |

## If a judge asks for a live run

After the README setup, run the command below with a trusted public domain. Open the resulting HTML even if the record failed. Expand the issues to explain what happened. Keep the saved demo available if the network is slow.

```sh
python -m lead_enrichment postman.com --provider directory --max-pages 3 -o live.json --html live.html
```

Directory mode needs no model. Ollama or OpenAI can add summaries and audience analysis. Website content changes and a supported quote can still be interpreted incorrectly. The demo measures coverage on three records. It does not establish accuracy, conversion rate or time saved.
