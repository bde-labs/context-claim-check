from typing import Optional
from .repo import RepoIndex


def is_found(claim: str, index: RepoIndex) -> bool:
    path = claim[:-1] if claim.endswith('/') else claim
    candidates = index.folders if claim.endswith('/') else index.files | index.folders
    return any(item == path or item.endswith('/' + path) for item in candidates)


def found_with_alternate(claim: str, alternate: Optional[str], index: RepoIndex) -> bool:
    return is_found(claim, index) or (alternate is not None and is_found(alternate, index))
