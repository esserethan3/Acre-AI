"""re's own functions, with every pattern kept. The standard module keeps 512 compiled patterns for the whole process
and drops one for each further one. The data room's reader uses more, so it compiled hundreds anew for every paper, two
thirds of its time; and what a busy portal pushed out of the search's 400 took a sixth of a second to compile again."""
import functools
import re
from re import I, M, S, Match, Pattern, escape

__all__ = ["I", "M", "S", "Match", "Pattern", "compile", "escape", "findall", "finditer", "fullmatch", "match",
           "search", "split", "sub"]
_kept = functools.lru_cache(maxsize=8_192)(re.compile)


def compile(pattern: str, flags: int = 0) -> Pattern[str]:
    return _kept(pattern, flags)


def search(pattern: str, text: str, flags: int = 0) -> Match[str] | None:
    return _kept(pattern, flags).search(text)


def match(pattern: str, text: str, flags: int = 0) -> Match[str] | None:
    return _kept(pattern, flags).match(text)


def fullmatch(pattern: str, text: str, flags: int = 0) -> Match[str] | None:
    return _kept(pattern, flags).fullmatch(text)


def finditer(pattern: str, text: str, flags: int = 0):
    return _kept(pattern, flags).finditer(text)


def findall(pattern: str, text: str, flags: int = 0) -> list:
    return _kept(pattern, flags).findall(text)


def split(pattern: str, text: str, maxsplit: int = 0, flags: int = 0) -> list:
    return _kept(pattern, flags).split(text, maxsplit)


def sub(pattern: str, new, text: str, count: int = 0, flags: int = 0) -> str:
    return _kept(pattern, flags).sub(new, text, count)
