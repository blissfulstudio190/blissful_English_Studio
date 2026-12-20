# Repository-wide duplicate audit

## Scope and repeatability

This pass reviews the entire tracked repository at the #444 refactoring base, including application Python, frontend/native JavaScript, embedded CSS and HTML, native/configuration files, tests, scripts and assets. Run these commands from the repository root with the optional development-only `Pygments` package installed:

```bash
python scripts/audit-duplicates.py --kind bytes
for kind in py js css html other; do
  python scripts/audit-duplicates.py --kind "$kind" --scope all --min-tokens 60 --output "/tmp/studio-$kind-clones.json"
done
python scripts/audit-duplicates.py --kind py --scope all --min-tokens 50 --output /tmp/studio-py-clones.json
```

The byte scan covers all tracked files (including assets and the generated dependency lockfile). Token scans preserve identifiers and strings; whitespace and comments are ignored. HTML excludes embedded JS/CSS, which are scanned separately. Source/test selection, minimum run length and retained seed fan-out are explicit. The detector verifies matching token runs after hashing. Reports are candidates for review, not semantic proof; different implementations of the same behavior and short runs may escape detection. The generated mobile lockfile is excluded from the token scan, not the byte scan.

## Consolidated implementations

- Student and teacher profile photo JPEG validation/transcoding; contact normalization and email syntax across signup, profile, invitations, social login, guest trial and notifications.
- Shared teacher/member resolution across conversation, materials, pronunciation and notices; separate route-level ownership, review and mutation checks remain explicit.
- Common Responses API text extraction for correction, diary topics, speaking feedback, score estimates and question drafting. Existing strictness, consent, accounting and provider behavior remain owned by the product adapters.
- Shared receipt issuer snapshot, bank member-order lookup and authorization, booking start timestamp, backup/disk snapshot, stored video response, normalized PDF rectangles, text wrapping and logo resize.
- Shared notification preference persistence, booking range painting for member/teacher calendars, browser study voice selection and local legacy booking history event fields.
- One composed source for repeated password eye icons, calendar icons and category choices. Nested includes validate paths and cycles; the rendered markup (excluding script/style payloads) was compared byte-for-byte with the prior composer.
- Identical legacy banner images use one tracked asset; legacy static URLs continue serving the same bytes. The former offline demo copied obsolete live UI and is retired from the current tree; its historical implementation is available in Git history. The preview entry now directs developers to the current local Flask application. Runtime-generated shortcut icon files are ignored rather than accidentally committed.
- Redundant journal artwork rules and superseded identical header/journey declarations were removed. No broad stylesheet rewrite or change to intentional layout widths.

## Remaining matches and why they are retained

The first scan identified one group of four identical files, ten Python clone pairs at 50 tokens, and 65 JS clone pairs at 60 tokens (including the historical standalone preview). At #444 the byte scan showed zero identical groups. The source scan found zero JavaScript pairs at 60 tokens and one Python pair at 50 tokens in two material endpoints.

The follow-up to #448 and #447 moves that last matched guard into `studio_request_context.learning_resource`. It checks the review scope and the teacher or member session before reading a resource. Each view continues to check ownership and permitted operations. TTS releases the database before speech synthesis. User history, teacher schedules and lesson notes share Seoul lesson times and common statuses. The teacher view retains its own no-show, cancellation and blocked-time rules.

Run the source-only measurements separately from the complete inventory above.

```bash
python scripts/audit-duplicates.py --kind bytes
python scripts/audit-duplicates.py --kind js --scope source --min-tokens 60
python scripts/audit-duplicates.py --kind py --scope source --min-tokens 50
```

The follow-up scanned 601 tracked files. It found zero identical file groups, zero JavaScript pairs across 79 sources and zero Python pairs across 218 sources at these thresholds. No inputs were skipped in these two source scans. Shorter repetitions and equivalent behavior expressed in different code still require review.

The CSS candidates are predominantly long shared selectors repeated across independent responsive breakpoints, later cascade layers, font-face unicode ranges and state-specific declarations. These are not interchangeable implementations; flattening them can alter specificity, keyboard focus, font fallback or mobile/desktop behavior. The remaining HTML matches are separate navigation/notification field instances with distinct IDs/names and bindings. Repeated test fixture setup, explicit expected values and independent assertions are intentionally visible rather than importing the production implementation as its own test oracle. CI path filters for pull requests and main pushes are independently scoped; both must trigger the same required checks. Generated lock metadata is not hand-edited. These are tracked audit candidates, not an assertion that every possible semantic duplicate is absent.

## Regression evidence

- Fast learning contracts: 20 Python and 86 Node tests passed.
- Fresh isolated runs: 158 launch readiness, 66 structure, 20 bank reconciliation, 50 diary, 10 accounting, 4 operations, 17 maintenance, 7 PDF annotation export, 6 Reader editing, 3 question bank, 2 speaking history, 2 speaking plan and 7 new shared-contract tests passed.
- Seven final-tree browser tests passed: password manager, slot-watch spacing, no-credit booking range, notification settings, all composed pages at four viewport sizes, mobile booking/pass widths, and journal playback menus.
- Initial single-process discovery mixed independent test fixture environments; the separate launch-readiness run passed. A whole-suite browser run started before the final edits was stopped rather than misreported as a passing final-tree run.
- Two packaged local OCR checks fail with `ocr_unavailable` in this environment; the exact same failures were reproduced on the unmodified #444 base in an isolated worktree. No OCR policy or provider changes were made.
- No production data, migrations, provider requests, merge or deployment performed. The PR must complete its own CI before any merge/deploy decision.

### CI follow-up
GitHub's diary workflow detected that the preceding garden/friends change placed its feature stylesheet after the shared final readability layer. Restored the established cascade order (feature stylesheet before readability). The formerly failing desktop/mobile shared-surface test, real friend/garden/conversation browser test, and all 66 structure tests passed after this correction. The final source refactor does not bypass or relax the original cascade test.
