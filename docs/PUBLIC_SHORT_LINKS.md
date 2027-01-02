# Public short links

Stable HTTPS entry points for QR codes, business directories and Kakao channel menus. Each alias uses the existing application flow; it does not create another booking or support system. The redirect is temporary, never cached and drops arbitrary query parameters.

| Link | Destination |
| --- | --- |
| /contact | Existing customer centre (guest/member) |
| /booking | Guest homepage booking section; member booking screen |
| /pricing | Guest pricing dialog; member pass page |
| /trial | Existing trial page |
| /signup | Existing signup flow |
| /login | Existing login flow |
| /about | Existing studio introduction |

Existing long URLs remain valid. For reliable attribution when an in-app browser suppresses the referrer, use `/contact?from=kakao`, `/contact?from=instagram` or `/contact?from=google_maps`. The first-party redirect maps only these fixed codes to canonical UTM values. Supported UTM source/medium codes and the existing `analytics=off` remain valid. Other parameters (including contact or identity data) are discarded. The fixed routes don't bypass account, staging or AI consent checks.

Optional GA4 events are `support_open` (desk rendered) and `support_started` (successful submission, method only: ai or agent). These are not sent without existing analytics consent, for excluded/teacher/test sessions, or for sample enquiries. They do not include message, email, identity, or AI answer. No account configuration or GA4 activation is changed. The GA reporting property may need custom event/key event configuration to show the funnel; current live event collection must be verified after production rollout.
