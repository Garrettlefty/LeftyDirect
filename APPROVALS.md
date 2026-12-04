# LeftyDirect release policy

All website, code, catalog and workflow changes must be proposed on a separate branch and submitted as a pull request into `main`. The owner alone decides when to merge. Never directly push to `main` or enable auto-merge. The owner merges personally after reviewing the exact revision and validation results. New material changes require renewed approval.

Until the owner explicitly authorizes autonomous catalog publishing, catalog refreshes may generate previews only. No automated writes to `main`. DNS, credentials, payouts, billing, affiliate agreements and repository access require separate explicit permission.

## Repository settings (owner)

Protect `main` with a required pull request, block force pushes and deletion, and disable bypass for administrators where supported. Require the `validate` status check once it has run successfully. Do not require a separate approving review if the connector authors PRs as the owner; GitHub prevents self-approval. In that case the owner's manual merge is the approval action, not an independently enforced identity gate. For a hard owner-only gate, use a separate contributor identity and required owner review with no bypass.

## Rollback

Revert the merged PR via a new reviewed PR. If an incident occurs, the owner can disable the catalog workflow and authorize an emergency rollback.
