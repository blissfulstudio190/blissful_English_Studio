# KakaoTalk consultation adapter (disabled by default)

The Kakao channel (@blissfulstudio) is an extra public entry point for the **existing** Studio contact assistant. It adds no second model, knowledge base or spending limit, and it never links Kakao IDs to students, sends invoices, books classes or reveals account information. Provider approval, the guest and studio daily quotas, monthly spending controls and published studio knowledge are the website's own. No customer identifiers, callback URLs or auth headers reach the provider.

## What a customer sees

| Message | Response | External AI | Callback |
| --- | --- | --- | --- |
| A frequent question from the website (label or full wording, Korean or English) | The website's fixed answer, at once | No | No |
| A request for a person (`상담원`, `talk to a human`, …) | `상담 연결` button to Karen's one-to-one chat | No | No |
| Any other question | Privacy notice with a one-tap `동의하고 AI에게 질문` / `Agree, ask AI` button | No | No |
| `AI 문의: 질문` / `AI question: question` (typed or tapped) | Waiting message, then the assistant's answer | Yes | Yes |
| Own bookings, payments or passes | Directed to sign in on the website, or to Karen | Topic only | Yes |

Every message carries `상담 연결` and a website Customer Centre button. Text containing an email address or phone number is never sent or offered for sending; this basic filter is not comprehensive. AI enquiries appear in the teacher Customer Centre titled [카카오톡]. Fixed answers and requests for a person are not recorded there; the conversation with Karen stays in the Kakao channel.

## Setup (channel owner)

Checked against the official [callback](https://kakaobusiness.gitbook.io/main/tool/chatbot/skill_guide/ai_chatbot_callback_guide), [skill](https://kakaobusiness.gitbook.io/main/tool/chatbot/skill_guide/make_skill) and [plugin](https://kakaobusiness.gitbook.io/main/tool/chatbot/main_notions/plugin) guides on 2027-01-02. The callback guide describes a switch on each block and no approval step. If the console asks for approval, apply there.

1. **Channel manager:** keep 1:1 채팅 on. `상담 연결` works only with it.
2. **Chatbot manager → 설정:** create a Kakao channel chatbot, select @blissfulstudio as the 운영 채널 and copy the 봇 ID. A list-menu `상담 연결` also needs a 개발 채널 with 1:1 채팅 on.
3. **Render (`blissful_English`):** set `KAKAO_CONTACT_SECRET` (at least 32 random characters), `KAKAO_CONTACT_BOT_ID` and `KAKAO_CONTACT_ENABLED=1`. Leave `KAKAO_CONTACT_CALLBACK_HOST` unset for now: fixed answers and handoff work without it, and AI questions offer Karen instead.
4. **스킬 → 생성:** URL `https://blissful-english-studio.com/api/studio/contact/kakao`, with headers `X-Booking-Request: 1` and `X-Blissful-Kakao-Key: <KAKAO_CONTACT_SECRET>`. Keep the secret out of URLs, logs, Git and chat.
5. **폴백 블록:** select the skill, set the response to 스킬데이터, and under 더보기(…) → Callback 설정 turn callback on with a waiting message. If the fallback block offers no callback, add a block for `AI 문의` / `AI question` with the same skill and callback on, and keep the skill on the fallback block too.
6. **웰컴 블록:** greet in Korean and English, say that AI questions go to an external AI, and add a `상담 연결` button.
7. **배포:** nothing reaches the live channel before the first deployment.
8. Send `AI 문의: 수강료가 얼마예요?` in the live channel. Render logs `Kakao callback not accepted, hostname: …`. Confirm that it is a kakao.com or kakao.co.kr host, set it as `KAKAO_CONTACT_CALLBACK_HOST`, and ask again.

Then verify in the live channel, with synthetic questions: a Korean and an English AI answer, a fixed answer, an account question, a phone number (must not be sent), `상담원`, and a closed or exhausted assistant. Check the records in the teacher Customer Centre (`kakao_delivery: sent`) and the Claude usage. Passing tests are not proof of delivery: they mock Kakao and the provider.

**Rollback:** unset `KAKAO_CONTACT_ENABLED` and remove the skill from the blocks. Website contact, orders, passes and saved enquiries are unaffected.

## Limits

- Skills must respond within five seconds; a callback URL works once, for five minutes. The adapter waits two seconds before calling back, because Kakao rejects a callback that arrives before it has processed the first response.
- Two callback workers per server process and no waiting queue. A restart can interrupt a pending request. A pending or failed delivery is not proof that a customer saw a reply; it is marked sent only if Kakao reports SUCCESS, and is never resent.
- A retried request keeps waiting for the first answer, without a second AI charge. Only the hash of the callback URL is stored.
- Each question is independent; there is no multi-turn memory. A teacher's reply in the Customer Centre is not pushed to Kakao, so Karen answers Kakao customers in the channel's own chat.
- Account linking and booking changes need a separate verified identity workflow.
