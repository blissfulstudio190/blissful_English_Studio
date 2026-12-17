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
- The maintenance suite covers backup rotation and page composition.

## Notification maintenance boundary
- `studio_notification_state.py` owns channel keys, scoped preference merging, push endpoint/key validation, per-owner device limits and notification dismissal persistence.
- `studio_notification_routes.py` registers the existing student/teacher settings, device and notification-center endpoints. Keep their names and responses stable; `app.py` supplies session, schedule, notice generation and delivery dependencies. Dispatch and provider configuration still belong to the existing application.
- `frontend/js/preferences-and-pwa.js` contains the shared browser push registration flow; each role retains its own API and identity guard. The slot-watch controls retain their own styles; obsolete profile notification layout rules are removed.
- Test settings, endpoint validation, device ownership, dismissal without deleting the source record, and the 320/430/900px preference panels before merging. Browser permission and service worker behavior are verified with stubs; real delivery still requires a separate configured-device check.
- Use the existing Render notification cron, not a duplicate schedule. Verify matching server and cron credentials privately; delivery readiness and browser capability are distinct from saved preferences.

### Teacher login prompts in notification settings

The notification routes return HTTP 403 with `code=teacher_session_required` before reading or changing settings when the teacher session is absent. The settings panel checks the current role through `/api/student/me` after this specific refusal. A confirmed teacher gets one retry with the original payload. A confirmed guest or student gets a sign-in link. A failed settings read clears the displayed device count. The browser regression covers each case, including an older response arriving after a successful read. Normal settings and device actions still take one API request each.

A remembered student login has a fixed expiry. Flask previously returned a replacement cookie on every background read, allowing a late student response to overwrite a newer teacher login. Ten authenticated reads with the same disposable remembered session produced ten replacement cookies at `4aea6c7` and zero after this change. The role-switch regression also checks token revocation and the teacher session after sign-in. Real phone delivery still needs verification on a configured device after an approved release.

With the same Python 3.12 and Radon 6.0.1 method, the repository mean MI moved from 46.486207 to 46.553595. The sessions module moved from 48.32 to 50.78 and the notification routes module from 36.89 to 36.73. The original repository floor is 46.201737 (rounded).

## Snapshot and restore verification

The CLI, daily schedule and teacher download share the read-only SQLite snapshot implementation in `backup.py`. A scheduled snapshot has a 20-second budget and the CLI has 60 seconds. Both check free space, include committed WAL pages, verify the standalone database, and sync it before publication. Publication needs hard-link support in the private backup directory. A filename collision preserves the existing snapshot. The weekly drill still operates on a disposable copy. To roll back the implementation, revert this change and restart the service. Existing backup names and files need no conversion.

At the PR baseline `085d2f1`, the maintenance suite ran 10 tests. The first snapshot changes brought that to 12, including committed versus uncommitted WAL data and publication collisions. The targeted launch checks for retained backups and restoration also passed on disposable databases.

A first offline restore and a before-restore safety copy use the same private staging and no-overwrite publication as backups. The CLI validates a staged copy, closes SQLite, syncs the file and then publishes it. When replacing an existing destination, it first preserves a verified safety copy and performs the restore through SQLite. The maintenance suite now includes both the full offline CLI round trip with a synthetic receipt and an interrupted first restore. These tests use temporary directories.

## Member inbox query baseline

Run `python -m unittest discover -s tests -p test_launch_readiness.py -k reminder_queries`. The fixture compares two bookings for one member with the same two plus 40 recently created bookings for another member. SQLite trace callbacks counted 9 and 49 SELECTs at the prior revision, and 7 and 7 after scoping by owner and folding the reschedule lookup into the booking query. The test compares the actual event payloads with the dispatcher's output for the same member. The inbox skips the dispatch-only content pass and still checks content visibility when displaying each item.

The two additive indexes cover booking-event history by booking and content notifications by owner and time. They are created through the existing schema initializer. Application rollback works with the indexes present. Old teacher clients can still update the two question settings without overwriting unrelated channels.

## Notification UI baseline

The browser reads an existing subscription in one place. Hosted sign-out and account switching retain their 700 ms lookup budget. Teacher device changes return current delivery readiness and device counts in the mutation response. The client still understands an older server that returns only `ok`. The responsive preference controls retain their form names and DOM order.

Across the style fragments, this change reduces source size from 527,529 to 525,704 bytes and literal `!important` occurrences from 2,128 to 2,115. A Chromium comparison against `085d2f1` covered all descendants of the student settings, teacher settings, and slot-watch panels at 320, 430, 600, 650, 760, 900, and 1440 px. All 2,450 element/viewport pairs matched in computed styles and bounds. The browser contract also exercises an unsaved checkbox during device connection and disconnection, with one API request per action.

## Public page assembly

The shared calendar and public business footer are cached in `studio_page.py`. The two-entry cache is keyed by the Seoul date, the public footer values, and whether the administrator link is visible. Session bootstrap, post visibility, account-specific navigation and HTTP responses are generated outside that cache. Restarting the process clears it.

On a disposable local Flask request for 2026-12-17, the 1,595,610-byte shell had identical SHA-256 before and after caching (`dbd616aa69f88ffe8e2234d8300f2a4ee1b1e71af749905500c75e7137f18a9c`). The median warm call to `studio_page_with_business()` across five batches of 20 calls fell from 9.51 ms to 0.006 ms. This measures shell construction inside Python. Network, database bootstrap and browser rendering are outside the measurement.

## Board and Beatitudes reads

Both feeds use `studio_board.py` to read reactions and comments for visible posts in batches of up to 400 IDs. The board applies its audience filter in SQL. Anonymous visitors receive public posts with empty comments. A teacher can still see all board visibilities. Video-presence queries use the existing primary key and leave the media BLOB in SQLite. The public article renderer uses the same public row for its metadata and body.

Run `python -m unittest discover -s tests -p test_launch_readiness.py -k board_list_query_count`. For a signed-in student, expanding the fixture from 2 to 32 visible posts increased SELECTs from 12 to 132 before batching. The same requests now take 6 SELECTs each. The regression also checks per-account reactions, private comment identifiers, video presence, and public article visibility.

## Push registration ownership

A returning browser can reconnect the same push subscription to its new account. A different key pair cannot replace another account's device. Device-limit refusals release the SQLite transaction before returning, and an expired delivery removes only the registration used for that attempt. The maintenance tests cover key padding, account switching, a refreshed device, and lock release. No provider credentials or live deliveries are needed.

## Reproducible quality baseline

| Indicator | Starting PR head `085d2f1` | Through `489a8d3` | Through `248a81f` | With the MI gate |
| --- | ---: | ---: | ---: | ---: |
| Top-level production Python files | 30 | 31 | 32 | 34 |
| Mean file Maintainability Index, out of 100 | 46.20 | 46.04 | 45.13 | 46.49 |
| Median file Maintainability Index, out of 100 | 46.32 | 44.32 | 44.77 | 46.77 |
| Radon function blocks with cyclomatic complexity at most 10 | 355 / 474 | 362 / 481 | 376 / 495 | 396 / 518 |
| Maintainability Index for `app.py` | 0.00 | 0.00 | 0.00 | 0.00 |

Use Python 3.12 and Radon 6.0.1 in a separate analysis environment. Run this from the repository root at either revision. Radon is optional development tooling. Its file score combines size, complexity, vocabulary and comments. The arithmetic mean weights each file equally. It covers Python only. The 88/100 project target remains unverified. Track the query counts, responsive behavior and CI outcomes alongside this measure.

```python
from pathlib import Path
from statistics import mean, median
from radon.complexity import cc_visit
from radon.metrics import mi_visit

sources = {p.name: p.read_text(encoding="utf-8") for p in Path(".").glob("*.py")
           if not p.name.startswith("test_")}
scores = {name: mi_visit(source, True) for name, source in sources.items()}
blocks = [b.complexity for source in sources.values()
          for b in cc_visit(source) if type(b).__name__ == "Function"]
print(len(scores), mean(scores.values()), median(scores.values()), scores["app.py"])
print(sum(c <= 10 for c in blocks), len(blocks))
```

The Maintenance contracts workflow enforces the unrounded mean from `085d2f1` and prints each module's MI alongside its original value. The baseline file records the immutable revision, tooling, and its 30 module scores. The check also verifies that their mean still equals the original floor before scoring the checkout. All current top-level production Python files participate, including new modules. At the quality-gate checkpoint the original 30 modules alone averaged 46.212667. Running the guard against the 32 files at `248a81f` failed at 45.128290 as expected.

Use `python scripts/measure-quality.py --compare-ref 248a81f` to reproduce the function comparisons. Modules added or removed are labeled in the MI table. The optional CC comparison includes methods and nested functions, pairs definitions by name and compares syntax trees to exclude formatting changes. Aim for CC at most 15 on new functions and 20 on edits. A legacy hotspot can improve incrementally with focused regression coverage. Review the actual code and measured behavior whenever the file population changes. The 88/100 aspiration remains open.

At this checkpoint, `studio_action` moved from 124 to 16, down from 182 originally. The route owns the transaction and chooses the authorized role once. The student notebook handles both the student mutation and teacher read paths. The action tests exercise the role matrix, Unicode duplicate matching, owner isolation and retries. The 25 added production functions have CC at most 13. Nine of the ten edited functions are at or below 20. The remaining one is `studio_accounting.snapshot`, down from 110 to 99 after consolidating the two monthly cash-flow calculations. The next increment should address the duplicated report work between student transactions and the whole-studio report, with parity tests for live and legacy payments, refunds and adjustments. [Module and function measurements](quality/maintenance-report.md)

Run test files that import the application in separate processes so each suite gets its own temporary database. GitHub's launch-readiness job now installs the repository-pinned OCR packages and exercises the packaged engine. The local registry did not provide those packages. Real-device push delivery, provider billing and a production restore remain separate operational checks.

## Saved posts and lesson inboxes

The board and Beatitudes use the same account-scoped lookup for saved post IDs. With 100 synthetic saved posts containing 8,192 text bytes each, the old lookup returned 822,090 JSON payload bytes to Python. The new lookup returned 190 bytes of IDs. Saving either source still checks current visibility, the common 300-item cap and duplicate saves in one write transaction. An existing snapshot keeps its original text and attachment fields.

Teacher threads and website notices now join questions directly to a note of the same owner. Website notices select neither question text nor the note body. Teacher threads retain the original 160-character preview. Five previously sliced lists now apply their existing limits in SQLite before decoding records. Run the launch-readiness tests matching `scrap_sources` and `lesson_question_projection` for the import, ownership, legacy key and retry contracts.

## Availability reads

`studio_schedule.py` now checks a day's candidate intervals against one SQLite result. The calendar, booking validation, manual booking and slot watches retain their original working hours, exclusions, lead times and blocked statuses. Availability is read from the caller's connection each time, including during a booking's write transaction. No cross-request availability cache is used. The 25-minute fixture went from 20 SELECTs to 1. Run the launch test matching `slots_use_one_day` for all supported durations and adjacent interval boundaries.

## Lesson-note writes

The saved-item owner and kind checks, payload persistence and attachment validation live in `studio_items.py`. The lesson-note module handles booked, historical and teacher-private notes. Draft validation and private-note editing use the same owner and booking checks. Queries for an existing note return at most one matching payload. The route keeps the role checks, transaction, and initial publication notice.

Run the launch tests matching `booked_note`, `lesson_materials` and `future_dated_lesson_note`. They cover older clients omitting optional fields, editing a note after a booking is cancelled, duplicate notifications, cross-account access and historical notes without matching reservations.


## Workspace reads

The workspace now fetches booking dates and student display names in a single query for its authorized notes. A separate query fills missing fields on older saved daily posts using currently published sources. The learning overview and note conversation use the same owner-matched note lookup. These reads leave stored snapshots untouched.

Run the launch test matching `workspace_metadata`. After the first request creates a referral code, adding 24 historical notes and 24 saved posts used to increase workspace SELECTs from 6 to 78. The updated endpoint issues 5 with either fixture. The test also checks historical dates, a booking referenced by a different owner, retained URL values, boolean video flags, and unpublished sources.


## Student edits and material details

Student lesson edits and annotations share an owner-checked write path in `studio_lesson_notes.py`. Annotation updates and clears affect the latest matching record. Student edits leave the teacher's note intact. The lesson conversation and material detail now apply the existing parent ID filters before decoding stored JSON. The original record IDs, timestamps, ordering and response fields are preserved.

Run the launch test matching `student_note_changes`. For one material, the prior endpoint decoded 26 vocabulary entries and 25 annotation records. The updated endpoint decoded the one matching record of each kind. The same test exercises a cross-account write, a teacher request for private annotations, invalid ranges, repeated student edits, and clearing an annotation.

## Rendering and loading measurements

| Operation and fixture | At `248a81f` | With the MI gate |
| --- | ---: | ---: |
| Calendar serializer peak Python allocations, 2,000 events | 2,832,672 bytes | 1,605,006 bytes |
| Calendar serializer median of nine warm runs | 22.17 ms | 20.61 ms |
| Teacher notebook SELECTs for vocabulary and saved posts | 2 | 1 |
| Image verification attempts for 16 valid inline images, 6 displayed | 16 | 6 |
| Inline stylesheets parsed by Chromium from the style fragments | 227 | 209 |
| CSS fragment source size | 525,704 bytes | 525,448 bytes |

Run `python scripts/benchmark-calendar.py` and pass a checkout directory to measure an older serializer. The fixture produced 712,416 identical bytes with SHA-256 `7014b01b3b9e0ace69f6126871c5117390115af62e93126dd7f94b611ae3015d`. The benchmark traces allocations separately from timing. The feed route also consumes its SQLite cursor directly.

The stylesheet change joins only adjacent anonymous style elements. Chromium produced the same 3,707 ordered CSS rules and identical rules for every named sheet. The teacher notification device action still uses one API request per mutation. No additional runtime package is needed. Tests matching `notebook`, `word_preview`, and `rich_formatting` cover the affected read, document and rendering paths.

## GA4 internal and development traffic

Analytics uses one consent and exclusion policy before mounting its existing
isolated, allowlisted statistics frame. The server's production-environment
gate serves no analytics client/frame on local, staging, review or core-launch
environments. After successful teacher authentication, a first-party boolean
cookie marks the browser, and the existing client persists the exclusion in
browser storage so logging out and testing via a student account remain
excluded. No user identifiers, IP addresses, or test event payloads are sent to GA4
for this purpose. Automated browsers advertising webdriver are excluded.

For manual testing in a fresh browser, visit the normal site with
`?analytics=off` before any navigation, or select **방문 통계 설정 → 이 브라우저
통계 제외 (테스트용)** in the footer. Use the footer to undo the exclusion while
signed out, from a normal URL without the opt-out parameter; consent remains a
separate requirement. The cookie lasts 365 days, while browser storage persists
until explicitly cleared; different devices/profiles need their own setting.
Do not enable analytics just for testing. Previously collected traffic is not
removed, and GA4 auto-collected iframe paths need a separate live-property
review after deployment.

Verification on PR #313: 56 structure, 92 isolated launch-readiness, 16
maintenance, 3 operations, 8 accounting, 2 captions, 18 diary, 9 Python and
3 Node learning-core checks passed. The structure test also executes five
offline analytics client cases (consent, allowlisting, opt-out/reset,
teacher/login persistence, automation and cross-tab updates). Repository mean
Python MI stayed 46.553595 (above the 46.201737 original floor); adjusted
analytics endpoint CC is at most 4 and teacher login remains 14. Local
Playwright Chromium could not launch because its executable was unavailable;
browser CI and real-property validation remain pending. No production data,
GA4 settings, billing or deployment was changed.

## PR 313 follow-up at e3cbda3

[Owner checklist](https://github.com/blissfulstudio190/blissful_English_Studio/pull/313#issuecomment-7798822590). Track Python 3.12 / Radon 6.0.1 against the higher starting mean 46.553595 and historical 46.201737. Use synthetic accounts and mocked providers throughout.

- [x] Journal reads, writes and correction concurrency. With a topic, 8 KiB recording and 8 KiB image on each of 1, 30 and 100 days, SQLite SELECT counts went from 8/211/701 to 1/1/1. Response SHA-256 prefixes match at 8f719bf25c94, caf5fdf73842 and 0f972211c3d2. Owner and day joins select metadata only. The route moved from CC 91 to 13. An expiring correction claim blocks overlapping paid work until release or worker timeout. Twenty Journal tests cover sharing, privacy, retries and quotas.
- [x] Learning and diary workflow filters cover common source, playback, Reader markup, shell and styles on PRs and tracked pushes.
- [x] Accounting snapshot CC 99 → 19. In-memory SQLite, 200 orders and bookings, 40 refunds, Korea time 2026-12-14. Monthly management reads 12 → 6 and the scoped student read stays at 4. Median of 30 calls in the first runs was 8.765 → 4.108 ms and 2.278 → 2.257 ms respectively. Shared-host times vary. Sorted JSON SHA-256 prefixes matched 4d27dc9c7fe6 and 00f0f302dce2. Nine tests include an independent prior-period comparison with adjustments, fractional passes, voids and a no-show.
- [x] Purchase CC 89 → 17, bank preview 72 → 16 and depositor edits 26 → 17. Forty synthetic same-amount competing bank orders took 46 → 5 SELECTs for one successful purchase. The transaction reads the member under the write lock and checks prior remitters in one indexed join. Preview groups unused deposits by amount before matching. All 20 relay tests and 92 launch tests passed locally, followed by the focused trial and bank checks.
- [ ] Frontend payload, CSS cascade and shared Reader lifecycle.
- [ ] Notice projections, dispatch and voice deduplication.
- [ ] Recovery, GA4, final measurements and CI.
