# Studio shared design system

The shared screen-only component layer is `frontend/styles/readability.html`, loaded after the legacy style fragments. Use the existing semantic classes rather than introducing new page-specific visual variants.

| Component | Shared contract |
| --- | --- |
| Typography | UI sans-serif, dark charcoal, 15px body, 13px secondary, 17px learning passages. Decorative/public headings retain their existing identity. |
| Buttons | primary = lavender fill; secondary/compact-action = neutral ink and outline; danger = red; disabled = neutral gray. Preserve selected, payment, pass and calendar states. |
| Forms | fields, full, check, native labels and input controls; responsive grids and readable contrast. |
| Headers | teacher-page-heading, payment-page-heading; compact title and grouped actions. Teacher calendar, community, introduction and student headings retain their approved exceptions; student pass purchase uses management styling. |
| Navigation | header-nav, profile-menu, tablists and existing ARIA selected/current states. |
| Cards | card, board-post, daily-post, diary-feed-post, extra-item; semantic pass/status/pinned variants remain distinct. |
| Filters | list-filters, acct-toolbar, board-compact-filters, daily-filters and teacher-msg-toolbar. |
| Dialogs | native dialog, viewport bounds, keyboard focus; dedicated fullscreen and print behaviors preserved. |
| Notifications | shared-notifications.js presents recognized visible inline errors in a persistent dismissible viewport panel; inline validation remains authoritative. No automatic retries or server changes. |
| Reading surfaces | white content, dark sage playback, red microphone/recording, neutral pause/stop/skip, lavender available feedback; compact settings contain volume and explicit opt-in floating player. User-authored formatting remains editable. |

Use shared CSS custom properties for spacing, text color, accent and control sizing. When migrating a legacy page, remove its redundant declarations only after comparing the computed styles at desktop, tablet and mobile sizes. Avoid new !important rules except where required to bridge existing legacy overrides. Keep print styles and booking/payment/permission behavior unchanged.

This is an incremental consolidation, not a deletion of every existing override. The existing nine layers still contain feature-specific layout and compatibility rules. PRs #249 and #250 separately address responsive page width and Reader controls; coordinate their browser regression checks with this layer.

Validation: test focus, 200% zoom, mobile touch sizes, wrapping, dialog/error visibility, tab states, saved rich text, and receipt/certificate print previews before deployment.

For every newly added or changed interface, group related actions, keep buttons content-sized instead of stretching across unused space, keep row/control gaps consistent (normally 6–10px), preserve readable line height and touch targets, and verify narrow/mobile and desktop widths. Use the available reading viewport for content rather than fixed-height nested panels.

### Shared action and label icons
Extend the existing `workspace-ui.js` action vocabulary for recognized button labels; keep text accessible and avoid duplicates on pre-existing SVG and Reader/rich-text controls. Use explicit `data-action-icon` for screen-only headings and metric labels, not arbitrary user-authored content. Keep the icon mask in the shared readability layer and retain native disclosure markers and checkbox inputs. Batch DOM mutations by unique button and observe only semantic icon-ownership attributes; do not observe action-icon writes, general class or playback-state updates. Editable regions and late-mounted native/study icons take precedence over automatic decoration. The student review feature is labeled 오답노트; its storage/API identifiers remain unchanged.

### Reader dock layout
Document Reader and inline read-aloud surfaces (journal, materials, lesson notes, and community entries) share a compact one-row transport: play/pause, 10-second seek, progress and settings. Secondary actions retain their original controls in the settings disclosure. Focus mode resets all positional offsets, reserves space above the document, and never turns the inline dock into an overlay. The optional separate floating player retains explicit opt-in. Normal Reader uses the standard page shell, title scale and site navigation, with a labeled My Learning return button for students. Only explicit Focus Mode hides the site header; Focus Mode contains no site logo or branding. Expandable buttons and icon disclosures visibly indicate when open using existing accent tokens, without changing shared sizing or spacing; saved annotations have a distinct Notes & Highlights entry and aligned row actions. Notes & Highlights replaces the reading pane while open to avoid competing scrollbars; closing restores the prior reading viewport. In shallow landscape the collapsed page panel control stays beside the document, rather than consuming a separate row. Document tools expose their settings directly without nested disclosures; Reading Area is a wrapping, content-sized control group. Save and Download are separate neutral actions, not active toggles. The page sidebar has a single adjacent collapse/expand control, independent of playback settings. Keep the established shared width, typography, spacing, colors and icon sizes unchanged in unrelated updates. Treat changes to shared readability as owner-approved work. The full original banner remains on public/home/intro pages; signed-in functional pages use a compact header with the existing handwritten wordmark and the same adaptive navigation. Pass recharge and the learning dashboard follow the standard width; authentication and checkout keep their established form-specific constraints.

### Document annotation controls

Use one control per action. Distinct Reader functions must use distinguishable symbols (page sidebar vs original document, bookmark vs saved annotations, page shadowing vs selected-range shadowing vs microphone recording, playback settings vs document tools); only controls for the same action, such as the four color-coded highlighter choices, use the same icon. Keep accessible names and pressed state. Highlight colors directly activate their own modes; tap again to exit. Typewriter edits are anchored to the original PDF page using normalized coordinates, never a viewport popup, and keep the existing safe placement and owner-scoped annotation storage. Sticky notes retain their separate text dialog. Reading Area is an explicit opt-in, never inferred from page numbers or margins. First-page PDF thumbnails are generated without OCR, loaded only near the visible library list, and cached in memory for the authenticated owner; non-PDF previews are clearly text excerpts, not layout facsimiles.

### My Learning dashboard
Keep the existing site-wide heading and page width standards. At wide sizes, show the next lesson, garden and remaining passes together, followed by goal/progress controls and a daily-learning/To-do workspace in two columns. On narrow screens, stack the workspace and keep related actions aligned with existing touch target sizes. All existing navigation, account restrictions, task and learning data remain intact.

### To-do List row actions
Task priority toggles, edit, deadline, reopen (expired only) and delete are visible next to the associated task without a row overflow menu. New-task priority and calendar controls are likewise direct; only the actual date picker opens. Active priorities retain their independent red/gold pressed states. Wrap the action group below the task text if necessary; preserve existing shared touch-target sizes and section disclosure behavior.

### Visual review for UI changes

When a change alters the visible interface, always provide a visual preview for the owner to review, ideally desktop and mobile screenshots of the actual changed markup and styles or an interactive HTML preview using synthetic data. Include the preview with the handoff; identify which views are verified and which use fixture data. Never use private student data or claim a mockup has been rendered in production.
### Compact workspace navigation and writing
The role-gated header uses its existing disclosure at up to 1100px (including phone landscape); larger screens retain direct destinations as content-sized buttons. Page navigation shares 44px minimum controls with icon-and-label rows and wraps on wider screens, while narrow screens preserve the existing grid and hidden/selected states. Journal metadata and media actions share one wrapping row; Before Edit and its existing native formatting disclosure occupy one heading row. Topic examples remain visible, and an absent topic uses a compact status instead of a large card. Shared rich-text and study-edit toolbars wrap existing controls; selections, identities, permissions, and saved data are unchanged. Browser regression coverage includes portrait, shallow landscape, tablet, and wide desktop; offline checks cannot verify computed layout.
