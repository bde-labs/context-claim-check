import os
from typing import Iterable, List, Set, Tuple
from .rules import BUILD, IgnoreRules


class RepoIndex:
    def __init__(self, files: Set[str], folders: Set[str]) -> None:
        # Keep the suffix indexes consistent with the paths used for exact lookup.
        self.files = frozenset(files)
        self.folders = frozenset(folders)
        self.reversed_files = sorted(path[::-1] for path in self.files)
        self.reversed_folders = sorted(path[::-1] for path in self.folders)


def build_index(walk: Iterable[Tuple[str, List[str], List[str]]], root: str, ignore: IgnoreRules) -> RepoIndex:
    files: Set[str] = set()
    folders: Set[str] = set()
    for directory, names, filenames in walk:
        def eligible(path: str) -> bool:
            return not any(part in BUILD for part in path.split('/')) and not ignore.matches(path)

        relative = os.path.relpath(directory, root).replace(os.sep, '/')
        if relative != '.' and not eligible(relative):
            names[:] = []
            continue
        names[:] = [name for name in names if eligible(os.path.relpath(os.path.join(directory, name), root).replace(os.sep, '/'))]
        for name in names:
            folders.add(os.path.relpath(os.path.join(directory, name), root).replace(os.sep, '/'))
        for name in filenames:
            path = os.path.relpath(os.path.join(directory, name), root).replace(os.sep, '/')
            if eligible(path):
                files.add(path)
    return RepoIndex(files, folders)


def decode_lines(data: bytes) -> List[str]:
    text = data.decode('utf-8')
    if text.startswith('\ufeff'):
        text = text[1:]
    lines = text.split('\n')
    if lines[-1] == '' and text.endswith('\n'):
        lines.pop()
    return [line[:-1] if line.endswith('\r') else line for line in lines]


def read_lines(path: str) -> List[str]:
    with open(path, 'rb') as source:
        return decode_lines(source.read())
