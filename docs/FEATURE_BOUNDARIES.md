# Studio feature ownership and maintenance boundaries

The existing Flask server remains one deployable application, one authorized data layer and one set of production records. Keep the existing role and privacy checks; do not turn source modularization into a framework rewrite, a database split, or a product-licensing project.

## Source ownership across the site

| Feature | Browser source owner | Server owner (existing modules) |
| --- | --- | --- |
| Public home and booking | home-calendar, booking-home-actions, booking-and-account, teacher-booking-actions, teacher-calendar-workspace | studio_booking_routes, studio_booking_slots, studio_booking_changes, studio_schedule, studio_teacher_bookings |
| Checkout, passes and receipts | checkout-policy-navigation, booking-and-account, booking-receipts, accounting | studio_pass_checkout, studio_pass_orders, studio_passes, studio_order_receipts, studio_accounting |
| Accounts and student management | account-preview-certificates, student-authentication, account-recovery-actions, student-directory, student-account-linking, profile-avatar | studio_member_signup, studio_member_sessions, studio_member_profile, studio_enrollment, studio_admin_session |
| Navigation | account-navigation, compact-navigation, bottom-menu | studio_page, studio_assets |
| Lesson notes and materials | student-lesson-workspace, student-lesson-annotations, teacher-lesson-note-editor, lesson-note-autosave, student-materials, teacher-workspace | studio_lesson_notes, studio_lesson_note_drafts, studio_materials, studio_teacher_material_library |
| Toofish and community | boards-and-checkout (board only after this extraction), beatitudes, post-slides, post-media-actions | studio_board_routes, studio_daily_posts, studio_post_slides, studio_pdf_study |
| Reader and language practice | teacher-reader, study-source, study-runtime, study-speech, scrap-lesson, vocabulary-notebook | studio_reader_routes, studio_reader_uploads, studio_reader_library, studio_speech_service, studio_pronunciation_routes |
| Learning overview and exams | learning-navigation, learning-progress, speaking-workspace, speaking-exam (ports), modules/speaking/* | studio_learning_dashboard, studio_learning_tasks, studio_learning_insights, studio_mock_exams |
| Favbread | journal-editor, journal-styles, journal-shared-feed, student-diary | studio_diary, studio_diary_community |
| Treedays | student-garden, garden-art, greenhouse-scene, garden-admin | studio_garden_routes |
| Lesson questions, messages and notifications | lesson-questions, teacher-messages, site-notifications, shared-notifications | studio_conversation_routes, studio_notification_routes, studio_notification_dispatch |
| Trial and reviews | trial-booking, lesson-review-actions | studio_guest_trials, studio_lesson_reviews, studio_review_rewards |
| Bootstrap and integration | messages-and-startup (bootstrap only), workspace-and-students (workspace and roster service coordination), ui-controls, studio-browser | app (composition), studio_web, studio_request_context, studio_response_policy |

Shared UI controls, dates, serialization, transport and role checks have one responsible implementation. Do not put feature-specific state in them. A feature should not reach into another feature's private DOM or storage when an existing public operation is available. Authorization stays server-side, especially PDF visibility, teacher notes, booking, payment and student identity. Maintain compatible URLs, response fields and persisted IDs.

## This increment

Four mixed JavaScript files were divided into 25 source owners. The composer still concatenates the existing classic-script execution scope in the exact original order. This is a source-ownership migration, **not** independent ES modules, code splitting, or elimination of global state. The existing four lazy/core groups and 20 separate page assets remain unchanged. Existing test harnesses now load the owner file directly without relaxing their assertions. The learning-core workflow covers every frontend JavaScript change, including new feature files; the ownership contract detects duplicate or unregistered entry points and mixed-owner regression for the extracted functions.

Baseline 868a30f98a487b25b6c21b5c6f45f76dd7be89ed: 4,456,939-byte composed page, SHA-256 11b12fe71902db0f76358b15c5418d1c4f413570691147a3d71f4a4060da11e8, identical after extraction. Startup template, styles and all 24 generated script assets match byte-for-byte. This proves assembly parity, not a substitute for full desktop and mobile browser tests. No DB migration is required; rollback is a normal commit revert.

## Follow-through

- Keep PR #829 responsible for PDF and comic-specific behavior and extraction, #832 for transport/request contracts and #830 for backup recovery. Do not copy those changes into this branch.
- Outstanding source owners to assess once those PRs settle: booking-and-account (booking, passes, checkout and transport), teacher-reader (document geometry, annotation, speech and navigation), journal-placement and speaking-simulation. Consider independent interfaces only where dependencies can be tested; avoid a speculative rewrite.
- Existing backend already has hundreds of focused studio modules and app.py is the WSGI composition root. Audit large cross-domain service implementations incrementally, not by bulk moving imports or changing Flask endpoint names. Keep the existing route and persistence tests, including role and ownership fixtures. 
- Follow AGENTS.md: full Chromium/WebKit CI before merge, explicit approval before production, Render After CI Checks Pass and commit-specific live verification. No real student records or billable integrations in tests.

## Phase 2 — independent speaking report contract

The speaking report calculations and answer snapshots now live in `speaking-report-data.js`: they accept explicit session data and never read the signed-in user, DOM, storage or transport. The simulation still owns the recording lifecycle, consent, private history, audio attachment and saving. The report module stays inside the existing lazy speaking group; its addition does not move speaking into the core bundle. Existing browser fixtures load it in the same order as production.

Completion criteria for the sitewide refactor (not a claim of current completion):
- Domain-specific source ownership and explicit testable dependencies for genuinely mixed files; shared primitives remain shared only when they have real cross-feature consumers.
- Reassess booking/account after #832, Reader after #829, and journal placement after #834's overlapping diary browser fixtures settle. Keep backend routes, role enforcement and persisted formats stable; audit oversized cross-domain modules only if they lack a clear owner.
- Run the complete offline contract suite, full desktop and mobile Chromium/WebKit CI, then check main push CI and the exact Render live revision. Keep this checklist open until the remaining domains have been assessed and the required deployment verification is complete.

Phase 2 local checks (mixed-age checkout with changed existing source/test files verified against #833 blob hashes): 25 Python learning contracts and 169 Node contracts passed, including explicit synthetic report-state/privacy and bundle-order checks. Local browser runtime missing; full CI on a draft promoted only after offline checks remains required.

### Phase 2 backend — shared writing correction port

`WritingCorrectionService` in `studio_writing_correction.py` now owns the existing reservation lifecycle, retry budget, provider request/stream parsing, usage ledger and failure restoration policy. It receives database, schema initializer, logger and response adapter explicitly. It does not import the diary, notes or vocabulary route controllers; they retain their own identity checks, AI opt-in, revision checks, draft data and persistence. All three use the same existing rate/budget ledger, not three duplicate implementations or new tables. Teacher topic generation remains separate. No provider or production data access was used for verification.

The existing diary, vocabulary, note and topic tests use disposable fixtures and mocked providers; existing assertions are retained and mock ownership follows the new service. A direct contract additionally exercises three reservation namespaces with one owner, duplicate rejection and failure restoration outside a Flask request context. Local results: 70 diary + 8 vocabulary + 11 notes + 13 weekly topic tests passed; learning core: 25 Python + 169 Node passed. Existing changed file blobs were verified against phase 2 head before editing. Browser binaries are unavailable (download blocked), so existing full Chromium/WebKit CI remains mandatory. Both diary and learning CI path filters explicitly include the new service.

### Phase 3 — Reader file activity lifecycle

`createReaderFileActivity` owns only the upload/open notice's private version token and accepts paint, hide and displayed-sheet preparation ports. The Reader remains responsible for owner checks, file transfer, library mutations, PDF rendering and its existing notice DOM. Stale completion, account change, independent instances and failure/retry are covered by eight offline synthetic tests. The factory stays in the existing lazy study bundle (no additional network request); this does not yet separate Reader's full document, annotation or playback state. No persistence, permission or API changes. The focused Node tests passed locally; the full checkout could not be cloned (DNS), so draft learning-core and full browser CI remain required. Do not mark the overall refactor complete.

### Phase 4 — real browser modules, first feature: the speaking exam

Until this phase every script was a classic one sharing a single global scope, whether or not it was bundled. `frontend/modules/` holds native ES modules. Nothing in them is global, and a module states what it needs in its `import` lines and in the `studio` ports it is given.

How it works, without a build step or a framework:

- `studio_modules.py` gives each module an address from its own content **and** everything it imports, so a changed file never runs beside a stale one. Unknown, circular or dynamic relative imports stop the server at start, not a student's browser.
- `/studio-modules/<digest>/<name>.mjs` serves public code only, without cookies, cached for a year. The sandboxed sample page (`/explore`) has an opaque origin, so these files carry `Access-Control-Allow-Origin: *`.
- `studioModules.load(feature)` in `frontend/js/studio-modules.js` is the door from a classic script. It fetches the files of that feature together on first use. After a network failure it asks again at fresh addresses, because a browser remembers a failed import.

To move a feature: put its code in `frontend/modules/<feature>/`, export one factory from `index.mjs`, add the feature to `FEATURES`, and keep a small classic adapter that passes the ports. Values that change, such as the signed-in student, are passed as getters. The factory owns its state, returns its public operations and a `dispose` that removes window and document listeners. Calculations go in a module that imports no DOM. Tests import the module directly.

The speaking exam is the first: question bank, exam data, report calculations, the exam itself and the teacher's question-bank page. Its question bank is no longer copied into an admin route of its own.

Measured against `bae4b1ef` (raw / gzip bytes):

| | Before | After |
| --- | ---: | ---: |
| Core script, every member page | 1,640,090 / 515,942 | 1,642,951 / 516,961 |
| Speaking, on opening the exam | 195,545 / 64,121 in 1 file | about 196,600 / 66,500 in 5 files |
| Classic files sharing the global scope | 116 | 114 |
| Classic files in one dependency cycle | 81 | 82 (the new adapter) |

This phase isolates one feature and supplies the mechanism. It does **not** make the first page smaller and does not reduce the coupling of the rest of the site.

### Open checklist for the sitewide goal

- [x] Module runtime, content addresses, retry, sandbox support, Chromium and WebKit tests
- [x] Speaking exam and the teacher's question bank
- [ ] Teacher-only tools that every member still downloads in the core script (lesson builder, question editor, calendar records)
- [ ] Toofish: picture-post practice, stories, boards, slides
- [ ] Treedays: garden art and scene, friends
- [ ] Vocabulary, dictionary, shared notes, customer support
- [ ] Reader, annotations and shadowing (after #860)
- [ ] Favbread and journals (after #858 and #859)
- [ ] My Learning and tasks (after #861)
- [ ] Booking, accounts, checkout and accounting (after #853 and #855)
- [ ] One session module with owner-only writes, so that the remaining cycle of 82 classic files can be broken
