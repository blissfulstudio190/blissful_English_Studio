# Payment reconciliation

This extends the existing Accounting module. No payment process, student
balance, archived receipt or external provider credential is migrated.

- External evidence is normalized CSV (source, reference, day, kind, amount,
  method, buyer). Source is payssam/bank/cash; kind is purchase/refund; method
  is Card, Debit card, Bank transfer or Cash as applicable. KRW integer amount,
  ISO Seoul date, and one stable provider transaction reference per event.
  For a website-created 결제선생 invoice, BES- followed by its 12 hex invoice
  tag also works. Do not use card/account numbers or credentials. The import
  saves the source-scoped hash, not the original reference. Preview is read-only.
- An already verified, exact tagged invoice may reconcile its existing payment
  automatically, including a split checkout. Ambiguous or external-direct
  payments require the administrator to review and link existing transactions.
  This does not settle or send anything to the provider.
- A genuinely missing external receipt can be recorded once through the existing
  manual ledger, explicitly selected and confirmed by an administrator. An
  outstanding website order or plausible existing transaction blocks that action.
- Manual grants stay zero-amount pass orders and are never issued again by
  reconciliation. Existing sales can be allocated across multiple grants or
  several sales to a grant; owner and capacity checks prevent cross-owner funding
  and over-allocation. Record original fractional issue count for historical
  grants before calculating allocated lesson value. Withdrawn/voided sales no
  longer contribute funded value; the original link remains in the audit log.
- Append-only link/unlink and classification events retain corrections. New
  grants can be classified pending, free/compensation or adjustment; do not
  confuse freely issued lessons or pending payments with actual cash received.
- The existing payment, accounting, refund, settlement, receipt and booking
  modules remain the primary sources, including their report exports and
  versioned monthly closes. This is management bookkeeping, not statutory tax
  or accrual accounting. It does not auto-issue archived tax or payment receipts.

## Verification and limitations

Synthetic unit tests cover read-only import previews, replay, conflicts,
same-owner split funding, verification of tagged invoice parts, no duplicate
receipts or passes, revoked links and endpoint authorization. Browser regression
is in the existing launch-readiness accounting browser file. Local Chromium
binary is missing; browser download failed. Full latest-main CI and Render
deployment/production browser verification are still required.

The normalized CSV is not claimed to be the native 결제선생 export schema.
The actual export columns or an approved provider history interface must be
validated before automating ingestion of direct external payments. No live
payment, refund, settlement, or historical write was attempted. Do not enable
new automatic collection or refund automation based solely on this file.
