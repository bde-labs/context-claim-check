import os
import sys
from typing import List, TextIO
from .claims import extract_claims
from .match import found_with_alternate
from .repo import build_index, read_lines
from .rules import BUILD, parse_gitignore, skip_reason


def walk_error(error: OSError) -> None:
    raise error


def escaped(text: str) -> str:
    return text.encode('unicode_escape').decode('ascii')


def has_symlink_component(path: str) -> bool:
    current = os.path.sep if os.path.isabs(path) else os.getcwd()
    for part in path.split(os.path.sep):
        if not part:
            continue
        current = os.path.join(current, part)
        if os.path.islink(current):
            return True
    return False


def main(argv: List[str], stdout: TextIO, stderr: TextIO) -> int:
    try:
        if len(argv) != 1 or argv[0].startswith('-') or not os.path.isdir(argv[0]):
            raise ValueError('expected one existing root folder')
        root = argv[0]
        if has_symlink_component(root):
            raise ValueError('root path contains a symlink')
        ignore_path = os.path.join(root, '.gitignore')
        ignore = parse_gitignore(read_lines(ignore_path) if not os.path.islink(ignore_path) and os.path.isfile(ignore_path) else [])
        index = build_index(os.walk(root, followlinks=False, onerror=walk_error), root, ignore)
        contexts = sorted(path for path in index.files if path.split('/')[-1] in ('AGENTS.md', 'CLAUDE.md') and not any(part in BUILD for part in path.split('/')) and not ignore.matches(path) and not os.path.islink(os.path.join(root, path)))
        if not contexts:
            output = 'no context files found\n'
            status = 0
        else:
            missing: List[str] = []
            checked = 0
            for path in contexts:
                for line, claim, alternate in extract_claims(read_lines(os.path.join(root, path)), index):
                    primary_skip = skip_reason(claim, ignore)
                    if primary_skip and primary_skip not in ('build', 'ignored'):
                        continue
                    candidates = [candidate for candidate in (claim, alternate)
                                  if candidate is not None and not skip_reason(candidate, ignore)]
                    if not candidates:
                        continue
                    checked += 1
                    if not found_with_alternate(candidates[0], candidates[1] if len(candidates) > 1 else None, index):
                        missing.append('{}:{}: missing: {}'.format(escaped(path), line, escaped(candidates[0])))
            if missing:
                output = '\n'.join(missing + ['missing claims: {} of {} checked'.format(len(missing), checked)]) + '\n'
                status = 1
            else:
                output = 'all {} claims found\n'.format(checked)
                status = 0
        stdout.write(output)
        return status
    except (OSError, UnicodeDecodeError, ValueError) as error:
        stderr.write('error: ' + escaped(str(error)) + '\n')
        return 2


def main_cli() -> int:
    """Console-script entry point: run with the process argv and standard streams."""
    return main(sys.argv[1:], sys.stdout, sys.stderr)


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:], sys.stdout, sys.stderr))
