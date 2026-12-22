# Viewer validation

This is a local packaging checkpoint, not a published release or a claim that hosted CI has run.

Local results on Windows / Python 3.12 (2026-09-06): the baseline integration run completed 66 tests, with 65 passed and the existing symlink-creation test skipped because this host cannot create that test symlink. A subsequent reviewer-found default-port normalization case adds one regression test, bringing the suite to 67 tests and the viewer-specific group to 20. JavaScript syntax and local documentation/private-data checks passed. The original independent-process demo remains part of the full suite.

The wheel and source tarball built successfully. A clean virtual environment installed the wheel without optional dependencies. Its `board-viewer` executable ran outside the checkout and returned all three UI assets plus the full synthetic message payload, without changing the temporary board. The three-process demo and release-file private-data scan also passed. The package version remains the project's existing 0.1.0; artifacts in `dist/viewer-preview` are an unpublished local working-tree preview, not replacements for a published version.

The viewer reuses the existing chatroom layout and controls. Project-specific labels, absolute source locations and discussion contents were removed. Only generic code, UI assets and synthetic test messages belong in the distributable package.

Validation commands:

```sh
python -m unittest discover -s tests -v
python examples/independent_processes.py
python scripts/check_docs.py
node --check scripts/viewer_static/app.js
python -m build
```

The viewer tests use temporary boards. They exercise whole-payload reads, more than 1,000 messages, optional direct-message grouping, reserved topic-name collisions, custom labels, Unicode and script-like text, explicit message/text limits, missing roots, HTTP origin/host checks, rejected writes, fixed asset routes and before/after board hashes.

Packaging must include `viewer_static/index.html`, `style.css` and `app.js` in both the wheel and source package. An installed-wheel smoke test should launch `board-viewer` against a synthetic temporary board from outside the source checkout, fetch the UI assets and state, and stop the helper afterward. A source ZIP should use `agent-message-board/` as its single top-level folder and exclude real board folders, keys, personal paths, caches and repository history.

JavaScript syntax and the server boundary tests are not interactive browser testing. No new screenshot or browser-interaction QA is claimed. Windows execution is checked locally; Linux/macOS jobs remain configured rather than locally executed. Existing uncommitted changes are preserved, and no commit, push, public hosting or release publication is implied.

[Viewer guide](VIEWER.md)
