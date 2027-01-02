// Journal styles load with the study tools and stay after the page styles.
const studioJournalStyles=`
 .diary-compact-dialog .teacher-journal-version{margin:8px 0 0;overflow-wrap:anywhere}
 .diary-compact-dialog .teacher-journal-version h4{font-size:13px;margin:0 0 4px;color:#52664c}
 .diary-compact-dialog details.teacher-journal-version summary{font-size:13px;color:#79649f;cursor:pointer}
 .diary-compact-dialog .diary-illustrated-editor textarea{display:block;width:100%!important;max-width:100%!important;box-sizing:border-box;min-height:100px;border:1px solid #ddd7df;border-radius:8px;font:inherit;resize:vertical;margin:0!important}
 .diary-compact-dialog .diary-illustrated-editor textarea[hidden]{display:none!important}
 .diary-compact-dialog .diary-illustrated-editor .board-actions{display:flex;justify-content:flex-end;gap:var(--studio-control-gap);margin:4px 0}
 .diary-compact-dialog .diary-illustrated-editor .board-actions button{width:auto;min-width:0;min-height:var(--studio-ui-control);padding:var(--studio-action-padding-block) var(--studio-action-padding-inline);margin:0}
 .diary-compact-dialog .diary-study-flow:not([hidden]){grid-template-columns:minmax(0,1fr);max-width:none;gap:6px;margin:4px 0}
 .diary-compact-dialog .diary-study-flow .diary-shadowing-section{padding:6px 0 0;border-top:1px solid #dce3d7}
 .diary-compact-dialog .diary-study-flow .diary-shadowing-section::before{display:none}
 .diary-compact-dialog .diary-study-flow .diary-speech-compact h3{text-align:left;margin:0!important;font-weight:400}
 .diary-compact-dialog .diary-study-flow .diary-playback-toolbar{justify-content:flex-start;gap:4px}
 .diary-compact-dialog .diary-study-flow .diary-recording-actions{justify-content:flex-end!important}

 .diary-compact-dialog{padding:14px;max-height:90dvh}

 #studentJournalPage.diary-compact-dialog{width:100%;max-height:none;overflow:visible;box-sizing:border-box;background:transparent;border:0;box-shadow:none}
 #studentJournalPage.hidden{display:none!important}
 #studentJournalPage .journal-list{max-height:none;overflow:visible}
 .diary-compact-dialog h2,.diary-compact-dialog h3,.diary-compact-dialog p{margin:4px 0 6px}
 .diary-compact-dialog .card,.diary-compact-dialog .learning-passage,.diary-compact-dialog .learning-feedback{padding:10px;margin:6px 0}
 .diary-compact-dialog textarea{min-height:0;line-height:1.55;padding:8px}
 .diary-compact-dialog [hidden]{display:none!important}
 .diary-compact-dialog .diary-rich-wrap{width:100%;box-sizing:border-box}
 .diary-compact-dialog .diary-rich-editor{width:100%!important;min-height:108px;max-width:100%;}
 .diary-study-flow .diary-speech-compact{background:transparent!important;border:0!important;box-shadow:none!important;padding:4px!important;margin:0!important}
 .diary-study-flow .diary-speech-compact .message{font-size:12px;line-height:1.4;margin:3px 0}
 .diary-study-flow .diary-speech-compact input[type=range]{accent-color:#829479}
 .diary-compact-dialog .board-actions{gap:6px;margin:6px 0}
 .diary-compact-dialog .diary-study-actions{display:flex!important;justify-content:flex-end;align-items:center;flex-wrap:wrap;gap:4px!important;margin:3px 0!important;padding:0!important}
 .diary-compact-dialog .diary-study-actions button{flex:0 0 auto!important;width:auto!important;min-width:0!important;min-height:32px!important;height:auto!important;padding:5px 10px!important;margin:0!important;font-size:12px!important;line-height:1.3!important}
 .diary-compact-dialog button{padding:6px 11px}
 .diary-compact-dialog label{margin:5px 0}
 .diary-compact-dialog input,.diary-compact-dialog select{padding:6px 8px}
 .diary-compact-dialog img{max-height:200px!important}
 .diary-compact-dialog p:empty{display:none}
 .diary-publish-panel:not([hidden]){
  box-sizing:border-box;display:grid;grid-template-columns:minmax(0,1fr);gap:16px;
  width:min(100%,820px);margin:10px auto;padding:clamp(12px,2vw,18px);border-radius:12px;
  background:white;box-shadow:inset 0 0 0 1px #ddd7e6;text-align:left;scroll-margin-block:110px;
  word-break:keep-all;overflow-wrap:anywhere
 }
 #studentJournalPage .diary-publish-panel :is(h3,p){margin:0;line-height:1.6;text-align:left}
 .diary-publish-settings,.journal-audience-content{display:grid;min-width:0;align-content:start;gap:8px}
 .diary-publish-settings h3{font-size:18px}
 .diary-publish-settings p{font-size:15px}
 .diary-scope-options,.diary-publish-actions,.journal-published,.journal-preview-heading{
  display:flex;align-items:center;gap:8px;flex-wrap:wrap
 }
 .diary-scope-options button{flex:1 0 max-content}
 #studentJournalPage :is(.diary-publish-panel,.journal-published) button{
  width:auto;min-height:44px;line-height:1.4;margin:0;padding:8px 10px;font-size:14px;white-space:nowrap
 }
 .diary-publish-actions{justify-content:flex-end}
 #studentJournalPage .diary-publish-actions button{min-width:84px}
 .diary-publish-panel .message:empty{display:none}
 .diary-publish-panel .message{color:#922c38}
 .journal-preview-heading,.journal-published{justify-content:space-between}
 .journal-published{margin:12px 0;padding:10px 14px;background:#eff5ec;border-radius:10px;color:#365b40}
 .journal-audience{border-top:1px solid #e2deea;padding-top:6px;word-break:normal}
 .journal-audience>summary{cursor:pointer;color:#594578;min-height:44px;display:list-item;align-content:center;font-size:14px;line-height:1.5}
 .journal-audience-content{padding:8px 0}
 .journal-shared-text{max-width:68ch;overflow-wrap:anywhere;font-size:16px;line-height:1.75;text-align:left}
 .journal-shared-text p{margin:0}
 .diary-scope-options button[aria-pressed='true']{background:var(--studio-nav-selected)!important;color:var(--studio-nav-selected-ink)!important;border:1px solid var(--studio-nav-selected-edge)!important}
 .diary-publish-panel[hidden]{display:none!important}
 .journal-list{display:grid;gap:0;margin:3px 0}
 .diary-compact-dialog .journal-row{display:flex;align-items:flex-start;justify-content:space-between;gap:6px;text-align:left;width:100%;background:transparent;border:0;border-bottom:1px solid #ddd;padding:6px 2px;border-radius:0;box-shadow:none;min-width:0;color:inherit}
 .journal-copy{display:grid;gap:2px;flex:1;min-width:0}
 .journal-topic{font-size:.95rem;line-height:1.35;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 .journal-preview{font-size:.85rem;line-height:1.35;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
 .journal-visibility{font-size:.75rem;white-space:nowrap;color:#71866a;margin-top:2px}
 .diary-compact-dialog audio{max-width:100%}
 .diary-saved-recordings{margin:4px 0 0;padding:3px 0;border-top:1px solid #e1e5dd;min-width:0}
 .diary-recordings-header{display:flex;align-items:center;justify-content:space-between;gap:6px;font-size:13px;line-height:1.3}
 .diary-compact-dialog .diary-recordings-play{width:30px!important;min-width:30px!important;min-height:30px!important;height:30px!important;padding:0!important;margin:0!important;border:0!important;background:transparent!important;box-shadow:none!important;color:#71866a!important;font-size:16px!important}
 .diary-compact-dialog .diary-recordings-play:disabled{opacity:.35;cursor:default}
 .diary-recordings-list{display:grid;gap:3px;margin-top:3px}
 .diary-recording-item{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:3px;align-items:center;padding:4px 0;border-top:1px solid #e1e5dd}
 .diary-recording-item p{grid-column:1/-1;margin:0!important;overflow-wrap:anywhere}
 .diary-recording-item audio{width:100%;min-width:0;height:32px}
 .diary-compact-dialog .diary-recording-item button{width:auto!important;min-width:0!important;min-height:30px!important;margin:0!important;padding:3px 7px!important;font-size:12px!important}

 .diary-speech-compact{display:grid!important;gap:3px!important;margin:0!important;padding:0!important;min-width:0}
 dialog:has(.diary-speech-compact){padding:12px!important;max-height:90dvh}
 .diary-speech-compact p,.diary-speech-compact h3{margin:0!important}
 .diary-speech-compact .read-aloud-passage,.diary-speech-compact .learning-passage{padding:10px!important;margin:0!important;line-height:1.55}
 .diary-speech-compact .learning-actions{display:flex!important;align-items:center;justify-content:center;flex-wrap:wrap;gap:2px!important;margin:0!important;padding:0!important}
 .diary-speech-compact .learning-actions button{min-height:32px!important;height:auto!important;width:auto!important;padding:3px 7px!important;margin:0!important;font-size:12px!important;line-height:1.3!important}
 .diary-study-flow:not([hidden]){display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start;width:100%;max-width:460px;margin:3px auto 2px;border-top:0;padding-top:0;box-sizing:border-box}
 .diary-study-flow[hidden]{display:none!important}
 .diary-study-flow section{min-width:0;padding:0;margin:0;overflow-wrap:anywhere}
 .diary-study-flow .diary-shadowing-section{position:relative;border-left:0;padding-left:12px}
 .diary-study-flow .diary-shadowing-section::before{content:'';position:absolute;left:0;top:2px;width:1px;height:56px;background:#bcc8b5;pointer-events:none}
 .diary-study-flow .diary-speech-compact{min-width:0;width:100%;box-sizing:border-box}
 .diary-study-flow .diary-speech-compact .learning-controls,.diary-study-flow .diary-speech-compact .read-aloud-settings{gap:3px!important}
 .diary-study-flow .diary-speech-compact select{max-width:100%;min-width:0}
 .diary-study-flow .diary-speech-compact .learning-actions{justify-content:flex-start}
 .diary-study-flow .diary-speech-compact .learning-feedback{min-width:0;overflow-wrap:anywhere}
 @media(max-width:420px){.diary-study-flow:not([hidden]){gap:5px}.diary-study-flow .diary-shadowing-section{padding-left:5px}.diary-study-flow .diary-speech-compact .learning-controls label,.diary-study-flow .diary-speech-compact .read-aloud-settings label{gap:3px!important}}
 .diary-speech-compact .learning-actions .speech-control-icon{min-width:40px!important;min-height:40px!important;background:transparent!important;border:0!important;box-shadow:none!important;padding:3px!important}
 .diary-speech-compact .speech-control-icon svg{width:24px!important;height:24px!important}
 .diary-speech-compact .speech-control-label{display:none!important}
 .diary-speech-compact .learning-selected-passage{margin:0!important;padding:6px!important}
 .diary-speech-compact .learning-controls,.diary-speech-compact .read-aloud-settings{display:flex!important;justify-content:center;align-items:center;flex-wrap:nowrap;gap:10px!important;margin:0!important;padding:0!important}
 .diary-speech-compact .learning-controls label,.diary-speech-compact .read-aloud-settings label{display:flex!important;align-items:center;gap:5px!important;margin:0!important;font-size:12px!important;white-space:nowrap;min-width:0;width:auto!important}
 .diary-speech-compact .learning-controls select,.diary-speech-compact .read-aloud-settings select{width:auto!important;min-width:0!important;padding:4px 6px!important;font-size:12px!important;min-height:28px!important}
 .diary-speech-compact .check{margin:0!important;font-size:12px!important;line-height:1.35}
 .diary-speech-compact .tiny{font-size:11px!important;line-height:1.35}
 .diary-speech-compact .learning-feedback{margin:0!important;padding:8px!important;gap:4px!important}
 .diary-speech-compact audio{width:100%;height:36px;margin:0!important}
 .diary-speech-compact [hidden],.diary-speech-compact .hidden,.diary-speech-compact .message:empty,.diary-speech-compact .learning-feedback:empty{display:none!important}
 .diary-study-flow .diary-speech-compact{gap:2px!important;align-content:start}
 .diary-study-flow .diary-speech-compact h3{font-size:15px;line-height:1.3;text-align:center}
 .diary-study-flow .diary-speech-compact .learning-actions{justify-content:center!important;gap:6px!important}
 .diary-study-flow .diary-speech-compact .learning-actions .speech-control-icon,.diary-study-flow .diary-record-icon{flex:0 0 40px!important;width:40px!important;height:40px!important;min-width:40px!important;min-height:40px!important;max-width:40px!important;padding:0!important;display:inline-flex!important;align-items:center;justify-content:center;background:transparent!important;border:0!important;box-shadow:none!important}
 .diary-study-flow .diary-record-icon{font-size:0!important;line-height:0!important;color:#71866a!important}
 .diary-study-flow .diary-record-icon::before{content:'';display:block;width:24px;height:24px;background:currentColor;mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round'%3E%3Crect x='9' y='2' width='6' height='12' rx='3'/%3E%3Cpath d='M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M9 22h6'/%3E%3C/svg%3E") center/contain no-repeat}
 .diary-study-flow .diary-record-icon[data-recording='true']{color:#b85c58!important}
 .diary-study-flow .diary-record-icon[data-recording='true']::before{mask:none;width:16px;height:16px;border-radius:2px}
 .diary-study-flow .diary-speech-compact .learning-controls,.diary-study-flow .diary-speech-compact .read-aloud-settings{gap:4px!important;flex-wrap:wrap;justify-content:center}
 .diary-study-flow:not([hidden]){max-width:740px;gap:12px}
 .diary-study-flow .diary-playback-toolbar{display:flex;align-items:center;justify-content:center;gap:3px;flex-wrap:wrap;min-width:0}
 .diary-study-flow .diary-playback-toolbar .learning-actions{flex:0 0 auto;flex-wrap:nowrap!important;width:auto!important}
 .diary-study-flow .diary-playback-toolbar .learning-controls,.diary-study-flow .diary-playback-toolbar .read-aloud-settings{flex:0 1 auto;flex-wrap:nowrap!important;width:auto!important;gap:3px!important}
 @media(max-width:600px){.diary-study-flow:not([hidden]){gap:6px}.diary-study-flow .diary-shadowing-section{padding-left:6px}.diary-study-flow .diary-playback-toolbar{gap:0;row-gap:1px}}
 .diary-study-flow .diary-speech-compact .diary-recording-actions{gap:4px!important}
 .diary-study-flow .diary-speech-compact .diary-recording-actions button{min-height:30px!important;padding:3px 7px!important}
 .diary-study-flow .diary-speech-compact .learning-feedback{padding:5px!important;gap:3px!important}
 @media(max-width:420px){.diary-study-flow:not([hidden]){gap:4px}.diary-study-flow .diary-shadowing-section{padding-left:4px}.diary-study-flow .diary-speech-compact .learning-actions .speech-control-icon,.diary-study-flow .diary-record-icon{flex-basis:36px!important;width:36px!important;min-width:36px!important;max-width:36px!important}}
 .diary-study-flow .study-single-row :is(.speech-control-icon,.diary-record-icon){flex:0 0 44px!important;width:44px!important;height:44px!important;min-width:44px!important;min-height:44px!important;max-width:44px!important}



 /* Compact student-only editor and single-column practice. */
 .diary-compact-dialog[id='studentJournalPage']{padding:8px 10px!important;max-height:94dvh;gap:3px!important}
 .diary-compact-dialog[id='studentJournalPage'] h2,.diary-compact-dialog[id='studentJournalPage'] h3,.diary-compact-dialog[id='studentJournalPage'] p{margin:2px 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .card,.diary-compact-dialog[id='studentJournalPage'] .learning-passage,.diary-compact-dialog[id='studentJournalPage'] .learning-feedback{padding:5px 7px!important;margin:2px 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .board-actions{margin:2px 0!important;gap:4px!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-study-flow:not([hidden]){gap:3px!important;margin:3px 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-shadowing-section{padding:3px 0 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact{padding:4px 6px!important;gap:2px!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .learning-selected-passage,.diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .read-aloud-passage{padding:4px 6px!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .learning-actions{justify-content:flex-start!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .learning-actions.diary-recording-actions{justify-content:flex-end!important}
 .diary-compact-dialog .diary-rich-wrap{display:grid;gap:3px;min-width:0}
 .diary-compact-dialog .diary-rich-editor{width:100%;box-sizing:border-box;min-height:76px;padding:6px 8px;white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #ddd7df;border-radius:7px;line-height:1.6;font-size:16px;font-family:Arial,'Noto Sans KR','Malgun Gothic',sans-serif;outline-offset:1px}
 .diary-compact-dialog .diary-rich-tail{min-height:42px}
 .diary-compact-dialog .diary-rich-wrap [hidden]{display:none!important}
 .journal-photo{position:relative}
 .journal-photo button{position:absolute;right:8px;top:8px}
 .journal-media-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
 .journal-attachments{display:flex;flex-wrap:wrap;align-items:center;gap:var(--studio-control-gap,8px);min-width:0}
 .journal-media-tools .journal-picker{padding:0;margin:0;border:0}
 .journal-picker summary{list-style:none}
 .journal-attachments .journal-picker summary::after{content:none}
 .journal-picker summary::-webkit-details-marker{display:none}
 .journal-media-tools .journal-media-action{display:inline-flex;align-items:center;justify-content:center;min-height:44px;min-width:44px;margin:0;padding:2px 5px;font-size:15px;line-height:1.35;gap:4px;box-sizing:border-box;white-space:nowrap}
 .journal-media-tools svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linejoin:round}
 .journal-media-tools .tiny{flex-basis:100%;font-weight:400}
 .journal-media-tools .journal-media-action[aria-expanded=true]{background:#ede9f6;color:#493568;border-color:#9481b5}
 .diary-compact-dialog .diary-rich-editor p,.diary-compact-dialog .diary-rich-editor div{margin:0!important}

 .diary-compact-dialog .diary-recordings-header{justify-content:flex-start;gap:4px;font-size:12px}
 .diary-compact-dialog .diary-saved-recordings{margin:2px 0 0;padding:2px 0 0}
 .diary-compact-dialog .diary-recordings-list[hidden]{display:none!important}
 .diary-compact-dialog .diary-seek{display:flex;align-items:center;gap:6px;min-width:0;margin:0!important;padding:0!important;flex:1 1 135px}
 .diary-compact-dialog .diary-seek input[type=range]{width:100%!important;min-width:50px;max-width:none!important;margin:0!important;accent-color:#79649f;flex:1}
 .diary-compact-dialog .diary-seek span{font-size:11px;white-space:nowrap;font-variant-numeric:tabular-nums}

 /* Journal page only: stronger contrast and comfortable writing, without enlarging archive or teacher dialogs. */
 #studentJournalPage.diary-compact-dialog .diary-topic-box{background:var(--studio-sage-surface,#f3f6f0);border:0;box-shadow:none;border-radius:12px;padding:10px 14px!important;margin:8px 0!important;color:#2f3b2c;min-width:0}
 #studentJournalPage .diary-topic-box>summary{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 8px;align-items:center;min-height:44px;cursor:pointer;list-style:none}
 #studentJournalPage .diary-topic-box>summary>span{grid-column:1}
 #studentJournalPage .diary-topic-box>summary::after{grid-area:1/2/span 2/3}
 #studentJournalPage .diary-topic-box summary::-webkit-details-marker{display:none}
 /* Daily topics: Studio mark and purple. The writer's own titles: green. */
 #studentJournalPage .journal-entry-topic{color:#3b6233!important}
 #studentJournalPage .journal-entry-topic.journal-topic-title{color:#62438a!important}
 .journal-topic-title::before{
  content:'';display:inline-block;width:1.1em;height:1.1em;margin-inline-end:.35em;vertical-align:-.2em;border-radius:.3em;
  background:url('/blissful-bookmark-icon.png') center/cover no-repeat
 }
 .journal-topic-heading{display:flex;align-items:center;gap:8px;color:#51386f;font:400 15px/1.5 var(--studio-display-font,Georgia,serif)}
 .journal-topic-heading img{display:block;width:26px;height:26px;margin:0;flex:none;border-radius:7px}
 #studentJournalPage .diary-topic-box .journal-prompt{font-family:Georgia,'Gowun Dodum',serif!important;font-weight:400!important;font-size:1rem;line-height:1.6;font-synthesis:none;min-width:0;overflow-wrap:anywhere;white-space:pre-line}
 #studentJournalPage .diary-topic-box:not([open]) .journal-prompt{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}
 .diary-topic-box.journal-topic-complete>summary::after{display:none}
 #studentJournalPage .journal-topic-complete summary{cursor:default}
 .journal-topic-detail{display:flow-root;padding-top:8px}
 #studentJournalPage .journal-topic-detail p{margin:0 0 6px;font-size:15px;line-height:1.6;color:#374151;white-space:pre-wrap}
 #studentJournalPage .journal-topic-detail .journal-topic-example{font-family:Georgia,'Gowun Dodum',serif}
 #studentJournalPage .journal-topic-detail img{float:right;width:min(42%,240px);height:auto;border-radius:16px!important;margin:0 0 8px 14px!important}
 #studentJournalPage.writing-focus .diary-topic-box,#studentJournalPage .diary-topic-box[hidden]{display:none!important}
 #studentJournalPage.diary-compact-dialog .diary-topic-box:not([hidden]) ~ .diary-title-field input{margin-top:0!important}
 #studentJournalPage.diary-compact-dialog .diary-title-field{display:grid;grid-template-columns:minmax(0,1fr);gap:4px;margin:8px 0!important;font-size:15px;color:#111827}
 #studentJournalPage.diary-compact-dialog .diary-title-field textarea{width:100%!important;min-height:42px;padding:8px 11px!important;border:1px solid #9ca3af;border-radius:8px;color:#111827;background:#fff;font-size:16px;line-height:1.5}
 #studentJournalPage .diary-rich-wrap{gap:5px}
 #studentJournalPage .diary-writing-heading{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:4px;min-width:0}
 #studentJournalPage .diary-writing-heading h3{font-size:15px;margin:0!important}
 #studentJournalPage .diary-writing-heading .journal-format{min-width:0;max-width:100%;margin:0;flex:0 1 auto}
 #studentJournalPage .diary-writing-heading .journal-format[open]{flex:1 0 100%}
 #studentJournalPage .diary-writing-heading .journal-format>summary{display:flex!important;margin-inline-start:auto;align-items:center;justify-content:center}
 #studentJournalPage .diary-rich-editor{min-height:clamp(150px,26dvh,240px);padding:16px 20px;border:1px solid #a5a7b2;border-radius:10px;background:#fff;color:#1f2937;font-size:18px;line-height:1.8;letter-spacing:0}
 #studentJournalPage .diary-rich-tail{min-height:72px}
 /* The title, tools and entry read as one page, like a blog post. */
 #studentJournalPage.diary-compact-dialog .diary-rich-editor{border:0;border-radius:10px}
 #studentJournalPage.diary-compact-dialog .diary-rich-editor:focus{outline-width:1px}
 #studentJournalPage .diary-rich-editor[data-empty]::before{content:attr(data-placeholder);float:left;height:0;color:#6b7280;pointer-events:none}
 #studentJournalPage .journal-reading-mode .diary-rich-editor[data-empty]::before{content:none}
 #studentJournalPage :is(.diary-rich-editor,.diary-title-field textarea,.diary-date-row input[type=date]):focus{outline:2px solid #79649f;outline-offset:1px;border-color:#79649f}
 #studentJournalPage.diary-compact-dialog .diary-study-actions{gap:8px!important;margin:6px 0!important}
 #studentJournalPage.diary-compact-dialog .diary-study-actions :is(button,select){min-height:44px!important;padding:6px 10px!important;font-size:16px!important;margin:0!important}
 #studentJournalPage.diary-compact-dialog .diary-study-actions .journal-editor-meta{min-width:0;flex:1 1 auto;justify-content:flex-start;gap:6px 10px;margin:0}
 #studentJournalPage.diary-compact-dialog .journal-editor-meta .diary-save-status{margin:0;min-height:0;text-align:left;overflow-wrap:anywhere}
 #studentJournalPage.diary-compact-dialog .journal-editor-meta .diary-save-status:empty{display:none!important}
 #studentJournalPage.diary-compact-dialog .journal-editor-meta .journal-correction-actions{display:flex;align-items:center;gap:8px;flex:1 0 100%;margin:0}
 #studentJournalPage.diary-compact-dialog .journal-correction-actions:not(:has(button:not([hidden]))){display:none}
 /* One row under the paper: Delete at the far left, the count and saved state, then every other button together. */
 @media(min-width:761px){
  #studentJournalPage.diary-compact-dialog .diary-study-actions .journal-correction-actions:has(button:not([hidden])){display:contents}
  #studentJournalPage.diary-compact-dialog .journal-correction-actions>*{order:2}
  #studentJournalPage.diary-compact-dialog .journal-correction-actions>.journal-delete-action{order:-1;margin-right:0!important}
  #studentJournalPage.diary-compact-dialog .journal-correction-actions>.diary-ai-correction{margin-left:0!important}
  #studentJournalPage.diary-compact-dialog .diary-study-actions .journal-editor-meta{column-gap:8px}
  #studentJournalPage.diary-compact-dialog .journal-editor-meta::after{content:"";order:1;flex:1 1 0}
 }
 #studentJournalPage.diary-compact-dialog .journal-editor-meta button[data-study-icon=refresh]{min-width:44px!important;padding:0!important}
 #studentJournalPage.diary-compact-dialog .journal-save-controls .journal-delete-action{margin-right:0!important}
 main.wrap #studentJournalPage.diary-compact-dialog .diary-editor-heading>.journal-writing-focus{margin-left:auto!important}
 #studentJournalPage.diary-compact-dialog .journal-mood-options button{font-weight:400!important}
 @media(max-width:390px){
  /* Leave room for wider fallback fonts and a non-overlay scrollbar. */
  main.wrap #studentJournalPage.diary-compact-dialog .diary-editor-heading{--journal-gap:4px}
  main.wrap #studentJournalPage.diary-compact-dialog .diary-editor-heading>.diary-date-row>button.primary:not([hidden]),
  main.wrap #studentJournalPage.diary-compact-dialog .diary-study-actions .journal-save-controls :is(button,select):not([hidden]){
   padding-inline:5px!important;min-width:44px!important
  }
  main.wrap #studentJournalPage.diary-compact-dialog .journal-save-controls :is(button,select):not([hidden]){font-size:var(--studio-ui-control-font,16px)!important}
  main.wrap #studentJournalPage.diary-compact-dialog .journal-editor-meta{column-gap:6px}
  main.wrap #studentJournalPage.diary-compact-dialog .journal-correction-actions .diary-ai-correction{padding-inline:6px!important}
 }
 @container journal-heading (17rem <= width < 23rem){
  main.wrap #studentJournalPage.diary-compact-dialog .diary-editor-heading>.diary-date-row{flex-wrap:nowrap}
  main.wrap #studentJournalPage.diary-compact-dialog .diary-date-row>.journal-date-picker{flex:1 1 0}
  main.wrap #studentJournalPage.diary-compact-dialog .diary-date-row>button.primary{flex:none}
 }
 #studentJournalPage .diary-study-flow:not([hidden]){display:grid;grid-template-columns:minmax(0,1fr)!important;gap:10px!important;width:100%;max-width:none;margin:5px 0!important}
 #studentJournalPage .diary-study-flow > :is(.diary-reading-section,.diary-shadowing-section){box-sizing:border-box;width:100%;min-width:0;margin:0!important;border:1px solid var(--studio-surface-border,#d1d5db);border-radius:10px;background:var(--studio-surface,#fff)}
 #studentJournalPage .diary-study-flow > .diary-shadowing-section::before{display:none!important}
 #studentJournalPage .diary-study-flow > section .diary-speech-compact{padding:0!important;gap:5px!important}
 #studentJournalPage .diary-study-flow > section .diary-speech-compact > h3{text-align:left;font-size:16px;line-height:1.4;margin:0 0 2px!important}
 #studentJournalPage .diary-study-flow > .diary-reading-section .diary-speech-compact > h3{color:var(--studio-ui-accent,#655087)}
 #studentJournalPage .diary-study-flow > .diary-shadowing-section .diary-speech-compact > h3{color:var(--studio-sage-ink,#40583b)}
 #studentJournalPage .diary-shadowing-section :is(.learning-selected-passage,.learning-feedback,.diary-saved-recordings){background:var(--studio-surface,#fff);border-color:var(--studio-surface-border,#d1d5db)}
 #studentJournalPage .diary-shadowing-section .diary-saved-recordings{border-top:1px solid var(--studio-surface-border,#d1d5db);padding-top:5px}
 #studentJournalPage .diary-reading-section .diary-speech-compact :is(.read-aloud-passage,.learning-selected-passage){background:transparent;color:#1f2937;font-size:18px;line-height:1.8}
 .journal-live-correction>div{white-space:pre-wrap;overflow-wrap:anywhere}
 #studentJournalPage.diary-compact-dialog .diary-corrected-card{background:#fff;border:1px solid #d1d5db;border-radius:9px;padding:10px 12px!important;font-size:18px;line-height:1.8;color:#1f2937}
 #studentJournalPage.diary-compact-dialog .learning-feedback{background:var(--studio-notice-bg,#f3f4f6);border-color:#d1d5db;font-size:15px;line-height:1.65;color:#1f2937}
 @media(max-width:480px){
  #studentJournalPage .diary-rich-editor{min-height:150px;padding:12px;font-size:18px}
  #studentJournalPage .diary-rich-tail{min-height:72px}
  #studentJournalPage .diary-study-flow:not([hidden]){gap:8px!important}
  #studentJournalPage .diary-playback-toolbar :is(.learning-controls,.read-aloud-settings){flex-wrap:wrap!important}
 }
 #studentJournalPage .diary-title-field textarea{
  field-sizing:content;overflow-wrap:anywhere;white-space:pre-wrap;resize:none;box-sizing:border-box;word-break:normal
 }
 /* Real document appearance, shared by the writer, audience preview and feed. */
 [data-journal-layout]{--journal-paper:#fff;--journal-edge:#d7d6dc}
 [data-journal-layout="lined"]{--journal-paper:#fffefa;--journal-edge:#dcdde6}
 [data-journal-layout="grid"],[data-journal-layout="dotted"]{--journal-paper:#fff;--journal-edge:#d5dbe5}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout]:not([data-journal-layout="plain"]){
  --journal-corner:clamp(22px,5vw,36px);
  background-color:var(--journal-paper);
  border:1px solid var(--journal-edge);border-radius:12px;box-shadow:none;box-sizing:border-box;min-width:0;
 }
 #studentJournalPage .diary-rich-wrap[data-journal-layout]:not([data-journal-layout="plain"]){padding:clamp(6px,2vw,18px)}
 #studentJournalPage .diary-rich-wrap[data-journal-layout]:not([data-journal-layout="plain"]) .diary-rich-editor{background:transparent;border-color:transparent}
 /* Notebook papers. Ruled lines follow the text's own line height. */
  :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout="grid"]:not([data-journal-layout="plain"]){
  background-image:linear-gradient(#dfe7f1 1px,transparent 1px),linear-gradient(90deg,#dfe7f1 1px,transparent 1px);background-size:20px 20px
 }
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout="dotted"]:not([data-journal-layout="plain"]){
  background-image:radial-gradient(circle,#c3cad8 1.2px,transparent 1.4px);background-size:18px 18px
 }
 [data-journal-layout="lined"] :is(.diary-rich-editor,.journal-rich-fragment),:is(.journal-shared-text,.journal-original,.diary-corrected-card)[data-journal-layout="lined"]>p,[data-journal-layout="lined"] .journal-pages-track>p{
  background-image:linear-gradient(transparent calc(100% - 1px),#dcdfeb 0)!important;background-size:100% 1lh!important;background-origin:content-box!important;background-repeat:repeat!important
 }
 /* Painted papers. The artwork stays in the border, so writing always sits on a calm page. */
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample):is([data-journal-layout=ringnote],[data-journal-layout=wildflower],[data-journal-layout=eucalyptus],[data-journal-layout=sunset],[data-journal-layout=night],[data-journal-layout=airmail],[data-journal-layout=news],[data-journal-layout=craft],[data-journal-layout=pool],[data-journal-layout=sea],[data-journal-layout=aurora],[data-journal-layout=snow],[data-journal-layout=cherry],[data-journal-layout=track]):not([data-journal-layout=plain]){--journal-corner:14px;border:solid transparent;border-radius:8px;box-shadow:inset 0 0 0 0 transparent,0 0 0 1px #e8e1d3;color:#2b3036}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=wildflower]:not([data-journal-layout=plain]){border-width:80px 10px;background:url(/static/journal/art/wildflower-top.webp?v=1) left top/216px 90px no-repeat border-box,url(/static/journal/art/wildflower-foot.webp?v=1) right bottom/216px 90px no-repeat border-box,#fdfbf5}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=eucalyptus]:not([data-journal-layout=plain]){border-width:80px 10px;background:url(/static/journal/art/eucalyptus-top.webp?v=1) left top/216px 90px no-repeat border-box,url(/static/journal/art/eucalyptus-foot.webp?v=1) right bottom/216px 90px no-repeat border-box,#fdfbf5}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=sunset]:not([data-journal-layout=plain]){border-width:84px 10px 14px;background:url(/static/journal/art/sunset-top.webp?v=1) center top/max(100%,560px) 116px no-repeat border-box,#fdfaf4}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=night]:not([data-journal-layout=plain]){border-width:84px 10px 14px;background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='40' height='40' viewBox='0 0 40 40'%3E%3Cpath d='M24 3a17 17 0 1 0 13 25a14 14 0 0 1-13-25z' fill='%23f6ecd2'/%3E%3C/svg%3E") right 22px top 10px/34px 34px no-repeat border-box,url(/static/journal/art/night-top.webp?v=1) center top/max(100%,560px) 116px no-repeat border-box,#fbfaf6}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=pool]:not([data-journal-layout=plain]){border-width:84px 10px 14px;background:url(/static/journal/art/pool-top.webp?v=1) center top/max(100%,560px) 116px no-repeat border-box,#fafdfd}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=sea]:not([data-journal-layout=plain]){border-width:84px 10px 14px;background:url(/static/journal/art/sea-top.webp?v=1) center top/max(100%,560px) 116px no-repeat border-box,#fdfbf5}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=aurora]:not([data-journal-layout=plain]){border-width:84px 10px 14px;background:url(/static/journal/art/aurora-top.webp?v=1) center top/max(100%,560px) 116px no-repeat border-box,#fbfafc}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=snow]:not([data-journal-layout=plain]){border-width:84px 10px 14px;background:url(/static/journal/art/snow-top.webp?v=1) center top/max(100%,560px) 116px no-repeat border-box,#fbfcfd}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=cherry]:not([data-journal-layout=plain]){border-width:84px 10px 14px;background:url(/static/journal/art/cherry-top.webp?v=1) center top/max(100%,560px) 116px no-repeat border-box,#fefafa}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=track]:not([data-journal-layout=plain]){border-width:84px 10px 14px;background:url(/static/journal/art/track-top.webp?v=1) center top/max(100%,560px) 116px no-repeat border-box,#fdfaf6}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=airmail]:not([data-journal-layout=plain]){border-width:68px 12px 12px;background:url(/static/journal/art/postage.webp?v=1) right 22px top 16px/105px 50px no-repeat border-box,linear-gradient(#fbf7ee,#fbf7ee) center/calc(100% - 16px) calc(100% - 16px) no-repeat border-box,repeating-linear-gradient(135deg,#b4665f 0 9px,#fbf7ee 9px 16px,#5d7793 16px 25px,#fbf7ee 25px 32px) border-box}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=news]:not([data-journal-layout=plain]){border-width:24px 18px;background:linear-gradient(#fdfbf5,#fdfbf5) padding-box,url(/static/journal/art/page-news.webp?v=1) 0 0/420px border-box}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=craft]:not([data-journal-layout=plain]){border-width:26px 16px 18px;background:url(/static/journal/art/tape-floral.webp?v=1) center top 5px/75px 30px no-repeat border-box,linear-gradient(#fdfbf5,#fdfbf5) padding-box,url(/static/journal/art/page-craft.webp?v=1) 0 0/320px border-box}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout=ringnote]:not([data-journal-layout=plain]){border-width:12px 12px 12px 42px;background:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='40' height='26' viewBox='0 0 40 26'%3E%3Ccircle cx='30' cy='14' r='4.500' fill='%23d8d0c2'/%3E%3Cpath d='M3 12Q16 3 30 14' stroke='%238d8478' stroke-width='2.400' fill='none' stroke-linecap='round'/%3E%3C/svg%3E") left top/40px 26px repeat-y border-box,radial-gradient(circle,#d3cdc2 1.1px,transparent 1.300px) 0 0/18px 18px padding-box,linear-gradient(#fefdf9,#fefdf9) center/calc(100% - 20px) calc(100% - 20px) no-repeat border-box,linear-gradient(#c9d0c0,#c9d0c0) border-box}
 /* A stretched tape repeats its pattern instead of stretching it. */
 [data-journal-stretch]::before{clip-path:polygon(0 0,100% 0,calc(100% - 4px) 25%,100% 50%,calc(100% - 4px) 75%,100% 100%,0 100%,4px 75%,0 50%,4px 25%)}
 [data-journal-sticker^=tape-][data-journal-stretch]::before{background-size:auto 100%;background-position:0 0;background-repeat:repeat-x;filter:drop-shadow(0 1px 1px #4a3b2a33)}
 /* Memo writing is drawn on the memo and stays out of the entry's text. */
 [data-journal-note]:not([data-journal-placement]):not(.journal-sticker-choice *){--journal-size:clamp(144px,38cqw,180px);float:right;width:var(--journal-size);height:calc(var(--journal-size)*var(--note-box,1));margin:2px 0 6px 10px}
 @container (max-width:310px){[data-journal-note]:not([data-journal-placement]):not(.journal-sticker-choice *){float:none;display:block;margin:4px auto}}
 [data-journal-wrap]:not([data-journal-placement]){float:right;width:var(--journal-wrap,clamp(88px,26cqw,120px));height:auto;aspect-ratio:1;margin:2px 0 6px 10px}
 .journal-reading-mode :is([data-journal-note],[data-journal-wrap]){display:none!important}
 [data-journal-sticker][data-journal-note]::before{background-size:100% auto}
 [data-journal-note]::after{
  content:attr(data-journal-note);position:absolute;left:calc(50% + var(--journal-size)*var(--note-x,0));top:calc(50% + var(--journal-size)*var(--note-y,0));transform:translate(-50%,-50%);
  width:calc(var(--journal-size)*var(--note-w,.72));height:calc(var(--journal-size)*var(--note-h,.7));overflow:hidden;white-space:pre-wrap;overflow-wrap:anywhere;text-align:left;
  color:var(--note-ink,#4a4038);font:400 max(11px,calc(var(--journal-size)*var(--note-size,.085)))/var(--note-lead,1.3) var(--note-font,'Gowun Dodum',sans-serif)
 }
 [data-journal-sticker=memo-yellow]{--note-w:.7;--note-h:.68;--note-y:.04}
 [data-journal-sticker=memo-check]{--note-w:.66;--note-h:.655;--note-x:.04;--note-y:.036;--note-size:.068;--note-lead:1.608}
 [data-journal-sticker=torn]{--note-w:.74;--note-h:.46;--note-box:.7}
 [data-journal-sticker=label]{--note-w:.7;--note-h:.22;--note-y:-.045;--note-box:.5}
 [data-journal-sticker=ticket]{--note-w:.55;--note-h:.2;--note-x:-.09;--note-y:.065;--note-size:.075;--note-box:.48;--note-ink:#8a4a3e}
 [data-journal-sticker=receipt]{--note-w:.5;--note-h:.5;--note-y:-.03;--note-size:.064;--note-font:'Courier New','Gowun Dodum',monospace}
 [data-journal-sticker=tag]{--note-w:.46;--note-h:.62;--note-y:.09;--note-size:.08}
 [data-journal-sticker=dymo]{--note-w:.94;--note-h:.16;--note-size:.1;--note-lead:1.6;--note-box:.24;--note-ink:#f6f4ee;--note-font:'Courier New','Gowun Dodum',monospace}
 [data-journal-sticker=date]{--note-w:.9;--note-h:.2;--note-size:.098;--note-lead:2;--note-box:.42;--note-ink:#9c4a45;--note-font:'Courier New','Gowun Dodum',monospace}
 :is([data-journal-sticker=label],[data-journal-sticker=dymo],[data-journal-sticker=date])[data-journal-note]::after{text-align:center}
 :is([data-journal-sticker=dymo],[data-journal-sticker=date])[data-journal-note]::after{white-space:nowrap;text-transform:uppercase;font-weight:700}
 #studentJournalPage .journal-media-overlay>.journal-memo-field{
  width:min(230px,calc(100% - 8px))!important;min-width:0;min-height:60px!important;height:60px;margin:0;padding:8px 10px;box-sizing:border-box;resize:none;border:1px solid #cfc4de;border-radius:10px;
  background:#fff;box-shadow:0 2px 8px #35224926;color:#2b3036;font-size:16px;line-height:1.4
 }
 /* A set sits at the foot of the page. The page keeps room for it below the writing. */
 :is(.diary-rich-editor,.journal-rich-fragment):has([data-journal-set])::after{content:"";display:block;clear:both;height:92px}
 .journal-reading-mode :is(.diary-rich-editor,.journal-rich-fragment):has([data-journal-set])::after{content:none}
 #studentJournalPage .diary-rich-editor.diary-rich-editor:has([data-journal-big]),.journal-rich-fragment:has([data-journal-big]){min-height:360px}
 #studentJournalPage .journal-picker .journal-sketch-open{justify-content:center;border-bottom:1px solid var(--studio-nav-line)}
 .journal-sketch{width:min(620px,96vw);max-height:96dvh;box-sizing:border-box;padding:14px;border:0;border-radius:14px}
 .journal-sketch h3{margin:0 0 8px;font-weight:400}
 .journal-sketch canvas{display:block;width:100%;height:auto;max-height:56dvh;aspect-ratio:4/3;object-fit:fill;box-sizing:border-box;border:1px solid #d5dbe5;border-radius:10px;background:#fff;touch-action:none;cursor:crosshair}
 .journal-sketch-tools,.journal-sketch-actions{display:flex;flex-wrap:wrap;gap:6px 14px;margin-top:8px}
 .journal-sketch-actions{justify-content:flex-end;gap:6px}
 .journal-sketch-group{display:flex;gap:4px}
 .journal-sketch :is(.journal-sketch-tools,.journal-sketch-actions) button{width:auto;min-width:44px;min-height:44px;margin:0;padding:6px 10px}
 .journal-sketch .journal-sketch-tools button[aria-pressed=true]{background:#e9e2f4;color:#403451;border-color:#9c87b8}
 .journal-sketch .journal-sketch-colors button{display:grid;place-items:center;padding:0;border:0;background:none;box-shadow:none}
 .journal-sketch-colors button::before{content:'';width:26px;height:26px;border-radius:50%;background:var(--swatch)}
 .journal-sketch-colors button[aria-pressed=true]::before{outline:2px solid #624886;outline-offset:2px}
 /* Framing chosen photos: the whole screen on a phone. */
 dialog.journal-crop{width:min(560px,96vw);max-width:none;height:min(780px,96dvh);max-height:none;box-sizing:border-box;margin:auto;padding:10px 12px calc(12px + env(safe-area-inset-bottom,0px));border:0;border-radius:14px;overflow:auto;background:#fff}
 dialog.journal-crop[open]{display:flex;flex-direction:column;gap:8px}
 @media(max-width:600px){dialog.journal-crop{width:100%;height:100dvh;margin:0;border-radius:0;padding-top:calc(6px + env(safe-area-inset-top,0px))}}
 .journal-crop button{width:auto;min-height:44px;margin:0;padding:6px 12px;font-size:16px}
 /* A phone on its side has the photo at the left and the choices at the right. */
 @media(min-width:601px) and (max-height:540px){dialog.journal-crop[open]{display:grid;width:min(820px,98vw);grid-template-columns:minmax(0,1fr) 270px;grid-template-rows:auto auto auto auto auto 1fr;align-content:start}dialog.journal-crop>.journal-crop-head{grid-column:1/-1}dialog.journal-crop>.journal-crop-stage{grid-column:1;grid-row:2/-1}dialog.journal-crop>:not(.journal-crop-head,.journal-crop-stage){grid-column:2}}
 .journal-crop-head{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px}
 .journal-crop-head h3{margin:0;font-size:17px;font-weight:400}.journal-crop-head>button:first-child{justify-self:start}.journal-crop-head>button:last-child{justify-self:end}
 .journal-crop-stage{flex:1 1 auto;min-height:140px;display:grid;place-items:center;container-type:size;background:#2b2831;border-radius:8px;overflow:hidden}
 .journal-crop-frame{position:relative;width:min(100cqw,calc(100cqh*var(--shape,1)));aspect-ratio:var(--shape,1);overflow:hidden;translate:var(--shift,0px) 0;touch-action:none;cursor:grab;user-select:none;-webkit-user-select:none}
 .journal-crop-frame.moving{cursor:grabbing}.journal-crop-frame:focus-visible{outline:3px solid #cbb8ea;outline-offset:-3px}
 dialog.journal-crop .journal-crop-frame>img{position:absolute;max-width:none!important;max-height:none!important;object-fit:fill!important;margin:0;pointer-events:none}.journal-crop-frame>img:not([src]){display:none}
 .journal-crop-frame::after{content:'';position:absolute;inset:0;opacity:0;pointer-events:none;background:linear-gradient(90deg,transparent calc(33.3% - 1px),#fff9 0 33.3%,transparent 0 calc(66.6% - 1px),#fff9 0 66.6%,transparent 0),linear-gradient(transparent calc(33.3% - 1px),#fff9 0 33.3%,transparent 0 calc(66.6% - 1px),#fff9 0 66.6%,transparent 0)}
 .journal-crop-frame.moving::after{opacity:1}
 .journal-crop .message{margin:0}.journal-crop .message:empty{display:none}
 .journal-crop-panel{min-height:84px;display:grid;align-items:center}.journal-crop-panel>[hidden]{display:none!important}
 .journal-crop-shapes,.journal-crop-tabs{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px}
 .journal-crop-tabs{grid-template-columns:repeat(3,minmax(0,1fr));gap:0;border-top:1px solid #ddd6e6}
 .journal-crop :is(.journal-crop-shapes,.journal-crop-tabs)>button{padding-inline:2px}.journal-crop-shapes>button[aria-pressed=true]{background:#e9e2f4;color:#403451;border-color:#9c87b8}
 .journal-crop .journal-crop-tabs>button{border:0;border-radius:0;background:none;box-shadow:none;color:#6b6474}.journal-crop .journal-crop-tabs>button[aria-pressed=true]{color:#403451;box-shadow:inset 0 2px #624886}
 .journal-crop .journal-crop-tabs>button::before{display:none!important}
 .journal-crop-slider.journal-crop-slider{display:flex;font-weight:400;align-items:center;gap:12px;margin:0;font-size:15px}.journal-crop-slider>span{flex:none;font-weight:400!important}.journal-crop-slider>input{flex:1;min-width:0;width:auto;height:44px;margin:0;padding:0;accent-color:#624886}
 .journal-crop-filters{display:flex;gap:8px;overflow-x:auto;scrollbar-width:none;overscroll-behavior-x:contain}
 .journal-crop .journal-crop-filter{flex:none;display:grid;justify-items:center;gap:3px;width:66px;padding:0;border:0;background:none;box-shadow:none;font-size:13px;color:#403451}
 .journal-crop .journal-crop-filter>img{width:60px;height:60px;max-width:none;margin:0;object-fit:cover;border-radius:8px}.journal-crop-filter[aria-pressed=true]>img{outline:2px solid #624886;outline-offset:-2px}
 .journal-crop-filter[aria-pressed=true]>span{font-weight:600}
 .journal-crop-strip,.journal-crop-order{display:flex;justify-content:center;gap:10px}.journal-crop :is(.journal-crop-strip,.journal-crop-order)[hidden]{display:none}
 /* Fingers do these on the photo itself; a keyboard or a screen reader still finds them. */
 .journal-crop-order:not(:focus-within){position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
 @media(hover:none) and (pointer:coarse){.journal-crop .journal-crop-zoom:not(:focus-within){position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}}
 .journal-crop-item{position:relative;flex:none}
 .journal-crop .journal-crop-thumb{position:relative;display:block;width:64px;height:64px;padding:0;border:2px solid transparent;border-radius:8px;overflow:hidden;touch-action:none}
 .journal-crop-thumb[aria-pressed=true]{border-color:#624886!important}
 .journal-crop-thumb>img{width:100%;height:100%;object-fit:cover;pointer-events:none}
 .journal-crop-thumb>span{position:absolute;left:3px;bottom:3px;min-width:20px;height:20px;border-radius:10px;background:#403451;color:#fff;font-size:13px;line-height:20px;text-align:center}
 .journal-crop .journal-crop-drop{position:absolute;top:-14px;right:-16px;width:44px;min-width:0;height:44px;padding:0;border:0;background:none;box-shadow:none}
 .journal-crop-drop::before{content:'';position:absolute;inset:10px;border:2px solid #fff;border-radius:50%;background:#403451 linear-gradient(#fff,#fff) center/10px 2px no-repeat}
 /* Photos in one place: turned sideways, with dots below. */
 :is(.diary-rich-editor,.journal-rich-fragment) [data-journal-photos]{display:block;position:relative;box-sizing:border-box;width:min(100%,calc(460px*var(--photo-ratio,1)));margin:8px auto;white-space:normal;user-select:none;-webkit-user-select:none}
 .journal-photos-track{display:flex;aspect-ratio:var(--photo-ratio,1);overflow:auto hidden;scroll-snap-type:x mandatory;overscroll-behavior-x:contain;scrollbar-width:none;border-radius:6px;outline:0}
 .journal-photos-track::-webkit-scrollbar{display:none}
 [data-journal-photos] .journal-photos-track>img[data-journal-photo][data-journal-photo]{flex:0 0 100%;display:block!important;float:none!important;width:100%!important;height:100%!important;max-width:none!important;max-height:none!important;margin:0!important;padding:0!important;border-radius:0!important;object-fit:cover!important;scroll-snap-align:center;scroll-snap-stop:always}
 .journal-photos-dots{display:flex;justify-content:center;gap:5px;padding:8px 0 2px}.journal-photos-dots>span{width:6px;height:6px;border-radius:50%;background:#403451;opacity:.28}.journal-photos-dots>span.on{opacity:1}
 [data-journal-photos]:focus-visible{outline:2px solid #78629c;outline-offset:2px}
 .journal-photos-turn.journal-photos-turn.journal-photos-turn{display:none;position:absolute;top:calc(50% - 30px);width:44px;min-width:0;height:44px;min-height:0;margin:0;padding:0;border:0;background:none;box-shadow:none;cursor:pointer}
 .journal-photos-turn.before{left:0}.journal-photos-turn.after{right:0}
 .journal-photos-turn::before{content:'';position:absolute;inset:8px;border-radius:50%;background:#fffd url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M9 5l7 7-7 7' fill='none' stroke='%23403451' stroke-width='2.500' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/16px no-repeat;box-shadow:0 1px 4px #0004}
 .journal-photos-turn.before::before{rotate:180deg}
 @media(hover:hover) and (pointer:fine){.journal-photos-turn.journal-photos-turn.journal-photos-turn:not([hidden]){display:block}}
 .journal-shared-text[data-journal-layout]:not([data-journal-layout="plain"]),.journal-original[data-journal-layout]:not([data-journal-layout="plain"]){padding:var(--journal-corner);display:flow-root}
 .journal-rich-fragment{display:flow-root;white-space:pre-wrap;overflow-wrap:anywhere}
 .journal-picker>.studio-dropdown-panel{width:min(20rem,calc(100vw - 28px));padding:var(--studio-menu-inset,1px);margin:0;text-align:left}
 .journal-border-list{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:0}
 .journal-sticker-categories{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:0;border-bottom:1px solid var(--studio-nav-line)}
 #studentJournalPage .journal-picker [hidden]{display:none!important}
 #studentJournalPage .journal-mood>summary.journal-media-action{cursor:pointer;border:1px solid #d2ceda;border-radius:7px;background:#fff;padding-inline:7px;gap:6px}
 #studentJournalPage .journal-mood>summary.journal-has-mood{
  background:#f1ecf8;color:#5e477c;border-color:#c9bbdb;box-shadow:none
 }
 .journal-mood-icon{display:block;flex:none;width:22px;height:22px}
 #studentJournalPage .journal-media-tools .journal-mood-icon{width:22px;height:22px}
 .journal-mood-badge{
  display:inline-flex;align-items:center;gap:6px;width:fit-content;max-width:100%;min-width:0;justify-self:start;
  padding:0;border:0;box-shadow:none;background:none;color:#362f41;font:400 15px/1.35 var(--studio-ui-font,sans-serif);
  box-sizing:border-box;vertical-align:middle;overflow-wrap:anywhere
 }
 .journal-preview-heading .journal-mood-badge{margin-inline-start:3px;vertical-align:middle}
 .journal-preview-heading>strong{max-width:100%;overflow-wrap:anywhere}
 #studentJournalPage .journal-mood-panel.studio-dropdown-panel{width:min(46rem,calc(100% - 16px))}
 .journal-mood-options{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:0}
 #studentJournalPage .journal-mood-options button{gap:6px}
 @media(max-width:750px){.journal-mood-options{grid-template-columns:repeat(3,minmax(0,1fr))}}
 @media(max-width:385px){.journal-mood-options{grid-template-columns:repeat(2,minmax(0,1fr))}}
 #studentJournalPage .journal-picker button{
  display:flex;align-items:center;justify-content:flex-start;gap:var(--studio-menu-icon-gap,4px);min-height:44px;height:auto;width:100%;min-width:0;
  margin:0;padding:2px var(--studio-menu-item-x,5px);font-size:15px;font-weight:400;line-height:1.3;text-align:start;white-space:normal;overflow-wrap:anywhere;
  border-radius:5px;box-shadow:none;
  color:#2c2936;background:transparent;border:0
 }
 #studentJournalPage .journal-picker button:focus-visible{outline-offset:-2px}
 #studentJournalPage .journal-picker button:is(:hover,:focus-visible){background:#f5f3f8}
 #studentJournalPage .journal-picker button[aria-pressed=true]{background:#eee9f6;color:#493766;box-shadow:inset 3px 0 #795e97}
 #studentJournalPage .journal-mood-options button[aria-pressed=true]{
  background:#f1ecf8;color:#5e477c;box-shadow:none;outline:1px solid #c9bbdb;outline-offset:-1px
 }
 #studentJournalPage .journal-mood-options button[aria-pressed=true]:focus-visible{outline:2px solid #624886;outline-offset:-2px}
 #studentJournalPage .journal-decor-panel{width:min(30rem,calc(100vw - 28px));max-height:min(375px,32dvh)!important}
 #studentJournalPage .journal-picker .journal-border-option{flex-direction:column;justify-content:flex-start;gap:4px;padding:6px 2px;text-align:center;font-size:14px}
 #studentJournalPage .journal-picker .journal-border-option[aria-pressed=true]{box-shadow:inset 0 0 0 2px #795e97}
 #studentJournalPage .journal-border-sample{
  zoom:.36;display:grid;place-items:center;width:100%;height:236px;box-sizing:border-box;border-radius:14px;color:#51466a;font:italic 400 46px/1 Georgia,serif
 }
 #studentJournalPage .journal-border-sample[data-journal-layout=plain]{border:2px solid #d3cfdb;background:#fff}
 #studentJournalPage .journal-border-sample:is([data-journal-layout=lined],[data-journal-layout=grid],[data-journal-layout=dotted]){border-width:2px;background-size:28px 28px}
 #studentJournalPage .journal-border-sample[data-journal-layout=lined]{background-image:linear-gradient(transparent 25px,#c5cadb 0)}
 #studentJournalPage .journal-border-sample[data-journal-layout=grid]{background-image:linear-gradient(#cdd8e6 3px,transparent 0),linear-gradient(90deg,#cdd8e6 3px,transparent 0)}
 #studentJournalPage .journal-border-sample[data-journal-layout=dotted]{background-image:radial-gradient(circle,#98a3b8 3px,transparent 3.500px)}
 #studentJournalPage .journal-set-list{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border-top:1px solid var(--studio-nav-line)}
 #studentJournalPage .journal-set-option [data-journal-sticker]{flex:none;width:28px;height:28px}
 .diary-rich-wrap{position:relative}
 .journal-media-overlay{position:absolute;inset:0;z-index:40;pointer-events:none}
 .journal-media-overlay[hidden]{display:none!important}
 .journal-media-overlay>*{position:absolute;pointer-events:auto;transform:translate(-50%,-50%)}
 #studentJournalPage .journal-media-overlay :is(.journal-media-remove,.journal-media-more>summary){
  display:grid;place-items:center;width:40px;min-width:40px;height:40px;min-height:40px;margin:0;padding:0!important;
  border:0!important;border-radius:50%;background:none!important;box-shadow:none!important;font-size:0!important;list-style:none;cursor:pointer;touch-action:manipulation
 }
 #studentJournalPage .journal-media-overlay :is(.journal-media-remove,.journal-media-more>summary)::before{
  content:'×';display:grid;place-items:center;width:24px;height:24px;box-sizing:border-box;border:1px solid #cfc4de;border-radius:50%;
  background:#fff;color:#51386f;font:400 18px/1 Arial,sans-serif;box-shadow:0 1px 4px #35224930
 }
 #studentJournalPage .journal-media-overlay .journal-media-more>summary::before{content:'⋯'}
 .journal-media-more>summary::-webkit-details-marker{display:none}
 .journal-media-menu{width:min(230px,calc(100vw - 24px))}
 .journal-media-group:not([hidden]){display:grid;grid-template-columns:repeat(2,minmax(0,1fr));border-bottom:1px solid var(--studio-nav-line,#e3dfea)}
 .journal-media-group[hidden],.journal-media-menu button[hidden],.journal-photo-resize[hidden]{display:none!important}
 #studentJournalPage .journal-media-menu button{justify-content:center;text-align:center;padding-inline:4px;font-size:15px}
 .journal-media-menu>button,.journal-media-group>button:only-child{grid-column:1/-1;width:100%}
 #studentJournalPage .journal-media-menu button:disabled{opacity:.4;cursor:default}
 #studentJournalPage .journal-media-menu button[aria-pressed=true]{background:#e9e2f4;color:#403451}
 .journal-sticker-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0;max-height:min(280px,38dvh);overflow-y:auto;overscroll-behavior:contain}
 #studentJournalPage .journal-picker .journal-sticker-categories button{padding-inline:1px;font-size:14px}
 #studentJournalPage .journal-picker .journal-sticker-categories button[aria-pressed=true]{box-shadow:inset 0 -3px #795e97}
 #studentJournalPage .journal-picker .journal-sticker-panel button{justify-content:center;text-align:center;font-weight:400!important}
 #studentJournalPage .journal-picker button.journal-sticker-choice{flex-direction:column;gap:1px;padding:4px 1px}
 [data-journal-sticker]{display:inline-block;width:1em;height:1em;vertical-align:-.15em;line-height:0;position:relative;white-space:normal;user-select:all}
 [data-journal-sticker]::before{content:"";display:block;width:100%;height:100%;background:var(--journal-sticker-image) center/contain no-repeat;transform-origin:center bottom}
 .journal-sticker-choice [data-journal-sticker]{width:56px;height:56px;user-select:none}
 [data-journal-sticker="bounce"]::before{animation:journal-hop 2s ease-in-out infinite}
 [data-journal-sticker="wave"]::before{animation:journal-wiggle 1.8s ease-in-out infinite}
 [data-journal-sticker="love"]::before{animation:journal-heart 1.5s ease-in-out infinite}
 [data-journal-sticker="sparkle"]::before{animation:journal-heart 2.4s ease-in-out infinite}
 [data-journal-sticker="dance"]::before{animation:journal-wiggle 2.1s ease-in-out infinite}
 [data-journal-sticker="sleep"]::before{animation:journal-float 2.8s ease-in-out infinite}
 @keyframes journal-hop{0%,55%,100%{transform:translateY(0)}25%{transform:translateY(-9%) rotate(-5deg)}}
 @keyframes journal-wiggle{0%,100%{transform:rotate(-7deg)}50%{transform:rotate(7deg)}}
 @keyframes journal-heart{0%,100%{transform:scale(.9)}50%{transform:scale(1.08)}}
 @keyframes journal-float{0%,100%{transform:translateY(0)}50%{transform:translateY(-7%)}}
 @media(prefers-reduced-motion:reduce){[data-journal-sticker]::before{animation:none!important}}
 .journal-measure-text :is([data-journal-photos],[data-journal-photo],[data-journal-sticker]),.journal-reading-mode [data-journal-placement]{display:none!important}
 :is(.diary-rich-editor,.journal-rich-fragment){display:flow-root;position:relative;isolation:isolate;container-type:inline-size}
 #studentJournalPage .diary-rich-editor:has([data-journal-placement]),.journal-rich-fragment:has([data-journal-placement]){min-height:180px;overflow:clip;overflow-clip-margin:6px}
 #studentJournalPage .diary-rich-editor:has([data-journal-photo][data-journal-placement]),.journal-rich-fragment:has([data-journal-photo][data-journal-placement]){min-height:320px}
 :is(.diary-rich-editor,.journal-rich-fragment) :is(img[data-journal-photo],[data-journal-sticker])[data-journal-placement]{position:absolute;float:none;margin:0;max-width:none;max-height:none;object-fit:contain}
 /* New anchored stickers allocate layout space without a character in the diary.
    A center drop reserves its own row; edge drops use the browser's native text wrapping. */
 :is(.diary-rich-editor,.journal-rich-fragment) [data-journal-sticker][data-journal-flow]{
  display:block;box-sizing:border-box;width:var(--journal-flow-bound);height:auto;
  aspect-ratio:1;min-width:0;min-height:0;max-width:100%;margin:4px 0 8px;position:relative
 }
 :is(.diary-rich-editor,.journal-rich-fragment) [data-journal-flow]::before{width:min(100%,var(--journal-flow-size));height:min(100%,var(--journal-flow-size));position:absolute;inset:0;margin:auto;transform:rotate(var(--journal-flow-angle));transform-origin:center}
 :is(.diary-rich-editor,.journal-rich-fragment) [data-journal-flow^="left,"]{float:left;margin:4px 10px 8px 0}
 :is(.diary-rich-editor,.journal-rich-fragment) [data-journal-flow^="right,"]{float:right;margin:4px 0 8px 10px}
 :is(.diary-rich-editor,.journal-rich-fragment) [data-journal-flow^="center,"]{float:none;clear:both;margin-left:clamp(0px,calc(100% * var(--journal-flow-x) - var(--journal-flow-bound) / 2),calc(100% - var(--journal-flow-bound)))}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original)[data-journal-layout]:is([data-journal-layout=wildflower],[data-journal-layout=eucalyptus],[data-journal-layout=sunset],[data-journal-layout=night],[data-journal-layout=pool],[data-journal-layout=sea],[data-journal-layout=aurora],[data-journal-layout=snow],[data-journal-layout=cherry],[data-journal-layout=track]){--journal-header-room:80px}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original)[data-journal-layout=airmail]{--journal-header-room:64px}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original):not(:is([data-journal-layout=wildflower],[data-journal-layout=eucalyptus],[data-journal-layout=sunset],[data-journal-layout=night],[data-journal-layout=pool],[data-journal-layout=sea],[data-journal-layout=aurora],[data-journal-layout=snow],[data-journal-layout=cherry],[data-journal-layout=track],[data-journal-layout=airmail])) :is(.diary-rich-editor,.journal-rich-fragment):has([data-journal-header]){--journal-header-room:80px;margin-top:80px}
 #studentJournalPage .diary-rich-editor:has([data-journal-header]),.journal-rich-fragment:has([data-journal-header]){overflow:visible}
 #studentJournalPage .diary-rich-editor:has([data-journal-dragging]){overflow:visible}
 .journal-reading-mode [data-journal-flow]{display:none!important}
 .journal-reading-mode :is(.diary-rich-editor,.journal-rich-fragment):has([data-journal-header]){margin-top:0}
 .diary-rich-editor :is([data-journal-photo]:not([data-journal-photos] *),[data-journal-sticker]){touch-action:manipulation;cursor:grab;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
 /* A sticker, or the selected photo, follows the finger at once. Other photos leave the swipe to the page. */
 .diary-rich-editor :is([data-journal-sticker],[data-journal-photo][data-journal-selected]){touch-action:none}
 .journal-rich-fragment .journal-behind{z-index:-1!important}
 .diary-rich-editor [data-journal-dragging]{cursor:grabbing;filter:drop-shadow(0 5px 7px #35224940)}
 .diary-rich-editor :is([data-journal-photo],[data-journal-sticker]):active{cursor:grabbing}
 .diary-rich-editor :is([data-journal-photo],[data-journal-sticker]):focus-visible{outline:2px solid #78629c}
 .journal-rich-fragment [data-journal-placement]{pointer-events:none}
 .diary-rich-editor [data-journal-sticker][data-journal-selected]:not([data-journal-placement]){z-index:1}
 :is(.diary-rich-editor,.journal-media-overlay) .journal-sticker-resize{
  position:absolute;width:var(--studio-ui-control,44px);height:var(--studio-ui-control,44px);display:grid;place-items:center;clip-path:circle(50%);
  cursor:nwse-resize;touch-action:none;user-select:none
 }
 .journal-sticker-resize:is([data-turn="90"],[data-turn="270"]){cursor:nesw-resize}
 .journal-sticker-resize::after{
  content:"";display:block;width:24px;height:24px;border:2px solid white;border-radius:50%;
  background:var(--studio-ui-accent,#655087) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M6 6h6M6 6v6M18 18h-6M18 18v-6M6 6l12 12' fill='none' stroke='white' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/20px no-repeat
 }
 #studentJournalPage .journal-reading-mode .diary-rich-editor:has([data-journal-placement]){min-height:clamp(150px,26dvh,240px);overflow:visible}
 .journal-reading-mode .journal-rich-fragment:has([data-journal-placement]){min-height:0;overflow:visible}

 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-photo]:not([data-journal-placement]){width:100%;max-width:100%;height:auto;max-height:420px;object-fit:contain;display:block;border-radius:6px;margin:8px auto}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-photo="left"]:not([data-journal-placement]){float:left;width:43%;margin:4px 14px 8px 0}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-photo="right"]:not([data-journal-placement]){float:right;width:43%;margin:4px 0 8px 14px}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-frame]{box-sizing:border-box}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-frame="rounded"]:is([data-journal-photo]){border-radius:22px}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-frame="polaroid"]:is([data-journal-photo]){padding:10px 10px 34px;background:#fff;border-radius:3px;box-shadow:0 2px 9px #3b32402e}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-frame="tape"]:is([data-journal-photo]){
  padding:20px 8px 8px;border-radius:3px;filter:drop-shadow(0 2px 4px #3b32402e);
  background:linear-gradient(#cdbce8d9,#cdbce8d9) center top/84px 24px no-repeat,linear-gradient(#fff,#fff) center bottom/100% calc(100% - 12px) no-repeat
 }
 [data-journal-selected]{outline:2px solid #78629c;outline-offset:2px}
 .journal-sticker-panel[hidden]{display:none!important}
 `;
