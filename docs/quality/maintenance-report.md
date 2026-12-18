# Maintenance quality checkpoint

Reproduce with Python 3.12, Radon 6.0.1 and `python scripts/measure-quality.py --compare-ref 248a81f`. The Maintenance contracts workflow publishes new module measurements for each checked revision.

## Application and domain extraction from PR 328

Compared with `acc164c3f70ec1ccbff2a5fde1cfd2afcf507078` using Python 3.12,
Radon 6.0.1 and the existing unweighted root production-module mean.

| Module | PR 328 | Refactored |
| --- | ---: | ---: |
| app.py | 0.00 | 34.07 |
| studio_diary.py | 28.52 | 29.77 |
| studio_lesson_notes.py | 27.19 | 41.26 |
| studio_speech_cache.py | 32.84 | 38.44 |
| Mean | 48.283579 | 48.395010 |

The WSGI entry point initializes the databases and registers the domain routes.
Diary lists still return recording counts. Reading a single saved entry now
omits that aggregate query. The lesson-note store scopes reads to the owner
and booking, and student annotations remain separate from teacher-only notes.
The speech cache uses the original length-prefixed file format and atomic
replacement. Reader and speech reservations now share the usage queries.

A disposable database comparison matched 177 schema objects and the complete
database dump after both revisions reopened an identical seeded fixture.
The route comparison matched 196 Flask rules and 499 representative path/method
lookups. Request hook order and ten sampled response bodies also matched.
The repository check enforces app.py MI of at least 1.00 and a mean strictly
above 48.283579. Run `python scripts/measure-quality.py --compare-ref acc164c`
in a checkout containing the original PR commit to reproduce the comparison.

The Chromium Diary, signup, and study-layout suites passed locally. The two
packaged-engine OCR tests reproduced the same dependency failure on the PR
baseline. Verify those tests with the pinned OCR wheels and run the WebKit
study-layout suite on the PR runner before merging.

## Domain-maintenance increment

Starting main: `48dd032c71620647cfbda237721aef58a9c95b5f` (PR 326 merge).
Re-measured with the existing Python 3.12 / Radon 6.0.1 script, using the
unweighted mean of production root Python modules; test files are excluded.

| Metric | Starting main | Proposed |
| --- | ---: | ---: |
| Mean MI | 47.866347 | 47.872538 |
| Production modules | 56 | 72 |
| Modules at MI >= 20 | 53 | 71 |
| Accounting report MI | 0.00 | 29.05 |
| Private diary MI | 15.60 | 23.07 |
| Lesson notes MI | 21.04 | 25.52 |
| app.py MI | 0.00 | 0.00 |
| app.py logical lines | 6701 | 6502 |
| app.py top-level functions with CC > 20 | 38 | 33 |
| app.py maximum function CC | 71 | 46 |

| Changed hotspot | Before CC | After CC |
| --- | ---: | ---: |
| init_schema | 71 | 1 |
| student_certificates | 67 | 5 |
| learning_materials | 56 | 15 |
| teacher_reader_upload | 48 | 15 |
| notification_events | 48 | 8 |

The measured mean is only marginally higher. A split is justified by discrete
ownership and simpler functions, not by increasing the number of files to
inflate the average. All 196 Flask URL rules, methods, and endpoint names match
the starting revision. No frontend, logo, favicon, pricing, data migration
semantics, provider settings or production database changes are included.

- Accounting separates validation, evidence queries, payment projection, pass
  allocation, persistence and append-only monthly closing from report assembly.
- Schema steps are grouped by member/booking, payment/order and events; preserve
  the original DDL and migration sequence. Pass-order initialization reads its
  column metadata once per table rather than repeatedly. An idempotence test
  verifies original booking/pass contents and audit records are preserved.
- Diary separates owner-scoped images, presentation, recordings, discussion and
  community projection. Shared lists join image position metadata without
  reading private image bodies: the 20-post fixture requires one image-related
  SELECT rather than a SELECT per post plus a position lookup.
- Certificate payload validation and attendance projection are independent of
  Flask authentication. Lesson draft history is independent of published notes.
- The route bodies for learning materials, Reader upload and notification
  generation delegate to focused functions without changing their endpoints.

Local verification: 300 Python tests across the existing offline/launch,
accounting, diary, bank/cash, Reader, notification and learning suites, plus
13 Node learning contracts and frontend JS syntax checks. The packaged OCR
suite passed in a virtual environment containing its configured English model;
the initial user-site install lacked the model at the expected prefix. Browser
binaries could not be downloaded in this environment and the system Chromium
launcher was nonfunctional, so the browser workflows must complete on GitHub
before merge. No real provider calls or production records were used.

The CI gate preserves the unrounded 48dd032 mean and now prevents any production
module except the existing app.py monolith from dropping below MI 20. The
longer-term 65 mean and app.py MI >= 20 are not achieved; next concentrate on
`customer_contact`, `health_diagnostics`, teacher topic management and the
remaining high-complexity account/message/payment routes, with explicit domain
dependencies and small reversible increments.

## Second domain-maintenance increment (PR 328 follow-up)

Comparison: first PR 328 head `ace581fd2538ea1f3bf746a510c4a8e41c19a46d`.
Same unweighted production-root-module MI measurement, Python 3.12 / Radon 6.0.1.

| Metric | First increment | Second increment |
| --- | ---: | ---: |
| Mean MI | 47.872538 | 48.283579 |
| Production modules | 72 | 77 |
| Modules at MI >= 20 | 71 | 76 |
| Private diary MI | 23.07 | 28.52 |
| Lesson notes MI | 25.52 | 27.19 |
| Speech cache MI | 31.81 | 32.84 |
| app.py MI | 0.00 | 0.00 |
| app.py physical lines | 6105 | 6002 |
| app.py functions with CC > 20 | 33 | 29 |
| app.py maximum function CC | 46 | 37 |

| Hotspot | Before CC | After CC |
| --- | ---: | ---: |
| Teacher diary topic | 38 | 9 |
| Direct messages | 37 | 20 |
| Lesson note conversation | 38 | 19 |
| TTS endpoint | 29 | 20 |
| Customer contact | 46 | 16 |
| Speech cache read | 10 | 5 |
| Speech cache prune | 9 | 6 |

- Diary topic drafts, approved topics and recommendation requests now have a
  distinct responsibility. The admin read uses two joined metadata queries, not
  separate image existence and position queries; private draft photos remain
  teacher-only until approval. The correction store keeps existing owner-scoped
  correction reuse and combines personal/shared/failed daily usage reads.
- Lesson-note questions and direct messages reuse role-aware read-receipt
  logic and the note-specific/owner-specific query boundary; the teacher's
  message directory aggregates unread counts in SQL without reading every
  message body per student.
- Speech-cache hit paths do not scan the cache directory; misses prune when
  inserting an audio entry, and the authenticated scheduled backup retains its
  pruning step. Cached entries still have a 30-day TTL, owner/voice-specific
  HMAC keys, size bounds, private storage and the existing non-blocking lock.
  Directory scanning uses one file metadata read per candidate, ignores
  symlinks, and handles concurrent file withdrawal. No provider, quota, voice,
  fallback or playback behavior was changed. Voice validation, safe SSML and
  WAV validation have a dedicated module; the unreferenced old untimed HTTP
  TTS implementation was removed after checking callers.
- Customer inquiry list reads use a database limit; individual lookups and reply
  updates query by ID and type instead of reading all private inquiries. Email
  delivery remains outside the write transaction and retains the same policy.

Verification: all 19 non-browser Python test suites (289 tests) passed in
separate disposable-data processes; the 13 Node learning contracts, existing
analytics regression (via structure suite), and all frontend JS syntax checks
passed. New cases cover topic draft photo scope and query count, note read
receipt scope, cache hit scan count, corrupt/empty cache and symlinks, and
speech settings/SSML/WAV/character units. All 196 URL rules/methods/endpoint
names still match the original app. No real provider calls or production data.
Local browser runtime remains unavailable; CI browser checks are required.

The prior unrounded mean is now a fixed non-regression floor. These actual
improvements do not achieve overall MI 65 or app.py MI 20; the monolith still
requires incremental domain-focused extraction. Next high-complexity targets
are operational health diagnostics, private student account linking, payment
success, and review gifts; do not alter financial/identity rules just for MI.

## Earlier checkpoint

Reference `085d2f1cb62a9e0409960f8cf256add528f9d08f`

| Production module | Reference MI | Current MI | Change |
| --- | ---: | ---: | ---: |
| `app.py` | 0.00 | 0.00 | +0.00 |
| `backup.py` | 57.40 | 39.33 | -18.08 |
| `generate-vapid.py` | 70.04 | 70.04 | +0.00 |
| `notification-cron.py` | 68.47 | 68.47 | +0.00 |
| `pdf_local_ocr.py` | 44.32 | 44.32 | +0.00 |
| `restore_db.py` | 36.91 | 45.22 | +8.31 |
| `studio_accounting.py` | 0.00 | 0.04 | +0.04 |
| `studio_accounting_routes.py` | 32.85 | 32.85 | +0.00 |
| `studio_ai_budget.py` | 60.69 | 60.69 | +0.00 |
| `studio_bank_matching.py` | 73.91 | 73.91 | +0.00 |
| `studio_board.py` | — | 40.41 | added |
| `studio_bookmark_art.py` | 100.00 | 100.00 | +0.00 |
| `studio_calendar_feed.py` | 54.12 | 78.21 | +24.09 |
| `studio_cash_receipts.py` | 35.59 | 35.59 | +0.00 |
| `studio_correction.py` | 77.53 | 77.53 | +0.00 |
| `studio_diary.py` | 15.85 | 15.85 | +0.00 |
| `studio_documents.py` | 31.34 | 36.09 | +4.75 |
| `studio_docx.py` | — | 51.31 | added |
| `studio_items.py` | — | 52.66 | added |
| `studio_learning_rules.py` | 49.91 | 49.91 | +0.00 |
| `studio_lesson_notes.py` | 41.35 | 21.04 | -20.31 |
| `studio_markup.py` | 29.33 | 37.49 | +8.16 |
| `studio_notebook.py` | — | 49.77 | added |
| `studio_notification_routes.py` | 34.07 | 36.89 | +2.83 |
| `studio_notification_state.py` | 33.22 | 36.35 | +3.13 |
| `studio_operations.py` | 32.99 | 32.99 | +0.00 |
| `studio_page.py` | 54.23 | 55.89 | +1.66 |
| `studio_passes.py` | 42.01 | 42.01 | +0.00 |
| `studio_reader_routes.py` | 54.42 | 54.42 | +0.00 |
| `studio_reading_preferences.py` | 49.61 | 49.61 | +0.00 |
| `studio_schedule.py` | 74.83 | 60.59 | -14.24 |
| `studio_security.py` | 50.94 | 50.94 | +0.00 |
| `studio_sessions.py` | 48.32 | 48.32 | +0.00 |
| `studio_speech_cache.py` | 31.81 | 31.81 | +0.00 |
| **Mean** | **46.201737** | **46.486207** | **+0.284471** |

Highest cyclomatic complexities, including methods and nested functions

- `studio_accounting.py:192` snapshot (99)
- `studio_diary.py:729` register_diary.private_diary (91)
- `app.py:2669` purchase (89)
- `app.py:4373` dispatch_notifications (73)
- `app.py:2950` bankapi_preview (72)
- `app.py:211` init_schema (71)
- `app.py:3642` site_notice_rows (69)
- `app.py:2545` student_certificates (67)
- `app.py:4807` learning_materials (56)
- `app.py:5368` assess_pronunciation (53)

Function changes since `248a81f`

| Function | Before CC | Current CC | Target |
| --- | ---: | ---: | ---: |
| `app.py / student_calendar_feed` | 9 | 9 | 20 |
| `app.py / teacher_manual_booking` | new | 8 | 15 |
| `app.py / teacher_pass_adjustment` | new | 11 | 15 |
| `app.py / set_student_level` | new | 6 | 15 |
| `app.py / update_teacher_profile_item` | new | 6 | 15 |
| `app.py / submit_referral` | new | 6 | 15 |
| `app.py / reward_referral` | new | 5 | 15 |
| `app.py / moderate_review` | new | 8 | 15 |
| `app.py / student_studio_action` | new | 10 | 15 |
| `app.py / teacher_studio_action` | new | 13 | 15 |
| `app.py / studio_action` | 124 | 16 | 20 |
| `app.py / material_docx_preview` | 26 | 13 | 20 |
| `app.py / admin_student_learning` | 9 | 9 | 20 |
| `app.py / garden_level_progress` | 6 | 6 | 20 |
| `studio_accounting.py / monthly_cash_flow` | new | 7 | 15 |
| `studio_accounting.py / monthly_cash_flow.month_bucket` | new | 1 | 15 |
| `studio_accounting.py / snapshot` | 110 | 99 | 20 |
| `studio_calendar_feed.py / render_calendar_feed` | 6 | 5 | 20 |
| `studio_documents.py / pdf_page_text` | new | 9 | 15 |
| `studio_documents.py / teacher_reader_document` | 36 | 18 | 20 |
| `studio_docx.py / document_element` | new | 4 | 15 |
| `studio_docx.py / paragraph_text` | new | 4 | 15 |
| `studio_docx.py / document_text` | new | 2 | 15 |
| `studio_docx.py / preview_blocks` | new | 10 | 15 |
| `studio_docx.py / preview_blocks.bounded_text` | new | 2 | 15 |
| `studio_items.py / StudioActionError.__init__` | new | 1 | 15 |
| `studio_items.py / decode_item` | new | 1 | 15 |
| `studio_items.py / studio_read` | 9 | 9 | 20 |
| `studio_markup.py / valid_image` | new | 6 | 15 |
| `studio_markup.py / RichCleaner.allowed_styles` | new | 6 | 15 |
| `studio_markup.py / RichCleaner.handle_starttag` | 32 | 16 | 20 |
| `studio_notebook.py / notebook_items` | new | 2 | 15 |
| `studio_notebook.py / add_expression` | new | 11 | 15 |
| `studio_notebook.py / add_scrap` | new | 4 | 15 |
| `studio_notebook.py / update_notebook` | new | 10 | 15 |

## Operational diagnostics and shared frontend ownership (PR 335 follow-up)

- The read-only health report delegates storage, financial integrity, provider budgets, and processing checks to focused helpers. Optional-table discovery uses one SQLite schema query. Existing check order, thresholds, status and detail contracts are retained.
- Pass allocation validation has direct fixtures for malformed JSON, duplicate credits, wrong owners/durations, and split half credits.
- The learning garden artwork and growth mapping move unchanged to a frozen shared classic-script namespace. Student and teacher callers use it without extra network requests or artwork changes; snapshot contracts cover each stage and multiple seeds.
- The maintenance step summary now records raw JS and CSS source byte counts, largest JS sources, and literal CSS override counts by fragment. These counts are not browser payload or runtime CSS usage measurements; avoid deleting cascading rules solely to improve the count.
