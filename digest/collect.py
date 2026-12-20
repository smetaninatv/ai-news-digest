"""Collect candidate items for one digest day.

    python -m digest.collect                       # yesterday (London), 2-day lookback
    python -m digest.collect --date 2026-12-18 --days 3
    python -m digest.collect --update-state        # also mark emitted items as seen

Writes data/<date>.json (full) and data/<date>.md (compact list for Claude).
Only the standard library is used, so it runs anywhere Python 3.9+ runs.
"""
import argparse
import concurrent.futures as cf
import gzip
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, time as dtime, timedelta

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    from backports.zoneinfo import ZoneInfo  # type: ignore

from . import parsers
from .sources import SECTIONS, SOURCES, TALK_KEYWORDS

LONDON = ZoneInfo("Europe/London")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


# ---------------------------------------------------------------- fetching
def fetch(url, timeout=25, retries=3):
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA, "Accept-Language": "en-US,en;q=0.9",
                "Accept-Encoding": "gzip",
            })
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                charset = r.headers.get_content_charset() or "utf-8"
                return raw.decode(charset, errors="replace")
        except (urllib.error.URLError, OSError) as e:  # includes timeouts
            last = e
            if isinstance(e, urllib.error.HTTPError) and e.code in (403, 404, 410):
                break
            if attempt < retries:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError("fetch failed for %s: %s" % (url, last))


def parse_source(src, text):
    kind = src["kind"]
    if kind == "feed":
        return parsers.parse_feed(text, src["url"])
    if kind == "html_list":
        return parsers.parse_html_list(text, src["link_re"], src["base"])
    if kind == "releasebot":
        return parsers.parse_releasebot(text, src["url"])
    if kind == "hf_api":
        return parsers.parse_hf_api(text)
    if kind == "perplexity":
        return parsers.parse_perplexity(text)
    if kind == "aie_catalog":
        return parsers.parse_aie_catalog(text)
    if kind == "github_repos":
        return parsers.parse_github_repos(text)
    raise ValueError("unknown kind " + kind)


# ---------------------------------------------------------------- filtering
def window(day, days):
    """London-local [start, end) covering `days` days ending with `day`."""
    start = datetime.combine(day - timedelta(days=days - 1), dtime.min, LONDON)
    end = datetime.combine(day + timedelta(days=1), dtime.min, LONDON)
    return start, end


def matches_keywords(item, keywords):
    if not keywords:
        return True
    hay = " %s %s " % (item.get("title", ""), item.get("summary", ""))
    hay = re.sub(r"[^\w\-]+", " ", hay.lower())
    hay = " %s " % hay
    for k in keywords:
        k = k.lower()
        if k.strip() != k:  # padded keyword: whole-word match
            if k in hay:
                return True
        elif re.search(r"(?<![a-z])%s(?![a-z])" % re.escape(k), hay):
            return True
    return False


def norm_url(u):
    """Comparable form of a URL: no scheme/www, no tracking params, no trailing slash."""
    u = u.strip()
    if "?" in u and "news.google.com" not in u:
        base, _, rest = u.partition("?")
        query, hash_, frag = rest.partition("#")
        keep = [p for p in query.split("&") if p and not re.match(r"(utm_\w+|ref|fbclid|gclid)=", p)]
        u = base.rstrip("/") + ("?" + "&".join(keep) if keep else "") + (hash_ + frag)
    return re.sub(r"^https?://(www\.)?", "", u).rstrip("/").lower()


def norm_title(t):
    t = re.sub(r"\s+-\s+[^-]{2,40}$", "", t)  # drop " - Publisher" (Google News)
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def score_talk(slug):
    words = slug.split("-")
    return sum(TALK_KEYWORDS.get(w, 0) for w in set(words))


def select(src, items, start, end, seen):
    out = []
    for it in items:
        pub = it.get("published")
        if pub is None or not (start <= pub < end):
            continue
        if not matches_keywords(it, src.get("keywords")):
            continue
        if src.get("video") and "/shorts/" in it["url"]:
            continue  # Shorts are teasers, not something to watch and learn from
        if norm_url(it["url"]) in seen or norm_title(it["title"]) in seen:
            continue
        out.append(it)
    # Cap per London day, keeping the feed's own order (Google News ranks by
    # relevance), so a busy evening of minor stories cannot push out the big one.
    cap, per_day, kept = src.get("max_items", 40), {}, []
    for it in out:
        d = it["published"].astimezone(LONDON).date()
        if per_day.get(d, 0) < cap:
            per_day[d] = per_day.get(d, 0) + 1
            kept.append(it)
    kept.sort(key=lambda x: x["published"], reverse=True)
    return kept


def pick_talks(items, seen, n=5):
    fresh = [t for t in items if norm_url(t["url"]) not in seen]
    fresh.sort(key=lambda t: (-score_talk(t["slug"]), t["slug"]))
    return [t for t in fresh if score_talk(t["slug"]) > 0][:n]


# ---------------------------------------------------------------- state
def load_seen(path):
    if not os.path.exists(path):
        return {}
    with open(path) as f:
        return json.load(f)


def save_seen(path, seen, day, items, keep_days=45):
    for it in items:
        seen.setdefault(norm_url(it["url"]), day.isoformat())
        seen.setdefault(norm_title(it["title"]), day.isoformat())
    cutoff = (day - timedelta(days=keep_days)).isoformat()
    # Talk picks never expire, so the same evergreen talk is not repeated.
    seen = {k: v for k, v in seen.items() if v >= cutoff or k.startswith("youtube.com/watch")}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(seen, f, indent=0, sort_keys=True)


# ---------------------------------------------------------------- output
def to_markdown(result):
    lines = ["# Candidates for %s (window %s to %s, London)" % (
        result["date"], result["window"][0][:16], result["window"][1][:16]), ""]
    for sec in SECTIONS:
        items = [i for i in result["items"] if i["section"] == sec]
        lines.append("## %s (%d)" % (sec, len(items)))
        for i in items:
            vid = "🎥 " if i.get("video") else ""
            s = " — " + i["summary"][:160] if i["summary"] else ""
            lines.append("- %s[%s] %s | %s | %s%s" % (
                vid, i["published"][:16].replace("T", " "), i["title"], i["source"], i["url"], s))
        lines.append("")
    lines.append("## Evergreen talk picks (not dated news; use at most one)")
    for t in result["talk_picks"]:
        lines.append("- 🎥 %s | %s | %s" % (t["title"], t["url"], t["page"]))
    if result["errors"]:
        lines += ["", "## Sources that failed (check with WebFetch if needed)"]
        lines += ["- %s: %s" % (k, v) for k, v in result["errors"].items()]
    return "\n".join(lines) + "\n"


def collect(day, days=2, seen=None, sources=None, fetcher=fetch, workers=8):
    seen = seen or {}
    sources = sources or SOURCES
    start, end = window(day, days)
    results, errors, talks = [], {}, []

    def run(src):
        # Google News is asked for one day more than the window; dates are filtered after.
        return src, parse_source(src, fetcher(src["url"].replace("{days}", str(days + 1))))

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(run, s) for s in sources]
        for fut in cf.as_completed(futs):
            try:
                src, items = fut.result()
            except Exception as e:  # one broken source must not stop the digest
                src = sources[futs.index(fut)]
                errors[src["name"]] = str(e)[:200]
                continue
            if src["kind"] == "aie_catalog":
                talks = pick_talks(items, seen)
                continue
            if not items:
                errors[src["name"]] = "parsed 0 items (page layout may have changed)"
            for it in select(src, items, start, end, seen):
                if "news.google.com" in src["url"]:
                    it = dict(it, summary="")  # Google News summaries just repeat the title
                if src.get("title_prefix") and not it["title"].startswith(src["title_prefix"]):
                    it = dict(it, title=src["title_prefix"] + it["title"])
                rec = dict(it, section=src["section"], source=src["name"],
                           published=it["published"].astimezone(LONDON).isoformat())
                if src.get("video"):
                    rec["video"] = True
                results.append(rec)

    # Dedupe across sources by URL, then by title; keep the first-listed source.
    order = {s["name"]: n for n, s in enumerate(sources)}
    results.sort(key=lambda r: (order[r["source"]], r["published"]))
    uniq, keys = [], set()
    for r in results:
        k1, k2 = norm_url(r["url"]), norm_title(r["title"])
        if k1 in keys or k2 in keys:
            continue
        keys.update([k1, k2])
        uniq.append(r)
    uniq.sort(key=lambda r: (SECTIONS.index(r["section"]), order[r["source"]], r["published"]))
    return {
        "date": day.isoformat(),
        "window": [start.isoformat(), end.isoformat()],
        "generated_at": datetime.now(LONDON).isoformat(timespec="seconds"),
        "items": uniq,
        "talk_picks": [{k: t[k] for k in ("title", "url", "page")} for t in talks],
        "errors": dict(sorted(errors.items())),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--date", help="digest day YYYY-MM-DD (default: yesterday, London)")
    ap.add_argument("--days", type=int, default=2, help="lookback in days ending on --date (default 2)")
    ap.add_argument("--out", default=os.path.join(ROOT, "data"), help="output folder")
    ap.add_argument("--state", default=os.path.join(ROOT, "state", "seen.json"))
    ap.add_argument("--no-seen", action="store_true", help="ignore the seen list (fresh run)")
    ap.add_argument("--update-state", action="store_true", help="add emitted items to the seen list")
    a = ap.parse_args(argv)

    day = date.fromisoformat(a.date) if a.date else (datetime.now(LONDON).date() - timedelta(days=1))
    seen = {} if a.no_seen else load_seen(a.state)
    result = collect(day, a.days, seen)

    os.makedirs(a.out, exist_ok=True)
    base = os.path.join(a.out, day.isoformat())
    with open(base + ".json", "w") as f:
        json.dump(result, f, indent=1, ensure_ascii=False)
    with open(base + ".md", "w") as f:
        f.write(to_markdown(result))
    if a.update_state:
        save_seen(a.state, load_seen(a.state), day, result["items"] + result["talk_picks"])

    counts = {s: sum(1 for i in result["items"] if i["section"] == s) for s in SECTIONS}
    print("%s: %d items %s, %d talk picks, %d failed sources -> %s.md" % (
        day, len(result["items"]), counts, len(result["talk_picks"]), len(result["errors"]), base))
    for k, v in result["errors"].items():
        print("  failed: %s: %s" % (k, v), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
