# PaySync cash receipt deployment checklist

The existing bank relay and bank account remain unchanged. This integration is disabled unless PAYSYNC_API_KEY is configured and PAYSYNC_AUTO_ISSUE=1. No historical receipts are generated. No fabricated transaction should be issued using the production API.

Before enabling:
- Confirm that the API key has read/write permission and workspace-wide account scope; never put it in GitHub.
- Confirm the PaySync workspace's business registration, cash-receipt tax category and item name (영어 수강료) match the studio's registered tax treatment.
- Review the applicable mandatory self-issue rules; the code currently self-issues for unmatched receipt preferences on each verified transaction of KRW 100,000 or more. Installment/split transaction edge cases require operator review.
- Review and publish the privacy disclosure below, including verified controller/processor legal names, contacts, retention and any cross-border transfer requirements. Update the policy version if required; do not enable until the disclosure has been approved.
- Run python -m unittest test_studio_cash_receipts and the existing project tests, confirm the live relay uses reconciliation (not preview) and verify the dispatch schedule. A single bounded queue operation is processed per authenticated relay/notification request.
- Confirm the first legitimate payment in PaySync and Hometax; compare amount, tax type, approval number, email and cancellation records. Do not create a fictitious transaction.
- Monitor the admin order list for FAILED/uncertain/submitting. Do not issue a second receipt for an uncertain mutation until the PaySync and Hometax records are checked. A timeout is not proof of failure. Manual dashboard correction or reissue is not synchronized automatically with an uncertain local record.
- PAYSYNC_AUTO_ISSUE=0 stops new automatic issuance and processing (including refunds); outstanding receipts must then be handled manually. The API key remains secret on Render.
- Existing database backups may contain pre-issuance identifiers until normal retention expires. Never store backups in GitHub.

## Draft privacy disclosure (requires review before activation)

계좌이체 현금영수증 발급을 신청하는 경우 발급 유형, 휴대폰 번호·현금영수증 카드 번호 또는 사업자등록번호를 처리합니다. 발급·취소·재확인 및 증빙서류 전송을 위해 해당 식별번호, 거래금액, 발급 유형 및 (이메일 전송 시) 이메일 주소를 페이싱크와 발급대행사 팝빌을 통해 처리하며, 국세청에 필요한 거래 정보를 전송합니다. 발급 신청 정보를 제공하지 않아도 수강권 구매는 가능하며, 관련 법령상 의무발행 대상 거래는 국세청 지정번호로 자진발급합니다. 스튜디오의 발급용 식별번호는 발급 요청 또는 주문 취소 시 운영 DB에서 삭제하며, 법정 증빙 및 거래 확인에 필요한 발급 식별자·승인번호·상태는 거래 보존기간 동안 보관합니다. 백업 사본은 기존 백업 보유기간을 적용합니다.

Verify vendor-specific disclosures against https://docs.paysync.kr/legal and the actual processor agreements before publication. This checklist is not the published privacy policy.
