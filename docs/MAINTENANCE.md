# Blissful maintenance runbook

Goal: operate the existing tutoring website safely with the smallest necessary maintenance burden. Toofish is independently developed; don't refactor Blissful solely to enable another product.

## Change sequence
1. Confirm current main and active PRs; identify one concrete maintenance problem and affected permissions/data.
2. Prefer modifying the existing implementation, preserving endpoints, CSS order, stored records and business rules. Add a focused regression test.
3. Run the offline maintenance and learning checks, then all applicable existing CI workflows. Review failures; never weaken a test to make it pass. Review responsive student/teacher UI for frontend changes.
4. Review the diff, deployment impact and rollback before asking for merge/production approval. Never use real student data in tests.

## Verification commands
- `python -m unittest discover -s tests -p test_maintenance.py -v` (standard library; synthetic SQLite and fragment fixtures)
- `bash scripts/verify-learning-core.sh` (Python/Node learning contracts)
- GitHub Actions: Maintenance contracts, Learning core contracts, My Diary verification, Launch readiness checks, and relevant payment/editor workflows. Passing offline tests is not evidence of live provider or deployment verification.

## Operations boundaries
- Keep the SQLite data and backup storage private; preserve the existing booking, billing and receipt contracts. Back up regularly and test restoration to a separate disposable DB. Do not store DB files or secrets in GitHub. The backup CLI still uses BOOKING_DB, BACKUP_DIR and BACKUP_RETENTION_DAYS (1–365, default 30).
- Restart the server after frontend source changes: studio_page.load_studio_page retains its per-process rendered page cache. Maintain CSS and JS include ordering. Fragment errors now identify the relevant source path without changing successful page output.
- Production deploy or migration is a separate approval step. Keep a rollback commit and a tested backup for changes affecting data. No real production operations are performed by the maintenance tests.

## First increment
- Extracted callable backup creation and rotation from CLI environment/side effects; explicitly close database handles before atomic publication and protect the live database and links from rotation.
- Extracted uncached page composition for isolated regression tests while preserving existing production cache and include rules. Missing fragment diagnostics identify the relative source path.
- Eight isolated maintenance tests passed locally. Full CI is pending on this PR. Next: inventory existing app.py domain overlaps and high-churn frontend styles, reduce duplication in focused reversible changes; update the historical README to reflect current operational behavior instead of using it as a release checklist.
