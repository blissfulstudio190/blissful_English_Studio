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

### Verified PaySsam PC manager export

The authenticated PC manager report **매출 보고서 → 모든 거래내역 보기 → 엑셀 다운로드**
was opened using Playwright/Chrome. Two genuine exports were parsed read-only;
only schema and aggregate counts were inspected. Five approved invoice rows
were recognized, including three without a website tag (not proof that all
untagged rows were manually issued). No live transaction or pass was modified.
The original transaction workbook has exactly these 13 columns:

`결제상태, 거래일시, 수납유형, 이름, 휴대전화번호, 품목, 승인번호, 금액(원), 결제수단, 매입사명, 할부개월, 취소일시, 취소번호`.

The reconciliation panel accepts this original `.xlsx` (up to 3 MB / 500 rows)
through the same read-only preview and administrator-confirmed save as CSV.
The server re-parses the workbook on save, never stores the original file, phone
number, approval number or item text, and reuses the existing evidence ledger.
The actual approved `청구서` rows with `간편결제` / `일반결제(키인)` and card
acquirer are supported as card-channel evidence; confirm the method, including
credit versus debit, before saving. A trusted existing tagged payment is linked
only under the prior exact proof checks. Untagged approvals use an opaque hash
of the exact transaction timestamp and approval number. The independent hashed
approval alias prevents two different approvals from silently collapsing to one
tag, including across repeat files. Existing normalized tag evidence can acquire
an alias only when all evidence fields agree. Unrelated prior hand-entered
references cannot be assumed to identify the same transaction.

Cancellation/partial-refund semantics, non-card and other receipt channels are
not verified by the live sample. The importer explicitly rejects the whole file
with a row-specific error when such rows or inconsistent fields are present;
review original evidence and use the normalized import rather than guessing or
silently dropping entries. Never infer a full refund from a cancellation status.
No live raw workbook, customer name, approval number or phone is included in
source/test fixtures. The live-session download was a read-only browser test,
not unattended ongoing synchronization. For unattended import, verify the
provider's approved API coverage/contract or an authorized session lifecycle,
including actual cancellations and native transaction references. Authentication
and complete month-by-month source coverage are still required before production
closing can be considered verified.
