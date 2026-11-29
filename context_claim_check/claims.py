import re
from typing import List, Optional, Set, Tuple
from .repo import RepoIndex

Claim = Tuple[int, str, Optional[str]]
EXTENSIONS = set('py md js ts tsx jsx json yaml yml toml sh txt cfg ini go rs java rb html css sql lock csv'.split())
PREFIXES = set('src lib app docs tests test scripts packages projects'.split())
SPAN = re.compile(r'(?<!`)`([^`]+)`(?!`)')
OPEN = re.compile(r'^ {0,3}(`{3,}|~{3,})')


def marker(line: str) -> int:
    positions = [p for p in (line.find('├── '), line.find('└── ')) if p >= 0]
    return min(positions) if positions else -1


def inline_claims(line: str, index: RepoIndex) -> List[str]:
    result: List[str] = []
    seen: Set[str] = set()
    top = {p for p in index.files | index.folders if '/' not in p}
    for match in SPAN.finditer(line):
        value = match.group(1).strip(' ')
        if any(c.isspace() for c in value):
            continue
        value = re.sub(r':[0-9]+(?::[0-9]+)?$', '', value)
        while value.startswith('./'):
            value = value[2:]
        if not value or '/' not in value:
            continue
        parts = value.rstrip('/').split('/')
        last = parts[-1]
        extension = last.rsplit('.', 1)[-1].lower() if '.' in last else ''
        if not (value.endswith('/') or extension in EXTENSIONS or parts[0] in PREFIXES or parts[0] in top):
            continue
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result


def extract_claims(lines: List[str], index: RepoIndex) -> List[Claim]:
    result: List[Claim] = []
    fence: Optional[str] = None
    fence_length = 0
    stack: List[str] = []
    base = 0
    root: Optional[str] = None
    in_tree = False
    for number, original in enumerate(lines, 1):
        line = original.replace('\u00a0', ' ')
        k = marker(line)
        if k >= 0:
            if not in_tree:
                base = k
                stack = []
                previous = lines[number - 2].replace('\u00a0', ' ').strip(' \t') if number > 1 else ''
                root = previous[:-1] if previous.endswith('/') and previous not in ('/', './') and not any(c.isspace() for c in previous) and marker(previous) < 0 else None
            in_tree = True
            offset = k - base
            if offset >= 0 and offset % 4 == 0 and not (set(line[:base]) - {' '}) and not (set(line[base:k]) - {' ', '│'}) and offset // 4 <= len(stack):
                name = re.split(r'  |\t| #', line[k + 4:], maxsplit=1)[0].strip(' ')
                if len(name) >= 2 and name.startswith('`') and name.endswith('`'):
                    name = name[1:-1]
                if name:
                    stack = stack[:offset // 4] + [name]
                    path = '/'.join(item[:-1] if item.endswith('/') else item for item in stack) + ('/' if name.endswith('/') else '')
                    result.append((number, root + '/' + path if root else path, path if root else None))
        else:
            in_tree = False
        if fence is not None:
            if re.match(r'^ {0,3}' + re.escape(fence) + '{' + str(fence_length) + r',}[ \t]*$', original):
                fence = None
            continue
        opening = OPEN.match(original)
        if opening:
            fence = opening.group(1)[0]
            fence_length = len(opening.group(1))
            continue
        if k < 0:
            result.extend((number, claim, None) for claim in inline_claims(original, index))
    return result
