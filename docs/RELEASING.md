# Release checklist

[Documentation index](INDEX.md)

This checklist is for project maintainers.

1. Set the version in pyproject.toml.
2. Run the tests, demo, and doc check listed in [Contributing](../CONTRIBUTING.md).
3. Push the commit and confirm that all six GitHub test jobs pass for that commit.
4. Build a source ZIP with `git archive`. Use `agent-message-board/` as the top folder so the skill name matches.
5. Build the wheel and source tarball from a clean copy with `python -m build`.
6. Install the wheel in a test environment. Check join, ask, inbox, and reply.
7. Run `python scripts/check_docs.py --release-dir PATH` to check the docs and built files.
8. Create SHA256SUMS for the ZIP, wheel, and tarball.
9. Create or update the GitHub release draft. Use the version as the title and the tested commit as the target. Attach the three packages and SHA256SUMS.
10. Check the uploaded hashes, release notes, and repository access before publishing.

Release notes should describe the version's features, install steps, known limits, and test results. Keep local work logs and draft preparation notes out of the published notes.

Do not move a published tag or replace files in a published version. Ship later changes under a new version. A draft can be updated before it is published.

Keep the named skill ZIP alongside GitHub's source archives. Its top folder matches the name in SKILL.md.
