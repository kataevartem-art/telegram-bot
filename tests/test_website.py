"""Keep public website in sync with the Telegram bot and avoid booking claims."""
import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import bot
from website.server import PublicSiteHandler


ROOT = Path(__file__).resolve().parents[1] / "website"


class WebsiteCatalogTests(unittest.TestCase):
    def test_web_country_catalog_matches_telegram(self):
        rows = json.loads((ROOT / "countries.json").read_text(encoding="utf-8"))["countries"]
        self.assertEqual(len(rows), 23)
        self.assertEqual(set(bot.COUNTRY_DATA), {row["name"] for row in rows})
        for row in rows:
            self.assertEqual(
                (row["provider"], row["url"]),
                bot.COUNTRY_DATA[row["name"]],
            )
            self.assertTrue(row["url"].startswith("https://"))
        self.assertEqual(
            next(x for x in rows if x["name"] == "Греция")["url"],
            "https://www.kosmosvize.com.tr/tr-tr/randevual",
        )

    def test_public_site_is_honest_about_booking(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn("не подключено", html.lower())
        self.assertIn("telegram", html.lower())
        self.assertNotIn("type=\"file\"", html.lower())
        self.assertIn("Visa Slots Antalya", html)


class WebsiteSecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), PublicSiteHandler)
        cls.port = cls.httpd.server_port
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        cls.thread.join(timeout=3)

    def request(self, method, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path)
        response = conn.getresponse()
        status = response.status
        headers = dict(response.getheaders())
        body = response.read()
        conn.close()
        return status, headers, body

    def test_health_endpoint_identifies_unconnected_bookings(self):
        status, headers, body = self.request("GET", "/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["bookings"], "not_connected")
        self.assertIn("Content-Security-Policy", headers)

    def test_site_and_privacy_are_readable(self):
        self.assertEqual(self.request("GET", "/")[0], 200)
        self.assertEqual(self.request("GET", "/privacy")[0], 200)
        self.assertEqual(self.request("GET", "/countries.json")[0], 200)

    def test_no_passport_upload_endpoint(self):
        status, _, _ = self.request("POST", "/upload")
        self.assertEqual(status, 405)


if __name__ == "__main__":
    unittest.main()
