# Speaking module

The portable portion lives in static/speaking-kit. The pure insights module takes newest-first attempts, an exam code and ISO calendar dates. The UI depends on standard browser APIs and injected capabilities. It does not read cookies, local storage, profile objects or private classroom records. Use the same comparison components from static/speaking-review.js.

The host provides a bridge for fetching the signed-in member's attempts and the selected audio stream, validating that a view still belongs to the same account, opening listening and practice, saving notebook text and refreshing the checklist. Replace the bridge and those callbacks when moving the feature. Authentication, access checks and the media routes must move together. Client-side role labels confer no permissions.

The planner store in studio_speaking_plan.py owns dates, stars and assignment invitations. Its SQLite foreign keys refer to the host's member and attempt IDs. The Flask adapter validates the current roster, supplies the Korean date and injects the checklist writer. Acceptance and task creation share one transaction. The current host supplies all exam recording, AI and question-bank services. This is a module within the existing deployment.

Only explicitly saved attempts retain original audio. The first and latest takes share a 48 MiB audio budget. Deleting an attempt or trimming the 60-attempt window removes associated audio and stars. A linked retry of an already archived recording reads the original from its existing protected URL. The comparison requires a shared prompt ID and unchanged prompt. Never include clips or answer text in summaries or planning data.

Run node tests/speaking_plan.mjs, node --test tests/speaking-rotation.test.mjs and the Python speaking and instructor suites. Check the module in a browser with synthetic signed-in accounts before release.

## Public mock exam links

`/mock/toss` closes at 00:00 KST on 28 December 2026 and `/mock/opic` at 00:00 KST on 31 December 2026. Change the dates in `studio_mock_guests.py` and the usage limits in `studio_mock_limits.py`. A visitor enters a name and agrees that the studio can review the recordings. This creates a normal roster record with a `mockguest_` ID and no usable email or password. A signed cookie identifies the browser; it is honoured only on the listed exam API routes, so booking, profile, notebook and other member routes still see a visitor. An attempt already under way can be saved for three hours after closing.

Finished or partly finished attempts are delivered automatically. Guest AI and voice use also counts toward the monthly limits under Settings → System. Guests get the full report. Their pronunciation clips share a daily pool set in `studio_mock_limits.py`. The administrator can open recordings and answers for these guests only; member answers keep the existing instructor-only rule. Guests have their own daily AI pool (100 transcriptions and 100 feedback requests each, 200 of each for all guests), separate from the members' pool, a share of the voice allowance, and limits on guest count, attempts and storage. Pronunciation scoring and notebook tools are not offered. Names are not verified, so another browser or a cleared cookie creates another record.

Run `python -m unittest discover -s tests -p test_mock_exams.py`.

### From guest to member

The result page offers sign-up after the exam has been delivered. `studio_mock_claims.py` sets a signed two-hour claim, then moves the exam on the first request after email, social or existing-account sign-in. It reuses the private profile merge, which leaves both profiles unchanged if an unrecognised record is linked. Moved attempts carry `guest` in the summary, so the administrator can still open those answers; later member attempts stay private.

Guests get the full result on the result page, including feedback on every answer and the estimated range, within the shared guest allowance. They cannot reopen it later. After moving, the member can reopen it in My Progress and request any missing feedback from the saved transcript.

## Pronunciation check in the exam report

Every recorded answer is sent to Azure from start to end in clips of up to 30 seconds, cut at a quiet moment. One exam a day per person is checked. Two clips run at once across the studio (`EXAM_SLOTS`), so the web server stays responsive; the exam screen waits for a turn. The text report appears and is saved first. Usage counts toward the Azure pronunciation limit in Settings → System.
