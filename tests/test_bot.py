import os
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test:dummy")

import bot


class AntalyaSchengenTests(unittest.TestCase):
    def setUp(self):
        self.slot = {
            "country": "Italy",
            "city": "Antalya",
            "date": "2099-02-14",
            "time": "09:30",
            "available": True,
            "booking_url": "https://www.idata.com.tr/ita/en",
        }

    def test_official_waitlists_are_supported(self):
        for country in ("Германия", "Дания", "Швеция", "Нидерланды", "Чехия", "Италия"):
            with self.subTest(country=country):
                self.assertIn(country, bot.COUNTRY_DATA)
                self.assertIn(country, bot.WAITLISTS)
                self.assertTrue(bot.WAITLISTS[country]["url"].startswith("https://"))
                self.assertTrue(bot.WAITLISTS[country]["note"])

    def test_official_waitlists_not_mistaken_for_live_slots(self):
        self.assertFalse(bot.FEED_URL or "")
        self.assertIn("Дания", bot.WAITLISTS)
        self.assertNotIn("Испания", bot.WAITLISTS)

    def test_italy_links_to_official_registration_portal(self):
        self.assertEqual(
            bot.COUNTRY_DATA["Италия"][1],
            "https://it-tr-appointment.idata.com.tr/en",
        )
        self.assertIn("одну индивидуальную запись", bot.WAITLISTS["Италия"]["note"])

    def test_greece_uses_official_booking_page(self):
        self.assertEqual(
            bot.COUNTRY_DATA["Греция"][1],
            "https://www.kosmosvize.com.tr/tr-tr/randevual",
        )
        self.assertIn("сначала заполнить", bot.APPOINTMENT_NOTES["Греция"])

    def test_23_verified_destinations(self):
        self.assertEqual(len(bot.COUNTRY_DATA), 23)
        self.assertEqual(set(bot.COUNTRY_DATA), set(bot.COUNTRY_CENTRES))
        self.assertTrue(all(
            centres == ("Анталья",) for centres in bot.COUNTRY_CENTRES.values()
        ))

    def test_all_supported_countries_accept_antalya(self):
        for country in bot.COUNTRY_DATA:
            with self.subTest(country=country):
                self.assertIsNotNone(bot.normalise_slot({
                    **self.slot,
                    "country": country,
                    "booking_url": bot.COUNTRY_DATA[country][1],
                }))

    def test_country_aliases(self):
        for requested, expected in (
            ("Italy", "Италия"), ("Belgium", "Бельгия"), ("Czech Republic", "Чехия"),
            ("Iceland", "Исландия"), ("Sweden", "Швеция"), ("Spain", "Испания"),
            ("Greece", "Греция"), ("Germany", "Германия"), ("Slovakia", "Словакия"),
        ):
            with self.subTest(requested=requested):
                result = bot.normalise_slot({
                    **self.slot, "country": requested,
                    "booking_url": bot.COUNTRY_DATA[expected][1]
                })
                self.assertEqual(result["country"], expected)

    def test_france_and_switzerland_excluded_no_antalya_official_intake(self):
        for name in ("France", "Switzerland", "Франция", "Швейцария"):
            self.assertIsNone(bot.normalise_slot({**self.slot, "country": name}))

    def test_other_city_rejected(self):
        self.assertIsNone(bot.normalise_slot({**self.slot, "city": "Ankara"}))

    def test_single_person_accepts_one_available_slot(self):
        result = bot.normalise_slot({**self.slot, "available_count": 1})
        self.assertIsNotNone(result)
        self.assertEqual(result["available_count"], 1)

    def test_rejects_no_individual_availability(self):
        empty = {k: v for k, v in self.slot.items() if k != "available"}
        self.assertIsNone(bot.normalise_slot(empty))
        self.assertIsNone(bot.normalise_slot({**empty, "available": False}))
        self.assertIsNone(bot.normalise_slot({**empty, "available_count": 0}))
        self.assertIsNone(bot.normalise_slot({**empty, "available_count": "1"}))
        self.assertIsNone(bot.normalise_slot({**empty, "available_count": True}))
        self.assertIsNone(bot.normalise_slot({**empty, "pair_available": "true"}))

    def test_legacy_pair_feed_is_still_accepted(self):
        old = {k: v for k, v in self.slot.items() if k != "available"}
        self.assertIsNotNone(bot.normalise_slot({**old, "pair_available": True}))

    def test_two_telegram_accounts_keep_independent_subscriptions(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(bot, "DB_PATH", str(Path(tmp) / "test.sqlite3")):
                bot.init_db()
                bot.subscribe(111111)
                bot.subscribe(222222)
                with bot.connection() as conn:
                    conn.execute("UPDATE subscriptions SET country=? WHERE chat_id=?",
                                 ("Италия", 111111))
                user_a = bot.subscription(111111)
                user_b = bot.subscription(222222)
                self.assertEqual(user_a["country"], "Италия")
                self.assertEqual(user_b["country"], "Все")
                self.assertEqual(user_a["enabled"], 1)
                self.assertEqual(user_b["enabled"], 1)

    def test_invalid_date_or_time(self):
        self.assertIsNone(bot.normalise_slot({**self.slot, "date": "no-date"}))
        self.assertIsNone(bot.normalise_slot({**self.slot, "time": "invalid"}))

    def test_booking_url_is_official_country_specific(self):
        for country, unsafe in (
            ("Италия", "https://evil.example/"),
            ("Испания", "https://www.blsslovakiavisa.com/turkey/ankara/"),
            ("Греция", "https://www.idata.com.tr/ita/en"),
            ("Бельгия", "http://visa.vfsglobal.com/tur/en/bel"),
        ):
            with self.subTest(country=country):
                result = bot.normalise_slot({
                    **self.slot, "country": country, "booking_url": unsafe
                })
                self.assertEqual(result["url"], bot.COUNTRY_DATA[country][1])

    def test_unique_alert_key_for_booking_page(self):
        first = bot.normalise_slot(self.slot)
        second = bot.normalise_slot({**self.slot, "time": "09:45"})
        self.assertNotEqual(first["key"], second["key"])


if __name__ == "__main__":
    unittest.main()
