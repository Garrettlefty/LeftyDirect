import copy
import datetime as dt
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import fetch_products as f

NOW = dt.datetime(2026, 12, 3, tzinfo=dt.timezone.utc)
CAMPAIGN = "1234567890"

def listing():
    return {
        "itemId": "v1|123|0", "title": "Callaway left-handed driver",
        "categoryId": "115280", "brand": "Callaway",
        "localizedAspects": [{"name": "Handedness", "value": "Left-Handed"},
                             {"name": "Golf Club Type", "value": "Driver"}],
        "buyingOptions": ["FIXED_PRICE"],
        "estimatedAvailabilities": [{"estimatedAvailabilityStatus": "IN_STOCK"}],
        "price": {"value": "150.50", "currency": "USD"},
        "itemAffiliateWebUrl": "https://www.ebay.com/itm/123?campid=" + CAMPAIGN,
        "image": {"imageUrl": "https://i.ebayimg.com/test.jpg"},
    }

class CatalogTests(unittest.TestCase):
    def test_valid(self):
        product = f.normalize(listing(), CAMPAIGN, NOW)
        self.assertEqual(product["id"], "ebay:v1|123|0")
        self.assertEqual(product["category"], "driver")
        self.assertEqual(product["price"], 150.50)
        self.assertTrue(product["dexterity_verified"])

    def test_title_only_rejected(self):
        item = listing()
        item["localizedAspects"].pop(0)
        self.assertIsNone(f.normalize(item, CAMPAIGN, NOW))

    def test_conflicting_aspects_rejected(self):
        item = listing()
        item["localizedAspects"].append({"name": "Dexterity", "value": "Right"})
        self.assertIsNone(f.normalize(item, CAMPAIGN, NOW))

    def test_right_title_rejected(self):
        item = listing()
        item["title"] = "Right-handed driver"
        self.assertIsNone(f.normalize(item, CAMPAIGN, NOW))

    def test_ambiguous_handedness_rejected(self):
        item = listing()
        item["localizedAspects"][0]["value"] = "Left or Right"
        self.assertIsNone(f.normalize(item, CAMPAIGN, NOW))

    def test_bad_prices(self):
        for value in (None, "0", "-5", "NaN", "Infinity", "unknown"):
            with self.subTest(value=value):
                item = listing()
                item["price"]["value"] = value
                self.assertIsNone(f.normalize(item, CAMPAIGN, NOW))

    def test_wrong_currency(self):
        item = listing()
        item["price"]["currency"] = "GBP"
        self.assertIsNone(f.normalize(item, CAMPAIGN, NOW))

    def test_wrong_category(self):
        item = listing()
        item["localizedAspects"][1]["value"] = "Fairway Wood"
        self.assertIsNone(f.normalize(item, CAMPAIGN, NOW))

    def test_parts_rejected(self):
        item = listing()
        item["title"] = "Left-handed driver head only"
        self.assertIsNone(f.normalize(item, CAMPAIGN, NOW))

    def test_bad_tracking_links(self):
        for url in ("#demo", "https://evil-ebay.com/?campid=" + CAMPAIGN,
                    "https://www.ebay.com/itm/123", "http://ebay.com/?campid=" + CAMPAIGN,
                    "https://www.ebay.com/itm/123?campid=999"):
            with self.subTest(url=url):
                item = listing()
                item["itemAffiliateWebUrl"] = url
                self.assertIsNone(f.normalize(item, CAMPAIGN, NOW))

    def test_unavailable_or_auction(self):
        for changes in ({"estimatedAvailabilities": []},
                        {"estimatedAvailabilities": [{"estimatedAvailabilityStatus": "OUT_OF_STOCK"}]},
                        {"buyingOptions": ["AUCTION"]},
                        {"itemEndDate": "2026-12-01T00:00:00Z"}):
            with self.subTest(changes=changes):
                item = listing()
                item.update(changes)
                self.assertIsNone(f.normalize(item, CAMPAIGN, NOW))

    def test_oauth_request(self):
        with patch.object(f, "request_json", return_value={"access_token": "mock-token"}) as req:
            self.assertEqual(f.application_token(Mock(), "id", "secret"), "mock-token")
            self.assertEqual(req.call_args.kwargs["auth"], ("id", "secret"))
            self.assertEqual(req.call_args.kwargs["data"]["grant_type"], "client_credentials")

    def test_deduplicate_and_tracking_header(self):
        def fake(session, method, url, **kwargs):
            self.assertEqual(kwargs["headers"]["X-EBAY-C-ENDUSERCTX"], "affiliateCampaignId=" + CAMPAIGN)
            if url.endswith("/search"):
                return {"itemSummaries": [{"itemId": "v1|123|0"}] * 2}
            return listing()
        with patch.object(f, "application_token", return_value="mock"), patch.object(f, "request_json", side_effect=fake) as req:
            self.assertEqual(len(f.fetch_ebay(Mock(), "id", "secret", CAMPAIGN, NOW)), 1)
            self.assertEqual(req.call_count, len(f.TERMS) + 1)

    def test_partial_failure_aborts(self):
        with patch.object(f, "application_token", return_value="mock"), patch.object(f, "request_json", side_effect=[{"itemSummaries": [{"itemId": "v1|123|0"}]}, listing(), f.SourceError("503")]):
            with self.assertRaises(f.SourceError):
                f.fetch_ebay(Mock(), "id", "secret", CAMPAIGN, NOW)

    def test_missing_credentials_no_write(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            target = Path(directory) / "preview.json"
            self.assertEqual(f.main(["--out", str(target)]), 2)
            self.assertFalse(target.exists())

    def test_failure_no_write(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"EBAY_CLIENT_ID": "id", "EBAY_CLIENT_SECRET": "secret", "EBAY_CAMPAIGN_ID": CAMPAIGN}), patch.object(f, "fetch_ebay", side_effect=f.SourceError("503")):
            target = Path(directory) / "preview.json"
            self.assertEqual(f.main(["--out", str(target)]), 1)
            self.assertFalse(target.exists())

    def test_production_output_blocked(self):
        with self.assertRaises(SystemExit):
            f.main(["--out", str(f.PRODUCTION)])

    def test_dry_run_preserves_catalog(self):
        before = f.PRODUCTION.read_bytes()
        with patch.dict(os.environ, {"EBAY_CLIENT_ID": "id", "EBAY_CLIENT_SECRET": "secret", "EBAY_CAMPAIGN_ID": CAMPAIGN}), patch.object(f, "fetch_ebay", return_value=[f.normalize(listing(), CAMPAIGN, NOW)]):
            self.assertEqual(f.main(["--dry-run"]), 0)
        self.assertEqual(f.PRODUCTION.read_bytes(), before)

if __name__ == "__main__":
    unittest.main()
