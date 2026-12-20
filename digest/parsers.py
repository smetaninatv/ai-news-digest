"""Parsers that turn a fetched page or feed into a list of items.

Every parser returns dicts with: title, url, published (aware datetime or
None), summary. All of them are pure functions of the text, so tests can feed
them saved fixtures.
"""
import html
import json
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin

MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
DATE_TEXT_RE = re.compile(r"\b((?:%s)[a-z]*\.? \d{1,2}, \d{4})\b" % MONTHS)
ISO_DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2}(?:T[\d:\.]+(?:Z|[+\-]\d{2}:?\d{2})?)?)\b")


def clean_text(s, limit=300):
    """Strip tags and entities, collapse whitespace, cut to `limit` chars."""
    if not s:
        return ""
    s = re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", s, flags=re.S)
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r" ([.,;:!?)])", r"\1", s)
    if limit and len(s) > limit:
        s = s[: limit - 1].rsplit(" ", 1)[0] + "…"
    return s


def parse_date(s):
    """Parse RFC 822, ISO 8601 or 'Dec 17, 2026' text into an aware datetime (UTC if no zone)."""
    if not s:
        return None
    s = s.strip()
    try:
        d = parsedate_to_datetime(s)
        if d is not None:
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, IndexError):
        pass
    iso = s.replace("Z", "+00:00")
    m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:[T ](\d{2}:\d{2}(?::\d{2})?)(\.\d+)?([+\-]\d{2}:?\d{2})?)?", iso)
    if m:
        day, tm, _frac, tz = m.groups()
        txt = day + ("T" + (tm if tm.count(":") == 2 else tm + ":00") if tm else "T00:00:00")
        if tz:
            if ":" not in tz:
                tz = tz[:3] + ":" + tz[3:]
            txt += tz
        try:
            d = datetime.fromisoformat(txt)
            return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    m = DATE_TEXT_RE.search(s)
    if m:
        txt = m.group(1).replace(".", "")
        for fmt in ("%b %d, %Y", "%B %d, %Y"):
            try:
                return datetime.strptime(txt, fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
    return None


def _local(tag):
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def parse_feed(text, base_url=""):
    """RSS 2.0 or Atom feed -> items."""
    text = text.lstrip("\ufeff \n\r\t")
    root = ET.fromstring(text.encode("utf-8"))
    items = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        rec = {"title": "", "url": "", "published": None, "summary": ""}
        dates = {}
        for child in el:
            tag = _local(child.tag)
            txt = (child.text or "").strip()
            if tag == "title":
                rec["title"] = clean_text(txt, 200)
            elif tag == "link":
                href = child.get("href")
                rel = child.get("rel", "alternate")
                if href and rel == "alternate" and not rec["url"]:
                    rec["url"] = href
                elif txt and not rec["url"]:
                    rec["url"] = txt
            elif tag in ("pubDate", "published", "updated", "date", "issued"):
                dates.setdefault(tag, txt)
            elif tag in ("description", "summary") and not rec["summary"]:
                rec["summary"] = clean_text(txt)
            elif tag == "content" and not rec["summary"]:
                rec["summary"] = clean_text(txt)
            elif tag == "group":  # YouTube media:group
                for g in child:
                    if _local(g.tag) == "description" and not rec["summary"]:
                        rec["summary"] = clean_text(g.text or "")
        for key in ("pubDate", "published", "date", "issued", "updated"):
            if key in dates:
                rec["published"] = parse_date(dates[key])
                if rec["published"]:
                    break
        if rec["url"] and base_url:
            rec["url"] = urljoin(base_url, rec["url"])
        if rec["title"] and rec["url"]:
            items.append(rec)
    return items


def parse_html_list(text, link_re, base):
    """Listing page (news index) -> items.

    For each link whose path matches `link_re`, look at the HTML from that link
    up to the next matching link to another page, and take the first heading as
    the title, the first date as the publish date and the first paragraph as
    the summary. Works for Anthropic, Mistral and Thinking Machines indexes.
    """
    text = re.sub(r"<svg.*?</svg>", "", text, flags=re.S)
    text = re.sub(r"<img\b[^>]*>|\sstyle=\"[^\"]*\"|\s(?:srcset|srcSet)=\"[^\"]*\"", "", text)
    pat = re.compile(link_re)
    links = []
    # Attribute values may contain ">" (e.g. Tailwind classes), so match quoted values whole.
    for m in re.finditer(r'<a\b((?:[^>"\']|"[^"]*"|\'[^\']*\')*)>(.*?)</a>', text, re.S):
        hm = re.search(r'\bhref="([^"#?]+)', m.group(1))
        if not hm:
            continue
        path = re.sub(r"^https?://[^/]+", "", hm.group(1))
        # Card links wrap a heading; category or nav links do not.
        if pat.match(path) and re.search(r"<h[1-4]\b", m.group(2)):
            links.append((m.start(), path))
    seen = {}
    for i, (pos, path) in enumerate(links):
        end = len(text)
        for pos2, path2 in links[i + 1:]:
            if path2 != path:
                end = pos2
                break
        chunk = text[pos:min(end, pos + 15000)]
        title_m = re.search(r"<h[1-4][^>]*>(.*?)</h[1-4]>", chunk, re.S)
        if not title_m:
            continue
        title = clean_text(title_m.group(1), 200)
        # Stop where the card ends (</article> or </li>) or at the next
        # heading with a different title: anything after belongs to another card.
        endm = re.search(r"</(article|li)>", chunk[title_m.end():])
        if endm:
            chunk = chunk[: title_m.end() + endm.start()]
        for hm in re.finditer(r"<h[1-4][^>]*>(.*?)</h[1-4]>", chunk[title_m.end():], re.S):
            if clean_text(hm.group(1), 200) != title:
                chunk = chunk[: title_m.end() + hm.start()]
                break
        # A date inside a <time> element beats a date found in loose text,
        # which may belong to a neighbouring card.
        date, quality = None, 0
        tm = re.search(r"<time[^>]*>(.*?)</time>", chunk, re.S)
        if tm:
            attr = re.search(r'datetime="([^"]+)"', tm.group(0))
            date = parse_date(attr.group(1) if attr else clean_text(tm.group(1), 0))
            quality = 2 if date else 0
        if not date:
            dm = DATE_TEXT_RE.search(clean_text(chunk, 0))
            if dm:
                date, quality = parse_date(dm.group(1)), 1
        pm = re.search(r"<p[^>]*>(.*?)</p>", chunk[title_m.end():], re.S)
        summary = clean_text(pm.group(1)) if pm else ""
        if DATE_TEXT_RE.fullmatch(summary or "x"):
            summary = ""
        url = urljoin(base, path)
        prev = seen.get(url)
        if prev is None or quality > prev["_q"]:
            seen[url] = {"title": title, "url": url, "published": date, "summary": summary or (prev or {}).get("summary", ""), "_q": quality}
    for it in seen.values():
        it.pop("_q", None)
    # Category/landing links like /news/announcements get the title of the
    # next card; drop titles that already belong to a more specific URL.
    by_title = {}
    for it in seen.values():
        cur = by_title.get(it["title"])
        if cur is None or (it["published"] and not cur["published"]):
            by_title[it["title"]] = it
    return list(by_title.values())


_JS_STR = r'"((?:[^"\\]|\\.)*)"'


def _js_unescape(s):
    try:
        return json.loads('"%s"' % s)
    except ValueError:
        return s


def parse_releasebot(text, page_url="https://releasebot.io/updates/anthropic"):
    """Releasebot vendor page -> one item per release (embedded JS data)."""
    items = []
    starts = [m.start() for m in re.finditer(r'\{id:\d+,slug:"[^"]*",release_details:', text)]
    for i, st in enumerate(starts):
        chunk = text[st: starts[i + 1] if i + 1 < len(starts) else st + 20000]
        slug = re.search(r'slug:' + _JS_STR, chunk)
        name = re.search(r'release_name:' + _JS_STR, chunk)
        summ = re.search(r'release_summary:' + _JS_STR, chunk)
        created = re.search(r'created_at:"([^"]+)"', chunk)
        rdate = re.search(r'release_date:"([^"]+)"', chunk)
        prod = re.search(r'product:\{id:\d+,slug:"([^"]+)"(?:,vendor:\{[^}]*\})?,display_name:' + _JS_STR, chunk)
        deep = re.search(r'release_deep_source:' + _JS_STR, chunk)
        if not (slug and name):
            continue
        product = _js_unescape(prod.group(2)) if prod else ""
        rel_name = _js_unescape(name.group(1))
        title = rel_name if not product or product.lower() in rel_name.lower() else "%s %s" % (product, rel_name)
        pub = parse_date(created.group(1)) if created else None
        if not pub and rdate:
            pub = parse_date(rdate.group(1))
        url = _js_unescape(deep.group(1)) if deep else ""
        if not url.startswith("http"):
            url = "%s#%s" % (page_url, _js_unescape(slug.group(1)))
        items.append({
            "title": clean_text(title, 200),
            "url": url,
            "published": pub,
            "summary": clean_text(_js_unescape(summ.group(1))) if summ else "",
        })
    return items


def parse_hf_api(text):
    """huggingface.co/api/blog JSON -> items (includes partner posts the RSS feed misses)."""
    data = json.loads(text)
    items = []
    for b in data.get("allBlogs", []) + data.get("communityBlogPosts", []):
        url = b.get("url") or ("/blog/" + b.get("slug", ""))
        items.append({
            "title": clean_text(b.get("title", ""), 200),
            "url": urljoin("https://huggingface.co", url),
            "published": parse_date(b.get("publishedAt")),
            "summary": "",
        })
    return items


def parse_perplexity(text):
    """perplexity.ai/hub/blog (Sanity JSON in the page) -> items."""
    items = []
    pat = re.compile(r'"publishedAt":"([^"]+)","slug":"([^"]+)","summary":' + _JS_STR + r',"title":' + _JS_STR)
    for m in pat.finditer(text):
        items.append({
            "title": clean_text(_js_unescape(m.group(4)), 200),
            "url": "https://www.perplexity.ai/hub/blog/" + m.group(2),
            "published": parse_date(m.group(1)),
            "summary": clean_text(_js_unescape(m.group(3))),
        })
    uniq = {}
    for it in items:
        uniq.setdefault(it["url"], it)
    return list(uniq.values())


def parse_aie_catalog(text):
    """ai.engineer sitemap -> talk items (no publish date: these are evergreen picks)."""
    items = []
    for m in re.finditer(r"<loc>(https://ai\.engineer/talks/([\w\-]{11})-([\w\-]+))</loc>", text):
        url, vid, slug = m.groups()
        items.append({
            "title": slug.replace("-", " ").capitalize(),
            "url": "https://www.youtube.com/watch?v=" + vid,
            "page": url,
            "slug": slug,
            "published": None,
            "summary": "",
        })
    return items


def parse_github_repos(text):
    """api.github.com/orgs/<org>/repos JSON -> one item per new public repo (forks skipped)."""
    items = []
    for r in json.loads(text):
        if r.get("fork") or r.get("private"):
            continue
        desc = clean_text(r.get("description") or "")
        items.append({
            "title": "New open-source repo: %s" % r.get("full_name", r.get("name", "")),
            "url": r.get("html_url", ""),
            "published": parse_date(r.get("created_at")),
            "summary": desc,
        })
    return items
