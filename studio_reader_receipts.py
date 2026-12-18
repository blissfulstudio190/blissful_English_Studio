"""Bounded mutation receipts for safe retries of owner-scoped Reader edits."""
import hashlib
import json
import re

ID = re.compile(r'[0-9a-f]{32}\Z')
MAX_RECEIPTS = 12
MAX_RECEIPT_BYTES = 750_000


class EditReceipt:
    """A receipt verifies that the same token always represents the same edit."""

    def __init__(self, stored, payload):
        self.token = payload.get('mutation_id')
        self.active = self.token is not None
        self.receipts = []
        self.digest = None
        if not self.active:
            return
        if not isinstance(self.token, str) or not ID.fullmatch(self.token):
            raise ValueError('Invalid edit token.')
        self.receipts = json.loads(stored)
        encoded = json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()
        self.digest = hashlib.sha256(encoded).hexdigest()

    def existing_changes(self):
        existing = next((r for r in self.receipts if r['id'] == self.token), None)
        if existing is None:
            return None
        if existing['digest'] != self.digest:
            raise ValueError('Edit token already used.')
        return existing['changes']

    def remember(self, changes):
        self.receipts.append(dict(id=self.token, digest=self.digest, changes=changes))
        self.receipts = self.receipts[-MAX_RECEIPTS:]
        while len(self.receipts) > 1 and len(json.dumps(self.receipts, ensure_ascii=True)) > MAX_RECEIPT_BYTES:
            self.receipts.pop(0)
        return json.dumps(self.receipts, ensure_ascii=False)
