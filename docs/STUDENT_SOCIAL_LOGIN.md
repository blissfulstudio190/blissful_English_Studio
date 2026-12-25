# 학생 간편 로그인 운영 안내

카카오, 네이버, Google은 각각 독립적으로 켤 수 있습니다. 기존 이메일 가입과 로그인은 유지됩니다. 로그인 전용 앱을 사용하고 Google Calendar 연동 키와 분리합니다.

## 설정

운영 주소는 `https://blissful-english-studio.com`입니다. 기존 주소 `https://blissful-english.onrender.com`을 쓰는 학생도 로그인할 수 있도록 **각 콘솔에 두 도메인의 콜백을 모두 등록**하고 기존 콜백은 지우지 않습니다. 아래 새 콜백을 먼저 등록한 다음 `PUBLIC_BASE_URL`을 새 주소로 변경합니다. 순서가 바뀌면 새 주소에서 간편 로그인이 실패합니다. 두 주소 외의 도메인에서는 로그인 버튼이 나타나지 않습니다. 기존 주소를 열면 로그인 여부와 관계없이 새 주소로 이동하며, 기존 주소에서 로그인했던 회원은 새 주소에서 한 번 다시 로그인합니다(`studio_canonical_address.py`). 이동 전에 열어 둔 화면에서 시작한 로그인과 결제를 마칠 수 있도록 기존 콜백은 유지합니다.

| 개발자 콘솔 | 리디렉션 URI | Render 환경변수 |
| --- | --- | --- |
| [카카오](https://developers.kakao.com/console/app) | `https://blissful-english-studio.com/api/student/social/kakao/callback` | `KAKAO_LOGIN_CLIENT_ID` (REST API 키), `KAKAO_LOGIN_CLIENT_SECRET` |
| [네이버](https://developers.naver.com/apps/#/list) | `https://blissful-english-studio.com/api/student/social/naver/callback` | `NAVER_LOGIN_CLIENT_ID`, `NAVER_LOGIN_CLIENT_SECRET` |
| [Google](https://console.cloud.google.com/auth/clients) | `https://blissful-english-studio.com/api/student/social/google/callback` | `GOOGLE_LOGIN_CLIENT_ID`, `GOOGLE_LOGIN_CLIENT_SECRET` |

1. 카카오 로그인을 활성화하고 REST API 키의 리디렉션 URI와 클라이언트 시크릿을 설정합니다. 동의 항목은 필요한 경우 이메일만 사용합니다. 채널 추가, 친구 목록, 메시지 전송은 사용하지 않습니다.
2. 네이버 로그인 웹 환경에 서비스 주소와 콜백을 등록합니다. 이메일 외의 추가 프로필은 요청하지 않습니다. 네이버에 필요한 검수를 완료한 뒤 일반 사용자 접근을 확인합니다.
3. Google 웹 애플리케이션 클라이언트에 리디렉션 URI를 등록합니다. 로그인 범위는 `openid email`입니다. 게시 상태와 허용된 사용자 범위를 확인합니다.
4. 로그인용 ID와 시크릿 두 값을 [Render 서비스의 Environment](https://dashboard.render.com/web/srv-dccqkmt6e07s73fikcug/env)에 저장합니다. 저장소, 브라우저 코드, 이슈, 채팅에는 키를 입력하지 않습니다. 선택한 제공자만 설정합니다. 실제 정책 문구와 버전을 검토하고 승인된 배포 절차를 따릅니다.

## 동작과 검증

- 이미 연결된 계정은 제공자와 서비스별 회원 식별값을 사용합니다. 제공자 이메일이 변경돼도 다른 회원으로 옮기지 않습니다.
- 처음 연결할 때 Google이 관리하는 인증된 Gmail 및 도메인이 일치하는 Workspace, 유효하고 인증된 카카오 자체 메일은 기존 인증 회원의 이메일이 같으면 바로 로그인됩니다. 그 외 주소, 네이버, 이메일 미제공은 입력한 주소로 인증번호를 보냅니다. 인증 후 같은 주소의 계정에 자동 연결됩니다. 한 제공자에 이미 다른 식별값이 연결되어 있으면 중단합니다.
- 일치하는 회원이 없으면 비밀번호 설정을 생략하고 기존 가입 양식으로 필수 정보, 약관 및 전화번호 정책을 확인합니다. 초대 회원과 비회원 체험, 관리자, 심사 계정은 기존 권한을 유지합니다.
- 내 프로필의 개인정보에서 연결 목록을 확인합니다. 비밀번호를 설정하지 않은 회원은 이메일로 비밀번호를 만든 다음 연결 해제, 이메일 변경 및 탈퇴 기능을 이용할 수 있습니다. 사이트의 연결을 해제하면 기존 로그인 세션이 종료됩니다. 외부 서비스의 앱 동의도 철회하려면 해당 서비스의 연결 관리에서 처리합니다. 다시 간편 로그인하면 동일 이메일 자동 연결이 다시 적용됩니다.
- 승인된 공개 전 확인에서는 테스트 계정으로 가입, 재로그인, 같은 주소의 다른 제공자, 동의 취소, 연결 해제, 비밀번호 재설정, 탈퇴를 확인합니다. 키, 인증번호, 인증 코드, 쿠키 및 리디렉션 쿼리를 기록하지 않습니다. 로그인용 키를 비활성화하기 전 간편 가입 회원에게 이메일 비밀번호 설정 경로를 확인합니다.
- 별도 데이터 변환 없이 두 테이블을 추가합니다. 기능을 중지하려면 해당 로그인 키 쌍을 제거하고 승인된 재시작 절차를 따릅니다. 계정 연결과 학생 데이터는 삭제하지 않습니다.

## 참고 자료

[카카오 REST API](https://developers.kakao.com/docs/ko/kakaologin/rest-api) · [네이버 로그인](https://developers.naver.com/docs/login/devguide/devguide.md) · [Google OpenID Connect](https://developers.google.com/identity/openid-connect/openid-connect) · [Google 이메일 확인](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token)
