# Studio source structure

- `static/index.html`: shared HTML shell and ordered include markers.
- `frontend/pages/*.html`: page-level markup fragments. Existing section IDs, nesting and order are preserved by the composer. Keep shared dialogs, footer, CSS and script entry points in the shell.
- `frontend/styles/layers-*.html`: CSS blocks in the original cascade order, including style IDs.
- `frontend/js/*.js`: feature-grouped sources; the main ordered fragments share the original script scope. Do not reorder without browser regression tests.
- `studio_page.py`: deterministic page composition and per-process cache. All ordinary, public SEO and review pages use it.
- Use the Flask server for local preview; opening the template directly with file:// is no longer supported. Restart the local server after source changes.
- This is source modularization, not a migration to independent browser modules or smaller network payloads.

- `accounting.js`: existing financial UI and student transaction controls; `teacher-calendar-records.js`: teacher calendar refresh and block controls. These were separated from SMS/authentication source without changing the composed script.

## Backend
`studio_security.py`: credential helpers; `studio_markup.py`: rich-text sanitizer; `studio_learning_rules.py`: pure learning rules; `studio_documents.py`: bounded document extraction and shared PDF lock. Accounting HTTP endpoints are registered by `studio_accounting_routes.py` with explicit application dependencies; the existing endpoint names and transaction boundaries are preserved. Other routes remain in `app.py` until extracted with equivalent regression coverage.

## Maintenance rules
- Consolidate and refactor existing shared Reader, Shadowing, learning records, accounting, notification and note-editor logic before adding another component, route, or storage model. Preserve established API contracts and data migrations.
- Ask for only essential input. Prefer optional metadata, existing values, and safe defaults; do not invent financial or identity data. Keep consent, destructive-action and payment safeguards. Make routine reversible actions directly editable or undoable.
- Validate shared modules in the disposable test database and browser workflows; never use production student data for testing. Document remaining limitations rather than treating a passing test suite as proof of exhaustive refactoring.

### Transaction and study UI
- Cart, checkout and pass purchase share the transaction heading and card rules in `payment-actions-at-top` and the same page width. Page-level headings sit outside content cards. Preserve the existing section ID/hidden-markup contract used by direct routing.
- `createStudyAudioSettings`, `bindStudyVoiceOptions`, and `confirmPronunciationTransfer` are the shared learning controls; keep privacy consent and identity-specific cleanup intact. Use the shared caption token for readable secondary UI text; preserve authored text and printable receipt layouts.
- Remove exact duplicate CSS only when selector, declarations and conditional context match; preserve intentional responsive and state-specific overrides.

### Scoped accounting reads
Student transaction history reuses the management ledger projection, filters orders, adjustments and manual entries in SQL, and skips lesson and recurring expense aggregates. Preserve the existing endpoint response and financial rules.

### Shared reading preferences
Teacher session bootstrap and the private speech-voice endpoint reuse one preference lookup. Reader and Shadowing retain their existing shared playback and voice controls; the unused inline-dock no-op and its call sites are removed.

### CSS cascade cleanup
Removed 135 earlier declarations (including 16 priority declarations) where a later declaration in the same source file has the same selector, value, importance and conditional context. Kept named style blocks used by existing tests, responsive states, and nonidentical fallback rules. This is a conservative cascade-preserving cleanup, not a complete design-system rewrite.

### Speech engine boundary
`frontend/js/speech-engine.js` contains the dependency-independent browser speech state machine and text slicing behind one frozen module. Existing learning and Reader call sites use compatibility functions in `learning-tools.js`; both timed and untimed Azure requests now share one request/error implementation. Remaining UI modules still use the original script scope.

### Lesson notes and reading preferences
`studio_lesson_notes.py` owns optional material validation and the versioned draft endpoint. `studio_reading_preferences.py` owns teacher/member reading preferences and shares the teacher lookup with session bootstrap. Existing URLs, authorization and database transaction semantics are preserved. Old draft payloads retain a previously saved materials value when the field is absent.

### Cross-file CSS consolidation
An additional 80 identical declarations and 31 already-overridden basic priority declarations were removed. The cleanup matches full selectors, conditional context and priority, and retains later effective declarations, responsive exceptions, named test fixtures and nontrivial fallbacks. Removed 59 more `!important` declarations; this does not claim that every remaining priority declaration is necessary.

### Shared note fields and study notices
`lesson-note-fields.js` owns the optional teaching-material field, per-student autocomplete, shared draft snapshots and content checks. `study-notices.js` owns the versioned, account-scoped and revocable data-transfer notices for listening, pronunciation assessment and AI correction. Browser profile controls reuse those notices; no new AI request is made by the disabled correction button. Existing notice storage keys are retained.

### Reading and Shadowing readability
The existing shared speech engine, profile voice defaults and draggable mini-dock remain authoritative. My Journal passes its original or corrected visible text roots into Reader and Shadowing. A shared CSS Highlight range paints the spoken word without editing rich HTML, selection or saved data; unsupported browsers still play audio without the in-place highlight. The dock exposes local voice selection without changing profile defaults. Existing surface rules use white reading panels and neutral controls; accent colors are reserved for states and headings.


### Reader original documents and private learning tasks
- The existing document library now preserves the last selected/read UTF-16 position and private highlights/notes in each saved owner-scoped document. Position updates avoid fetching the original BLOB. Library storage and PDF geometry have their own cohesive modules; the lesson PDF viewer and Reader share the same bounded renderer and lock.
- PDF pages load lazily within a continuous original-layout scroll surface. Embedded or OCR words that can be matched to the existing text offsets support original-page selection and spoken-word overlays. Unmatched words or scan-only pages use the extracted-text/OCR view. DOCX uses the existing structural Word preview (headings, paragraphs and tables; it is not a full Word layout engine). TXT/pasted text scrolls continuously. Shadowing retains the existing extracted-text practice surface.
- Reader and Shadowing start inline. Only the explicit floating player button or the open mini-player’s mode chooser can create a floating player. Closing it stops playback. Ordinary playback and navigation do not reopen it. Azure document Reader uses a single near-end lookahead, a bounded request wait and no automatic device-voice fallback. Lookahead can generate one unused chunk if the user stops, within existing quota accounting. Page transitions can still incur generation latency.
- My Learning stores a private, reversible checklist in the existing scoped item store; tasks are excluded from generic teacher and student workspace projections.
- Verification: offline learning contracts, launch readiness, structure and maintenance tests passed locally; system Chromium is unavailable in this environment, so browser regression tests must run in CI. The measured repository mean MI remains above the PR 313 enforced floor but below the preceding head; no quality gate was changed.

### Journal and community labels
- Counting My Blessings is the shared teacher/student journal editor; 7 Days of Beatitudes is the personal archive; Favbread is the public diary feed. Stable entry IDs, privacy, policy, and audio behavior are unchanged. The ordinary student board is retired from navigation and its public URLs redirect to Favbread. Toofish and reviews remain. The legacy board schema and shared API contracts are not dropped in this UI-only retirement: the guest board was empty when inspected, but private/archived rows were not independently counted. No production database migration, disposal, or Favbread-style journal editor redesign is included.

### Optional journal media
The media controls sit above the editor. New photos use image position zero and the existing after-image rich fragment. Legacy entries retain both rich fragments until the user replaces or removes the photo. Text-only entries need no media or card preferences.

Six instrumental loops under `static/journal/` were synthesized for Studio. Four additional tracks are 45-second excerpts of public-domain recordings from Musopen via Wikimedia Commons. The music picker previews locally. Done saves a validated track ID and optional start and length in seconds with the owner's design. Cancel and Escape discard pending choices. Legacy track-only selections play the full track. It never starts playback on selection or reload. Teacher views and PNGs exclude music. Public posts include music only with separate consent to the exact clip. Changing the clip or unpublishing clears that consent. The schema adds nullable track, clip_start and clip_length columns for existing designs. For new loops, update the allowlist and duration in studio_diary_design.py and the labels, duration and waveform in journal-music.js. Each waveform uses 76 equal windows of mono audio, with RMS normalized to hexadecimal values from 0 to f.


The owner can set a mood and adjust the card alignment, crop, and zoom. Older rows leave these values empty. Favorites, recent track IDs, music volume, and saved design presets are local to this browser and account. Recommendations and archive summaries run locally. The comparison view renders a separate text diff, leaving the original editor markup intact.

Journal publishing supports posts with text, an optional photo and an optional song. PNG and device sharing use only the selected still card. SNS sharing opens the device share sheet for Instagram, Facebook or other installed image targets. If file sharing is unavailable, save the PNG and upload it in the target app. Copy caption uses the existing clipboard helper for the entire selected original or corrected text on explicit request. These actions do not publish the entry or export its music.

### Public feed music

Listening starts with a user gesture and ends on mute, tab hiding, or leaving the feed. One audio element follows the visible post. Silent posts pause it. Studio serves the built-in clips. Apple songs use the official embedded player and require its play control. Leaving an Apple post removes the player. No personal music uploads are used.

The four recordings below were published by Musopen. The Wikimedia Commons source pages identify the recordings as public domain. The compositions are also public domain. The local excerpts are normalized and faded out.

- J. S. Bach, Goldberg Variations BWV 988, Shelley Katz on piano. [Variation 1](https://commons.wikimedia.org/wiki/File:Bach,_J_S_-_Goldberg_Variations,_BWV988_-_02._Variation_1_(Shelley_Katz).flac) and [Variation 25](https://commons.wikimedia.org/wiki/File:Bach,_J_S_-_Goldberg_Variations,_BWV988_-_26._Variation_25_(Shelley_Katz).flac).
- Antonio Vivaldi, The Four Seasons, The Modena Chamber Orchestra. [Spring I](https://commons.wikimedia.org/wiki/File:The_Modena_Chamber_Orchestra_-_Vivaldi%27s_Spring,_RV_269_-_I._Allegro.ogg) and [Winter II](https://commons.wikimedia.org/wiki/File:The_Modena_Chamber_Orchestra_-_Vivaldi%27s_Winter,_RV_297_-_II._Largo.ogg).

To rebuild these tracks, run `python scripts/import-journal-music.py` with FFmpeg installed. It checks each recording against its reviewed SHA-256 digest and prints the corresponding waveform. Review the composition and the recording rights before adding any new music.

### Apple Music discovery

The picker shows current US and Korean charts, artwork, and artist or song search through Apple’s public chart feeds and iTunes Search API. Search uses the US song catalog because Korean iTunes Store search can return empty results. Availability and preview length depend on the provider and region. The Studio endpoint sends only the typed music query, chart region, or numeric song IDs. Album artwork and the player load directly from Apple. A bounded per-process cache holds results for 15 minutes. The Studio tab remains available during provider outages and throttling.

Only a numeric song reference prefixed with `apple:` can be saved for Apple songs. The API rejects external URLs and clip offsets for these references. The official player handles preview and playback. No Apple audio is fetched by the Studio server, mixed into video, or played as an automatic background clip. New providers that allow automatic playback or video synchronization require separate rights and integration.

`frontend/js/garden-art.js` owns the pure learning garden growth mapping and deterministic artwork behind the frozen `StudioGardenArt` interface. Student and teacher rendering use the same implementation; include it before `learning-tools.js` in the ordered classic-script group.


### OPIc / TOEIC Speaking simulation and optional AI feedback

- My Learning has a separate student-only OPIc / TOSS tab. OPIc begins with an original seven-section background survey, six-level self-assessment, separate goal grade, sample question and microphone permission check. Topic clusters are sampled from selected interests. The first seven questions are followed by a second self-assessment (easier/similar/harder); the remaining five or eight questions reflect the revised level. OPIc has a 40-minute overall timer, no individual answer time cap, and up to two spoken question plays (text fallback if the approved Azure voice is unavailable); question one is always self introduction. The original mock structure is an approximation of the personalized exam, not a fixed official question order. TOSS presents its 11 official task types and timers in sequence, including the 45-second information preview and two presentations of question 10. Two modes use the same question sequence: Full simulation follows exam timing and shows all feedback only afterwards; Practice lets students see the question, replay it, advance voluntarily, receive per-answer feedback, and retry. Results from practice are retained in the final review without duplicate AI requests. Original question prompts use the existing approved Azure Neural speech service in professional US English (Jenny for OPIc, Andrew for TOSS), not official voice recordings. The first clip is prepared before timing starts, later clips are prefetched one ahead during recording, and clip replays within a session reuse the same audio. Azure consent is obtained in orientation using the existing listening preference; no microphone recordings or private survey answers are sent to Azure. If speech is unavailable, the text is shown rather than falling back to a device voice. Both exams show concise Korean target descriptions; TOSS options also show the Korean score-to-grade mapping. Preparation and recording advance automatically for TOSS in Full simulation. The final review has expand/collapse-all and an explicit sequential analysis-all action for recorded answers, reuses previously completed analyses, and stops on an API error or usage limit.
- After the practice session, each private recording can be replayed, automatically transcribed with prior consent (after each answer in Practice; sequentially after the test in Full simulation), and the editable transcript can be sent for a goal-aligned suggested answer plus at most three prioritized Korean learning points. Read-aloud suggestions preserve the source passage. Feedback never claims official scoring or pronunciation analysis from text. Recording, transcripts and feedback remain in memory in the current browser view; leaving the learning tab or changing account clears them.
- Goal-based coaching distinguishes all nine OPIc targets and ten Korean TOEIC Speaking goal labels/ranges shown in the UI, preserving the exact selected score. The original practice targets build on the [ACTFL proficiency overview](https://www.actfl.org/proficiency-guidelines-overview) and [ETS score descriptors](https://www.ets.org/pdfs/toeic/toeic-speaking-writing-score-descriptors.pdf). Korean reporting sublevels and ten-point steps are instructional progressions, not separately validated score rubrics. Task-specific feedback prioritizes task completion and confirmed information, then the most important target-level improvement. Read-aloud text is never rewritten; missing personal details remain prompts for the student. One existing request returns the suggested answer and up to three actionable corrections, with no extra provider call.
- AI is deliberately **off** until the owner sets `SPEAKING_AI_APPROVED=1` and configures `OPENAI_API_KEY` on the web service. Default transcription model `gpt-transcribe` (override using `OPENAI_TRANSCRIBE_MODEL`); suggestions use existing `OPENAI_PROOFREAD_MODEL` or `gpt-4.1-mini`. Automatic transcription is enabled by default as a selectable option, but **only** runs following consent at the orientation screen using the versioned account-scoped, revocable learning-popup setting. Declining or disabling it leaves recordings and manual entry available. Automatic conversion is single-attempt per answer; errors stop the queue without automatic retries. AI suggestions remain explicit user requests. No live API calls in tests. Long recordings are converted locally into sequential WAV chunks of at most 120 seconds (mono 16 kHz); received transcript portions remain editable if a later chunk fails. Bound each operation to 15 attempts per member/day and 100 attempts studio-wide/day; provider failures do not trigger retries. Only attempt counts are stored, deleted at withdrawal or on the next day's use. Transcription is not included in the existing text-token usage estimate; review provider billing and budgets before enabling.
- The practice interface, original survey choices, topic questions and timing cap are not an official test clone. Test audio and target-specific suggestions on synthetic data after the owner enables AI.
