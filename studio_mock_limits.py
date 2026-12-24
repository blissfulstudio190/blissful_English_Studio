"""Mock exam guest IDs and public usage limits. No Flask, settings or database dependencies."""

PREFIX = 'mockguest_'
MAX_GUESTS = 300
MAX_ATTEMPTS = 50
MAX_MEDIA_BYTES = 2 * 1024 ** 3
# Transcriptions and feedback are counted separately, and never against the members' allowance.
PERSONAL_AI_REQUESTS = 100
DAILY_AI_REQUESTS = 200
DAILY_SPEECH_CHARS = 60000
# Clips of up to 30 seconds, about eight hours of speech across all guests.
DAILY_PRONUNCIATION_CHECKS = 1000


def is_guest(owner):
    return str(owner or '').startswith(PREFIX)
