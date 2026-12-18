# Toofish readiness — incremental extraction

Purpose: make proven English learning logic reusable without changing the Blissful Studio tutoring product. Toofish will have its own repository, brand, auth, data and configuration. No production records, credentials or studio-specific pricing should be copied.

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


## Correction adapter increment
- `studio_correction.py` builds the existing OpenAI request and parses the completed response without network, Flask, identity or database dependencies; `studio_learning_rules.validate_correction_result` validates the provider-neutral text pair. The diary route uses these functions directly, retaining its existing API, consent, model configuration, retry logic, usage accounting and persistence.
- Offline tests cover request privacy, unchanged output schema, Unicode, paragraph preservation, length limits, and malformed/incomplete responses. No live provider calls are necessary.
- Existing SQLite persistence remains in Blissful; a future independent Toofish PostgreSQL implementation must not reuse studio data or auth. Pronunciation normalization, mobile API versioning and native playback remain outstanding.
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
