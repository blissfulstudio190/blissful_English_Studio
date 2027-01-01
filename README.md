# Blissful English Studio — maintenance entry point

For current maintenance goals, regression commands and operating boundaries, use [the maintenance runbook](docs/MAINTENANCE.md). The sections below are historical starter and feature notes; old prices, opening hours, integration and preview instructions may no longer match the production service. Verify live behavior against current application code and configuration, not historical examples.

For current source development, install `requirements.txt` and start `python app.py` against a disposable local database (see the maintenance runbook). The server composes the frontend fragments; opening `static/index.html` directly is not a valid test of the current application. Historical integration and preview instructions below are not current production setup guidance.

## Current local preview
The former self-contained offline demo duplicated old booking, account and dashboard code and is no longer maintained. `preview.html` now points to the current Flask application; use the disposable local database instructions in the runbook. The historical standalone demo remains available in Git history, not as another implementation in the current tree. Never enter real member data in a local preview.

# Blissful English Studio — lesson booking starter

## Development conventions
- Reuse existing UI components, CSS tokens, API transport, authorization, validators and database tables before adding alternatives. Search existing implementations first.
- Keep student and teacher versions on the same component and workflow whenever possible; express differences through role checks or configuration, not duplicated pages or handlers. Keep server-side ownership and authorization authoritative.
- Consolidate duplicate helpers, event handlers and conflicting style overrides in the code being changed. Remove superseded code only after checking callers and tests; avoid unrelated large rewrites.
- Keep a single source of truth for identity, status, prices, dates and business rules. Preserve historical records and use compatible migrations, not parallel stores.
- Prefer modifying existing functions and styles over adding one-off patches. Preserve necessary confirmation for destructive, financial, privacy and external-publishing actions; avoid redundant confirmations for routine teacher edits.
- Add or update regression tests for shared paths and role-specific permissions; verify existing student and teacher flows before merging. Never claim unrun tests passed.

## Preview
Download and open `static/index.html` in a modern browser. Choose Create account, enter fictional contact details and a unique test password (at least 8 characters). Buy a demo 4- or 8-lesson bundle, book a lesson with one pass, and open My lessons to reschedule or cancel. The teacher login is hidden whenever a student is signed in. Teacher login uses the newly requested preview password supplied in the conversation. No money is collected. Browser storage is local, inspectable, and not secure; do not use real student information or share this teacher preview with students. Clear browser site data to remove preview records.

## Run the shared booking server
Requires Python 3.10+ with time zone data (on Windows install `tzdata` if needed).

```
python -m pip install -r requirements.txt
python app.py
```

Visit http://127.0.0.1:5000. This mode stores shared student accounts and reservations in `bookings.sqlite3`, but simulates payments by default. It uses salted scrypt hashes for student passwords and signed HTTP-only session cookies. Booking identity is derived from the signed-in account; student history queries use the account ID. Older bookings without an account ID are visible to the teacher but are not automatically assigned to students. The local default teacher password matches the preview; to change it, set `ADMIN_KEY` before starting the server (use a new unique strong password). Use a persistent random `SESSION_SECRET` to retain sessions on restart. Public deployment requires `PUBLIC_DEPLOYMENT=1`, HTTPS, a strong teacher password, and a persistent session secret. Do not expose the demo server publicly. Student self-registration is enabled; email verification and password reset are not implemented. Add these and production rate limiting before launch. The server is the source of truth for prices and availability and uses transactional overlap checks. Reservations are available for the next 90 days at half-hour start times. All times are KST.

## Connect payment (Toss Payments)
1. Open a Toss Payments merchant account and obtain a payment-widget client key and secret key. Set `TOSS_CLIENT_KEY` and `TOSS_SECRET_KEY` as private environment variables on the server. Use test keys first. Do not put the secret in HTML.
2. Set `ADMIN_KEY` to a strong unique random secret of at least 20 characters, `SESSION_SECRET` to a persistent random secret of at least 32 characters, `PUBLIC_DEPLOYMENT=1`, and `BOOKING_DB` to a durable database path.
3. Use HTTPS on a registered/approved domain and run the app behind a production reverse proxy, e.g. `waitress-serve --listen=127.0.0.1:5000 app:app`. Use persistent storage, backups, access controls, and rate limiting on admin and booking endpoints.
4. Configure the payment widget's DEFAULT payment methods and AGREEMENT variants, and verify the provider's required merchant settings and payment methods. Test the redirect and server confirmation with the provider's sandbox. The app creates a bundle order and confirms its amount and order on the server. Only confirmed purchases grant passes in live mode. Uncertain outcomes are recorded for merchant review, without granting passes. The integration is implemented but has not been tested against a Toss account.
5. Before launch, add your actual business details, lesson delivery/location, privacy notice, cancellation/refund terms and required merchant disclosures. Add booking confirmation email/SMS, provider webhooks, a reconciliation/refund process, abuse prevention, and production monitoring. The current teacher dashboard does not issue payment refunds or send notifications. Teacher cancellation of a pass-backed booking returns one pass, irrespective of the student cutoff. Review security and data retention before collecting student details. Do not launch as-is as a production payment service.

Docs: https://docs.tosspayments.com/guides/v2/payment-widget/integration

## Customize
Edit the branding in `static/index.html`; update pricing and hours in both the HTML and `app.py` together. The displayed site uses the working name Blissful English Studio. Current schedule: Mon–Fri 18:00–22:00, Sat 10:00–18:00, Sun 14:00–20:00. Rates: 50 min ₩48,000; 100 min ₩90,000 (₩45,000 per 50 minutes). Only these two durations can be purchased in new bundles. Existing 30-, 60-, 90- and 120-minute credits, if present in an existing database, remain usable at their original duration; historical purchases are not repriced.

## Lesson bundles and booking changes
Students buy four or eight lessons of a single duration. Prices are the regular per-lesson rate multiplied by bundle size (no discount or expiry configured). One matching pass is deducted atomically with each reservation; the oldest available matching bundle is used first. Students can reschedule or cancel a pass-backed booking at least 48 hours before its original start time (KST). Rescheduling preserves the original pass and duration; cancellation returns that pass. Before the lesson date, inside 48 hours and at least 5 hours before the start, students can still move the lesson to another open time on the same date; any other change goes through the teacher. A lesson moved this way keeps the under-48-hour cancellation terms, even if its new start is more than 48 hours away. From midnight KST on the lesson date students can only cancel, until the instant class starts. Same-day cancellations return 0.5 pass for 50- and 100-minute lessons and nothing for 25-minute lessons. Older pay-per-lesson bookings are preserved and require teacher handling; do not assume they can be refunded as passes. The teacher dashboard displays student purchases and remaining credits. Bundle refunds, expiry terms and payment reconciliation require separate operational policies and implementation. The local preview is for fictional data only and cannot synchronize records between devices.

## Validation
In the preceding version, Python and JavaScript syntax checks passed. SQLite and route logic were exercised with a stubbed Flask request/session layer, including bundle purchase, debit, duplicate-slot rejection, reschedule, cancellation and double-cancellation, 48-hour cutoff, account isolation and teacher-login restriction. The full Flask server and browser flow could not be tested in the provided environment (Flask unavailable and local-file browser navigation blocked). This pricing revision checks Python/JavaScript syntax and bundle price calculations; full browser/server and live Toss checkout have not been tested. Do not deploy for real payments without integration tests and security review.

### Saved profiles
Students register with their name, email and optional phone number. The My profile page allows editing those fields; email changes require the current password. New reservations use the signed-in account's saved details automatically, without contact input or a repeat consent checkbox. The booking endpoint ignores client-supplied identity fields. Historical reservations retain their original contact snapshots. Email ownership verification is not implemented; add it before production.

### Purchase receipts and pass dashboard
Students can open Purchase history after sign-in and print a receipt for a confirmed purchase; demo/test receipts clearly show zero collected. Print dialog supports saving as PDF. The receipt displays the order creation time and current account holder, not a verified billing identity or provider tax receipt. Pending/failed orders do not offer receipts. Remaining passes are displayed by lesson duration on My lessons and Passes, with counts and progress bars. No database migration is required.


### Studio board (게시판)
Teacher dashboard: create, edit, pin and delete plain-text posts, with Notice, Lesson materials, English tips and General categories. Signed-in students can read and filter posts, but cannot modify them. The server stores posts in the existing SQLite database and creates the table on startup. The file preview uses local browser storage only; posts are not shared across devices. File attachments are not supported. See the comments update below.


### Navigation and comments update
The logo returns to the welcome home page without signing out. The sticky header shows Board and the appropriate login/sign-out actions. The board is private: guests see a sign-in prompt. Signed-in students and teachers may comment; students may delete their own comments and teachers may delete any. Deleting a post removes its comments. Comment text is displayed as plain text and names are visible to signed-in members; contact details are not included. The standalone preview stores comments in localStorage; the hosted app stores them in SQLite. Existing databases add the comment table automatically.

## Launch essentials update (read first)

This revision supersedes earlier instructions about registration and checkout. The standalone preview is a local demonstration using fictional information only. It has no email delivery, shared data, or real payments. The server has email verification, password reset, policy records and a public-deployment guard. It is not a security-audited or legally approved production service.

1. Install requirements in a virtual environment (`pip install -r requirements.txt`). Run `python app.py` for local development only. In local server development without email settings, registration signs students in directly and password recovery is disabled. The demo teacher password is unchanged. Never expose the development server to the Internet.
2. Set the variables in `.env.example` using the hosting service's secret manager or a private shell environment (the application does not automatically load .env files). Generate a new unique teacher password and persistent session secret. Use HTTPS and a production WSGI server such as `waitress-serve --listen=127.0.0.1:8000 app:app` behind an HTTPS reverse proxy. Configure trusted proxy settings and access/rate limiting at the host; the built-in IP throttle is per process only. Restrict database file permissions and encrypt the host volume. Existing accounts must verify their email when migrated to public mode. Changing an email requires the current password and triggers reverification. Reset links expire in 30 minutes; verification links in 24 hours. Both are hashed in SQLite, invalidated on use, and sent by TLS SMTP. Passwords use scrypt. Password reset invalidates prior student sessions. Never log mail links or payment secrets.
3. Replace `policies/privacy.txt`, `terms.txt`, and `refund.txt` with reviewed, accurate policies (including the actual legal business identity, contact, processing/retention/transfer details, and applicable refund calculations); use a new `POLICY_VERSION` and `POLICIES_APPROVED=1` only after review. The privacy and terms acknowledgment is recorded at registration; checkout records acceptance of current terms/refund policy per order. Do not use the 48-hour reservation lock as a blanket refusal of statutory refunds. Korean academy/tuition refund rules may apply depending on business classification and course arrangements; check the applicable rules, including https://www.law.go.kr/LSW/lsInfoP.do?lsiSeq=290261 . The draft is intentionally not a final legal determination. Cash refund requests require manual review and payment-provider reconciliation; there is no automatic cash refund action.
4. Set actual Toss Payments merchant keys only after onboarding and testing the payment widget and server confirmation, including failures, duplicates, refunds and interrupted payments. Use a separate database and hostname for test keys. Without payment keys, public mode disables purchases rather than granting fake paid passes. Do not promote a test database to production. Verify whether payment widget credentials are the appropriate type for the merchant integration. Reconcile any processing/review transactions with the provider before granting or deducting passes; no payment webhook or refund reconciliation automation is included. Public mode requires HTTPS, reviewed policies, contact, authenticated SMTP and strong credentials; these checks do not substitute for a security review.
5. Backups: set BOOKING_DB and BACKUP_DIR, create the private directory (`mkdir -m 700 /private/studio-backups`), then run `python backup.py`. The script uses SQLite's online backup API and integrity check, and rotates backups using BACKUP_RETENTION_DAYS (default 30; review against your retention policy). Schedule daily in the hosting platform (example cron: `0 3 * * * /path/to/venv/bin/python /path/to/backup.py`, with environment supplied securely). Store encrypted off-host copies, restrict access, and test restoration regularly. Automatic backups will not run until the schedule is configured. To restore, stop the application, preserve the original DB and WAL/SHM files, restore a tested backup into a new private database path, point BOOKING_DB to that path and restart; validate accounts and reconcile payments before reopening.
6. Test on real mobile and desktop browsers, verify all flows using test accounts and payment test keys, and review accessibility, account recovery delivery, authorization, data subject requests, incident response and provider settings. The supplied preview is responsive but full browser/server integration testing is outstanding. Do not collect real personal data until the public configuration and privacy review are complete.

### Homepage calendar and recovery navigation
The homepage has a public, read-only calendar with a 90-day browsing window and 50/100-minute availability. It uses the existing /api/slots endpoint, which returns start times only; account and pass checks remain enforced when booking. Local preview availability reflects the current browser only. The verification resend action is inside the password recovery dialog.

## Extended workspace
- Student navigation: **My studio** (waiting list, referral code, trial purchase). Teacher navigation: **Student management**, select a student, then select the individual booking to save lesson notes and one optional attachment. In My lessons, each booking has a Lesson notes button. Notes are tied to booking ID, so rescheduling retains them.
- Attachments in lesson notes: PDF, PNG, JPG, TXT, DOCX, XLSX, PPTX up to 3 MB per item; stored in the shared database. Preview uses browser storage and can hit quota. Do not upload sensitive or untrusted files; production malware scanning and storage quotas are not configured. Attachments download rather than render inline.
- Manual bookings use an available pass and normal overlap checks. A student with no usable pass can be booked without one; that lesson carries no pass or payment. Pass adjustments require a reason and are recorded, not monetary refunds. Complimentary grants do not generate payment receipts.
- Trial: one 50-minute pass per account at KRW 24,000 (half price), using the same payment checkout. A pending order can be retried; failed provider confirmations require reconciliation. Existing normal bundles are unchanged.
- Waiting list: signed-in students enter an unavailable future slot, then refresh My studio to see if available. No email/SMS push, queue priority, automatic reservation, or pass deduction for waitlisting. Availability is not guaranteed.
- Referrals: a student submits another student's code once. Teacher approves a reward after the referred student's first elapsed, non-cancelled lesson from a paid regular bundle (teacher should confirm attendance); referrer receives one free 50-minute pass. No cash equivalent.
- Reviews: students can submit a review after an elapsed, non-cancelled lesson; teacher approves/hides; only approved text and rating appear on public home page under the generic name Verified student. Editing a review returns it to moderation. Avoid personal information in review text.
- Existing email recovery, policies, homepage availability calendar, payments and launch guardrails retained. Review and expand all policies before launch, especially referral, trial, review publication, file retention/deletion and refund terms. No real payments or emails in standalone preview. No live deployment performed.

## Compact homepage update
- Reviews have a separate public board; signed-in students with completed lessons submit or edit one review, teachers approve or hide it. Homepage shows up to three approved reviews.
- Private messaging is disabled in UI and API. Existing message records are retained in the database but no longer returned by the workspace API; review retention/deletion before launch.
- Profile photos are optional, cropped and compressed to 256px JPEG, validated and re-encoded by the server, stored in the student record and visible only to that student. Students may remove them.
- At wider desktop widths the login, calendar and reviews sit side by side; narrower screens stack the review panel.

## Homepage and revised pricing
New sales: 50 minutes ₩48,000 or 100 minutes ₩90,000, with 4- or 8-pass bundles; 50-minute trial ₩24,000 once per account. Homepage trial button opens registration for guests and the trial purchase for signed-in students; the intent persists in the same tab through email verification. Existing 120-minute passes and bookings keep their original terms. Private messaging remains disabled. Review board is separate and published reviews are public. Profile photos are private to the account holder in the student UI. Compact banner and side-by-side homepage cards adapt to smaller screens.

## One-time trial and full-width banner
The trial is limited to one purchase per registered account, even after the pass is consumed. A cancelled booking returns the same pass; it does not restore trial purchase eligibility. An existing pending checkout can be resumed rather than creating another order. The trial option is hidden after purchase or payment review. The original banner title is cropped into a wide strip; the outer decorative edges are extended on desktop and a tighter crop is used on mobile. Standalone preview uses local browser data; distinct accounts or cleared local storage cannot be linked to one person.


Latest navigation: waiting-list form and entries live in My lessons, referral code/form and status in Passes below the purchase form. The trial is once per student account; after successful purchase it disappears, even after use. Pending checkout can be resumed. Banner uses a short landscape crop.

### Profile and public reviews
Student profile uses a compact two-column desktop layout. Student navigation no longer contains My studio; teacher-only Student management remains. Anonymous visitors may submit reviews without registration. Guest reviews start pending, are rate-limited in the server, and require teacher approval. Public guest reviews are labelled unverified. For public deployment use a shared rate limiter or CAPTCHA for additional spam protection, and finalize privacy/terms.

Upcoming reservations and the waiting list share a two-column desktop grid on Book a lesson, stacking on narrow screens.

### Optional notebook writing correction

Expression writing and saved drafts work without an AI key. AI Correction requires an explicitly approved workflow: set `VOCAB_AI_APPROVED=1` and the existing server-side `OPENAI_API_KEY` only after confirming provider budget and reviewing the privacy notice. It uses the existing `OPENAI_PROOFREAD_MODEL`, per-member/studio proofreading limits, retry and usage ledger; it does not enable journal AI. No provider request is made until a member explicitly requests correction and agrees to processing. Disable the flag to stop new requests without deleting saved drafts or corrections. All Time / This Year / This Month aggregate owner-scoped learning records using the studio clock.

### Journal AI Correction

My Journal uses the existing diary correction endpoint and requires `DIARY_AI_APPROVED=1` and the server-side `OPENAI_API_KEY`. Enable these only after confirming the provider budget and privacy notice. A fresh correction requires explicit user action and account-scoped transfer consent. Disabling the flag prevents new corrections; existing saved versions remain available.

### Picture captions drafted by AI

A public Toofish post gets the words of its pictures on its own. After a save, and when the server starts, one worker in `studio_slide_captions.py` sends the cuts nobody has written to Claude Opus 5.6, newest post first, and fills them in. Posts published before this feature are included. Each picture is read once (`read` on the slide), so the cost is per post, never per member. What the teacher wrote is never changed. AI로 빈 컷 채우기 in the editor does the same for a draft. It needs the server-side `ANTHROPIC_API_KEY`, sends no student data and stops at the same Claude monthly limit as the customer centre.

A public post with a PDF and no pictures gets study passages from the PDF through the same worker, key and limit (`studio_pdf_study.py`). It sends the text of the first 100 pages, at most 300,000 characters, or pictures of 20 pages spread over them when the PDF is a scan. Each PDF is read once; replacing the file reads the new one.

### Customer centre AI answers

고객센터 can answer an enquiry at once when the customer presses AI 답변 바로 받기. It uses Claude Haiku 5.5 and requires `CONTACT_AI_APPROVED=1` and the server-side `ANTHROPIC_API_KEY`; set the flag only after publishing the matching privacy notice. Only the title and text are sent. `studio_contact_agent.py` reads the published introduction, refund rules and terms as its facts, and describes the signed-in member's own invoice, deposit and passes on the server with fixed sentences. An invoice can be sent once more only within 25 minutes of the order and only after a failure before the final send was authorized. Anything else waits for a person. Usage has its own Claude monthly limit (USD 100 by default) beside the other paid services.
