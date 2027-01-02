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
| Learning overview and exams | learning-navigation, learning-progress, speaking-workspace, speaking-simulation | studio_learning_dashboard, studio_learning_tasks, studio_learning_insights, studio_mock_exams |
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
