import os
import unittest

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test:dummy")

import bot


class SlotNormalisationTests(unittest.TestCase):
    def setUp(self):
        self.slot = {
            "country": "Italy",
            "city": "Antalya",
            "date": "2099-02-14",
            "time": "09:30",
            "pair_available": True,
            "booking_url": "https://www.idata.com.tr/ita/en",
        }

    def test_italy_in_antalya(self):
        result = bot.normalise_slot(self.slot)
        self.assertIsNotNone(result)
        self.assertEqual(result["country"], "Италия")
        self.assertEqual(result["city"], "Анталья")

    def test_belgium_in_antalya(self):
        result = bot.normalise_slot({
            **self.slot, "country": "Belgium",
            "booking_url": "https://visa.vfsglobal.com/tur/en/bel",
        })
        self.assertEqual(result["country"], "Бельгия")

    def test_france_in_ankara(self):
        result = bot.normalise_slot({**self.slot, "country": "France", "city": "Ankara"})
        self.assertEqual(result["country"], "Франция")
        self.assertEqual(result["city"], "Анкара")

    def test_france_gaziantep(self):
        result = bot.normalise_slot({**self.slot, "country": "France", "city": "Gaziantep"})
        self.assertEqual(result["city"], "Газиантеп")

    def test_switzerland_in_istanbul(self):
        result = bot.normalise_slot({
            **self.slot, "country": "Switzerland", "city": "Istanbul"
        })
        self.assertEqual(result["country"], "Швейцария")
        self.assertEqual(result["city"], "Стамбул")

    def test_switzerland_in_ankara(self):
        result = bot.normalise_slot({
            **self.slot, "country": "Switzerland", "city": "Ankara"
        })
        self.assertEqual(result["country"], "Швейцария")

    def test_france_not_falsely_listed_in_antalya(self):
        self.assertIsNone(bot.normalise_slot({
            **self.slot, "country": "France", "city": "Antalya"
        }))

    def test_spain_excluded(self):
        self.assertIsNone(bot.normalise_slot({**self.slot, "country": "Spain"}))
        self.assertNotIn("Испания", bot.COUNTRY_DATA)

    def test_rejects_single_appointment(self):
        self.assertIsNone(bot.normalise_slot({**self.slot, "pair_available": False}))

    def test_rejects_unknown_country(self):
        self.assertIsNone(bot.normalise_slot({**self.slot, "country": "Unknown"}))

    def test_rejects_invalid_date(self):
        self.assertIsNone(bot.normalise_slot({**self.slot, "date": "no-date"}))

    def test_booking_url_restricts_hosts(self):
        result = bot.normalise_slot({
            **self.slot, "booking_url": "https://example.com/phishing"
        })
        self.assertEqual(result["url"], bot.COUNTRY_DATA["Италия"][1])

    def test_distinct_cities_use_distinct_alert_keys(self):
        first = bot.normalise_slot({**self.slot, "country": "Switzerland", "city": "Ankara"})
        second = bot.normalise_slot({**self.slot, "country": "Switzerland", "city": "Istanbul"})
        self.assertNotEqual(first["key"], second["key"])


if __name__ == "__main__":
    unittest.main()
