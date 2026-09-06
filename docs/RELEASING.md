# Release steps

[Doc index](INDEX.md)

This page is for the person who ships a release. A draft is not a public release.

1. Check the version in pyproject.toml.
2. Run the tests, demo, and doc check from [Help with the project](../CONTRIBUTING.md).
3. Push the change. Wait for all six GitHub test jobs to pass on that exact commit.
4. Build the source ZIP from that commit with `git archive`. Use `agent-message-board/` as its top folder so the skill name fits.
5. Build the wheel and source tarball from a clean copy. Use `python -m build`.
6. Install the wheel in a fresh test folder. Test join, ask, inbox, and reply.
7. Run `python scripts/check_docs.py --release-dir PATH` to check the docs and to scan the built files for local paths or private keys.
8. Make SHA256SUMS for the ZIP, wheel, and tarball. This file holds a hash for each file so people can check their copy.
9. Update the GitHub draft. Use a plain title, such as `v0.1.0`. Set its target to the tested commit. Upload the three files and SHA256SUMS. Remove stale assets from that draft when you replace them.
10. Check the draft's target, file hashes, and repo access. Get the owner's go-ahead before making it public or publishing it.

Do not move a tag that is already public. Use a new version for changes to a public release. Never reuse an old test result for changed code.

GitHub makes its own source archives when a release is published. Keep the named skill ZIP too: its folder name matches SKILL.md.
