# Toofish readiness — incremental extraction

Purpose: make proven English learning logic reusable without changing the Blissful Studio tutoring product. Build and verify My Journal and community in Blissful first. Later ship Toofish in its own repository with separate branding and configuration, using a common account identity and the same social service via scoped APIs. No production records, credentials or studio-specific pricing should be copied.

## Current boundary and first changes
- `studio_learning_rules.py`: pure correction mistake selection, word timing/UTF-16 offsets, existing studio garden policy and lesson title rules. No Flask, SQLite, provider calls or web state. The diary compatibility import preserves existing callers.
- `frontend/js/speech-engine.js`: existing injected browser speech state machine and source slicing. The offline JavaScript contracts verify slicing and stale playback callbacks. Browser speech adapters are not React Native implementations.
- `scripts/verify-learning-core.sh`: dependency-free Python and Node contract checks. Existing CI remains necessary for end-to-end behavior.
- No new API, native app, database or product behavior is introduced by this extraction.

## Next increments, in priority order
1. Inventory correction, learning-point, pronunciation and TTS API contracts and their authentication/consent/cost dependencies. Document real request/response examples using synthetic data.
2. Separate provider-neutral correction and pronunciation result normalization from provider adapters, Flask routes, budget counters and storage. Add fixtures for error cases, accents, Unicode and provider failures; preserve existing visible behavior.
3. Consolidate Reader/Shadowing source segmentation and playback state with explicit injected device adapters. Keep native recording and playback as future mobile-specific implementations.
4. Isolate journal editor/domain rules from studio identity, teacher-only views and publication policy. Keep recording private by default and test all visibility/ownership transitions.
5. Separate existing garden mechanics from teacher-assessed CEFR gates; retain studio policy, design independent Toofish activity rewards later.
6. Document versioned mobile-friendly API contracts, authentication and privacy boundaries; create a synthetic-data integration consumer before extracting a versioned shared package.
7. Build Toofish independently (social feed, one-sentence writing, correction, speaking, content export, garden); defer video/music until moderation, storage cost and licensing are addressed.

## Acceptance
For each extraction: existing endpoint and UI behavior preserved, tests covering pure functions plus integration paths, no production access or provider spend, no new global dependencies, and explicit remaining limitations. The full studio regression/browser checks and a future independent mobile consumer are required before calling the learning engine reusable.

Verification status: new tests and workflow are proposed in this change. Record actual CI results in the PR; do not infer a pass from test creation.


### Administrator-only Toofish engagement
- The existing administrator daily-post response supplies only aggregate numbers; anonymous, member, instructor and public/SEO responses do not receive engagement fields. The normal Toofish cards, opened post and moderator list display a compact count line only for the authorized administrator.
- Detail opens (including shared links) increment a first-party count; list rendering, admin previews, refreshes, review sessions and explicitly excluded browsers do not. The browser suppresses repeat opens of the same post in the same tab for 30 minutes. The endpoint validates publication and rate-limits requests. These are estimated detail views, not unique people, feed impressions or historical GA page views.
- Scrappers are distinct current members who keep the whole post or at least one of its pictures; removing the final saved copy removes that member from the count. Existing whole-post scraps are counted; old picture scraps are attributed only when the picture uniquely matches a current post. New picture scraps carry the exact source.
- Vocabulary additions are cumulative successful new saves with validated Toofish source: picture/PDF words, text selection/dictionary and saved-copy lessons. Duplicate saves do not increment. Older vocabulary has no reliable post identifier and cannot be backfilled. Deleting vocabulary does not undo the historical addition count.
- One additive aggregate table has no visitor identifiers or vocabulary text. Deleting a post clears its counters; withdrawing preserves them. A prior release can ignore the table. No polling/new provider. Tests use synthetic posts and accounts; no production data accessed. Local permission, duplicate, source, deletion and core/structure checks; full browser CI required where browser binaries are unavailable.


## Correction adapter increment
- `studio_correction.py` builds the existing OpenAI request and parses the completed response without network, Flask, identity or database dependencies; `studio_learning_rules.validate_correction_result` validates the provider-neutral text pair. The diary route uses these functions directly, retaining its existing API, consent, model configuration, retry logic, usage accounting and persistence.
- Offline tests cover request privacy, unchanged output schema, Unicode, paragraph preservation, length limits, and malformed/incomplete responses. No live provider calls are necessary.
- Existing SQLite persistence remains in Blissful; a future Toofish client must not access studio databases, session cookies or credentials directly. Pronunciation normalization, mobile API versioning and native playback remain outstanding.
- Verification: changes and tests committed for CI; record observed results before merging.

## Reader annotation and speaking practice maintenance (PR #344)
- Reader and Lesson Materials share PDF coordinate/zoom, Typewriter formatting, semantic icon and retry helpers. Reader annotation edits use owner-scoped transactional, bounded idempotency receipts and conflict-checked inverse deltas; session undo/redo is bounded. Lesson Materials uses its existing revision persistence and page-scoped history.
- Reading exclusions remain manually configured; preview shades the excluded area without modifying the source. Thumbnail cache is process-local and expires, with ownership/expiry checked before access. Adaptive toolbar moves existing controls instead of cloning them.
- Question content is separate from exam orchestration; selection records bounded recent question-group IDs per account/browser. Weak-task trends retain only opt-in feedback category summaries locally, not recordings, transcripts or survey answers; mandatory introductions may repeat. These trends are practice indicators, not official exam grades.
- Verify offline contracts, PDF export, Chromium desktop/mobile geometry and CI. Physical Apple Pencil and iOS hardware are not available in this environment; pointer handling is designed for mouse/touch/pen, not claimed as real-device certification. No production data or provider calls.


## Reader speech and page-transition maintenance
- The shared timed-speech controller uses bounded sentence-aware chunks, preserves original UTF-16 offsets, and prioritizes the immediate successor before a single page lookahead. The selected voice/rate, consent, owner-scoped server cache and cancellation/error behavior remain authoritative. Device word-mode remains explicit.
- PDF speech uses an independent normalized plan for printed line wraps, real paragraph/list breaks and line-end hyphens; original text, saved annotations, layout and source coordinates are unchanged. A conservative bounded cross-page continuation is allowed when both plans are prepared and the next page clearly begins mid-sentence; when geometry is unavailable, respect manual reading exclusions and use ordinary page continuation. The first prepared Azure clip is reused only on an exact text/voice/owner match.
- Warm one next visible-document page during playback even beyond the intersection margin, prioritizing foreground layout; keep the existing bounded distant-page pruning. Separate PDFium text/geometry and reading-region validation from image rendering and library storage. No provider calls in verification.
- Local offline learning, Reader owner/edit, PDF export, structure and quality checks were exercised. Browser fixtures cover joined page offsets and prefetched audio transfer; this host lacks the Playwright browser binaries. Actual speech acoustics and page transition timing require an approved real-document smoke test after CI.

## Teacher Workspace and material reuse
- The signed-in teaching workspace uses the existing booking/student/notes routes, shows today's lessons in chronological order, links to their notes, groups frequent actions, and keeps accounting separate. The compact workspace navigation collapses without adding another application framework. Existing branding and Reader Focus Mode remain unchanged.
- Shared note forms preview earlier published content, explicitly reuse it, show an unpublished student-only-content preview, retain private note separation, and support optional homework goal/deadline and selected library attachment. Server-backed versioned drafts also support one unpublished date-note draft per student. Existing explicit Save publishes; private notes and raw local file selection do not autosave with the public draft.
- Homework is never inserted into a learner's private checklist by the teacher. The member explicitly accepts a saved assignment through the owner-scoped task route; repeated requests are idempotent. Its optional goal/deadline are copied on acceptance, and a submitted homework response may mark that linked task done. Checking/deleting the private task never submits homework or awards garden credit. Goal counters distinguish actual practice activity from accepted task completion. The additive Shadowing daily-goal column preserves earlier clients' values.
- The teacher-only material catalog uses the existing item store, with compact searchable metadata, favorites, archive/restore, duplication, and bounded bulk assignment. Student deliveries are independent snapshots (including file data), not live mutable references: changes to catalog templates do not alter previous submissions, annotations, Reader positions, or student copies. Only explicit teacher assignment delivers material. Selecting a library attachment for a lesson note is applied only upon Save; text-only material can be explicitly inserted into the lesson.
- Verification: new tests cover owner scope, accept/retry/submit/remove, draft privacy and recovery, independent material delivery and note attachments. Browser tests cover the Accept interaction and note preview; local Chromium wrapper lacks its executable, so browser CI is required. No production data, live providers, deployment, or merge.

## Blissful-first journal and community

- Current implementation: the studio resolves learning identity through `learning_member_id` without Reader uploads, bookings or purchases. The existing student session is still required for member actions. Teacher identity and moderation remain studio policies.
- `studio_diary_social.py` builds the common feed and comment fields after server-side audience checks. The host supplies the approved name, media and links. No client can select a new audience through these changes.
- Next, add explicit, revocable publication consent for the second app before connecting it. Default existing posts, comments and media to no cross-app distribution. Enforce consent on individual reads and image access as well as lists. Private entries and teacher shares stay out of the feed. Test withdrawal, audience changes and deletion before rollout.
- Use a stable shared identity with separate application sessions. Support social membership without enrollment. Keep lesson notes, bookings, payment data and teacher privileges outside the social API. Neither a second client nor account linking is active yet.

### Journal document decorating
Added inline photos and allowlisted sticker atoms to the existing two-fragment journal persistence and an explicit rich-publication marker. The existing text/correction contracts, legacy photographs, music consent, and visibility gates remain in place. Template styles are applied to the real document as well as existing export options. Local offline learning contracts and diary endpoint tests passed; browser fixture exercised insertion, selection, photo alignment, reduced-motion, responsive widths, deletion and restoration. Full CI and live deployment remain separate checks.


### Portable journal decoration geometry
- frontend/js/journal-placement.js is an account/API-independent DOM module for pointer, keyboard and touch positioning, rotation, responsive sizing and stacking. It stores only bounded per-mille numeric coordinates, angle, aspect ratio and layer on allowlisted rich-media atoms. Legacy four-field sticker positions and inline photos stay readable; no shared account, booking or payment dependency is introduced.
- studio_diary_rich.py validates the same geometry on save and publication; private journal content and the rich-publication consent remain host responsibilities. The journal editor supplies callbacks for selection, autosave and read-only/reading state. A future separate Toofish client can adopt this format and module without sharing Studio credentials or its database.
- Reader and Shadowing continue to consume plain passage text. Free decorations hide during practice and have an explicit hide/show control on the published presentation. Existing still-card export remains a separate projection (not an exact export of the free layout).

### Garden and friends follow-up consolidations
- `studio_garden_progress.py` is the single authorized growth projection used by My Learning, teacher student learning, teacher student preview and friend visits. Only the owner refresh and trusted learning/assessment changes persist an earned cycle; visitor responses contain the existing appearance-only fields, not the member's score, level, or learning history.
- Friend and garden tables initialize through the existing schema startup path, preserving the original additive tables, identities and saved audiences. The existing learning-member resolver can use the caller's transaction, and the two routes reuse the private JSON helper.
- Friend controls use the shared DOM, compact dialog, clipboard and status helpers. Friend and lesson-message dates reuse the Seoul date module, with distinct compact/grouped formats. Friend messages remain separate from lesson messages. No new external provider, production database access, or deployment.
- Local verification includes the offline learning contracts, launch readiness, diary, structure, accounting and maintenance suites, plus populated Chromium friend, garden and lesson-message layouts. CI and live production verification remain separate.

### Unified lesson attachment Reader
- Lesson Materials, teacher material delivery and Library, and Lesson Notes (including question and message views) use the same attachment entry helper and existing private document Reader. Selecting a file-only student material opens it directly; selecting a material with authored lesson content retains the lesson overview, from which the actual attachment opens directly. PDF/DOCX/TXT no longer mount another document viewer on the lesson page. Text-based lesson practice, homework, downloads and non-Reader image attachments keep their established paths.
- Repeated material titles of the same type/date are grouped without deleting or conflating separate records. A file's matching basename is not rendered a second time. Physical notebook source pages are passed into the Reader. A matching old saved PDF viewport page serves as a fallback when no Reader position exists; the Reader's own saved position takes priority.
- The legacy material PDF JavaScript is no longer in the application bundle. Isolated historical browser fixtures and owner-scoped annotation export API remain for compatibility. Prior material PDF marks and notes remain in their original storage and can be downloaded as an annotated original; they are not automatically converted into editable Reader highlights. No production records were accessed or modified.
- Verify offline learning contracts, structure, browser tests with synthetic PDF/DOCX/TXT handoff and original owner-scoped PDF annotation export. Dedicated Reader import retains the existing file size, daily limits, private Library limits and consent rules. No merge or deployment without approval.

### Garden name discovery
- My Learning and the shared diary use one friend dialog. Members choose a unique 2–32 character garden name; case, Unicode compatibility forms and excess spaces normalize to one unique key. Search uses the exact garden name only, not the English/profile name or former friend code. Defaults use the registered English first/last initials (JY-Garden). A collision uses MMDD’s first and last digits (09 for May 9); a second collision prepends the last year digit (009 for 1990). Further collision counters or missing-profile anonymous fallbacks preserve uniqueness. Only partial digits enter the name; the full birth date and age are not returned. Defaults remain stable after profile changes.
- Search remains opt-in independently of the existing garden audience. Existing private accounts remain private. The database migration adds the name and unique normalized key to the existing friend profile; prior opaque codes are retained internally only for existing links and authenticated relationship actions. Existing friendships, messages, care and blocked relationships remain owner-ID based and survive renaming. No public member directory or private profile fields are returned.
- Garden names update on the person's own dashboard, friend listings, search results, message threads and garden visit headings. The diary byline stays unchanged. No new production data was accessed, no merge or deployment authorized.
- Local verification: 22 Python + 90 JS learning contracts, 167 launch readiness tests (including additive migration, rename/duplicate normalization, consent, blocked pairs and old-link behavior), 67 structure tests, populated Chromium garden/friend workflow and shared More control. Checked mobile 320/390px, landscape 844px, desktop 1366px and 200% zoom of the friend list; production CI and deployment are separate.

### Studio Workspace and diary scheduling

- The teacher workspace shows four named groups (수업, 학습, 소통, 관리). 통합 검색 is first and supports group names. The recent list stores at most four menu keys in page memory and clears on role changes. It holds no student records or search text.
- The existing visible teacher badge check refreshes pending counts as lessons end. Marking a no-show refreshes the counts immediately after a successful save.
- The private workspace attention endpoint computes counts for completed lessons without notes, unapproved prompts, and conversations awaiting a reply. Reading a message leaves it pending until the teacher replies. Teacher preview now opens from the roster (sample) or the selected student's detail (eligible students only) using the existing read-only preview.
- Under 학습 콘텐츠, the diary planner reads seven dates at a time. A teacher can reuse published text, check duplicate prompts, change draft dates, preview and approve selected items together. A move swaps drafts and pictures only. Approval rechecks every reviewed version inside one transaction. Pending and future material remains private until its publication date. The review screen identifies the public Favbread audience. The teacher question bank uses its existing protected route.
- Teacher settings have five tabs. The payment configuration view reads availability flags only. Member notification and learning notice choices have dedicated settings tabs. Garden privacy controls moved to Garden without changing the sharing defaults.
- Regression coverage includes real diary routes with synthetic data and a mocked provider, role changes, owner checks, consent, phone/desktop layouts, navigation and focused browser workflows. Live delivery, production credentials, billing and deployment are outside these tests. Run the workspace browser suite in CI before merging. No migration is required.

### Watering message controls
- `studio_garden_messages.py` owns the bilingual message list and the only selection rule. My Garden, friend visits and the administrator preview all receive one chosen pair from the server; the browser no longer carries the default list or picks at random.
- The 17 original messages are copied into the existing table once, keeping messages saved after PR #498. They can then be edited, hidden or deleted like any other; deleted defaults do not return on restart. At least one message must stay visible.
- Every visible message appears once before any repeats. Frequency 2 or 3 adds turns after that first pass. The order is random or the saved list order. A visitor's turn is stored with their account, survives reloads and devices, and is removed with the account. The administrator preview has a separate turn and never records a watering.
- The schema change only adds columns, a settings row and a turn table. The previous release can still read the message table.

### Garden growth motion and watering popup
- Each earned gain on My Learning moves once from the amount last shown on that device to the new amount: the meter fills, each drawing finishes in its own way, the goal responds, and the plant changes with the milestone. A gain earned on another screen waits until the meter is visible with no dialog open. Thresholds, saved progress, species order and watering message order are unchanged; the only new stored value is a per-account display marker in the browser.
- The watering popup uses a larger picture and larger English and Korean text, places them side by side in landscape, and fits enlarged text without scrolling. A custom message near the 160-character limit in both languages can still scroll at 200% browser zoom on a phone.
- Next: owner review of the motion speed on a real iPhone and Android phone.

### Shared journal cards, likes and fold controls
- The shared journal reads `likes`, `liked`, `comments` and, for signed-in viewers, `author_photo`. `POST /api/diary/community/like` and `GET /api/diary/community/photo` reuse the post's own audience check. Profile photos are never served to visitors.
- One new table, `diary_post_likes`, is created on first use. Triggers clear it when a post is retracted or an account is deleted. The previous release ignores it, so a rollback needs no migration.
- Next: owner review of the preview, then merge.

### Teacher week view
- `studio_time_blocks.py` owns opening and closing time. Closing one date adds a `bookings` row with status `blocked`; opening one date removes it and can extend that date beyond the regular hours. "Every week" edits `schedule_weekly`. `schedule_days` holds dates with their own hours or location.
- `studio_schedule.py` reads those tables for student slots, manual bookings, vacancy alerts and locations. `frontend/schedule.json` supplies the first values once, plus public holidays. Editing hours in that file no longer changes an existing database.
- Lessons and unsettled payments are never changed. Closing regular hours lists the lessons that stay. Dates with their own hours stay as they are, and the count is shown.
- The homepage hours and the search engine opening hours are generated from `schedule_weekly`.
- Undo covers the latest change and is refused after any later one. Google Calendar sync is one-way (Studio to Google), so a Google event never closes a time.
- Marking one open time, or 수업 추가 in the toolbar, shows an inline lesson form: student, length and place, plus date and start time from the toolbar. It uses the shared roster, `/api/admin/passes` and the existing `manual` action, so pass deduction, conflicts and calendar sync follow the Students page. The marked time suggests the length. After a refusal the calendar reloads and shows the reason; nothing is added. Closed times must be opened first. Covered by `tests/test_browser_time_blocks.py`.
- The schema change adds three tables. A rollback ignores them: hours return to the previous release's file, while closed dates (`blocked` rows) still apply.
- The redesign (today in one line, lesson blocks, panel beside the calendar) is live since December 30, 2026 (#719).
- Next: owner review of the clean-up (one list of upcoming bookings, no repeated shortcuts, one unwritten note count, each day's location as small text), then merge.

### Play Store preparation
- Shared journals and comments can be reported in place. `studio_diary_reports.py` owns the member report and the teacher's decision. Taking a post down only ends sharing; the private journal stays.
- One new table, `diary_reports`, is created on first use. Triggers clear it with the post, comment or account. The previous release ignores it, so a rollback needs no migration.
- The store app shows no purchase path (see mobile/README.md). The website keeps every purchase screen.
- Not covered: reports on Toofish comments, reviews and neighbor messages. Not verified: a signed build on a real phone.
- Next: buy and connect the domain, then follow mobile/play/README.md.

### Site-wide layout and type
- Titles and buttons share Georgia (Gelasio) and Gowun Dodum at weight 400 from the rules in `studio-ui-readability`; body text, labels and fields keep the UI font.
- `tests/test_browser_layout_consistency.py` opens every student and teacher page at five sizes in the real app and checks type, page edges and sideways scrolling. It also checks that every admin route refuses visitors, students and instructors.
- Limits: Chromium at 683 × 425 stands in for 200% zoom. Real iPhone and Galaxy screens and Safari are not measured by this file.
- Next: owner review of the lighter button type on a real phone.

### Size in proportion to the column
- 쉐도잉 keeps a passage's own size and face; a size applies only after the member picks one in Aa, and 기본 removes it. A size saved earlier still applies. The practice player measures its own column (`practice-steps.html`), so it is one or two 44px rows everywhere it is used.
- The opened Toofish post reads at 18px on a computer and gives its text and player the height they need before the comments. 예약 정보, the Favbread topic, the notification title, the print buttons and the pair of actions under a lesson were also brought to the size of their card.
- `tests/test_browser_layout_consistency.py` checks the player and the text at five window sizes.
- Limits: measured in Chromium with synthetic data. Safari and real phones were not measured.
- Homework, lesson notes and saved expressions start at 18px, and a form's button is at most 320px wide from a 600px window (owner decision, December 30, 2026). The teacher's note editor is shown at the same 18px.
- Next: owner review of the pull request.


### Reader Shadowing Studio
- The document Reader uses a single practice controller and one stable panel for the current sentence, original voice, recorder, comparison, assessment and attempt history. The old separate pronunciation drawer and compact result relocation are removed; other diary and lesson practice continues to use the shared recorder, speech player and feedback renderer. No new API, database table, provider, or background polling.
- Desktop has the source beside the practice panel; narrow screens use one full-height practice surface with a close action. In-panel original-voice controls, labeled recording actions, and actual provider feedback are preserved. Source offsets, word highlighting and owner-scoped notebook actions continue to work. Repeated words detected in prior real feedback can suggest another available sentence; no invented scores or generative provider call. Students may explicitly save the practice sentence and tips as a scrap.
- The active document retains up to 20 temporary takes in browser memory, including previous takes after retry, close and segment/page changes. Explicit download/delete is available. New document, sign-out, or reload clears temporary audio; no automatic sharing or durable server storage. Saved documents remember the last full-page practice segment locally on the same browser; the original Reader position is restored on close. Analysis success is cached per take and in-flight requests are coalesced (including a close/reopen); failed analysis leaves the take available for retry. Recording and playback stop/release on exit. The existing consent, quota/account checks, 29-second recording limit and provider contracts remain authoritative.
- Offline learning-core, structure and synthetic controller lifecycle tests are the local verification path. The updated populated browser fixture checks mobile/desktop/landscape geometry, same-panel feedback, exact source offsets, retry/history, re-open and microphone release. Chromium is not installed on this executor and its download was denied (403); the isolated Shadowing fixture passed in remote CI. Actual-device microphone checks remain unverified. Full CI must pass before production deployment. No production data or billable provider calls were used.
- Shadowing follow-up: the existing session-only recorder and per-take analysis cache remain the sole owners. No permanent audio storage or weak-sentence review collection. An explicit new analysis scrolls to its feedback (respecting reduced motion); previous real provider bands compare accuracy, fluency and completeness where available. An optional, initially off setting advances after the latest take finishes playing, within the current page. Microphone cancellation/permission recovery and background/disconnect stop preserve previously captured takes; tab-exit warning applies only while recording. The existing garden/5R destinations are unchanged. Pronunciation POSTs log only response status and duration, including rejected requests. Local learning contracts and structure/request-timing tests passed with synthetic data. Real Chromium/WebKit and actual device microphone behavior remain to be verified, no provider charges or production data used.
- During the full-suite gate, repeated story music dismissal races were traced to the asynchronous native dialog close event. Explicit story dismissal now stops its media and timer before closing; the existing immediate-silence browser assertion remains intact.

### Bandwidth efficiency (January 1, 2027)
- Published Toofish slide feed requests an optional 1600-pixel WebP derivative, without modifying the original or any saved reference. The individual post and sharing still use original files; the carousel prepares at most the next image. The bounded in-process derivative cache retains no original files. Browser revalidation is private and authorization runs before a 304; unpublished slides, saved scraps and other sensitive APIs keep no-store. No edge-cache or billing changes.
- Full notification fallback is 60 seconds, pending-payment history 10 seconds and Reader progress checkpoints 15 seconds. Teacher notification revision checks and active friend conversations retain their 5-second intervals for prompt invoice alerts and reactions. The 2-second active bank checkout status, explicit Reader saves and focus/visibility safeguards remain.
- External backup uploads optionally gzip the snapshot before authenticated encryption (BLISSBK2). The current restore utility reads both BLISSBK1 and BLISSBK2; keep this updated utility alongside recovery instructions. Existing monthly copies and local snapshots are unchanged. Compression failure or no size benefit falls back to the original format.
- API timing logs now include endpoint-only aggregate known response lengths (not exact billed egress, no account identities or URLs). No private payload, credentials or live provider requests in tests.
- Local focused image, backup and timing tests, learning contracts, populated mobile and desktop feed/shared-post/learning/messaging/Reader regressions passed; full production CI and deployment remain separate.
- Follow-up: measure actual response bytes and image quality after release, then consider account-private diary gallery derivatives and binary Reader transport if measured savings justify their broader export/compatibility changes. Preserve high-resolution journal photos and private access. Batch production changes and assess external object storage separately before any external cost or configuration change.

### Teacher header alignment
The compact header uses the page gutter and outer rail inset independently of section widths. Removed the unused per-view header width map. Local Chromium checks passed for nine teacher views with the rail open and folded, compact role navigation and notification targets. Offline learning checks passed (24 Python, 158 Node). Next check WebKit and enlarged text before release.

## Role navigation and teacher calendar

- The shared compact wordmark starts 12 CSS pixels from the left. Teachers open Calendar, students open My Learning and visitors retain About. The wide public artwork remains a separate layout.
- The teacher calendar links each lesson to notes, materials and student details. The editor verifies the selected booking before opening. Sending still requires an explicit action. Calendar and directory rows use nicknames or a stable member alias. Linked calendar records omit contact values. Existing booking, billing and credit rules are unchanged.
- Keep Korean dates and times as the source of truth for reservations. The confirmation, student overview and calendar detail show the device time as well when outside Seoul. The overview links directly to a confirmed online lesson when a valid Meet URL exists.
- Student and teacher weekly bookings share one date policy. Up to 13 dates within 90 days are checked against studio availability and passes. The teacher action commits only after every occurrence succeeds. Each occurrence is an independent booking after creation. Existing cancellations, pass returns, note drafts, materials, homework, backup and billing flows remain in place. Do not charge again at attendance.

### Data boundaries and compatibility

- Teacher directory, profile, classroom and ledger reads use the existing session guard. A scope selects the response fields and grants no privileges. The directory returns aliases and the latest level, without profile photos, contacts or teacher text. Profile requests select the encoded owner in the workspace, bookings and pass history. The ledger still provides names and birth dates for disambiguation. The default teacher workspace and roster no longer return bulk contact or name fields in student rows. Update cached clients together with the server. Teacher-only accounting and record exports remain separate.
- The existing students, bookings, schedule, studio_items, pass_orders and pass_adjustments structures remain authoritative. No table was dropped, renamed or duplicated. Workspace initialization adds indexes for level lookups and credit history. A synthetic database retained all 5,000 history records after a second initialization and passed SQLite integrity_check.
- A local Flask test with 500 synthetic students and 5,000 level entries returned 147,114 bytes for directory reads versus 1,880,404 bytes for the full workspace. Median of three warm requests was 14.3 ms versus 39.2 ms. This compares two projections on the same build and is not a production latency estimate.

### Verification and follow-up

- Local Chromium checks used synthetic teacher and student sessions. The logo boxes matched at 390, 768, 1280 and 1917 pixels. A teacher booked two weekly lessons and the student saw both bookings and two debits. Tests also covered insufficient credit, conflicts, role isolation, scoped materials, profile selection, homework recovery and the backup restore path. Learning contracts passed (24 Python and 161 Node cases).
- Full cross-browser CI, external payment providers and production restore drills were outside this local run. Before release, run staging checks against an anonymized copy and confirm deployment configuration, including garden browsing, backup retention and restore alerts. No production data or deployment was involved.
### Music identification in posts and shared diaries

A persistent note precedes the song title in both feeds. Verified with verify-learning-core.sh and BrowserDiary.test_beatitudes_filter_controls_align in Chromium. A separate populated post control check covered play and stop styling at 1200, 844, 362 and 320 CSS pixels, including 200% text at 320. Audio delivery and physical devices were outside this visual check. Confirm on mobile Safari before release.

The note now follows the shared player across diary and post editors, feeds, opened posts and stories, including Apple disclosures. The editor keeps its separate play and title buttons. Offline learning checks and five Chromium cases passed (long diary titles at 100% and 200%, shared feed alignment, diary story, public Apple diary and Toofish background music). Device Safari remains unverified.

### Opened picture size

Opening a Toofish slide keeps at least the board picture width across the 13 tested viewport sizes. Music shares space with the actions when possible. The public Nine Judges sixth slide in local Chromium at 1236 × 838 measured 544px on the board and 565px in detail (previously 464px). The adaptive detail, swipe/share, picture reading and background music browser cases and verify-learning-core.sh passed. Check touch behavior on physical Safari before release.

### Picture learning controls

The opened post places shadowing and the current word and scrap controls together below the vocabulary. The song stays with the picture. The journal entry point follows the last slide and hides again on return. Guest prompts and the teacher's read-only button preview do not write student data. Verified the offline contracts, Chromium adaptive detail, slide sharing, word and scrap storage, and per-picture word display. Local previews used a synthetic member and public slides 6 and 19. Physical Safari and live voice services remain unverified.

The detail toolbar follows 단어추가 → 스크랩 → 쉐도잉 in DOM and visual order. The episode-wide action follows the group. Chromium adaptive-detail and swipe/share tests and offline contracts passed. Check real touch devices before release.

### Reading pane and larger picture

The desktop date and music now sit in the right column. At 1236 × 838 the picture measures 622 × 778 CSS pixels. The episode vocabulary row groups disclosure and save-all, followed by the full-width journal entry point on the last slide. Offline contracts and seven Chromium tests passed across adaptive detail, post reading, swipe/share, music, individual and full vocabulary, and home controls. The home test emitted page-close warnings after passing. Physical mobile Safari remains to be checked.

### Picture detail readability

Local Chromium verification with synthetic student data covered six browser tests for adaptive detail, one-picture reading, music, episode navigation, whole-post study and swipe/share. The adaptive test initially caught stacked finish buttons and passed on rerun after correcting their width. At 1236 × 838 the image measures about 626 × 782 CSS pixels. Detail uses a progress bar, a single learning row, save-all inside the expanded vocabulary and paired final actions above music. Checked the reading pane at 360px as well. Learning core passed 24 Python and 160 JavaScript tests. No production deployment. Physical iOS Safari remains unverified.

### Whole-post vocabulary and lesson access

In local picture detail, each slide offers the full vocabulary disclosure. Chromium confirmed that saving one of six words and then adding the remaining five from a middle slide leaves six stored entries. The test waits for saved labels because disabled controls also indicate pending requests. The final detail action 교재로 공부하기 opens the existing whole-post lesson and saves one scrap. Teacher questions are used when present. Verified individual saves, responsive detail, whole-post study, post music pause/resume and diary feed behavior in Chromium with test accounts. Core checks passed (24 Python, 160 JS). No live deployment or verification of teacher-authored questions for the specific production episode. Check on physical iOS Safari before release.

### Visible picture-post controls

Detail shows 단어 전체 추가 beside the collapsed word list, a labeled pause/play control, touch navigation arrows and 이 글로 일기 쓰기 on every picture. The final picture adds 이 글로 공부하기. Local Chromium tests covered saving from a collapsed list, pause/resume, touch navigation, starting a diary from a sentence and opening the whole lesson (passed on rerun after a network-idle timeout). Also checked the 6→7 touch transition and title/quotation in a synthetic student's new journal. Core tests passed (24 Python, 160 JS). No deployment. Verify on physical Safari next.

### Picture detail button clarity

The per-word + follows its meaning with a small ring and retains the 44px touch target. Study controls have visible outlines. Play and pause use icons with accessible labels. Local Chromium passed four tests covering layout, individual and bulk saving, and audio state. The bulk assertion now checks the six expected expressions independently of unrelated test vocabulary. Core passed 24 Python and 160 JS tests. Physical Safari remains unverified. No deployment.

### Vocabulary order and picture arrows

The vocabulary disclosure and whole-post save follow the current words before the picture actions. Both save buttons name their scope and remaining count. Arrow backgrounds use 65% opacity, preserving the glyph and touch target. Three Chromium tests passed for responsive layout and word saving, plus 24 Python and 160 JS core checks. Verified touch navigation 6 to 7 and back in local Chromium. No deployment. Physical Safari remains unverified.

### Picture reading layout and emoji picker

Separated series titles and subtitles, grouped picture tools and kept both vocabulary actions directly below the words. In picture detail the smile icon opens the complete emoji row with heart first. Choosing an emoji inserts it in the draft and closes the picker. The cached comment panel keeps one trigger and the separate comment sheet retains its own row. Local Chromium passed adaptive detail (including repeated opening, first emoji, selecting and closing), vocabulary, picture reading and swipe/share checks. Core passed 24 Python and 160 JavaScript tests. No deployment. Verify on physical iOS Safari next.

### Study from any picture

Local Chromium tests with synthetic accounts verified starting the whole post lesson from the first picture, navigating covers and later pictures, individual and batch word saves, responsive detail layout, and music playback controls with simulated audio. Desktop and mobile previews show the music player on the date row. The learning core suite passed 24 Python and 160 JavaScript tests. No production changes were made for this preview.

In the picture detail preview, the remaining count and plus share a single button for each batch. Local Chromium screenshots at 360 and 1236 pixels show both buttons alongside their respective labels.

Local Chromium adaptive detail testing verified an 8px gap between scrap and shadowing. At 360px and 1236px both controls have separate rounded borders and backgrounds.

Local Chromium verified the four picture actions in one row from 360px to 1920px. 글쓰기 opened the My Notebook notes list and returned to an open note with its title intact. Both the adaptive detail and picture vocabulary browser tests passed.
### My Learning task dates
Pending deadlines show Today and Tomorrow on the Seoul calendar. Midnight and tab return refresh the labels in place. Equal-width badges align 6px after the date at 320, 390, 667 and 1366px, with arrows and all five actions sharing a row on phones, with a separate single-task check. No API or storage changes. Offline learning checks passed (24 Python, 160 Node), as did six Chromium task tests including year rollover, priority, editing, and phone layouts. Verify on WebKit in CI before merging. Production was not changed.

### Treedays garden illustrations and watering
- All 30 species grow from seed to harvest with their own proportions, leaf positions and branching. The first leaves remain attached as new shoots grow. Buds develop at 35 points and open in sequence from 43. Early spring plants put out leaves as their flowers fade. Fallen petals lie on the soil at 57–66. Fruit and seed heads grow from existing flower stalks from 60. A fresh pot arrives at 90–99, while the collection keeps the flowering and ripe views.
- The dashboard, learning flow, feed, visits and watering message use the shared plant drawing. The owner sees the same score in their feed and dashboard. Visitors still receive only the public milestones. A server test checks these against garden notifications. No change to scores, order, permissions, stored progress or original WebP artwork.
- The watering message keeps the selected pot and one watering can. Water darkens the soil, and wilted stems lift only on a confirmed decrease in wilt. Seeds and fresh pots stay still even if given a previous wilt value. The paper background gets a soft shadow around white blossoms. Reduced motion keeps the resting state. Simulated 2 GB memory and data saver settings disabled leaf animations while retaining the breeze on flowers.
- The dashboard and feed share sky selection. Nearby feed cards render first, with a 650 ms fallback for cards outside the viewport. Pots that open entries and scenes with journal text render immediately. The feed regression passed after adding the fallback. No production timing or memory measurements.
- Local Chromium checks used synthetic gardens. For every species, we checked points 0–99, both wilt levels at 5–89 and stored plants at 90–99. Across 8,400 resting states at 280 CSS pixels wide, 89,089 visible crown tiles kept at least one pixel of clearance. Measured upright joints stayed within 0.8 pixels and pairs of buds, blooms or harvests overlapped by at most 35% of the smaller painted area. At both breeze extremes across 15 sample scores, 26,250 joint measurements showed no drift.
- A separate check projected 22 drops per plant at each of the 3,000 species and score combinations. All 66,000 endpoints fell within the soil ellipse. The recovery flag appeared in the 2,550 eligible test states and stayed off in the other 450. A browser regression also measures stem tilt and its return, including unchanged wilt and reduced motion.
- Another 6,048 scene checks rotated species and points through 42 sky settings, three rooms and 12 pots at 1366×850, 820×1080, 320×700 with enlarged text and 844×390. Automatic sky modes used fixed inputs. All five finished pot glazes were included.
- Learning contracts, studio structure, diary and launch readiness checks passed locally. The 17 targeted garden browser cases passed including focused reruns. Follow up on physical phones, particularly Safari, during watering and growth transitions and while scrolling populated feeds. Full CI and production remain unverified.

### Treedays mobile WebKit follow-up
- The browser can dispatch a dialog's close event after the next watering message opens. Remove the old dialog before assigning the next description so the English and Korean IDs each resolve once. A regression opens and closes two messages in a single task.
- A rapid reload from My Learning exposed a workspace request starting as WebKit discarded the document. Start history and workspace reads together. Reuse only the same student's filtered records for the notebook on this opening. Guest access, fresh reads after edits and owner checks remain in place. The growth and reload test passed twice in WebKit after the change. The new member isolation regression and the notebook refresh test passed.
- Keep the sky fallback palette with the painting lookup. The existing style size limit remains unchanged. The dashboard and feed completed 6,048 Linux WebKit scene checks at 390×844, 430×932, 320×700 with enlarged text, and 844×390.
- Playwright WebKit 26.5 with the iPhone 13 profile checked all 30 species at points 0–99. The separate drawing audit covered 8,400 states and 89,089 painted pieces. There were no recorded clipping, attachment or overlap violations at the thresholds above. At two breeze extremes, 26,250 measured joints had no drift. A standalone device page using the application renderer, watering dialog and styles measured all 3,000 popup drawings in groups of ten. All 66,000 projected drop endpoints were inside the soil. The populated application also passed the message size, enlarged text and rotation tests.
- Local checks included the learning contracts, studio structure, diary, launch readiness and targeted Chromium and WebKit cases with synthetic accounts. These runs do not establish physical Safari behavior. Verify on an actual iPhone, including tappable controls and the watering animation, and complete full CI before merging. No release is recorded here.

### Mobile menus in the combined Treedays release
- In WebKit, opening a scrap menu briefly added its buttons to the card before the menu moved into the top layer. The extra height caused a second resize during layout. Keep the buttons out of the card layout until the menu opens. The existing scrap practice test reproduced the resize error in three consecutive runs. Two local WebKit runs then passed at 360×740, 844×390 and 1280×800 with the error check intact.
- An enabled return-to-reading button can remain in a hidden Reader page. Ignore hidden buttons and pages when deciding whether to hide mobile support. Check the booking page and reopening support after closing the dialog with a synthetic member.

### Shared reading and comment controls
Applied shared responsive controls to picture posts, plain posts and lesson text. Kept PDF attachment tools and existing journal privacy boundaries. The shared vocabulary saver skips saved pairs, checks the current owner and retains source sentences. Reopening the shared comment panel collapses its picker without clearing a comment in progress.
Local synthetic Chromium checks covered student, visitor and teacher picture posts, phone and desktop controls, notebook draft return, PDF vocabulary, lesson materials, shadowing, music controls, diary selection, mobile comments and garden tagging. The mobile keyboard test passed in isolation after an empty journal fixture in a combined run. The learning core passed 25 Python and 164 JS tests. No real accounts, billing, paid providers or production writes were used. Remaining verification is the full CI run, followed by the normal Render release and public page checks.

Consolidated repeated CSS selectors with native nesting. The unchanged style size and priority budgets pass. Passed all 85 local structure checks, 11 repository deduplication checks and 250 launch readiness tests. The structure test now checks the expanded shadowing condition and cleanup on slide change.

Matched the mobile shared link placeholder to the full-width image. Both direct and query-string links passed the first-paint and slide loading regressions. The student source workspace passed with the two controls following Shadowing measured for 44px minimum size, alignment and spacing.

On Chromium, swiping beyond the first picture could navigate back even with the track visible. Limit horizontal touch panning at either end while preserving pinch zoom and vertical scrolling. The mobile feed test now checks returning from the last picture and advancing again. The consecutive cover, PDF and phone tests passed locally.
### Content study: comprehension, retrieval and transfer
- All existing Toofish slide and prepared PDF study buttons share the updated scrap lesson; text-only posts and saved English excerpts can also use it. Reading retains the original media, teacher notes, optional Korean translation, saved-word and existing speech/shadowing tools. A learner can hide the source to summarize aloud or in writing and compare it again. Text without prepared glosses never receives invented questions or translations.
- Guided and final automatic practice uses typed contextual recall, masking repeated/inflected target occurrences; no random notebook distractors, no prefilled initials or automatic full translation. Explicit teacher choices remain available and count as supported recognition rather than independent recall. The source picture is hidden during retrieval instead of blurred. Hints and reveal are explicit; a wrong form, hint, reveal, or supported response is retained for review. A second source sentence is used where the same expression and meaning are already documented. Fixed-choice answer validation accepts only the expected form; contextual typed answers require the grammatical surface form. Unscorable legacy questions are skipped rather than inventing clues.
- Default study includes all unique source expressions (up to 120), an optional independent five-expression quick review that does not change whole-lesson completion, and a final personal application prompt. Previous weak responses recommend an appropriate level; missed/support evidence is not a mastery score. The existing notebook save action feeds the existing owner-scoped 5R schedule and writing feedback. No AI calls, new database tables, background tasks or audio persistence are added by this change. Free response is explicitly self-checked, not AI-graded or silently saved.
- The existing scrap progress contract is bounded at 140 steps and 120 review expressions; prior completed lessons stay completed, and stable saved positions are retained where a source/word remains available. Teacher-authored quiz editing remains limited to five questions per level; the automatic learning sequence is not. Students' original saved content is not rewritten. Uncaptioned media or image-only PDFs still need teacher-provided or existing teacher-approved generated captions before meaningful question generation.
- Verification uses synthetic records, the local learning-core suite, structure/slides/PDF tests, and populated Chromium image/PDF and text-only cases at phone, landscape and desktop widths. The remote full Chromium/WebKit and production gates are separate. Real student outcomes and device pronunciation are not claimed.

## Shadowing practice notebook (PR #857, #860)
- The Reader no longer has an inline Shadowing player or a My Mistakes button. Word and passage tools appear only in the document tools menu. My Mistakes elsewhere and its data are unchanged.
- `studio_shadow_practice.py` is Flask-free: owner, clock and source check are passed in, so an independent client can reuse the rules with its own storage. `shadow-practice.js` takes units and callbacks and knows nothing about the Reader, routes or saving.
- No new table, provider, dependency or recording storage. Pronunciation assessment runs only from its own button, with the existing notice.
- Tests: pure rules, including eight simultaneous adds on a file database; the route, with account isolation and a second device; the engine in Node; and browser flows for word and passage tools, both add choices, search and filters, continuous practice, layout stability while recording, and microphone and URL release at 320, 390, 844x390 and 1366 px. Synthetic data only.
- Limits: a real microphone, real voices and a live assessment were not exercised by these tests. Merging two member accounts can leave the same text twice. Only the latest 300 passages fit per account.
- Next: move the sentence splitter and player state behind injected device adapters before a native client reuses them.
