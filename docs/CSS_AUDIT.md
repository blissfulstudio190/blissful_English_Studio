# CSS cascade audit — 2027-01-01

The shared page design system and product-specific behavior remain authoritative.
This is a source-cascade deduplication audit, not a declaration that every CSS
rule is used or that different selectors are interchangeable.

## Scope and safeguards

- 75 ordered head style fragments, four standalone CSS files and three plain
  injected CSS literals were inspected. Each standalone/runtime asset is
  compared independently. Generated font assets, dynamic/inline styles,
  uncertain selector equivalence, native nesting, keyframes, named layers,
  author content and browser fallback declarations are not automatically removed.
- Nine adjacent head-rule pairs were joined (538 bytes); five repeated
  declarations and one adjacent pair in the journal runtime literal were
  removed (127 bytes). A separate duplicated save-control geometry rule was
  consolidated across the static/runtime journal owners.
- The resulting audit finds zero provably repeated declarations in these
  sources. Twenty further adjacent pairs (1,221 bytes in 15 files) are
  opportunities for structural coalescing, not duplicate declarations. They
  are left for after the PRs owning those files have landed. Do not edit the
  ongoing Toofish, Favbread, Reader, garden, notification or PDF work here.
- The existing CSS and important-declaration caps are unchanged. No server,
  database, payments, permissions, saved documents or authored diary changes.

## UX work

Reservation/history and lesson-note/material peer tabs occupy equal-width
tracks. The normal-sized mobile English learning-tab label is kept on a single
line; the separate Korean translation remains intentional. Journal correction
pagination stays on one line, with horizontal scrolling inside the pager if
necessary instead of reducing 44px targets or putting one action on a new row.
Teacher material search and new-material controls use the existing shared
control height and padding. The established page widths remain unchanged.

## Repeatable verification

Run `python scripts/audit-css-cascade.py` to report candidates, and pass
`--protect PATH` for each path owned by a concurrent PR before using
`--apply`. Review the diff and run all existing suites. The repository test
guards known provable duplicate declarations and covers condition and selector
list safety. The browser regression exercises lesson/profile peer tabs,
paginated correction controls and lesson-material form at narrow touch,
landscape and desktop sizes. Existing study and diary suites cover additional
navigation, enlarged text and populated entry states.

Local core and structure suites passed; the Chromium launch is blocked by
the missing executable (download also failed). The full real-browser GitHub
workflows are necessary to verify the final change; physical handsets and
manual screenshots remain unverified. See the PR for final CI and deployment
evidence. No new production deployment has been initiated by this audit yet.

Integration follow-up: after merging main containing Reader Shadowing (#787) and notification pagination (#789), the audit identified one identical `min-width:0` on the Reader Shadowing panel. The earlier declaration is removed; the later identical declaration remains in reader-actions.html. This is outside the changed hunks of other open PRs. The duplicate guard remains unchanged.
