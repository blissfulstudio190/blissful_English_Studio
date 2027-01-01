# Shared viewport layout audit — 2027-01-02

## Scope

Follow-up to merged CSS audit #794. Reader original and text rendering is owned by
#822; all lesson-document attachments use that shared Reader. This change does not
reintroduce the retired material PDF renderer. PR #823 owns reading actions,
post detail/media and comments; #820 owns support navigation; #821 owns the
learning overview. The changes here avoid the files changed by those open PRs.

## Layout owners and decisions

| Surface | Finding | Decision |
| --- | --- | --- |
| Shared modal/inline forms | Shallow-landscape rule selected every open dialog, including in-page booking results and dedicated sheets. | Keep the safety cap for ordinary modal dialogs; inline forms and explicitly managed surfaces keep their own layout. Ordinary dialog content remains scrollable. |
| Teacher lesson notes and materials | Inner listing had separate 65vh and 54dvh/480px ceilings; shallow rules also constrained the surrounding pane. | Use one viewport-constrained desktop pane and one scrollable row list; mobile and short landscape use the page flow. Search and counts stay outside list scrolling. |
| Student lesson materials | Obsolete fixed height rules and sticky positioning conflicted with the existing page-flow list. | Remove obsolete height/scroll rules and keep the page as scroll owner. Image previews retain natural aspect ratios; PDF opens in Reader. |
| Shared rich-text fullscreen (posts, material, notes) | Fixed 55dvh minimum failed to use available writing space; explicit viewport height was redundant with fixed inset. | Fullscreen form uses its actual inset bounds; editor wrapper grows into spare space. The form remains scrollable if populated controls and content exceed the viewport. Preserve the original mounted form and save controls. |
| Reader, diary / shadowing, learning practice | Their specialized layout and anchor/recording behavior must not be replaced globally. | Keep existing owners; Reader fix #822 and active work remain separate. |
| Booking/calendar, receipts, finance and profile | Normal-flow pages and dedicated print/popup surfaces have intentional sizes. | No blanket height/overflow reset, no print changes, no transaction or permission changes. |
| Community, stories, comments, support | Dedicated panels own their size and scrolling; #823 owns community interaction changes. | Avoid overriding dedicated sheets with the generic shallow-dialog cap; no content/action changes. |

## Verification
- Synthetic populated styles use the current main style fragments and template.
- Chromium geometry regression: 1366×1100, 1024×768, 390×844, 844×390;
  long teacher lists, ordinary modal scrolling, inline booking result,
  fullscreen writer, resize and exit. Existing action-icon suite and CSS
  budget / selector checks also run locally. Learning-core ran on the
  available checkout (not a full fresh main clone).
- Local WebKit is not installed; full GitHub CI on the final PR revision
  is required before merge, including browser and launch checks.
- No production records, APIs, payments or paid services used. Production
  deployment and actual signed-in page verification remain pending.

Do not merge on draft checks alone. Recheck main integration and Render
deployed commit and server health after full checks.
