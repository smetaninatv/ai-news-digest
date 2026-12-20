# ai-news-digest

A daily AI news digest email, built to use as few tokens as possible.

Scripts fetch the sources (RSS/Atom feeds, a few news index pages, Google News
searches), keep only items from the digest day and drop anything an earlier
digest already covered. Claude then reads one compact Markdown list instead of
browsing three dozen sites, picks the best items and writes the email.

![Architecture: public sources feed a GitHub Action that fetches, parses, filters, dedupes and commits data/D.md; a Claude scheduled task pulls it at 09:46, chooses items and sends the email through Gmail only if there is at least one item](docs/architecture.png)

The full page, with the daily timeline and the rules the system keeps, is
[`docs/architecture.html`](docs/architecture.html) (open it in a browser).

The Action and the scheduled task both run without your laptop. If the Action
has not run, the scheduled task runs the collector itself.

## Sections and sources

| Section | Sources |
|---|---|
| Anthropic | anthropic.com/news and /engineering, Releasebot (all Anthropic release notes), Claude Code GitHub releases, new repos in the anthropics GitHub org, Anthropic YouTube, Google News |
| AWS | AWS News Blog, AWS ML Blog, AWS What's New (AI keywords only), Google News |
| Microsoft | Microsoft Foundry blog, Microsoft Source (AI only), GitHub Blog and Changelog (Copilot/AI only), Microsoft Developer YouTube, Google News |
| Dev & architecture | Hugging Face blog (incl. partner posts), LangChain, Latent Space, Perplexity blog, Hamel Husain (evals), YouTube (AI Engineer, Nate Herk, IndyDevDan, Cole Medin, AI Jason, LangChain), evergreen AI Engineer talk picks, Google News (coding agents, evals) |
| Other AI news | The Neuron, Google AI and Developers blogs, OpenAI, Mistral, Thinking Machines, Google News |

The list lives in [`digest/sources.py`](digest/sources.py). Add a feed with
`kind="feed"`; a news index page without a feed with `kind="html_list"` and a
`link_re` for its article links.

## Run it

Python 3.9+, standard library only.

```bash
python3 -m digest.collect                        # yesterday (London), 2-day lookback
python3 -m digest.collect --date 2026-12-18 --days 3 --no-seen
```

Output: `data/<date>.md` (what Claude reads) and `data/<date>.json`.
`--update-state` adds the emitted items to `state/seen.json` so they are not
sent again; the Action does this, manual runs normally don't.

## Tests

```bash
python3 -m unittest discover -s tests -t .                 # offline unit tests
LIVE=1 python3 -m unittest tests.test_live_dec18 -v        # live check vs the real sites
```

The live test checks that a run for 18 Dec 2026 finds the ten items of the
first hand-made digest. It depends on those pages still listing them, so it
is a regression check for the parsers, not part of CI.
[`examples/2026-12-18.md`](examples/2026-12-18.md) is that run's output.

## Scheduled task

The prompt is in [`ROUTINE.md`](ROUTINE.md).
