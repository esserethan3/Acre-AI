#!/usr/bin/env python3
"""
leftover — what of a search text nothing read, in its own words.

criteria.parse() names what it knows to be a requirement and cannot answer. A wish of which no rule knows a word
("absentee owner", "owned by a family trust", "for a vineyard") went by without a sign, and the result looked as if it
had been met. Here a text is cut into its parts, at its punctuation and before its small words ("300 acres | owned | by
a family trust | near Waco"), and a part is one that nothing read if the text says the same to the reader without it.

    unread("300 acres owned by a family trust near Waco", profile, read, known)    ["owned by a family trust"]

What asks for nothing is passed over (_LIGHT): the words of wishing and asking, those for land at large, and those for
the person who asks. A part that is only named by a bare word of it ("water") is named whole ("a water well").
"""
from __future__ import annotations
import kept_patterns as re

# the words that ask for nothing by themselves
_LIGHT = frozenset(
    # small words
    "a an the and or but nor so if as of off on in at by for from to into onto upon up down out over under"
    " above below along about around near nearby close closer closest next between within inside outside"
    " with without through across toward towards behind beside after before since until while because then"
    " than that this these those which who whom whose what when where why how there here it its itself they"
    " them their he she him her his hers we us our ours own you your yours my mine me i is are was were be"
    " been being am isn't aren't do does did done don't doesn't didn't has have had having haven't can could"
    " can't couldn't may might must shall should will would won't wouldn't etc e.g i.e ie eg per via yes"
    " yeah not no".split()
    # how much, and how sure
    + "any all each every both either some such more most less least much many few several couple lots"
      " plenty enough only just also too very really quite pretty super rather fairly even ever still yet"
      " again already always maybe perhaps possibly probably preferably ideally hopefully definitely"
      " absolutely roughly approximately approx exactly actually basically simply honestly else other others"
      " another same one ones thing things something anything everything nothing stuff kind kinds sort type"
      " types bit little minimum min maximum max total first second new existing current currently now today"
      " possible plus minus bonus better best good great nice nicer nicest larger bigger smaller greater"
      " fewer higher lower longer whatever whichever neither none nowhere otherwise instead however unless"
      " especially frankly particular particularly specific specifically anyway somehow give take provided"
      " providing assuming regardless decent solid ideal perfect right okay ok fine well-suited suitable"
      " cool awesome beautiful wonderful excellent sure able".split()
    # wishing and asking
    + "want wants wanted wanting need needs needed needing look looks looking find finds finding search"
      " searches searching seek seeks seeking hope hopes hoping interested interest prefer prefers preferred"
      " love loves loved like likes liked help please pls plz thanks thank thx hi hello hey dear show shows"
      " gimme send get gets getting got gotta pull buy buys buying purchase purchasing acquire acquiring"
      " shop shopping try tries trying think thinking consider considering plan plans planning dream dreams"
      " dreaming willing ask asks asked asking tell told say says said know wonder wondering go goes going"
      " gonna come comes make makes made let lets let's put use used using work works suit suits exist"
      " exists see pick shortlist required require requires important essential necessary mandatory critical"
      " priority must-have must-haves haves optional negotiable exception exceptions problem problems issue"
      " issues concern concerns matter matters mind care cares rush hurry fancy special factor dealbreaker"
      " nr tho though ugh god whatsoever obviously purely entirely question questions table tops wish wishes"
      " scratch rephrase thats way soon advance happy simple set move moving relocating pay carry carrying"
      " run running back ready welcome dollar dollars year years month months week weeks day days req iso lf"
      " dev operator selection no-nonsense helped choose chooses choosing chose become becomes becoming"
      " locate heading spend spending serious whole choice choices dealbreakers deal-breaker deal-breakers"
      " breaker breakers preference preferences requirement requirements criteria criterion size budget"
      " results chance live living stay stays staying keep keeps keeping hate hates mean sorry kindly note"
      " morning afternoon evening i'm i'd i've i'll im ive we're we'd we've we'll it's that's there's what's"
      " who's where's you're they're wanna lookin dont doesnt cant wont".split()
    # land at large
    + "somewhere someplace anywhere everywhere wherever sit sits sitting lie lies lying stand stands".split()
    + "radius side sides line lines away ground basin hub hundred hundreds thousand dozen mostly mainly"
      " partly mix retired couples seeker seekers".split()
    + "land lands place places spot spots tract tracts parcel parcels property properties site sites"
      " acreage acre acres ac piece pieces lot area areas location locations region part parts listing"
      " listings deal deals option options opportunity opportunities candidate candidates project projects"
      " market sale available located state county counties city town texas tx tx. real estate mile miles mi"
      " foot feet ft minute minutes hour hours".split()
    # the one who asks
    + "acs cty cnty co co. cos w/ outskirts suburb suburbs".split()
    + "client clients customer customers buyer buyers purchaser investor investors builder builders"
      " developer developers broker brokers agent agents realtor company firm team group nonprofit family"
      " families wife husband spouse partner partners boss engineer lender kid kids child children son"
      " daughter dad mom mother father brother sister parents grandma grandpa friend friends people folks"
      " guy guys everyone everybody someone somebody anyone anybody time timer timers crew church's youth".split())
# (figures in words: "a quiet | ten acres")
_COUNTS = frozenset("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen"
                    " seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred"
                    " thousand million half quarter third dozen section sections".split())
_FIGURES = _COUNTS - frozenset("one half quarter third section sections".split())
_LIGHT |= _COUNTS
# (what a part may begin with though it asks for nothing: "off grid", "less than fifteen minutes from a store")
_LEADS = _COUNTS | frozenset("regardless near around along by between inside outside across through toward towards"
                             " beyond next close closest closer away off out over under above below up down behind"
                             " beside less more least most much many few several couple lots plenty enough minimum min"
                             " maximum max first second new existing future planned good better best live lives living"
                             " based moved year years month months week weeks day days way great nice decent mostly"
                             " mainly partly hundred hundreds dozen retired family church youth no not never without"
                             " outskirts suburb suburbs"
                             " except miles mile minutes hours".split())
# (at its end it keeps "is fine", "would be nice")
_LAND = frozenset("land lands place places spot spots tract tracts parcel parcels property properties site sites"
                  " acreage acre acres ac area areas location please thanks and or but with for in on at of the a an"
                  " out up there here already somewhere looking wants want needs need seeks seeking is are that to"
                  " texas tx it my our".split())
# (with a place behind them: "not too far | from Austin", "a short drive | outside Waco", "halfway | between")
_HEDGES = frozenset("far away way ways distance drive drives commute ride trip hop haul halfway midway immediately"
                    " directly slightly somewhat barely nowhere well short long quick easy reasonable driving"
                    " commuting striking reach".split())
_TO_PLACE = (r"\s+(?:from|outside|out|of|to|between|beyond|but"
             r"|(?:(?:to )?the )?(?:north|south|east|west)[a-z]*(?=\s+(?:side\s+)?of\b))\b")
_REFUSES = r"\b(?:no|not|never|without|nothing|nor|neither|avoid\w*|exclud\w*|except\w*|\w+n't)\b"
_START = (r"(?:and|but|or|nor|plus|also|with|w/|without|that|which|who|whose|where|when|while|because|since|so|if"
          r"|unless|near|in|on|at|by|for|from|to|into|along|off|over|under|above|below|between|within|around|behind"
          r"|beside|towards?|across|outside|inside|next|close|no|not|having|then|as"
          r"|(?:north|south)?(?:east|west)?(?:ern)?(?<=[htn])(?=\s+of\b))")
_CUT = re.compile(r"\s*\b(?:as|so) long as\b|[;:()\[\]!?•|]+|,(?!\d{3}\b)|\.(?=\s|$)|\s[-–—]+\s"
                  rf"|\s+(?={_START}(?:\s|$))|\n", re.I)
_TAIL = re.compile(rf"\s+(?:by|of|for|with|on|from|at|in|to)\s[^,;:.()!?\n]*?(?={_CUT.pattern}|$)", re.I)
_END = re.compile(r"(?:(?<=[!?])|(?<=\.)(?<!\bft\.)(?<!\bst\.)(?<!\bmt\.)(?<!\bapprox\.)(?<!\bac\.)|;|\n)\s+", re.I)
_WORD = re.compile(r"(?<![\w'’$.-])(?:us[ -]?\d{2,3}[a-z]?\b"      # (US 281 is a road, and no "us")
                   r"|(?:[^\W\d_]|\d+(?!\s*(?:st|nd|rd|th|s)\b)(?=[a-z]))[\w'’-]*)", re.I)
_FIGURE = re.compile(r"\d+(?:-?(?:k|mm?|ac|acres?|mi|miles?|kv|mw|gw|kw|ft|sf|mgd|afy?|s|st|nd|rd|th|x|yrs?|hrs?"
                     r"|mins?))")
_ROAD = re.compile(r"(?:i|ih|us|sh|fm|rm|hwy|highway|interstate|loop|spur)[ -]?\d+[a-z]?")
LETTERS = 24_000                                 # (read anew for one text, at the most: about a second's work)
SHOWN = 12                                       # (parts named one by one)


def _words(said: str) -> list:
    """The words of a part that may ask for something, in small letters."""
    words = [w.lower().replace("’", "'") for w in _WORD.findall(said)]
    return [w for w in words if w not in _LIGHT and re.sub(r"'(?:s|d|ll|re|ve|m)$", "", w) not in _LIGHT
            and not _FIGURE.fullmatch(w) and not _LIGHT.issuperset(w.split("-"))]


def _asks(said: str) -> list:
    """The same with its figures in words: "say twenty total"."""
    return _words(said) + [w for w in re.findall(r"[a-z]+", said.lower()) if w in _FIGURES]


def _how_far(t: str, end: int, words: list) -> bool:
    """Whether the words of a part that ends there only say how far off the place behind it is: "a short drive | from
    Austin"; "a well | south of Waco" is a wish."""
    return bool(words) and _HEDGES.issuperset(words) and re.match(_TO_PLACE, t[end:], re.I) is not None and not (
        "well" in words and re.match(r"\s+(?:to|the|north|south|east|west)", t[end:], re.I))


def _at(word: str, said: str) -> int:
    """Where a word of `said` begins with this one, or a part of it behind a hyphen ("shape" in "odd-shaped"); or -1."""
    at = said.find(word)
    while at > 0 and (said[at - 1].isalnum() or said[at - 1] in "_'"):
        at = said.find(word, at + 1)
    return at


def _whole(word: str, said: str) -> str:
    """The word of `said` that begins with this one, whole: "irrigation" for "irrigat", "odd-shaped" for "shape"."""
    at = _at(word, said)
    if at < 0:
        return word
    end = at + len(word)
    while end < len(said) and (said[end].isalnum() or said[end] in "_'-"):
        end += 1
    while at and (said[at - 1].isalnum() or said[at - 1] in "_'-"):
        at -= 1
    return said[at:end].strip("-'")


def _cut(text: str, start: int, end: int) -> list:
    """Where the parts of text[start:end] stand: [(start, end)]."""
    out: list = []; at = start
    for m in _CUT.finditer(text, start, end):
        out.append((at, m.start())); at = m.end()
    return [(a, b) for a, b in [*out, (at, end)] if text[a:b].strip()]


def _told(said: str) -> str:
    """A part as it is named: in small letters, without the light words that lead to it and the land that ends it."""
    words = " ".join(said.split()).lower().split(" ")
    while words[1:] and words[0].strip("'’") in _LIGHT - _LEADS and not (words[0] == "us" and words[1][0].isdigit()):
        words.pop(0)
    while words[1:] and words[-1] in _LAND and words[-2] != "per" and not (
            words[-1] in ("texas", "tx") and re.fullmatch(r"(?:north|south|central)?(?:east|west)?", words[-2])):
        words.pop()                                          # ("not west texas" is a part of the State)
    said = " ".join(words)
    return said if len(said) <= 90 else said[:said.rfind(" ", 0, 88)] + " …"


def unread(text: str, p: dict, read, known: str) -> None:
    """Names among p["ignored"] each part of a text that nothing read, where p is what `read` makes of the text and
    `known` the words that its rules met. A bare word that p names of such a part gives way to the whole of it."""
    left = LETTERS; text = re.sub(r"[^\S\n]+", " ", re.sub(r"\s*\n\s*", "\n", text))

    def met(word: str, among: list) -> bool:                 # (the "Fort" of Fort Worth is not the "forty" minutes)
        return word in among or word not in _COUNTS and any(word.startswith(x) or x.startswith(word)
                                                            for x in among if len(x) > 2)

    def without(t: str, parts: list) -> str:
        out, at = "", 0
        for a, b in sorted(parts):                           # (within a part it leaves no pause: "a quiet | ten acres")
            within = re.search(r"\w\s+\Z", t[:a]) and re.match(rf"\s+(?!{_START}\s)\w", t[b:], re.I)
            out += t[at:a] + (" " if within else " , "); at = b
        return out + t[at:]

    def bare(x: str, said: str) -> bool:                     # "water", of "a water well"; "i-35", of "west of I-35"
        return (_ROAD.fullmatch(x) or not re.search(rf"\d|{_REFUSES}", x)) and all(_at(w, said) >= 0 for w in x.split())

    def idle(t: str, was: dict, parts: list) -> bool:
        """Whether t says the same without these parts."""
        nonlocal left
        left -= len(t)
        if left < 0:
            return False
        now = read(without(t, parts)); said = " ".join(t[a:b] for a, b in parts).lower()
        return (all(now[k] == was[k] for k in was if k not in ("text", "ignored"))
                and not set(now["ignored"]) - set(was["ignored"])
                and all(x in now["ignored"] or bare(x, said) for x in was["ignored"]))

    def alone(t: str, was: dict, parts: list) -> list:
        """Those of the parts that nothing read, each looked at by itself."""
        if not parts or idle(t, was, parts):
            return parts
        half = len(parts) // 2
        return alone(t, was, parts[:half]) + alone(t, was, parts[half:]) if half else []

    def of(t: str, was: dict, parts: list) -> list:
        found = alone(t, was, parts)
        if not found or len(found) == len(parts) or idle(t, was, found):
            return found
        # ("wooded, lots of trees": each goes without a loss, as long as the other stays)
        found = [x for x in found if not idle(t, was, [y for y in found if y != x])]
        return found if found and idle(t, was, found) else []

    def finer(t: str, among: list, parts: list) -> list:
        """The runs of words in these parts that no rule met, as [[(start, end) of each]]: "hay farm", of "a 40 acre hay
        farm"."""
        out: list = []
        for a, b in parts:
            run: list = []                                   # (light words may stand between them)
            for m in _WORD.finditer(t, a, b):
                if _words(m[0]) and not met(m[0].lower(), among):
                    between = t[run[-1][1]:m.start()] if run else ""
                    if not run or re.search(r"[\d,;:.()]", between) or _asks(between):
                        run = []; out.append(run)
                    run.append(m.span())
        return [run for run in out if (run[0][0], run[-1][1]) not in parts
                and not _how_far(t, run[-1][1], _words(t[run[0][0]:run[-1][1]]))]

    ends = [m for m in _END.finditer(text)]; parts: list = []; known_as: list = []
    starts = [0, *(m.end() for m in ends)]
    for start, end in zip(starts, [*(m.start() for m in ends), len(text)]):
        t = text[start:end]; was = p if len(starts) == 1 else None
        cut = [(a, b) for a, b in _cut(t, 0, len(t)) if _asks(t[a:b])]
        if not cut:
            continue
        left -= 0 if was else len(t); was = was or (read(t) if left > 0 else p)
        named = {w for x in was["ignored"] for w in _WORD.findall(x)}
        among = [w.lower() for x in was["understood"] for w in _WORD.findall(re.sub(r"\([^()]*\)", " ", x))] + [
            w for w in _WORD.findall(known) if not any(w.startswith(x) for x in named)]
        rest, given = [], []
        for a, b in cut:
            words = _asks(t[a:b])
            if all(met(w, among) for w in words) or _how_far(t, b, words):
                continue
            by = [x for x in was["ignored"] if all(met(w, _WORD.findall(x)) for w in words)]      # (named already)
            if not by or re.search(r"\d", t[a:b]):
                rest.append((a, b))
            elif all(bare(x, t[a:b].lower()) for x in by):
                given.append((a, b))
        cut = rest
        found = of(t, was, cut); inner = finer(t, among, [x for x in cut if x not in found])
        whole = of(t, was, [(run[0][0], run[-1][1]) for run in inner])
        found += whole + of(t, was, [x for run in inner if run[1:] and (run[0][0], run[-1][1]) not in whole
                                     for x in run])
        parts += [(start + a, start + b) for a, b in found]; known_as += [(start + a, start + b) for a, b in given]
    if len(starts) > 1:                                      # (what one sentence says may tell how another is read)
        parts, known_as = sorted(parts + known_as), []
        parts = parts if parts and idle(text, p, parts) else of(text, p, parts)
    runs: list = []                                          # neighbours are one part: "owned | by a family trust"
    for a, b in sorted(parts + known_as):
        if runs and re.fullmatch(r"\s*(?:(?:and|or|&)\s*)?", text[runs[-1][1]:a]):
            runs[-1][1] = b
        else:
            runs.append([a, b])
    for run in runs:                                         # ("held | by one family": the rest of it asks for nothing)
        more = _TAIL.match(text, run[1])                     # (not in "a ranch | in Real County")
        if more and not _asks(more[0]) and not re.search(r"\d", more[0]) and not any(
                run[1] < a < more.end() for a, _ in runs) and not any(
                w[0].isupper() and w in x for w in _WORD.findall(more[0]) for x in p["understood"]):
            run[1] = more.end()
    p["ignored"] = [_whole(x, text.lower()) for x in p["ignored"]]
    named = []
    for a, b in runs:
        said = _told(text[a:b]); of_it = [x for x in p["ignored"] if bare(x, text[a:b].lower())]
        if of_it and said in of_it[0]:
            continue
        if of_it:                                            # (in the place of the bare words that named it)
            p["ignored"] = list(dict.fromkeys(said if x == of_it[0] else x for x in p["ignored"] if x not in of_it[1:]))
        elif not any(said in x for x in named + p["ignored"]):
            named.append(said)
    p["ignored"] = [x for x in p["ignored"] if not any(x != y and f" {x} " in f" {y} " for y in p["ignored"] + named)]
    p["ignored"] += named[:SHOWN] + [f"and {len(named) - SHOWN} more parts of the text"] * (len(named) > SHOWN) + [
        "this text is long: some of its parts may have gone unread without being named here"] * (left < 0)
