# Agent development instructions

Blissful English Studio is an existing tutoring service. Preserve booking, passes, billing, receipts, ownership, teacher/student permissions, privacy, saved content and production data. Toofish and Favbread are independent products, not additional studio tenants.

## Maintenance objective
Blissful's refactoring goal is reliable, low-cost ongoing website maintenance, not preparing the tutoring service to become another product. Keep independently licensed or independently configured products in separate repositories. Prioritize stability, clear domain ownership, regression coverage, operational observability, safe backups and recovery, dependency/cascade consolidation, and simple deploy/rollback procedures. Avoid speculative extraction or new frameworks solely for mobile reuse.

## UX review before and after changes

- At the start, check the owner's existing decisions, applicable preferences and intentional exceptions against every affected step and role. Use the latest explicit instruction if decisions conflict. Never ask the owner to repeat choices already available.
- Before reporting completion, compare the implemented flow with that checklist, including pending, failure, success and follow-up actions. Fix omissions within the approved scope, then repeat the relevant checks. Cover recurring issues with tests. Report unverified cases and distinguish proposed changes from implemented behavior.

## Defaults for every request
- Match student and teacher page widths to 수강권 충전 (the centered `--studio-page-standard` in frontend/DESIGN-SYSTEM.md). My Learning (every tab), 일기쓰기, 내 일기장, 공유 일기장, lesson notes, lesson materials and the Toofish board for students and teachers use the 예약가능시간 width (`--studio-page-booking`). Preserve the existing widths of 스튜디오 소개, 수업예약, 예약가능시간, teacher Studio Workspace, 수강생, Reader and Accounting.
- Apply the owner's established decisions and the relevant design system without asking them to restate routine details. Inspect the whole reported flow, including the rest of a screenshot and other consumers of the same component. Resolve related defects within scope. Keep unrelated changes separate.
- Check the first view and the shortest path through the task. Keep primary content and frequent actions immediately reachable, remove redundant steps and excess spacing, and preserve input, reading position, focus and preferences through transitions.
- Audit each visible action before arranging it. Remove duplicate entry points, inert controls and manual reload/retry buttons where entering the screen or a browser reload suffices. Show reset only while a filter is active. Do not move redundant actions into another menu. Preserve distinct actions, unsaved-work recovery, access, privacy and transaction safeguards.
- Compare sibling pages and tabs in the rendered app. Check title typography and position, shared header height, button/input/select heights, icon and label centering, left/right edges, gaps and the first content row. Preserve approved widths and exceptions, share styles and add geometry regressions. Do not compensate with empty rows or smaller text.
- Review the full student journey before sharing a preview, including the form, confirmation, completion and history. Measure matching buttons’ widths, heights, type size, weight and gaps. Check both edges of dividers and the spacing around policies, consent, totals and primary actions. Keep the layout compact without shrinking text or tap targets.
- Keep student previews separate from teacher examples and simulation controls. Student checkout shows the next action and actual order/payment information. Keep invoice delivery stages, failures and review alerts teacher-only. Use plain Korean such as 카카오톡이나 문자 and 주문하기. Keep student order cancellation in My Profile → 구매 내역 only.
- For UI changes, exercise the real populated controls with synthetic data and the full style cascade. Check desktop, narrow phone, landscape, enlarged text, and relevant open, closed and fullscreen states. Check labels, icons, hit targets, focus, contrast, wrapping, overlap, nested scrolling and content movement. Include a visual preview, a regression test for the failure and the limits of verification. In every preview that compares versions, write 변경 전 and 변경 후 on the pictures themselves, never only in a caption or by position (owner request, December 30, 2026). A closed or empty fixture alone cannot establish that an expanded control fits.

## Work loop
- Read README.md, frontend/README.md, frontend/DESIGN-SYSTEM.md and docs/TOOFISH_READINESS.md before shared learning work.
- Inspect existing implementations, current branch and active PRs before editing. Before retaining a legacy feature or compatibility code, verify actual callers and, where authorized, read-only aggregate production record counts or usage. Distinguish verified empty/unused from unknown; do not preserve dead code routinely, and do not infer data absence from an empty public view. Never inspect individual private records merely to count them, or delete records without explicit authorization. Prefer consolidation and explicit dependencies over wrappers, duplicate code and new frameworks.
- Make a small reversible change, add or maintain regression coverage, run the relevant checks, inspect failures, repair them, and record evidence. Continue within the approved scope until verified or blocked.
- Use `bash scripts/verify-learning-core.sh` for the offline learning contracts, then the existing relevant diary, launch readiness, browser and other workflows. This fast check is not a substitute for full CI. Never weaken tests, fabricate passing results or report an unmeasured quality score.
- Keep existing API and persistence contracts compatible. Never use real student data, production credentials or billable provider calls in automated tests.
- Preserve teacher/student and private/public access controls. Keep AI and voice provider secrets server-side; no shared database or user credentials across products.
- No automatic merge, production deployment, irreversible schema changes or external charges without approval. Ask only for genuine blockers or approval-sensitive decisions.
- Record completed changes, verification evidence, limitations and the next actionable task in the readiness document or PR.

## GitHub Actions minutes
- Open every pull request as a **draft** and keep it a draft while pushing work. Drafts run only the fast checks. Before marking it ready, run the affected browser tests locally, for example `python scripts/run-tests-parallel.py --workers 2 test_browser_diary.py`.
- Mark it **Ready for review** when the work is finished: that starts the full browser, launch readiness and Android suites. Green checks on a draft are not full verification. If more than a small fix is needed, convert it back to a draft first.
- WebKit and its Ubuntu packages come from a copy that `browser-packages.yml` renews on main each week (`.github/actions/webkit`). Without a copy they download as before.
- Merge only after the full suites have passed on the final commit. Merging main into the branch first lets main skip repeating the identical code.

## Render deployment checks
- For Blissful, check the `blissful_English` service in `blissfulstudio's workspace` and confirm its connected repository and branch. Keep Render on **After CI Checks Pass**. A merge alone does not authorize a manual deployment.
- After a merge, inspect the actual merge SHA with `github_fetch_commit_workflow_runs` and **explicitly set `event: "push"`**. The default `pull_request` lookup only covers PR runs. Check the current `main` SHA separately if it advanced. A passing PR or an empty default lookup cannot establish deployment readiness.
- Match full commit IDs in Render deployment history. If the intended revision is live, verify the affected page. If queued, building or updating, follow the existing deployment through completion. Check for a newer revision before retrying. Never enqueue another deployment merely because the previous version is still visible.
- While push checks are pending, wait for completion and allow Render to pick up the commit. If checks fail or are missing, inspect the failed job, workflow triggers and Render events. Fix the cause and verify the new push. Do not use a manual deployment to bypass CI.
- For an explicitly requested redeploy, confirm the reason (for example, a configuration-only change), target SHA and service state again immediately before triggering it. Report the trigger, final live SHA and page verification separately.
