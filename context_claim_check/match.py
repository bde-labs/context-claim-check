from bisect import bisect_left
from typing import List, Optional
from .repo import RepoIndex


def is_found(claim: str, index: RepoIndex) -> bool:
    path = claim[:-1] if claim.endswith('/') else claim
    if path in index.folders or (not claim.endswith('/') and path in index.files):
        return True
    prefix = path[::-1] + '/'

    def suffix_match(paths: List[str]) -> bool:
        position = bisect_left(paths, prefix)
        return position < len(paths) and paths[position].startswith(prefix)

    return suffix_match(index.reversed_folders) or (not claim.endswith('/') and suffix_match(index.reversed_files))


def found_with_alternate(claim: str, alternate: Optional[str], index: RepoIndex) -> bool:
    return is_found(claim, index) or (alternate is not None and is_found(alternate, index))
