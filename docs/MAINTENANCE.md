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
- [x] Startup and public assets. Build the template once from the same allowlisted fragments. Only fingerprinted public scripts use immutable caching. The HTML and student APIs stay uncached. A signed-in student receives study scripts and a teacher also receives accounting. Guest signup and overlapping bootstrap attempts load each group once. Local Chromium checks covered role transitions, sign-in recovery and preloads.
- [x] CSS cascade. Identical selector, property and enclosing rule groups had 645 earlier declarations overridden at equal or higher priority, now 55. The scan skipped custom properties, vendor prefixes and commented values. Removed 592 redundant declarations. Literal `!important` uses fell from 2,115 to 2,038. Kept uncertain fallbacks and responsive exceptions. On offline Chromium, 27 screenshot hashes and 8,334 element comparisons (sorted computed styles and bounding boxes) matched the pre-cleanup markup. Views were account, student, profile, My Lessons, teacher profile, Reader, accounting, passes and authentication at 360, 768 and 1366 px, height 800. Scripts, motion and external resources were disabled for this static comparison. Separate interactive tests cover compact layout, controls and accessibility.
- [x] Reader and inline Shadowing share word lookup and microphone ownership. At 4,096 tokens the last-word lookup takes at most 14 array reads. A late permission grant or stale stop callback cannot replace the next recording. The dock chooser reuses the same visible list during refresh. Teacher and student browser tests covered full pages, repeated selections, voice fallback, recording, feedback and cleanup.
- [x] Notification dispatch CC 73 → 8, site inbox 69 → 9 and content permissions 31 → 14. Shared claims retain per-channel event IDs and cumulative limits of 3, 6 and 10. Verified the authorization gate, 13 persisted reminders even with a full send budget, independent channel choices, generic lock-screen text and zero replays after uncertain delivery. The provider mocks do not establish live phone delivery.
- [x] Voice assessment CC 53 → 12. A short-lived keyed digest prevents concurrent identical submissions per owner without storing text or audio. An accepted attempt still consumes quota on timeout. The mock returned one success, one overlapping 409, one later timeout and a quota refusal, for two provider calls. TTS reuse required consent and made two reservations across three successful requests by two users. Diary transient retries remain limited to one with a separate shared-budget check.
- [x] Recovery and analytics. All 16 maintenance cases passed with disposable databases, including committed-only WAL snapshots, rotation, collision protection, private restore safety copy and failed publication. Six offline GA4 client cases ran through the structure suite, including an opted-out student test browser across practice, logout and return, automated browsing, owner exclusion, cross-tab changes, consent and reset. Live GA4 property and Render/provider delivery remain outside this offline verification.

### Follow-up evidence

For a paired run with the same disposable fixtures, time 30 calls after setup and use the median. Count SQLite statements with trace callbacks separately from timing. Results include the Flask test client for Journal and page responses. Accounting measures the Python report directly.

| Workload | Reads before → after | Median ms before → after |
| --- | ---: | ---: |
| Journal, 1 day | 8 → 1 | 1.376 → 1.271 |
| Journal, 30 days | 211 → 1 | 1.961 → 1.637 |
| Journal, 100 days | 701 → 1 | 3.645 → 2.483 |
| December report with comparison | 12 → 6 | 9.255 → 4.697 |
| Student transactions | 4 → 4 | 2.587 → 2.495 |
| Guest home response | — | 14.234 → 4.806 |
| Teacher admin response | — | 18.284 → 8.214 |
| Student home response | — | 16.947 → 6.529 |

The bank history test traces one SELECT for 40 competitors whether prior remitter digests exist or not. It verifies zero expansions of legacy case variants without history and one for an actual historical collision. The full purchase fixture still returns HTTP 200 with five reads.

The composed source fell from 1,600,218 to 1,583,623 bytes. Layer files fell from 526,120 to 508,402 bytes and JS source grew from 907,266 to 908,389 bytes. The compressed core, study and accounting groups transfer 188,943, 30,313 and 10,375 bytes respectively when needed. Home HTML fell from 1,607,269 to 790,923 bytes and teacher HTML from 1,607,307 to 791,451 bytes. With Python tracemalloc started immediately before warming three roles and garbage collection afterwards, retained allocations fell from 12,351,030 to 5,639,543 bytes. The intermediate per-role cache retained 23,435,770 bytes and was replaced. This measures allocations for these requests only.

Chromium medians across four fresh contexts on a local threaded Flask server. Visit each route twice in the same context. Block HTTPS dependencies and service workers, wait for load and session readiness plus 120 ms. Read Navigation and Resource Timing and CDP Performance metrics. Count same-origin responses with positive transfer size plus the document. API counts include observed requests. Median counts may be fractional. The request window and shared host introduce noise. Cold loads can fetch more files and home layout did not improve.

| Page | Encoded bytes before → after | Transfers | API calls | DOMContentLoaded ms | Script ms | Layout ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Home cold | 1,882,634 → 1,255,213 | 11 → 11.5 | 4 → 3.5 | 845.25 → 782.25 | 180.83 → 99.91 | 81.23 → 97.04 |
| Home warm | 1,607,417 → 791,071 | 5 → 5 | 3 → 3 | 329.75 → 221.80 | 65.30 → 40.14 | 9.98 → 10.91 |
| Teacher cold | 1,882,609 → 1,296,384 | 11 → 14 | 4 → 4 | 875.35 → 740.90 | 183.71 → 107.20 | 86.68 → 72.52 |
| Teacher warm | 1,641,642 → 791,572 | 7 → 6 | 4 → 4 | 300.00 → 240.15 | 64.63 → 27.89 | 6.79 → 5.75 |

### Quality gates and remaining work

Run `python scripts/measure-quality.py --compare-ref e3cbda3937d9fabf15dca2c4dbf614a8db169cd5` with Python 3.12 and Radon 6.0.1. Both unrounded floors are enforced. Mean MI went from 46.553595 to **46.926954**. The mean includes new modules. File-level changes include regressions, especially in the template composer. Across the comparison, 76 new functions have maximum CC 15 and 19 edited functions have maximum CC 19. The original 182-CC `studio_action` remains at 16. The next legacy hotspots are `init_schema` (71), `student_certificates` (67) and `learning_materials` (56). The entry point grew from 6,078 to 6,169 lines despite moving out asset composition, bank relay matching and pronunciation feedback.

| Changed production module | MI at e3cbda3 | MI after |
| --- | ---: | ---: |
| app.py | 0.00 | 0.00 |
| studio_accounting.py | 0.04 | 0.00 |
| studio_accounting_routes.py | 32.85 | 32.80 |
| studio_diary.py | 15.85 | 15.99 |
| studio_page.py | 55.89 | 55.39 |
| studio_sessions.py | 50.78 | 51.31 |
| studio_assets.py | new | 55.71 |
| studio_bank_relay.py | new | 47.91 |
| studio_pronunciation.py | new | 49.77 |

Use **88/100** as a review target. Award each category only when all its checks have supporting evidence. Treat any known critical security, data integrity or financial defect as a release blocker regardless of points. No studio-wide rating is asserted here.

| Points | Required review evidence |
| ---: | --- |
| 25 | Financial, pass, booking, refund and receipt parity with concurrent and repeated submissions |
| 20 | Authorization, account isolation, consent, private caches, exclusion and failure-path checks |
| 20 | Both MI floors, changed-function CC targets, and review of module boundaries and duplicate logic |
| 15 | Repeatable query, latency, memory and transfer improvements with documented tradeoffs |
| 10 | Desktop and mobile visual parity, keyboard accessibility and interactive Reader regression checks |
| 10 | Complete green CI on the actual PR head, offline recovery and documented operational limits |

Local checks passed for 97 launch, 56 structure, 24 signup browser, 20 Diary browser, 20 Diary, 20 bank, 12 receipt, 9 accounting, 3 operations, 2 caption, 2 speech cache and 9 Python plus 7 Node learning checks. Two of five local PDF checks needed the pinned OCR engine and model, whose package downloads returned HTTP 403. Use the Launch readiness CI job with those dependencies for the authoritative result. Check the latest PR #313 head and its seven pull-request workflows before approval. Keep final SHA-specific results in the handoff so recording them does not change the tested commit. No production data, live settings, provider calls, merge or deployment were used.

## Daily backup and notification scheduler (Render)

The existing five-minute `blissful-studio-notifications` Cron Job can run
both tasks without provisioning another paid service. In Render, set its
start command to `python notification-cron.py` (remove the old wrapper that
skips the entire script when push notifications are disabled). Leave the
five-minute UTC cron expression unchanged. Keep the web service's persistent
disk and database path unchanged. Set `PUBLIC_BASE_URL`, `NOTIFICATION_KEY`
and `BACKUP_KEY` in the Cron Job environment; BACKUP_KEY must exactly match
the existing web service value. Never copy a secret into GitHub, a chat or a
log. The same workspace's administrator must configure it directly in Render.

Backup time is Korea time: 03:00, with catch-up checks at 03:15, 04:00, 12:00,
and 20:00 (each has a five-minute window). The cron first queries the
authenticated, no-store status endpoint. If today's daily snapshot and this
week's isolated restore evidence are complete, it skips creating a new backup.
If not, it requests the existing atomic daily/weekly snapshot and checks
completion. The retained-file naming, seven daily and four weekly retention,
integrity checks, and restore-copy implementation are unchanged. An explicitly
invoked `python notification-cron.py --backup-only` checks immediately
regardless of time, without sending notifications. Notifications retain their
existing enablement checks and are not blocked by backup failures.

After deploying, verify that the Cron Job's log reports "Database backup and
isolated restore verified" (or "Database backup: already verified") and the
teacher System Status reports both checks healthy. The absence of restore
evidence is not itself proof of database corruption. Do not clear historical
incidents to disguise a failing check. Until scheduled backup is verified,
download a manual backup from the administrator's private database screen
and keep it in encrypted external storage. Restoration must use an isolated
copy, never the live database. A successful local restore drill does not
verify the off-site copy.

### Persistent storage incident (January 2027)

The persistent disk was configured at 1 GB and automatic snapshots failed the
conservative free-space check. Do not lower that guard or discard the last
known-good snapshot. Increase capacity in Render (owner approved 10 GB; actual
change and recovery must be verified in the dashboard). A weekly name now
links the verified immutable daily snapshot instead of consuming a duplicate
copy on the same disk; the storage summary counts shared inodes once.
The weekly restore drill uses a private disposable temporary directory outside
the permanent backup folder. Retention keeps seven daily and four weekly names;
rotation waits for successful weekly restore verification and skips live database
aliases. Existing files require no conversion. Daily attempt evidence is separate
from restore and outside-copy evidence and keeps a failed attempt pending for
retry. Administrator alerts at 80% and 90% are deduplicated separately. A separate
backup warning uses the same free-space requirement as the snapshot writer,
even before the disk reaches 80%. The
administrator system status displays the most recent local backup timestamp.

The four outside-backup settings were not listed as direct Render web-service
environment variables at inspection (linked environment groups not verified). Do not describe any remote backup as verified until the private
bucket is connected, a new encrypted backup arrives, and a downloaded copy is
decrypted and restored in isolation. Maintain an independently secured passphrase
and never upload the database, keys or credentials to GitHub.

Moving large media to object storage is a separate staged operation: inventory
aggregate bytes by source (Reader documents, lesson attachments, image/video
posts), retain access-control checks server-side, use private object keys scoped
to owners, checksum and verify each copied object, keep current local data and
fallback reads during cutover, test guest/member/teacher access and deletion
semantics, and only remove originals after a verified restore and explicit
owner approval. Existing shared recordings are distinct from temporary
Shadowing recordings; do not purge previously consented shared recordings.

### Outside backup copy (December 25, 2026)

The daily and weekly files share a disk with the live database. When all four settings below are on the **web service**, the same scheduled run also sends an encrypted copy to S3-compatible storage at another company. Without them nothing changes, and System Status says the backups are only on this server.

| Setting | Value |
| --- | --- |
| `OFFSITE_BACKUP_URL` | `https://storage-address/bucket-name` |
| `OFFSITE_BACKUP_KEY_ID`, `OFFSITE_BACKUP_SECRET` | A key that can only read and write this private bucket |
| `OFFSITE_BACKUP_PASSPHRASE` | 20 or more characters, also kept somewhere outside Render |
| `OFFSITE_BACKUP_REGION` | Optional; `auto` unless the storage company names one |

The file is encrypted (AES-256-GCM) before it leaves. Seven daily copies replace one another and the first copy of each month stays. Each upload's size is checked. A failed copy keeps the server's own backup, leaves the day pending so the next window tries again, and turns System Status critical once 36 hours pass without a copy.

**Losing the passphrase makes the copies unreadable, and nobody can recover it.** To restore, download a copy and run `python studio_offsite_backup.py copy.enc restored.sqlite3` with the passphrase set, then follow the isolated restore steps above. Do this once after setup. Only a stand-in storage service was used in tests.

## Analytics quality and reporting (December 2026)

- GA sources live in `frontend/analytics/` and are composed only into the
  existing consent-gated client and blank-frame endpoints. The transport frame
  replaces its initial history entry with the first canonical reporting URL
  **before** loading Google; it never changes frame history again. Manual page
  views and other events set the current allowlisted URL/title/referrer as tag
  context and explicit event parameters. No raw application URL, member ID,
  post ID, memo, title, file name, text, recording, answer, or score is sent.
- Nonproduction, review, demo/test checkout, authenticated teachers, browser
  automation, manually opted-out browsers and explicit bank test checkout are
  excluded. `?analytics=off` on an HTML entry point also sets the exclusion
  cookie server-side. Session-dependent scripts and frame responses are private
  and non-cacheable; revocation or exclusion in another tab stops collection
  and discards queued events. Existing prior GA data cannot be reclassified.
- Public Favbread and signed-in Reader, My Journal, Lesson Notes, Lesson
  Materials and My Vocabulary use fixed reporting paths. My Learning tab
  changes emit one page view, not an additional overview view. The optional
  #338 speaking tab uses its two known exam button values; the implementation
  is compatible with the tab when that independent PR is merged, not a new
  exam implementation. Teacher versions of all these pages remain excluded.
- Sharing a journal as pictures sends `share` with a fixed `method` and
  `content_type` only. In GA4 see Reports > Engagement > Events > share. The
  numbers cover consenting, non-excluded visitors, not every share.
- Active participation is an estimate: focus/visibility, trusted interaction,
  a 60-second inactivity ceiling, 30-second checkpoints, and final best-effort
  flush on tab hide/route switch/pagehide. Long passive reading/listening can
  be undercounted; no keystrokes, pointer coordinates, or content are retained.
- Funnels: use `page_view` by page title, `trial_interest`, `generate_lead`,
  `signup_email_verified`, `signup_phone_verified`, `sign_up`, `cart_added`, `checkout_started`, `order_submitted`, `purchase`,
  `trial_booked`, `lesson_booked`. New step events follow valid user actions or
  successful order responses, not arbitrary form submissions; an order is
  **not** a payment. Purchase uses the existing fixed SKU/amount and hashed
  transaction ID, observed payment confirmation only; local duplicate guards
  complement GA transaction-ID deduplication. Do not interpret this as an
  accounting ledger; purchases without consent or an observed confirmation
  can be missing.
- Use `pageTitle` or page path **plus query string**, not path alone, to
  distinguish the SPA sections. Exclude `/analytics-frame` from historical
  report comparisons; 148 of 410 page views in the Dec 12–18 sample were this
  transport path. Example approved channel tags: `?utm_source=naver&utm_medium=organic`,
  `?utm_source=daangn&utm_medium=qr`, `?utm_source=instagram&utm_medium=social`.
  Known search/social referrers are canonicalized; unknown referrers, free-form
  campaign names, and arbitrary tracking parameters are not collected.
- Post-deployment owner checks (no production settings changed in this PR):
  In GA4 web stream Enhanced Measurement, turn off page changes based on browser
  history when manual page views are used. Official Google reference:
  https://developers.google.com/analytics/devguides/collection/ga4/views .
  Check DebugView/Realtime or the next processed reporting interval for one
  canonical page event per navigation, zero new `/analytics-frame` views,
  and no events from an opted-out browser. Mark desired business outcomes as
  key events in GA4 and create a funnel exploration based on the above event
  names. Keep historical results separate; do not delete the analytics property
  or replace the data stream. Validate in a controlled nonproduction mock before
  observing normal consented traffic; do not generate artificial live purchases.

## Incremental quality maintenance (December 18, 2026)

- The fingerprinted `speaking` bundle is fetched only on entry to the student
  speaking tab. Keep its library before its controller and preserve the retry
  path; do not eagerly include it in core. The navigation and account
  certificate code now lives in `frontend/js/account-navigation.js`, loaded
  immediately after `booking-and-account.js` to preserve shared scope.
- Payment adjustments project only the targeted purchase/refund rather than
  rebuilding the entire ledger during the transaction. Keep projection rules
  for excluded/test/legacy entries centralized. SMS acceptance and redacted
  provider evidence are separated from outbound transport.
- For the audited base commit 12b7e1a, core was 803,801 bytes raw and 235,476
  bytes gzip; after splitting speaking, 738,296 raw and 215,299 gzip. These are
  deterministic bundle sizes, not measured load times or Core Web Vitals.
  The quality workflow now publishes mobile and desktop Lighthouse lab reports
  and bundle sizes; lab results are not real-user field measurements.
- Maintainability is guarded by the previous production mean MI floor; do
  not weaken complexity gates to raise the score. Prefer small, tested
  extractions over wholesale rewrites or metric-only changes.
- Repository owner: protect the default branch with PR-only changes and the
  always-running `offline-maintenance` and `baseline` checks after verifying
  their exact check names and reviewing the open PRs. Do not require
  path-filtered jobs unconditionally, as otherwise unrelated PRs may be
  blocked. This code change does not change repository protection settings.
- After deployment, check production mobile portrait/landscape and desktop
  usability, GA4 consent/exclusion behavior, and real-user performance.
  Investigate recurring HTTP 503/429 using service logs and correlated request
  timing; do not infer a root cause from counts alone. Keep backup/restore
  evidence and review it without restoring to the live database.

### Automatic maintenance page

`python maintenance-switch.py` runs every minute as its own Render Cron Job, so it works while the site is down.
It shows the maintenance page while Render swaps in a new version, or after three failed health checks,
and removes it after three good ones. A page switched on by hand has no `?auto=1` mark and is never touched.

Settings, on that Cron Job only: `RENDER_API_KEY` (limit it to Services write and Deploys read, and never put it on the
web service or in the repository), `SITE_SERVICE_ID` (the web service; Render reserves `RENDER_SERVICE_ID`), `PUBLIC_BASE_URL`, `PRIVATE_BASE_URL` (the web service's
internal address and port) and `MAINTENANCE_SWITCH`. Until the last is `on`, the job only logs what it would do.
To stop it, suspend the Cron Job, then check that Maintenance Mode is off on the web service.

### Public mobile startup and bounded document rendering

The canonical unauthenticated homepage is composed from the same header,
calendar, introduction and footer source as the full app, omitting unused
private header destinations. The calendar hydrates its server-rendered month
in place, avoiding rebuilding it at startup or on same-month date changes. It contains no
student, teacher, finance, document, or journal screens. The explicitly
requested app/deep-link routes, authenticated and staging/review pages retain
the existing role-aware application shell. Public navigation enters the
existing app via same-origin URLs; a narrow allowlist replays only non-mutating
navigation actions after verified guest startup. Account verification
fragments are kept in the browser fragment. Authenticated app routes are not
yet all independent bundles; no layout or private permission contract was
rewritten to force an arbitrary score.

The home stylesheet preserves cascade/media order and removes only selectors
requiring IDs or classes absent from the guest markup and JS vocabulary. Optional/negated functional
selectors are deliberately kept; generic and unknown rules are not discarded.
The CSS and home calendar/navigation scripts are fingerprinted cacheable
assets; session HTML and private responses remain no-store. The homepage uses
only its existing Gowun Dodum and variable Noto Sans KR fonts. Gowun Dodum is served
by this site from `static/fonts` with every character available, on every page; rebuild
it with `scripts/build-gowun-dodum.py`. Noto Sans KR is subset to static public UI
characters (never runtime business/session data; other text falls back to system fonts). Calendar date formatting avoids ICU initialization during the
first paint. Native-app user agents retain the full integration shell, and guest
visibility restoration checks for an account change. Responsive
WebP variants are derived from the original banner/wordmark. Existing logos
and shortcut icons remain unchanged.

Reader and Lesson Materials continuous PDF surfaces share a bounded distant-
page removal policy. The currently read page and nearby pages are protected;
unloaded pages preserve their original aspect ratio and can load again.
Reader skips eviction during editing/selection, and obsolete PDF fetches are
cancelled when pages leave the viewport. Persisted annotations/reading
positions and speech plans remain authoritative. The cap is a soft limit:
visible/nearby and active pages can exceed it. Existing shared speech state
rules are not replaced by a parallel controller.

The source-level CI budget for the new guest home is HTML <60 KB raw,
CSS <80 KB gzip, and JS <10 KB gzip; Lighthouse reports mobile/desktop lab
scores separately. These enforce deterministic payload sizes without requiring
a flaky single-run external-font/network score. Continue to measure field
performance and signed-in routes after deployment; do not treat lab scores as
a production guarantee. The previous full app remains available at
`/?page=home` for regression checks and entry from the lightweight home.

## Site-wide loading and response time (2026-12-25)

- **Stylesheet.** `studio_assets.external_styles` joins the head's style blocks, in cascade order, into one fingerprinted `/studio-assets/styles-<sha256>.css`. It was 1.1 MB of inline CSS in every no-store member and teacher page. The server refuses to start on an unbalanced block, because a joined file cannot recover as separate style elements do. `load_studio_page` still returns the inline source for tests and review pages.
- **Shipped files.** Images and music under `/static` are public for one day. Unversioned JS and CSS revalidate on each use. `index.html`, missing files and staging stay no-store. A replaced image can take up to a day to reach a returning browser; rename it if that matters.
- **Lesson-note files.** The current client sends `X-Studio-Attachments: deferred`, and `studio/workspace` then returns only each file's name and `note_id`. `studio/note-attachment` returns the file under the same owner and teacher rule. Without the header the response is unchanged, so tabs opened before a deployment keep working.
- **Indexes.** `studio_items_note_booking` and `studio_items_material_title` are additive and can be dropped. Queries must repeat the indexed `json_valid` expression to use them. First startup builds them once.
- **Browser.** Page changes scroll once, before paint, instead of forcing a second style and layout pass. Simultaneous reads of the workspace or the same slots share one request, never across a write.

Lab medians on synthetic data (60 members, 1,800 notes with 300 300-KB files, 600 700-KB materials), not production measurements. Browser: Chromium, 390 px, 4x CPU slowdown, 20 Mbps, 40 ms, median of three runs, external fonts unavailable; ranges are two separate measurements.

| Measure | Before | After |
| --- | --- | --- |
| Member repeat load, transfer | 2.6 s, 1,580 KB | 1.6-2.1 s, 482 KB |
| Teacher repeat load, transfer | 2.5 s, 1,642 KB | 1.7-2.4 s, 544 KB |
| Teacher workspace response | 564 ms, 93 MB | 109 ms, 3 MB |
| Navigation badge query | 236 ms | 7 ms |
| Member notice poll | 13 ms | 4 ms |

Next: style recalculation dominates what remains (about 1.1 MB of CSS, 418 `:has()` uses). Production CPU, memory, database size and field performance are unmeasured.

### Fewer style and layout passes (2026-12-25)

Style recalculation on this stylesheet costs about the same whether one or many elements changed, because `html` and `body` carry `:has()` rules. The gain comes from asking for layout less often:

- Adaptive menus take their width from the resize observer, skip notices that change no input, and reuse a measurement taken with the same items and width, checking only that it still fits. Fonts, text size and window changes clear it.
- The error summary checks a message's text before its visibility. The study dock checks ownership and hidden ancestors before geometry. A hidden Reader reads no width.
- Page changes scroll only when the page has scrolled since the last one.
- `#records` (upcoming bookings) and the month grid use `content-visibility:auto`, so they are drawn when near the viewport. Full-page screenshots leave them blank. They clip at the edge, so `#records` keeps room for focus rings.
- The Studio Workspace rail remembers only the teacher's own press, not a resize.
- The guest script drops whole-line comments at build time.

Lab results on the same synthetic data, 390 px, 4x CPU slowdown, 20 Mbps and 180 ms latency; not field data. Each figure is the median of three runs, and the range is two rounds, alternating with main at 87a92f3 ("before"). The machine's speed varies.

| Measure | Before | After |
| --- | --- | --- |
| Member first load | 3.2-3.5 s | 2.4-3.0 s |
| Member repeat load | 2.2-2.5 s | 1.6-2.4 s |
| Teacher first load | 2.9-3.8 s | 2.7-2.8 s |
| Teacher repeat load | 2.8-3.3 s | 1.8-2.2 s |
| Member opens Reader | 654-790 ms | 242-364 ms |
| Teacher opens Reader | 947-1,186 ms | 445-540 ms |
| Teacher opens Students | 618-691 ms | 236-374 ms |
| Teacher first opens the calendar | 512-533 ms | 492-612 ms |

First content paints at about 1.1 s in both. The calendar holds more than 200 upcoming bookings here, which is what keeps it near 0.5 s. Median member menu click to paint fell from about 285 ms to 210 ms, and member pages scrolled at 57-60 fps. Menus showed the same destinations as before in 420 combinations of role, page and width.
Production runs in Oregon, so each request from Korea also pays the ocean round trip.

### First load, server threads and timing (2026-12-25)

- **Study code after the first page.** Home, Booking and the teacher calendar open without the Reader and journal bundle. It is fetched early at low priority and runs once the page has loaded (`loadStudyAfterFirstView`). Until then a button press is held, starts the load at once and then runs. Other pages still wait for the bundle, and so does a mock-test result saved before signing up. A new landing page belongs in `studioLightViews` only if it works without that bundle. The learning overview, where members land, also opens first; its other tabs still wait.
- **Header.** Menus ask for fonts after loading, and read their width again when the page's class changes instead of measuring once with the old width.
- **Footer logo.** Signed-in pages use the 34 KB WebP that guests already had, not also the 114 KB PNG.
- **Threads.** `studio_request_timing.widen_server` raises Waitress's default from 4 to 8 on Render. One AI answer can hold a thread for up to 28 seconds. `--threads` in the start command still wins.
- **Timing logs.** Logger `studio.timing` writes `Slow API request` at 300 ms or more, `API timing` every 10 minutes while requests arrive (count, p50, p95, max and the three slowest endpoints), and `AI call` with the kind, model, seconds, output tokens and outcome. They hold no member, query, body or answer. Queue wait and network time are not included.

Lab results against main at ec4bed05: same synthetic data, cold cache, HTTP/2, 20 Mbps, median of five loads. Not field data.

| First load | Before | After |
| --- | --- | --- |
| Member, phone (4x slower CPU), 180 ms | 2.9 s | 1.9 s |
| Teacher, phone (4x slower CPU), 180 ms | 3.0 s | 2.2 s |
| Member, phone (4x slower CPU), 80 ms | 2.6 s | 2.0 s |
| Teacher, phone (4x slower CPU), 80 ms | 2.7 s | 2.3 s |
| Member, desktop, 180 ms | 1.1 s | 1.0 s |
| Teacher, desktop, 180 ms | 1.2 s | 1.1 s |

Single teacher phone loads ranged from 2.1 to 2.6 s. Teacher pages scrolled at 56-60 fps with the CPU slowed four times. Correction prompts already ask only for the text and short tips, so most AI time is the provider writing.

### Live diary correction (2026-12-25)

AI 다듬기 in the journal sends `stream: true`. `studio_correction_stream.py` reads the provider's event stream on its own thread and passes the corrected text on as JSON lines; the last line holds the status and the saved result. Nothing is sent before the first text, so an early failure keeps its normal HTTP status. If the writer leaves, the correction is still saved. If it fails midway, the unfinished text goes away and the use is returned. Requests without `stream` answer as before, and so do vocabulary and note corrections. The `AI call` log line adds `first text`. Tests use a stand-in provider; no real provider stream was available.

## Unused style cleanup (December 25, 2026)

About 60 KB of the 1.19 MB style source was removed. A rule went only if it needs a class or ID that no source file contains, or if a later rule with the same selector, conditions and importance always replaces it. Nested rules and newer CSS values were left alone. The computed style of every element on the guest, member and teacher pages was compared with main in Chromium and matched. When you delete a screen, delete its rules too.

## 2026-12-26: priority overrides and large feature files

- **Styles.** `!important` uses fell from 3,706 to 3,085. A flag was removed only when, for every rule that can meet it, the same rule still wins by specificity and order.
- **Dead rules.** 279 declarations were removed because another rule matches every element they match and always beats them, judged from the selectors alone. Rules for controls that no longer exist, such as `#mobileNav`, went too.
- **Evidence.** Which rules can meet was read from 2,088 page states recorded while every browser test ran, plus the class lists in the source. States that no test opens rely on the source lists only.
- **Remaining.** Most of the remaining flags still beat an older, more specific rule. Removing them needs that older rule rewritten, one screen at a time.
- **Scripts.** `learning-tools.js` is now eleven files in the same order; the split left the compiled core script byte-identical. The journal's editor, late styles and shared feed left `student-diary.js`. `teacher-reader.js` stays whole.

### Opening a saved lesson file in the Reader (2026-12-26)

- **By reference.** Material and library details send a file's name and a reference (`X-Studio-Attachments: deferred`), not its contents. `POST .../reader/document` accepts `source` (`material_id`, `note_id` or teacher-only `library_id`) and reads the file on the server through `studio_attachment_sources.stored_attachment`, under the same ownership rule. Before, the browser downloaded the file and uploaded it again. Responses without the header, and uploads with `data`, are unchanged.
- **Drawn pages.** `studio_reader_layouts.ReaderLayoutCache` keeps up to 12 MB of recent PDF pages in memory, keyed by file digest. Every request checks access first. Failed or busy OCR is not kept.
- **First page with the document.** Opening a file or saved document sends `layout_page` (0 resumes) and gets that page drawn in `layout`. Pages that need text recognition, and any failure, return null and load separately as before. Page images are JPEG quality 82 (was 88).
- **Older page position.** It loads beside the document instead of before it, and never moves a reader who has started.

Lab result, median of three, synthetic PDFs, local server, 150 ms latency, 20 Mbps down and 10 Mbps up, click to first page image. Not field data.

| Material | Before | After |
|---|---|---|
| 1.6 MB scanned PDF | 4.78 s | 1.44 s |
| 60 KB text PDF | 1.63 s | 1.40 s |

Clicking a material in the list to first page image, same conditions: 1.6 MB scan 4.08 s originally, 1.10 s by reference, 0.82 s with the first page included; 60 KB text PDF 1.31 s, 1.05 s, 0.83 s.

## 2026-12-31: buttons on one row, and another pass over unused styles

- **Buttons.** Every student and teacher page was measured at 1366, 390 and 360px for two-line labels, unequal heights in a row and buttons alone on a row. Kept posts, the student list heading and the post editor's tools now use one row. `test_no_button_stands_on_a_row_of_its_own` checks them.
- **Styles.** A parser found 6 rules for screens that no longer exist and 27 declarations that a later rule with the same selector and conditions always replaces. They were removed. The computed style of 236,178 elements on the student and teacher pages at 390 and 1280px was the same before and after.
- **Remaining.** `readability.html` still holds about 40% of the styles, and about 3,500 `!important` uses remain. They beat older, more specific rules, so removing them means rewriting one screen at a time.

## 2026-12-31: less to download, and words found in their sentence

- **Page code.** `external_page_scripts` in `studio_assets.py` gives each script block of 3,000 characters or more its own fingerprinted file, in its old place. A member's page fell from 535 KB to 226 KB of HTML. The rest comes from the browser's cache on the next visit.
- **Brotli.** Scripts and styles are compressed with Brotli in the background after a restart: 832 KB instead of 1,073 KB for all of them. Requests before that, and browsers without it, get gzip. Without the `brotli` package everything stays gzip.
- **Lab result.** Median of three, local server, 1.6 Mbps, 150 ms, CPU slowed four times, member home until the page appears: first visit 9.6 s to 8.2 s, next visit 3.8 s to 3.2 s. Data on the next visit 537 KB to 257 KB. Not field data.
- **Study words.** 98 of 105 words on the live posts are now found in their sentence, in the form the story uses (`scrapWordSpot`). Before, about 30% of the questions showed only the Korean meaning. A word without a sentence is asked last.
- **Safari's engine.** `diary-verification.yml` runs the loading, reading and practice tests in WebKit too.
- **Styles.** A second parser compared every selector in every list with later rules under the same or wider conditions and found 3 more replaced declarations in 9,795 rules. Nothing else can be proved unused from the source. More reduction means rewriting a screen.

## 2026-12-31: style files split by feature

- **Files.** `readability.html` (545 KB) and `layers-08.html` (134 KB) are now 39 files named after their screen or feature. The largest style file is about 60 KB.
- **Unchanged.** Every rule and its order are the same, compared with a CSS parser on the composed page before and after. Seven style tags were added where one block was cut.
- **Remaining.** About 3,500 `!important` uses, 1,250 color values and 160 font sizes. Merging those changes what people see or needs one screen rewritten at a time.

## 2026-12-31: Toofish rules in one file

- **File.** Toofish's own rules stood in 16 style files. 296 of them are now in `frontend/styles/toofish.html`, in their old order. About 40 stay where they were, because a rule of equal weight for another screen stands between.
- **Removed.** 92 declarations that a later rule replaced in every state that was opened.
- **Check.** On one live page, every computed value of every visible element was read with the old styles and then with the new ones: visitor, member and teacher, 20 screen sizes from 320 to 1460px, the list, its search, an opened post of each kind, comments, words and the editor.
- **Remaining.** The values themselves (colors, sizes, `!important`) are unchanged.
