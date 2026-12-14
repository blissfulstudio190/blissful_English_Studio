# Studio source structure

- `static/index.html`: HTML markup and ordered include markers.
- `frontend/styles/layers-*.html`: CSS blocks in the original cascade order, including style IDs.
- `frontend/js/*.js`: feature-grouped sources; the first nine share the original script scope. Do not reorder without browser regression tests.
- `studio_page.py`: deterministic page composition and per-process cache. All ordinary, public SEO and review pages use it.
- Use the Flask server for local preview; opening the template directly with file:// is no longer supported. Restart the local server after source changes.
- This is source modularization, not a migration to independent browser modules or smaller network payloads.

## Backend
`studio_security.py`: credential helpers; `studio_markup.py`: rich-text sanitizer; `studio_learning_rules.py`: pure learning rules; `studio_documents.py`: bounded document extraction and shared PDF lock. Routes and database transactions remain in app.py to preserve endpoint names and configuration.
