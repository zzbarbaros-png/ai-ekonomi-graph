#!/usr/bin/env python3
"""Fetch current Google News RSS headlines and select them.

With TYPESAFE_API_KEY set, TypeSafe Jev decides which headlines to keep.
Without it, a simple keyword filter is used so the site still gets news.
"""
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus, urlparse
from urllib.request import Request, urlopen
import json
import os
import xml.etree.ElementTree as ET

# All feeds use the Turkish Google News edition so every headline is in Turkish.
# "global" = world news reported in Turkish; "turkey" = news about Türkiye.
FEEDS = [
    ("global", "Yapay zekâ", 'küresel yapay zeka veri merkezi çip yatırım -Türkiye'),
    ("global", "Ekonomi", 'dünya ekonomisi küresel piyasalar Fed ECB enflasyon -Türkiye'),
    ("global", "Turizm", 'dünya turizmi küresel turizm havayolu otel turist -Türkiye'),
    ("turkey", "Yapay zekâ", 'Türkiye yapay zeka veri merkezi çip teknoloji'),
    ("turkey", "Ekonomi", 'Türkiye ekonomi piyasa enerji yatırım şirketler'),
    ("turkey", "Turizm", 'Türkiye turizm turist otel turizm geliri'),
]
LOCALE = ("tr", "TR", "TR:tr")
PER_CATEGORY_DAY = 2  # per scope, local day and category -> up to 6 per day

API_URL = "https://api.typesafe.ai/v1/systemone"
MODEL = "jev-latest"

def clean(s):
    return " ".join((s or "").split())

def fetch_candidates(now):
    istanbul = timezone(timedelta(hours=3))
    local_today = now.astimezone(istanbul).date()
    first_day = local_today - timedelta(days=6)
    items = {}
    for scope, category, query in FEEDS:
        locale = LOCALE
        q = quote_plus(f"{query} when:7d")
        url = f"https://news.google.com/rss/search?q={q}&hl={locale[0]}&gl={locale[1]}&ceid={locale[2]}"
        req = Request(url, headers={"User-Agent": "AkisNews/1.0 (public RSS reader)"})
        with urlopen(req, timeout=25) as response:
            root = ET.fromstring(response.read())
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
        if any(w in a["title"].casefold() for w in SPAM_WORDS):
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
    script_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(script_dir) if os.path.basename(script_dir) == "scripts" else script_dir
    target = os.path.join(repo_root, "news.json")
    with open(target, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"{selector}: kept {len(kept)} of {len(candidates)} candidate headlines.")

if __name__ == "__main__":
    main()
