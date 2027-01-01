"""Booking cutoffs shared by availability, cancellation and customer support."""
import json
from pathlib import Path

POLICY = json.loads((Path(__file__).parent / 'frontend/shared/booking-policy.json').read_text(encoding='utf-8'))
DATE_HOURS = POLICY['dateHours']
TIME_HOURS = POLICY['timeHours']
SHORT_MINUTES = POLICY['shortMinutes']
LATE_RETURN = POLICY['lateReturn']
