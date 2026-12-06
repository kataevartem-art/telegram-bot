import os
import unittest

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test:dummy")

import bot


class AntalyaSchengenTests(unittest.TestCase):
    def setUp(self):
        self.slot = {
            "country": "Italy",
            "city": "Antalya",
            "date": "2099-02-14",
            "time": "09:30",
            "pair_available": True,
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
        self.assertIn("отдельный аккаунт", bot.WAITLISTS["Италия"]["note"])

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

    def test_no_one_person_false_alert(self):
        self.assertIsNone(bot.normalise_slot({**self.slot, "pair_available": False}))
        self.assertIsNone(bot.normalise_slot({**self.slot, "pair_available": 1}))
        self.assertIsNone(bot.normalise_slot({**self.slot, "pair_available": "true"}))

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
