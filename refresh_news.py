#!/usr/bin/env python3
"""Fetch current Google News RSS headlines and select them.

With TYPESAFE_API_KEY set, TypeSafe Jev decides which headlines to keep.
Without it, a simple keyword filter is used so the site still gets news.
"""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import quote_plus, urlparse
from urllib.request import Request, urlopen
import html
import json
import os
import random
import re
import time
import xml.etree.ElementTree as ET

# Tourism news comes from turizmlog.com (see fetch_turizmlog); it has no RSS feed.
# All feeds use the Turkish Google News edition so every headline is in Turkish.
# "global" = world news reported in Turkish; "turkey" = news about Türkiye.
FEEDS = [
    ("global", "Yapay zekâ", 'yapay zeka (ABD OR Çin OR Avrupa OR küresel OR Nvidia OR OpenAI OR Google) -Türkiye'),
    ("global", "Ekonomi", '(Fed OR ECB OR "küresel piyasalar" OR "dünya ekonomisi" OR "ABD ekonomisi" OR "Avrupa ekonomisi" OR petrol fiyatları) -Türkiye'),
    ("turkey", "Yapay zekâ", 'Türkiye yapay zeka veri merkezi çip teknoloji'),
    ("turkey", "Ekonomi", 'Türkiye ekonomi piyasa enerji yatırım şirketler'),
]
LOCALE = ("tr", "TR", "TR:tr")
PER_CATEGORY_DAY = 2  # per scope, local day and category -> up to 6 per day

API_URL = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-latest"

def clean(s):
    return " ".join((s or "").split())

TURIZMLOG = "https://www.turizmlog.com"
TURIZMLOG_MAX = 40
TURIZMLOG_BUDGET_SECONDS = 120  # cap article fetches so a slow site cannot eat the whole job
# Headlines mentioning these go to the "Dünya" view; the rest to "Türkiye".
WORLD_WORDS = ("dünya", "küresel", "avrupa", "abd", "amerika", "almanya", "ingiltere", "rusya", "çin", "japonya",
               "fransa", "paris", "italya", "ispanya", "yunanistan", "dubai", "birleşik arap", "suudi", "mısır",
               "londra", "new york", "uluslararası", "unwto", "iata")
TR_WORDS = ("türkiye", "türk", "antalya", "istanbul", "izmir", "bodrum", "muğla", "kapadokya", "ankara", "tursab",
            "türsab", "tüketim", "tga", "kültür ve turizm bakan")
# Short names that are prefixes of unrelated words. "çin" must not match "için" or "çini";
# "abd" must not match "Abdullah". Apostrophe suffixes ("ABD'li", "Çin'den") still match,
# as do Çinli and its case/plural forms (Çinlilerin, Çinlilerden, Çinliye).
_CIN_INFLECTION = (
    r"l[iı](?:"
    r"ler(?:i|in|e|de|den|le)?"
    r"|lar(?:ı|ın|a|da|dan|la)?"
    r"|yi|ye|yı|ya|nin|nın|de|da|den|dan|yle|yla|si|sı"
    r")?"
)
STRICT_END = {
    "abd": r"(?:['’]\w*)?(?!\w)",
    "çin": rf"(?:['’]\w*|{_CIN_INFLECTION})?(?!\w)",
}
RETRY_STATUSES = {429, 500, 502, 503, 504}
GOOGLE_HEADERS = {"User-Agent": "AkisNews/1.0 (public RSS reader)", "Accept": "application/rss+xml, application/xml, text/xml, */*"}
PAGE_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AkisNews/1.0; public news reader)"}

def _retry_delay(attempt, exc):
    """Seconds to wait. Honor a numeric Retry-After, otherwise exponential backoff with jitter."""
    headers = getattr(exc, "headers", None)
    raw = headers.get("Retry-After") if headers is not None and hasattr(headers, "get") else None
    try:
        header = float(raw)
    except (TypeError, ValueError):
        header = None
    if header is not None and header > 0:
        return min(header, 20)
    return min(20, 2 ** attempt) + random.uniform(0, 0.4)

def _read(url, timeout, attempts=4, headers=None, opener=urlopen, sleep=time.sleep):
    """GET url. Retry rate limits and transient network errors; other HTTP errors raise immediately."""
    headers = headers or GOOGLE_HEADERS
    last = None
    for attempt in range(attempts):
        req = Request(url, headers=headers)
        try:
            with opener(req, timeout=timeout) as response:
                return response.read()
        except HTTPError as e:
            last = e
            try:
                e.close()
            except Exception:
                pass
            if e.code not in RETRY_STATUSES or attempt + 1 == attempts:
                raise
            delay = _retry_delay(attempt, e)
            print(f"HTTP {e.code} from {urlparse(url).hostname}; retrying in {delay:.1f}s ({attempt + 1}/{attempts - 1})")
            sleep(delay)
        except (URLError, TimeoutError, ConnectionError) as e:
            last = e
            if attempt + 1 == attempts:
                raise
            delay = _retry_delay(attempt, e)
            print(f"Network error from {urlparse(url).hostname}: {e}; retrying in {delay:.1f}s ({attempt + 1}/{attempts - 1})")
            sleep(delay)
    raise last

def _get(url, timeout=20, attempts=3):
    return _read(url, timeout=timeout, attempts=attempts, headers=PAGE_HEADERS).decode("utf-8", "replace")

def load_dotenv(path):
    """Load KEY=VALUE lines into the environment. Existing variables win; blank values are ignored."""
    try:
        fh = open(path, encoding="utf-8")
    except FileNotFoundError:
        return
    with fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and val and key not in os.environ:
                os.environ[key] = val

def _meta(page, prop):
    for pattern in (rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]*content=["\']([^"\']*)',
                    rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name)=["\']{re.escape(prop)}["\']'):
        m = re.search(pattern, page, re.I)
        if m:
            return clean(html.unescape(m.group(1)))
    return ""

def fold_tr(text):
    """Lowercase for matching. Map İ and I to i first so İstanbul and İçin do not split under casefold."""
    return (text or "").replace("İ", "i").replace("I", "i").casefold()

def _has_word(text, words):
    # Match at a word start so "çin" never matches "için", while "Türklerin" and "Almanya'da" still match.
    def found(w):
        end = STRICT_END.get(w, "")
        return re.search(rf"(?<!\w){re.escape(w)}{end}", text)
    return any(found(w) for w in words)

def turizmlog_scope(title):
    t = fold_tr(title)
    if _has_word(t, TR_WORDS):
        return "turkey"
    if _has_word(t, WORLD_WORDS):
        return "global"
    return "turkey"

def parse_stamp(stamp):
    """Parse an ISO time. Keep an explicit Z/offset; trim extra fraction digits such as .0000000."""
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?)(\.\d+)?(Z|[+-]\d{2}:?\d{2})?", (stamp or "").strip())
    if not m:
        raise ValueError(stamp)
    base, frac, tz = m.groups()
    frac = (frac or "")[:7]  # '.' plus at most 6 digits
    if tz == "Z":
        tz = "+00:00"
    elif tz and ":" not in tz:
        tz = tz[:3] + ":" + tz[3:]
    else:
        tz = tz or ""
    return datetime.fromisoformat(base + frac + tz)

def fetch_turizmlog(now, first_day, istanbul):
    """Read recent tourism articles from turizmlog.com. Never fails the whole run."""
    try:
        home = _get(TURIZMLOG + "/")
    except Exception as e:  # network/site problem: keep the other news
        print(f"turizmlog.com could not be read: {e}")
        return []
    paths = []
    for m in re.finditer(r'href=["\'](?:https?://(?:www\.)?turizmlog\.com)?(/haber/[a-z0-9-]+)["\']', home, re.I):
        if m.group(1) not in paths:
            paths.append(m.group(1))
    out = []
    deadline = time.monotonic() + TURIZMLOG_BUDGET_SECONDS
    for path in paths[:TURIZMLOG_MAX]:
        remaining = deadline - time.monotonic()
        if remaining <= 1:
            print("turizmlog.com: time budget used up, keeping what was read so far")
            break
        url = TURIZMLOG + path
        try:
            page = _get(url, timeout=min(10, remaining), attempts=2)
        except Exception as e:
            print(f"Skipped {url}: {e}")
            continue
        title = _meta(page, "og:title")
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.I | re.S)
        if h1:
            title = clean(html.unescape(re.sub(r"<[^>]+>", " ", h1.group(1)))) or title
        stamp = _meta(page, "article:published_time")
        if not title or not stamp:
            continue
        try:
            published = parse_stamp(stamp)
        except ValueError:
            continue
        if published.tzinfo is None:
            published = published.replace(tzinfo=istanbul)  # site shows Istanbul time
        published = published.astimezone(timezone.utc)
        local_day = published.astimezone(istanbul).date()
        if local_day < first_day or published > now + timedelta(minutes=10):
            continue
        out.append({
            "title": title,
            "url": url,
            "source": "Turizmlog",
            "published_at": published.isoformat().replace("+00:00", "Z"),
            "scope": turizmlog_scope(title),
            "categories": ["Turizm"],
        })
    print(f"turizmlog.com: {len(out)} recent articles")
    return out

def fetch_candidates(now):
    istanbul = timezone(timedelta(hours=3))
    local_today = now.astimezone(istanbul).date()
    first_day = local_today - timedelta(days=6)
    items = {}
    for scope, category, query in FEEDS:
        locale = LOCALE
        q = quote_plus(f"{query} when:7d")
        url = f"https://news.google.com/rss/search?q={q}&hl={locale[0]}&gl={locale[1]}&ceid={locale[2]}"
        try:
            root = ET.fromstring(_read(url, timeout=25, attempts=4, headers=GOOGLE_HEADERS))
        except (HTTPError, URLError, TimeoutError, ET.ParseError, ConnectionError) as e:
            raise RuntimeError(f"Google News feed could not be read ({scope}, {category}): {e}") from e
        time.sleep(1)
        for node in root.findall("./channel/item"):
            title = clean(node.findtext("title"))
            link = clean(node.findtext("link"))
            source = clean(node.findtext("source")) or "Google News RSS"
            pub = node.findtext("pubDate")
            if not title or not link or not pub:
                continue
            parsed_link = urlparse(link)
            if parsed_link.scheme != "https" or parsed_link.hostname != "news.google.com":
                continue
            try:
                published = parsedate_to_datetime(pub)
                if published.tzinfo is None:
                    published = published.replace(tzinfo=timezone.utc)
                published = published.astimezone(timezone.utc)
            except (TypeError, ValueError, OverflowError):
                continue
            local_day = published.astimezone(istanbul).date()
            if local_day < first_day or local_day > local_today or published > now + timedelta(minutes=10):
                continue
            key = title.casefold()
            article = items.setdefault(key, {
                "title": title,
                "url": link,
                "source": source,
                "published_at": published.isoformat().replace("+00:00", "Z"),
                "scope": scope,
                "categories": [],
            })
            if category not in article["categories"]:
                article["categories"].append(category)
    for a in fetch_turizmlog(now, first_day, istanbul):
        items.setdefault((a["scope"], a["title"].casefold()), a)
    # Keep the newest PER_CATEGORY_DAY candidates per scope, local day and category,
    # so tourism is not crowded out by economy headlines.
    articles = sorted(items.values(), key=lambda x: x["published_at"], reverse=True)
    selected = []
    per_day = {}
    for a in articles:
        local_day = datetime.fromisoformat(a["published_at"].replace("Z", "+00:00")).astimezone(istanbul).date().isoformat()
        key = (a["scope"], local_day, a["categories"][0])
        if per_day.get(key, 0) >= PER_CATEGORY_DAY:
            continue
        per_day[key] = per_day.get(key, 0) + 1
        a["id"] = f"n{len(selected)}"
        selected.append(a)
    return selected

class MissingKey(RuntimeError):
    pass

# Simple fallback filter used only when TYPESAFE_API_KEY is not configured.
SPAM_WORDS = ("sponsored", "advertorial", "sponsorlu", "reklamdır", "promo code", "coupon code", "indirim kodu", "kupon kodu")

def choose_with_keywords(articles):
    kept = []
    for a in articles:
        if any(w in fold_tr(a["title"]) for w in SPAM_WORDS):
            continue
        clean_article = {k: v for k, v in a.items() if k != "id"}
        clean_article["selection"] = "keyword"
        kept.append(clean_article)
    return kept

def choose_with_jev(articles):
    if not articles:
        return [], MODEL
    api_key = os.environ.get("TYPESAFE_API_KEY")
    if not api_key:
        raise MissingKey()
    state = {
        "purpose": "Public, source-linked seven-day Turkish-language AI, economy and tourism news feed. Each candidate is a recent Google News RSS record.",
        "candidate_records": [
            {"id": a["id"], "title": a["title"], "source": a["source"], "published_at": a["published_at"], "region": a["scope"], "topics": a["categories"]}
            for a in articles
        ],
    }
    questions = {}
    for a in articles:
        questions[a["id"]] = {
            "type": "noul",
            "instructions": {
                "question": "Would an editor include this specific candidate in the public AI, economy and tourism news feed?",
                "candidate": {"id": a["id"], "title": a["title"], "source": a["source"], "published_at": a["published_at"], "region": a["scope"], "topics": a["categories"]},
            },
            "criteria": {
                "true": "The headline reports a concrete, recent and informative development relevant to AI, the economy, tourism, business, markets, technology infrastructure, energy, investment, or their intersection.",
                "false": "The headline is off-topic, promotional or an advertisement, a routine price move, unsupported speculation, a duplicate-like rewrite, or lacks a clear recent news event relevant to AI, the economy or tourism.",
            },
        }
    payload = {"model": MODEL, "state": state, "questions": questions}
    request = Request(API_URL, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}, method="POST")
    with urlopen(request, timeout=90) as response:
        result = json.loads(response.read())
    answers = result.get("answers") if isinstance(result, dict) else None
    if not isinstance(answers, dict) or set(answers) != set(questions):
        received = sorted(answers) if isinstance(answers, dict) else []
        raise RuntimeError(f"TypeSafe answer IDs did not match the {len(questions)} submitted questions; received {len(received)} answers. Refusing to publish a partial selection.")
    kept = []
    for a in articles:
        answer = answers[a["id"]]
        probability = answer.get("noul") if isinstance(answer, dict) and answer.get("type") == "noul" else None
        if not isinstance(probability, (int, float)) or isinstance(probability, bool) or not 0 <= probability <= 1:
            raise RuntimeError(f"TypeSafe returned an invalid Noul answer for {a['id']}; refusing to publish an incomplete selection.")
        if probability >= 0.70:
            clean_article = {k: v for k, v in a.items() if k != "id"}
            clean_article["selection"] = "TypeSafe Jev"
            clean_article["selection_probability"] = probability
            kept.append(clean_article)
    return kept, result.get("model") or MODEL

def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(script_dir) if os.path.basename(script_dir) == "scripts" else script_dir
    load_dotenv(os.path.join(repo_root, ".env"))
    now = datetime.now(timezone.utc)
    candidates = fetch_candidates(now)
    if candidates:
        try:
            kept, model = choose_with_jev(candidates)
            selector = f"TypeSafe {model}"
            selection_status = "selected"
        except MissingKey:
            print("TYPESAFE_API_KEY is not set; using the simple keyword filter.")
            kept = choose_with_keywords(candidates)
            selector = "Anahtar sözcük filtresi"
            selection_status = "keyword_filter"
    else:
        kept, selector, selection_status = [], "TypeSafe Jev (no candidates; no call)", "no_candidates"
    output = {
        "generated_at": now.isoformat().replace("+00:00", "Z"),
        "provider": "Google News RSS",
        "selector": selector,
        "selection_status": selection_status,
        "candidate_count": len(candidates),
        "refresh_interval_hours": 6,
        "articles": kept,
    }
    target = os.path.join(repo_root, "news.json")
    with open(target, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"{selector}: kept {len(kept)} of {len(candidates)} candidate headlines.")

if __name__ == "__main__":
    main()
