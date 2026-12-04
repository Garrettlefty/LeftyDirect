# Catalog preview setup

The scheduled workflow is read-only. It reports counts and never commits or publishes product data. Missing credentials or API failures are reported as failed runs, rather than as successful imports. Existing products.json remains unchanged, including demo listings and older manually entered Amazon prices; remove demo listings and verify current product data before launch.

## eBay first

1. Confirm production Browse API access and eBay Partner Network eligibility for affiliate links.
2. In repository Settings > Secrets and variables > Actions, add EBAY_CLIENT_ID (production App ID), EBAY_CLIENT_SECRET (production Cert ID), and EBAY_CAMPAIGN_ID (your EPN campaign).
3. After the owner merges the proposed code, run the catalog preview from Actions > Update LeftyDirect catalog (preview only) > Run workflow.
4. Inspect the run result. A successful run must report a positive count. No catalog contents are logged or written by the scheduled job.
5. Review a sample of live listings and the permitted storage/refresh requirements before proposing a separately approved publishing workflow.

The importer uses client credentials OAuth, Browse search and item details, and the API-provided affiliate URL. It checks structured handedness, club type, availability, positive USD price, fixed-price purchase option, category and tracking. The search is bounded to 20 results per term and may omit valid listings; it is a proof of integration, not a comprehensive inventory. Fairway woods are not in the current storefront categories and are deliberately excluded. API failures abort the entire preview; transient failures can be retried by rerunning the workflow.

To run locally, install requirements, set the three environment variables securely, and run python scripts/fetch_products.py --dry-run. Optional --out accepts only a new file outside the repository; never commit a preview file before reviewing affiliate data terms. Never print or commit secrets.

## Amazon and other retailers

The legacy PA-API importer and dependency are disabled. Amazon directs publishers to Creators API; implement that adapter only after confirming eligibility and the applicable data usage rules. No Amazon credentials are needed for eBay preview. Other retailer adapters await approved feeds.

## Tests

Run python -m unittest discover -s tests -v. Tests mock API calls and cannot establish live production access, product availability or commission attribution.

References:
- https://developer.ebay.com/develop/api/buy/browse_api
- https://developer.ebay.com/api-docs/buy/static/api-browse.html
- https://affiliate-program.amazon.com/creatorsapi/docs/en-us/migrating-to-creatorsapi-from-paapi

## Rollback

Owner can revert the PR using a separately reviewed change. The proposal does not alter index.html or products.json, or enable publishing.
