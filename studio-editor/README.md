# Blissful Advanced Video Editor (Shotstack)
The admin-only embedded editor uses @shotstack/shotstack-studio 2.40.1. It is optional and separate from the existing FFmpeg workflow. It imports rendered slide images as individual clips, Azure narration as separate audio clips, verified background music as a track, and synchronized caption cues as editable text clips. Slide designs are raster images; individual words in the slide itself are not separately editable. Advanced captions are phrase/word/sentence cues, not the original ASS word-highlight animation. Editing tracks independently does not automatically move associated tracks when a slide is rearranged; adjust the linked audio/captions in the timeline as needed.
 
Build once per Render deployment (Node 20–24 is needed):
 
```sh
npm --prefix studio-editor install --ignore-scripts --no-audit --no-fund
npm --prefix studio-editor run build
```
 
Append both commands to your existing Render Build Command after Python installation, preserving the existing Python setup. The editor is disabled until static/shotstack-editor/index.html exists. No Shotstack API key or cloud render is used. No media is automatically uploaded to Shotstack. The SDK may fetch fonts or its normal supporting resources; browser network behavior requires testing.
 
The browser returns a rendered MP4 to Content Studio. At most 3.2 MB can be attached/published through the existing website; larger MP4s are downloaded instead. The advanced project is session-only. Edits do not rewrite Quick Editor source slides or caption settings. Publishing remains a separate explicit action.
 
The package is under PolyForm Shield 1.0.0; use subject to its license. The repo's npm install could not be executed in the development environment because registry DNS was unavailable. A CI build job is included. Do not claim browser/SDK compatibility until it passes and an actual admin browser export is tested.
