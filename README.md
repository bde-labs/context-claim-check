# context-claim-check

Find stale paths in your AGENTS.md and CLAUDE.md files before your coding agent trusts them.

[![Checks](https://github.com/bde-labs/context-claim-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/context-claim-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

Run `python3 -B -m context_claim_check.cli ROOT` from this folder. The tool reads AGENTS.md and CLAUDE.md files and reports path claims that do not exist. Run `bash check` for tests and a clean sample.

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/context-claim-check context-claim-check ROOT

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/context-claim-check
context-claim-check ROOT

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/context-claim-check.git && cd context-claim-check
python3 -B -m context_claim_check.cli samples/drift
bash check
```

Output of `python3 -B -m context_claim_check.cli samples/drift` (exit code 1):

```text
AGENTS.md:1: missing: docs/missing.md
AGENTS.md:4: missing: docs/absent.md
docs/CLAUDE.md:1: missing: docs/other.md
missing claims: 3 of 8 checked
```

## Usage

This is a hint, not proof. It checks selected inline code spans and Unicode folder diagrams, not Markdown links, prose paths, ASCII trees, or all Markdown syntax. Inline candidates need a slash and a folder suffix, recognized extension, common first directory, or indexed top-level name. Fenced code is ignored for inline spans, but diagrams are still checked. Tree root labels can match with or without the label.

URLs, absolute paths, wildcards, placeholders, malformed paths, build directories and ignored paths are skipped. Only the root `.gitignore` is read: comments and negations are ignored; name patterns match parts and slash patterns match root-anchored prefixes. `*`, `?`, and character classes match within one path segment; a `**` segment matches multiple segments. This is not full Git ignore behavior. Context files in build folders or matched by this subset are skipped. Symlinked context files and ignore files are not read, and symlinked folders are not traversed. A root path containing a symlink is rejected.

Matching is case-sensitive and permits a suffix match anywhere in the repository. This leniency can hide a wrong path. Folder claims must match folders. Dependency rules are out of scope. The tool does not change files or use the network.

## Contributing

Bug reports and rule ideas are welcome in [issues](https://github.com/bde-labs/context-claim-check/issues). Questions and usage notes go in [discussions](https://github.com/bde-labs/context-claim-check/discussions). Run `bash check` before you open a pull request; it runs the unit tests and the bundled samples.
