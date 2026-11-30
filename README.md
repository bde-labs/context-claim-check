# Context claim check

Run `python3 -B -m context_claim_check.cli ROOT` from this folder. The tool reads AGENTS.md and CLAUDE.md files and reports path claims that do not exist. Run `bash check` for tests and a clean sample.

This is a hint, not proof. It checks selected inline code spans and Unicode folder diagrams, not Markdown links, prose paths, ASCII trees, or all Markdown syntax. Inline candidates need a slash and a folder suffix, recognized extension, common first directory, or indexed top-level name. Fenced code is ignored for inline spans, but diagrams are still checked. Tree root labels can match with or without the label.

URLs, absolute paths, wildcards, placeholders, malformed paths, build directories and ignored paths are skipped. Only the root `.gitignore` is read: comments and negations are ignored; name patterns match parts and slash patterns match root-anchored prefixes. `*`, `?`, and character classes match within one path segment; a `**` segment matches multiple segments. This is not full Git ignore behavior. Context files in build folders or matched by this subset are skipped. Symlinked context files and ignore files are not read, and symlinked folders are not traversed. A root path containing a symlink is rejected.

Matching is case-sensitive and permits a suffix match anywhere in the repository. This leniency can hide a wrong path. Folder claims must match folders. Dependency rules are out of scope. The tool does not change files or use the network.
