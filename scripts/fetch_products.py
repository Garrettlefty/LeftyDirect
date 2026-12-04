#!/usr/bin/env python3
"""Read-only affiliate catalog preview. Never writes the production catalog."""
import argparse
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote, urlsplit, parse_qs

import requests

ROOT = Path(__file__).resolve().parents[1]
PRODUCTION = ROOT / "products.json"
API = "https://api.ebay.com"
TERMS = ("driver", "irons", "hybrid", "wedge", "putter", "complete golf set")
LEFT = {"left", "left hand", "left handed", "lh"}
HAND_KEYS = {"handedness", "dexterity", "hand orientation", "hand"}
CATEGORIES = {
    "driver": "driver", "iron": "iron", "irons": "iron", "iron set": "iron",
    "hybrid": "hybrid", "rescue": "hybrid", "wedge": "wedge",
    "putter": "putter", "complete club set": "set", "complete set": "set",
    "package set": "set", "club set": "set",
}

class SourceError(Exception):
    pass

def clean(value):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(value).lower()).split())

def aspects(item):
    result = {}
    for entry in item.get("localizedAspects") or []:
        key = clean(entry.get("name", ""))
        value = clean(entry.get("value", ""))
        if key and value:
            result.setdefault(key, set()).add(value)
    return result

def confirmed_left(title, fields):
    values = set().union(*(fields.get(key, set()) for key in HAND_KEYS))
    if not values or not values <= LEFT:
        return False
    return not re.search(r"\b(right(?: hand(?:ed)?)?|rh|ambidextrous|both hands)\b", clean(title))

def category(fields):
    values = fields.get("golf club type", set())
    mapped = {CATEGORIES.get(v) for v in values}
    return next(iter(mapped)) if len(mapped) == 1 and None not in mapped else None

def secure_url(value, domain=None):
    if not isinstance(value, str):
        return False
    try:
        url = urlsplit(value)
        host = url.hostname or ""
        return (url.scheme == "https" and bool(host) and not url.username
                and not url.password and (domain is None or host == domain
                or host.endswith("." + domain)))
    except ValueError:
        return False

def normalize(item, campaign, now):
    title = item.get("title") or ""
    fields = aspects(item)
    kind = category(fields)
    if not isinstance(title, str) or not title.strip() or not kind or not confirmed_left(title, fields):
        return None
    if re.search(r"\b(head only|heads only|shaft only|headcover only|adapter only|broken|for parts)\b", clean(title)):
        return None
    if str(item.get("categoryId")) != "115280":
        return None
    if "FIXED_PRICE" not in (item.get("buyingOptions") or []):
        return None
    avail = item.get("estimatedAvailabilities") or []
    if not avail or any(a.get("estimatedAvailabilityStatus") not in {"IN_STOCK", "LIMITED_STOCK"} for a in avail):
        return None
    end = item.get("itemEndDate")
    if end:
        try:
            if dt.datetime.fromisoformat(end.replace("Z", "+00:00")) <= now:
                return None
        except (TypeError, ValueError):
            return None
    price = item.get("price") or {}
    try:
        amount = float(price.get("value"))
    except (ValueError, TypeError):
        return None
    if not math.isfinite(amount) or amount <= 0 or price.get("currency") != "USD":
        return None
    link = item.get("itemAffiliateWebUrl")
    if not secure_url(link, "ebay.com") or parse_qs(urlsplit(link).query).get("campid") != [campaign]:
        return None
    source_id = item.get("itemId")
    if not isinstance(source_id, str) or not source_id.strip():
        return None
    image = (item.get("image") or {}).get("imageUrl")
    brand = item.get("brand") or "Unknown"
    return {
        "id": "ebay:" + source_id, "brand": brand, "name": title,
        "category": kind, "hand": "left", "price": round(amount, 2),
        "currency": "USD", "retailer": "eBay", "affiliate_url": link,
        "image_url": image if secure_url(image) else None,
        "specs": {"hand orientation": "Left (structured retailer data)"},
        "dexterity_verified": True, "added_at": now.date().isoformat(),
    }

def request_json(session, method, url, **kwargs):
    try:
        response = session.request(method, url, timeout=20, **kwargs)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            raise ValueError("Expected object")
        return data
    except (requests.RequestException, ValueError) as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        # Do not print response bodies, request headers, credentials or URLs.
        raise SourceError(f"eBay request failed ({status or type(exc).__name__})") from None

def application_token(session, client_id, client_secret):
    data = request_json(session, "POST", API + "/identity/v1/oauth2/token",
                        auth=(client_id, client_secret),
                        data={"grant_type": "client_credentials",
                              "scope": API + "/oauth/api_scope"})
    token = data.get("access_token")
    if not isinstance(token, str) or not token:
        raise SourceError("eBay did not return an application token")
    return token

def fetch_ebay(session, client_id, client_secret, campaign, now):
    if not campaign.isdigit():
        raise SourceError("Invalid eBay campaign ID")
    token = application_token(session, client_id, client_secret)
    headers = {"Authorization": "Bearer " + token,
               "X-EBAY-C-MARKETPLACE-ID": "EBAY_US",
               "X-EBAY-C-ENDUSERCTX": "affiliateCampaignId=" + campaign}
    ids = set()
    products = []
    for term in TERMS:
        data = request_json(session, "GET", API + "/buy/browse/v1/item_summary/search",
                            headers=headers, params={"q": "left handed golf " + term,
                            "category_ids": "115280", "limit": 20,
                            "filter": "buyingOptions:{FIXED_PRICE}"})
        summaries = data.get("itemSummaries", [])
        if not isinstance(summaries, list):
            raise SourceError("Invalid eBay search response")
        for summary in summaries:
            source_id = summary.get("itemId")
            if not isinstance(source_id, str) or not source_id or source_id in ids:
                continue
            ids.add(source_id)
            item = request_json(session, "GET", API + "/buy/browse/v1/item/" + quote(source_id, safe=""),
                                headers=headers)
            if item.get("itemId") != source_id:
                raise SourceError("eBay returned mismatched item ID")
            product = normalize(item, campaign, now)
            if product:
                products.append(product)
    return sorted(products, key=lambda p: p["id"])

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Print counts only; no writes (default)")
    parser.add_argument("--out", type=Path, help="Optional preview JSON outside repository")
    args = parser.parse_args(argv)
    if args.out and (args.out.resolve().is_relative_to(ROOT) or args.dry_run):
        parser.error("Preview output must be outside repository and cannot be combined with --dry-run")
    keys = [os.environ.get(k, "").strip() for k in
            ("EBAY_CLIENT_ID", "EBAY_CLIENT_SECRET", "EBAY_CAMPAIGN_ID")]
    if not all(keys):
        print("BLOCKED: missing eBay production API or campaign credentials; no catalog written.")
        return 2
    now = dt.datetime.now(dt.timezone.utc)
    try:
        with requests.Session() as session:
            products = fetch_ebay(session, *keys, now)
    except SourceError as exc:
        print(f"FAILED: {exc}; no catalog written.", file=sys.stderr)
        return 1
    if not products:
        print("BLOCKED: no verified eligible products; no catalog written.")
        return 1
    print(f"Preview: {len(products)} verified eligible eBay listings. Production catalog unchanged.")
    if args.out:
        # Exclusive creation prevents clobbering a previous preview or other file.
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump({"generated_at": now.isoformat(), "source": "ebay-preview",
                       "products": products}, stream, indent=2, allow_nan=False)
    return 0

if __name__ == "__main__":
    sys.exit(main())
