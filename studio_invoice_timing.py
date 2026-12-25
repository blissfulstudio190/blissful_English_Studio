"""Shared server-side timing policy for the Playwright invoice lane."""
BROWSER_ATTEMPT_SECONDS = 40
BROWSER_FORM_LEASE_SECONDS = 45
BROWSER_RESULT_SECONDS = 30
BROWSER_RETRY_SECONDS = (10, 20, 30)
WORKER_POLL_SECONDS = 5
# Read-only login check: often enough to renew the session and warn early.
SESSION_CHECK_SECONDS = 2 * 60 * 60
SESSION_RETRY_SECONDS = 5 * 60
