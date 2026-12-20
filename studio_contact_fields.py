"""Shared contact normalization and email syntax (not mailbox verification)."""
import re


def member_contact(data):
    return (str(data.get('name', '')).strip(), str(data.get('email', '')).strip().lower(),
            str(data.get('phone', '')).strip())


def valid_email_syntax(value):
    return re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value) is not None
