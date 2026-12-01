import re
from bisect import bisect_right
from typing import List, Optional, Set, Tuple
from .repo import RepoIndex

Claim = Tuple[int, str, Optional[str]]
EXTENSIONS = set('py md js ts tsx jsx json yaml yml toml sh txt cfg ini go rs java rb html css sql lock csv'.split())
PREFIXES = set('src lib app docs tests test scripts packages projects'.split())
OPEN = re.compile(r'^ {0,3}(`{3,}|~{3,})')


def marker(line: str) -> int:
    positions = [p for p in (line.find('├── '), line.find('└── ')) if p >= 0]
    return min(positions) if positions else -1


def inline_claims(line: str, index: RepoIndex) -> List[str]:
    result: List[str] = []
    seen: Set[str] = set()
    runs = list(re.finditer(r'`+', line))
    by_length = {}  # type: dict
    for run_index, run in enumerate(runs):
        by_length.setdefault(len(run.group()), []).append(run_index)
    run_index = 0
    while run_index < len(runs):
        opening = runs[run_index]
        previous = opening.start() - 1
        while previous >= 0 and line[previous] == '\\':
            previous -= 1
        length = len(opening.group()) - ((opening.start() - previous - 1) % 2)
        if length == 0:
            run_index += 1
            continue
        candidates = by_length.get(length, [])
        next_index = bisect_right(candidates, run_index)
        if next_index == len(candidates):
            run_index += 1
            continue
        closing_index = candidates[next_index]
        closing = runs[closing_index]
        run_index = closing_index + 1
        if length != 1:
            continue
        value = line[opening.end():closing.start()].strip(' ')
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
        if not (value.endswith('/') or extension in EXTENSIONS or parts[0] in PREFIXES
                or parts[0] in index.files or parts[0] in index.folders):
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
