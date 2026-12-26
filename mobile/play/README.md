# Blissful English Studio · Google Play 출시 준비

![Google Play 소개 이미지](feature.png)

- [한국어 및 영어 스토어 문구](listing.json)에서 언어별 앱 이름, 간단한 설명, 자세한 설명, 출시 노트를 복사한다. 실제 출시 시점의 서버 기능과 대조한다. Greenhouse 문구는 PR #589가 운영 사이트에 배포된 뒤에만 쓴다.
- [스토어 아이콘](icon.png)은 512×512 PNG다. 앱과 같은 손글씨 로고를 사용한다.
- [소개 이미지](feature.png)는 1024×500 RGB PNG다. 수정할 때는 [원본 레이아웃](feature.html)을 저장소 내에서 열고 Noto Serif CJK KR이 설치된 Chromium에서 1024×500, 배율 100%, DPR 1로 캡처한다. 배너 연락처가 보이지 않는지 확인한다.
- 실제 기기에서 데모 계정으로 Greenhouse, 일기 작성, Reader, 쉐도잉, 말하기 시험 연습, 단어장, 학습 기록을 세로 화면으로 캡처한다. 실명, 연락처, 실제 수업과 학생 자료는 제외한다.

## 빌드 확인

새 체크아웃에서 Node 22, JDK 17, Android SDK 36, Python 3을 사용한다. Expo가 android 디렉터리를 생성한다.

```sh
cd mobile
npm ci
npm test
npm run check:android
```

CI는 서명 없이 AAB를 빌드하고 패키지, 대상 SDK, 권한, 백업 설정과 번들 구성을 검사한다. 이 파일은 배포하지 않는다.

## 새 도메인 연결 (서명 빌드 전)

앱은 `https://blissful-english-studio.com` 한 곳에만 연결된다. 아래를 마치기 전에 서명 빌드를 만들지 않는다.

학습 화면은 모두 웹사이트에서 불러온다. 웹사이트에 배포한 학습 기능은 앱을 다시 올리지 않아도 앱에 나타난다.

- [x] 도메인을 구입하고 Render `blissful_English` 서비스에 연결한다. www 없는 주소의 HTTPS 접속을 확인했다(2026-12-26).
- [ ] Render의 `PUBLIC_BASE_URL`을 새 주소로 바꾼다. 이메일 링크, 캘린더 구독, 검색 주소에 쓰인다.
- [ ] 카카오, 네이버, Google 로그인 콘솔에 새 주소의 콜백을 추가한다. 목록은 docs/STUDENT_SOCIAL_LOGIN.md에 있다.
- [ ] 기존 onrender.com 주소는 계속 열어 둔다. 입금 확인 연동(integrations/bankapi)이 이 주소를 사용한다.

## 계정 및 심사

- [ ] D-U-N-S 발급 후 조직명과 주소를 대조한다. 개발자 표시명 Blissful KP, 연락처, 조직 인증 및 등록비를 계정 소유자가 확인한다.
- [ ] 패키지 com.blissfulstudio.english 사용 가능 여부와 첫 버전 1.0.0 (1)을 확인한다. 소유자 승인 후 EAS production과 Play 앱 서명을 설정한다. 업로드 키는 별도 보관하고 다음 업로드부터 versionCode를 올린다. preview APK는 내부 확인용이다.
- [ ] 심사 전용 계정에는 가상 수업과 복습 자료를 넣는다. 비밀번호는 Play Console 앱 액세스에만 입력하고 추가 인증이나 결제 없이 접근 가능한지 확인한다.
- [ ] 대상 연령, 콘텐츠 등급, 광고 여부, 공유 일기장의 신고·차단·관리 절차를 확인한다. 앱에는 구매 화면이 없으므로 스토어 문구에도 앱 안에서 구매할 수 있다고 적지 않는다.
- [ ] 배포 승인 후 운영 도메인에서 /policy/privacy 및 /static/account-deletion.html 공개 접근을 확인한다. 테스트 계정으로 웹과 앱 양쪽에서 탈퇴 및 보관 예외를 검증한다.

**App access 안내 초안**

Sign in with the review account provided in Play Console. Open My Journal to write a sample entry. Open the sample reading material in Reader to test playback and Shadowing. Allow microphone access only to record a practice clip. No purchase is required for the supplied materials.

## 데이터 보안 검토 초안

실제 서버 설정과 SDK별 전송 내역을 기준으로 필수 여부, 목적, 제3자 공유 여부, 전송 암호화, 보관 및 삭제 기간을 확정하고 개인정보처리방침에 반영한다.

| 항목 | 확인할 처리 범위 |
| --- | --- |
| 이름, 연락처, 계정 ID | 가입, 로그인, 수업 운영, 본인 확인 |
| 예약 및 구매 내역 | 결제 대행사 전송과 법정 보관 범위 |
| 일기, 교정, 사진, 파일, 음성 | 기기 저장과 서버 업로드 구분, 공개 범위, 강사 공유, 선택한 AI 기능의 OpenAI 및 Azure 전송 |
| 학습 활동, 기기 식별자 | 진도, 분석 도구 설정, 원격 알림 활성화 시 Expo 및 FCM 토큰 처리 |
| 기기 인증 | 시스템 인증 결과만 사용하는지, 생체 정보가 전송되지 않는지 확인 |

## 실기기 점검

- [ ] Greenhouse: 손가락으로 화분 옮기기, 물주기, 다른 회원 Greenhouse, 뒤로 가기를 확인한다.
- [ ] 나의 학습의 모든 탭(노트, 단어장, 스크랩, 오답노트, 수업 일지, 자료, 숙제, 말하기 시험)과 사전, 일기 다꾸, Reader 문서 길게 누르기를 확인한다.
- [ ] 간편 로그인으로 가입한 계정이 비밀번호 찾기로 비밀번호를 만들고 앱에 로그인하는지 확인한다. 앱에서는 Google, 카카오, 네이버 버튼을 숨긴다.

- [ ] 작은 화면과 태블릿에서 로그인, 앱 잠금, 재시작, 로그아웃 후 계정 간 캐시 분리를 점검한다.
- [ ] 사진 선택기, 카메라, 마이크, 알림을 각각 허용하거나 거부한다. 권한 없이도 글을 저장할 수 있어야 한다.
- [ ] Reader 북마크, 기기 저장, 오프라인 읽기, 화면 잠금 중 재생과 중지를 확인한다. FOREGROUND_SERVICE_MEDIA_PLAYBACK 용도와 요청 시 심사용 재생 시연 자료를 준비한다.
- [ ] Android 16 및 16 KB 페이지 크기 환경에서 설치와 실행을 확인한다. 내부 테스트에서 Play 사전 출시 보고서를 검토한다.
