import fnmatch
import re
from typing import List, Optional

BUILD = {'node_modules', 'dist', 'build', '.venv', 'venv', '__pycache__', '.git', 'target', 'coverage', '.cache', '.next'}


class IgnoreRules:
    def __init__(self, names: List[str], anchored: List[str]) -> None:
        self.names = names
        self.anchored = anchored

    def matches(self, claim: str) -> bool:
        parts = claim.rstrip('/').split('/')
        return any(fnmatch.fnmatchcase(part, pattern) for pattern in self.names for part in parts) or any(
            fnmatch.fnmatchcase('/'.join(parts[:i]), pattern)
            for pattern in self.anchored for i in range(1, len(parts) + 1))


def parse_gitignore(lines: List[str]) -> IgnoreRules:
    names: List[str] = []
    anchored: List[str] = []
    for line in lines:
        line = line.rstrip(' ')
        if not line or line.startswith(('#', '!')):
            continue
        if line.endswith('/'):
            line = line[:-1]
        if not line:
            continue
        if '/' in line:
            anchored.append(line[1:] if line.startswith('/') else line)
        else:
            names.append(line)
    return IgnoreRules(names, anchored)


def skip_reason(claim: str, ignore: IgnoreRules) -> Optional[str]:
    if '://' in claim or claim.startswith('www.'):
        return 'url'
    if claim.startswith(('/', '~')) or re.match(r'^[A-Za-z]:', claim):
        return 'absolute'
    if any(c in claim for c in '*?[]'):
        return 'wildcard'
    if any(c in claim for c in '{}<>$@%'):
        return 'placeholder'
    parts = claim[:-1].split('/') if claim.endswith('/') else claim.split('/')
    if any(c in claim for c in ' \t:\\|"\',;') or any(not p or set(p) == {'.'} or p == '…' for p in parts):
        return 'not-a-path'
    if any(part in BUILD for part in parts):
        return 'build'
    if ignore.matches(claim):
        return 'ignored'
    return None
