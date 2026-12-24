"""Mock exam guest IDs and public usage limits. No Flask, settings or database dependencies."""

PREFIX = 'mockguest_'
MAX_GUESTS = 300
MAX_ATTEMPTS = 20
MAX_MEDIA_BYTES = 2 * 1024 ** 3
# Part of the shared daily AI allowance, so visitors cannot use up the members' share.
DAILY_AI_REQUESTS = 50
# Two answers in each exam. Signing up opens the rest.
FREE_FEEDBACK = 4
DAILY_SPEECH_CHARS = 60000


def is_guest(owner):
    return str(owner or '').startswith(PREFIX)
