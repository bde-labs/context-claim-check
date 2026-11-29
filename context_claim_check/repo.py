import os
from typing import Iterable, List, Set, Tuple


class RepoIndex:
    def __init__(self, files: Set[str], folders: Set[str]) -> None:
        self.files = files
        self.folders = folders


def build_index(walk: Iterable[Tuple[str, List[str], List[str]]], root: str) -> RepoIndex:
    files: Set[str] = set()
    folders: Set[str] = set()
    for directory, names, filenames in walk:
        names[:] = [name for name in names if name != '.git']
        for name in names:
            folders.add(os.path.relpath(os.path.join(directory, name), root).replace(os.sep, '/'))
        for name in filenames:
            files.add(os.path.relpath(os.path.join(directory, name), root).replace(os.sep, '/'))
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
