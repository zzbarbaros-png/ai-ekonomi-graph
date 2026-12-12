#!/usr/bin/env python3
"""Offline checks for headline scope, timestamps, and Google News retries."""
from datetime import datetime, timedelta, timezone
from urllib.error import HTTPError
import os
import tempfile
import unittest

import refresh_news as rn


class FakeBody:
    def __init__(self, payload):
        self.payload = payload

    def read(self):
        return self.payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class ScopeTests(unittest.TestCase):
    def test_icin_is_not_china(self):
        self.assertEqual(rn.turizmlog_scope("Yabancı platformlar için Meclis gündeminde"), "turkey")
        self.assertEqual(rn.turizmlog_scope("Alanya'da oteller için yeni dönem"), "turkey")
        self.assertEqual(rn.turizmlog_scope("İçin ayrılan bütçe belli oldu"), "turkey")

    def test_china_and_usa_still_match(self):
        self.assertEqual(rn.turizmlog_scope("Çin'den gelen turistler arttı"), "global")
        self.assertEqual(rn.turizmlog_scope("Çinli turistler rekor kırdı"), "global")
        self.assertEqual(rn.turizmlog_scope("Çinlilerin turizm harcamaları rekor kırdı"), "global")
        self.assertEqual(rn.turizmlog_scope("Çinlilerden gelen talep arttı"), "global")
        self.assertEqual(rn.turizmlog_scope("Çinlilere vize kolaylığı geldi"), "global")
        self.assertEqual(rn.turizmlog_scope("Çinliye yönelik kampanya başladı"), "global")
        self.assertEqual(rn.turizmlog_scope("ABD'li ziyaretçiler Paris'e akın etti"), "global")
        self.assertEqual(rn.turizmlog_scope("ABD merkez bankası faiz kararı"), "global")

    def test_false_friends_stay_local(self):
        self.assertEqual(rn.turizmlog_scope("Abdullah otel yatırımı açıkladı"), "turkey")
        self.assertEqual(rn.turizmlog_scope("Çini atölyesi turizme açıldı"), "turkey")
        self.assertEqual(rn.turizmlog_scope("Çinko fiyatı turizmi ilgilendirmiyor"), "turkey")
        self.assertEqual(rn.turizmlog_scope("Çinili hamam restorasyonu bitti"), "turkey")

    def test_turkish_inflection_and_istanbul(self):
        self.assertEqual(rn.turizmlog_scope("Türklerin Avrupa tatiline ilgisi arttı"), "turkey")
        self.assertEqual(rn.turizmlog_scope("Almanya'da turizm canlandı"), "global")
        # İstanbul must win over Avrupa. Unicode casefold would miss the dotted İ.
        self.assertEqual(rn.turizmlog_scope("İstanbul'da Avrupa hattı doldu"), "turkey")

    def test_greece_is_world_without_relying_on_icin(self):
        title = "Yunanistan akreditasyonu için acentelerin randevu süresi 11 Aralık’ta doluyor"
        self.assertEqual(rn.turizmlog_scope(title), "global")
        self.assertFalse(rn._has_word(rn.fold_tr(title), ("çin",)))


class StampTests(unittest.TestCase):
    def test_keeps_explicit_offset(self):
        parsed = rn.parse_stamp("2026-12-05T19:00:00+03:00")
        self.assertEqual(parsed.utcoffset(), timedelta(hours=3))
        self.assertEqual(parsed.hour, 19)

    def test_zulu_is_utc_not_istanbul(self):
        parsed = rn.parse_stamp("2026-12-05T16:00:00Z")
        self.assertEqual(parsed, datetime(2026, 12, 5, 16, tzinfo=timezone.utc))

    def test_naive_stays_naive(self):
        self.assertIsNone(rn.parse_stamp("2026-12-05T19:00:00").tzinfo)

    def test_extra_fraction_and_numeric_offset(self):
        self.assertEqual(rn.parse_stamp("2026-12-05T19:00:00.0000000+03:00").utcoffset(), timedelta(hours=3))
        self.assertEqual(rn.parse_stamp("2026-12-05T19:00:00+0300").utcoffset(), timedelta(hours=3))

    def test_rejects_garbage(self):
        with self.assertRaises(ValueError):
            rn.parse_stamp("yesterday")


class RetryTests(unittest.TestCase):
    def test_retries_429_then_returns_body(self):
        calls = []

        def opener(req, timeout):
            calls.append(timeout)
            if len(calls) == 1:
                raise HTTPError(req.full_url, 429, "Too Many Requests", {"Retry-After": "0.5"}, None)
            return FakeBody(b"<rss>ok</rss>")

        delays = []
        body = rn._read("https://news.google.com/rss/search?q=1", 5, attempts=3, opener=opener, sleep=delays.append)
        self.assertEqual(body, b"<rss>ok</rss>")
        self.assertEqual(calls, [5, 5])
        self.assertEqual(delays, [0.5])

    def test_404_is_not_retried(self):
        def opener(req, timeout):
            raise HTTPError(req.full_url, 404, "Not Found", {}, None)

        delays = []
        with self.assertRaises(HTTPError):
            rn._read("https://news.google.com/rss/search?q=1", 5, attempts=4, opener=opener, sleep=delays.append)
        self.assertEqual(delays, [])

    def test_gives_up_after_the_last_429(self):
        def opener(req, timeout):
            raise HTTPError(req.full_url, 429, "Too Many Requests", {}, None)

        delays = []
        with self.assertRaises(HTTPError):
            rn._read("https://news.google.com/rss/search?q=1", 5, attempts=3, opener=opener, sleep=delays.append)
        self.assertEqual(len(delays), 2)
        self.assertTrue(all(d > 0 for d in delays))


class EnvTests(unittest.TestCase):
    def test_loads_missing_key_without_overriding(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, ".env")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("# comment\nTYPESAFE_API_KEY=from-file\nEMPTY=\nALREADY=nope\n")
            os.environ["ALREADY"] = "keep"
            os.environ.pop("TYPESAFE_API_KEY", None)
            os.environ.pop("EMPTY", None)
            try:
                rn.load_dotenv(path)
                self.assertEqual(os.environ["TYPESAFE_API_KEY"], "from-file")
                self.assertEqual(os.environ["ALREADY"], "keep")
                self.assertNotIn("EMPTY", os.environ)
            finally:
                os.environ.pop("TYPESAFE_API_KEY", None)
                os.environ.pop("ALREADY", None)

    def test_keyword_filter_drops_promo_titles(self):
        kept = rn.choose_with_keywords([
            {"id": "n0", "title": "Fed faiz kararı açıklandı", "url": "https://news.google.com/x"},
            {"id": "n1", "title": "İndirim kodu ile uçuş fırsatı", "url": "https://news.google.com/y"},
        ])
        self.assertEqual([a["title"] for a in kept], ["Fed faiz kararı açıklandı"])
        self.assertEqual(kept[0]["selection"], "keyword")
        self.assertNotIn("id", kept[0])


if __name__ == "__main__":
    unittest.main()
