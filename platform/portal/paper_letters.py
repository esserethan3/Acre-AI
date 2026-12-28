"""Letters of utilities, water suppliers and cities, appraisals and other papers: the rules that find what they tell,
and what tells a finding from a mention (diligence.py)."""
import paper_patterns as re
from denials import DENIER, NO, NOT, VERBS, denied, named, supposed
from paper_mentions import BOX, ENDED, Mention, ended, wanted

# between two words of one statement: what parts them, and up to eight more with none that denies or supposes it
_LETTER = r"(?:[^.;\n]|\.(?=[\d.])|(?<=\.\.|\bno)\.(?![\d.]))"
_PART = r"(?:[^\w.;\n]|\.(?=[\d.])|(?<=\.\.|\bno)\.(?![\d.]))+"
_THEN = (rf"(?:{_PART}(?!(?=[nmcuit])(?:not|never|neither|no(?!\. ?\d)|may(?! \d)|might|can|could|if|unless|until"
         rf"|that|t)\b)\w+){{0,8}}?{_PART}")
_WITHIN = rf"{_LETTER}{{0,90}}?"
_NUMBER = r"(?:half|one|two|three|four|five|six|ten|\w{3,5}(?:teen|ty)(?:-\w+)?|hundred|thousand)"
# what a customer asks of a utility; and the words with which it cannot, or does not, give it
_LOAD = (r"(?:loads?|demand|requests?|application|project|power|capacity|MW|megawatts|kilowatts|site|tract|customers"
         r"|connection|delivery point|amount|service(?! (?:dates?|calls)\b))\b")
# a word more on the same thing
_MORE = r"(?!(?:of|for|about|regarding|on|in|to|that|with|from)\b)[\w-]+"
_FOR_IT = rf" (?:that much |(?:any part|all) of )?(?:{_MORE} ){{0,5}}?{_LOAD}"
# "no capacity", and not "no capacity charge"
_CAPACITY = (r"capacity(?! (?:upgrades?|constraints?|limit|issues?|concerns?|charges?|shortfalls?|problems?"
             r"|restrictions?|shortages?|deficits?|deficienc(?:y|ies)|increases?|improvements?|expansions?"
             r"|stud(?:y|ies)|analys[ei]s|reservations?|fees?|or pressure"
             r"|(?:is|was|will be|would be) (?:required|needed|necessary)))(?!-)")
_CANNOT = (r"(?:can(?:not| not|['’]t)|could not|will not|won['’]t|may not lawfully"
           r"|(?:unable|infeasible|impossible|inadequate|insufficient"
           r"|(?:not|no) (?!only\b)(?:[\w-]+ ){0,5}?(?:able|position|ability|feasible|possible|practical|prepared"
           r"|willing|way|plans?|capable|facilities|built|enough|adequate|sufficient)) (?:[\w ]{3,40} )?(?:to|of))")
_SERVE = (r"(?:supply|accommodate|support|meet|approve|grant|accept|provide|offer|extend|connect|carry(?! \d)|add"
          r"|take on|commit|reserve|furnish|handle|(?:proceed|go (?:forward|ahead)) with|deliver)")
_GAVE_NOT = (r"(?:declined?|declining(?= (?:to|the|this|your)\b)|den(?:y|ies|ied|ying|ial)|rejected|refused?"
             r"|turn(?:ed)? (?:[\w-]+ ){0,3}?(?:down|away)|voted down|disapproved"
             r"|not (?:to )?(?:approved?|granted)(?! or\b)|(?:will|voted (?:\w+ )?that it) not be "
             r"(?:issued|granted|approved)|(?:decided|voted) against|against (?:issuing|granting))")
# the day that the current is on: what comes into service, and when
_ON = (r"(?:in(?:to)?[- ](?:service|operation)|(?<!de-)energi[sz]\w+|in place|on ?line"
       r"|(?:have|bring|expect|take|receive) (?:\w+ )?(?:power|service)|service (?:date|commencement)|operation date"
       r"|lead time|backfeed|power on|estimate for (?:service|[^.;\n]{0,60} is)\b|construction [^.;\n]{0,40}take"
       r"|(?:ready|released) for service|earliest (?:date|day)\b[^.;\n]{0,40} (?:power|service|serve)"
       r"|(?:service|power|delivery point|station|substation|line|facilities|upgrades|improvements"
       r"|construction)\b[^.;\n]{0,30} (?:provided|available|delivered|complete|finished|(?<!kept )ready|anticipated"
       r"|be built|be constructed)|(?:service|power|delivery)\b[^.;\n]{0,30} "
       r"(?:(?:begin|start)s?|(?:planned|expected|scheduled) (?:for|in|by))"
       r"|completion (?:date )?of [^.;\n]{0,30}(?:facilities|station|line|upgrades)"
       r"|(?:feed|feeder|line)\b[^.;\n]{0,20} will follow|power\b[^.;\n]{0,20} be on|(?:is|goes?) hot|power:)"
       r"(?:[^.;?\n]{0,40}\?\s*A[.:])?")
_WHEN = rf"(?:20\d\d|q[1-4]|(?:\d+\)?|{_NUMBER}) (?:months|weeks|years))"
# what is asked of a district, a water supplier or a city; and that it takes no more of them, or none for now
_PERMIT = (r"(?:permits?|applications?|requests?|taps|meters|connections?|hook-?ups|customers|(?:site )?plans|plats?"
           r"|projects|approvals|loads|amendments?)\b")
_TAKING = r"(?:accept|approv|tak|mak|issu|add|process|grant|sett)ing"
_CLOSED = (r"(?:stop(?:s|ped)?|halt(?:s|ed)?|pause[sd]?|frozen|ceased|suspend(?:s|ed)|on hold|on a waiting list"
           r"|prohibited)")
_TAKEN = r"(?:accepted|added|approved|issued|sold|set|made|granted|processed|allowed|permitted)"
_SHUT = (rf"no ({_MORE} ){{0,2}}{_PERMIT}((?!moratori)[^.;\n]){{0,60}}?(?<!to) be(ing)? {_TAKEN}"
         rf"|no (new|additional|further|more) ([\w-]+ ){{0,3}}?{_PERMIT}[^.;\n]{{0,40}}? are {_TAKEN}"
         rf"|((cannot|will not|may not|no longer|not to|not able to|unable to) "
         rf"(accept|approve|take( on| in)?|issue|add|process)|(not|no longer) ([\w-]+ )?{_TAKING}"
         rf"|(bars|bar(red)?|enjoined|prohibits?) [^.;\n]{{0,30}}? from {_TAKING})(?! (an?|the|your)\b) "
         rf"({_MORE} ){{0,3}}?{_PERMIT}"
         r"|(applications|permits|requests|connections|taps|meters|customers)\b[^.;\n]{0,40} are (not|no longer) "
         r"(being )?(accepted|issued)"
         rf"|(accepts?|(add|approve|issue|sell|set|take( on)?)s?(?= no (additional|further|more|new))) no "
         rf"([\w-]+ ){{0,3}}?{_PERMIT}|(hold|shelve) (all|every) ({_MORE} ){{0,3}}?{_PERMIT}"
         rf"|{_CLOSED} (?!work\b)([\w-]+ ){{0,6}}?{_PERMIT}|{_PERMIT}{_THEN}{_CLOSED}"
         rf"|(freeze|ban|hold)( of [\w ]{{3,20}})? on (?!your\b)([\w-]+ ){{0,3}}?{_PERMIT}"
         rf"|(connection|tap|meter|permit) (ban|freeze)|bars (all|any|new|the) ([\w-]+ ){{0,4}}?{_PERMIT}"
         rf"|{_CLOSED} (the |all )?(approval|issuance|processing|acceptance|filing) of")
_ACRE_FEET = r"acre[- –]?(?:feet|foot|ft)|ac\.?[- ]?ft|AFY?"
# a city's words: the use that is planned; a change of the tract's zoning; and a district's name
_USE = (r"(?:uses?(?! of an? )|what you (?:propose|plan|describe)"
        r"|data (?:processing|halls|(?:(?:processing|and \w+) )?cent(?:er|re)s?)|server farms?|(?:such as|like) yours"
        r"|project|facilit(?:y|ies)|campus)\b")
_DISTRICT = r"(?-i:[A-Z]{1,3}(?:-?[A-Z\d]{1,3})?)\b"
_ZONE = (rf"(?:rezon(?:e|ed|ing)|zoning|zone (?:map )?change"
         rf"|chang(?:es?|ing) (?:to {_DISTRICT}|(?:of )?(?:the )?(?:base )?district)"
         r"|planned development(?: district)?)")
_OVER = re.compile(r"(?:(?!\b(?:not|never|\w+n['’]t|until|unless|if|once|when|will|shall|may|might|can|could|would"
                   r"|should|to be)\b)[^.;]){0,60}\b(?:lifted|expired|ended|lapsed|repealed|rescinded|terminated"
                   r"|removed|withdrawn|ran out|came to an end|no longer in (?:effect|force|place))\b"
                   r"(?!\s*[:?]\s*no\b)", re.I)
_REFUSED = re.compile(r"\b(?:not|never|cannot|\w+n['’]t|unable to|decline[sd]? to|refuse[sd]? to"
                      r"|den(?:ied|y) (?:the|your|an?) (?:request|application)|insufficient|inadequate)\b(?! exempt)"
                      r"(?!.*\b(?:more|less|greater|later|excess) (?:than|of)(?: [\w-]+){0,4}\s*$)"
                      r"(?:(?!\b(?:but|however|although|except|because|since|and (?:the|it|we|a)"
                      r"|as (?:the|it|your|this))\b)[^;:,]){0,80}$", re.I)
_REFUSED_AFTER = re.compile(r"(?:(?!\b(?:but|however|and)\b)[^;:,]){0,60}\b"
                            r"(?:not|never|cannot|\w+n['’]t|unavailable|denied|refused)\b"
                            r"(?! (?:exceed|more|less|later|requir|need))", re.I)
# a figure is refused where it is not given, and not where it is not all: "40 MW is not available", "the 40 MW is not
# firm"
_NOT_GIVEN = re.compile(r"(?:(?!\b(?:but|however|and)\b)[^;:,]){0,60}\b"
                        r"(?:(?:not|never|cannot|\w+n['’]t)\s+(?:"
                        r"(?:be|been|yet|currently|now|presently|have|has)\s+)*"
                        r"(?:available|served?|provided?|supplied|supply|committed?|granted|guaranteed?|possible"
                        r"|permitted|allowed|approved|issued?|included?|assured|exist)|unavailable|denied"
                        r"|refused)\b", re.I)
_REPEALED = re.compile(r"(?:\bmoratorium|\. It) (?:was|has been) (?:repealed|lifted|rescinded)\b(?! for\b)", re.I)


def _moratorium(x: Mention) -> bool | None:
    """One that was rejected, repealed or has ended. (The rule matches a permit denied as well.)"""
    if "moratori" not in x.what.lower():
        return None if x.key == "denied" else _stands(x) and not (
            _UNTIL.match(x.tail) or _OVER.match(x.tail) or re.search(r"\b(?:considered|discussed) "
                                                                     r"(?:an? )?$", x.head, re.I))
    if re.match(r"[^.;]{0,60}\b(?:(?:but|and)\s+(?:was\s+)?(?:not|never)\s+(?:adopted|enacted|imposed)|rejected"
                r"|allowed to lapse|failed)\b", x.tail, re.I):
        return False
    if re.search(r"(?<!not )(?<!yet )(?<!never )\b(?:lifted|repealed|ended|rescinded|terminated|rejected|withdrew"
                 r"|voted down|against(?! \w+ing)|declined to (?:adopt|impose)"
                 r"|(?:voted|agreed) to (?:lift|repeal|end|rescind))\s+(?:[\w-]+\s+){0,3}$", x.head, re.I) and not (
            re.search(r"\b(?:until|unless|if|may|might|asked|request\w*|petition\w*)\b", x.head, re.I)):
        return False                                         # "the Board repealed its moratorium"
    if (not re.search(r"\w", x.head + x.tail) and re.search("moratori", x.t[x.b:x.b + 400], re.I)      # a heading
            or re.match(r" (?:would|could|requires?)\b|[^.;]{0,60}\bnot (?:reach|apply to|affect|cover) [^.;]{0,40}\b"
                        r"(?:tract|project|industrial)\b", x.tail, re.I)
            or re.search(r"\bno (?:\w+ )?(?:power|authority) to (?:adopt|impose) (?:an? )?$"
                         r"|\b(?:proposal for|motion to impose|staff to study|would impose|talk [\w ]{0,20}of"
                         r"|by adopting|may adopt|would let \w+ adopt|consider\w*) an? (?:\w+ )?$", x.head, re.I)
            or re.search(r"\b(?:several|other|some|neighboring) (?:\w+ )?"
                         r"(?:cities|counties|towns)\b", x.head + x.tail, re.I)
            or _REPEALED.search(x.t, x.b, x.b + 1500)):
        # what one would take; one that ended, as the paper goes on
        return False
    if re.search(r"\boutside (?:of )?(?:the |any )?$", x.head, re.I) and not DENIER.search(x.head) or (
            re.search(r"\blet (?:the|its|that) $", x.head, re.I)
            and re.match(r" (?:lapse|expire|end)\b", x.tail, re.I)):
        return False
    till = "until|unless|before|if" + ("" if re.match(r"\s+(?:was|had)\b", x.tail) else "|once|when|after")
    if _OVER.match(x.tail) and not re.search(rf"\b(?:{till})\b[^.;,]{{0,30}}$", x.head, re.I):
        return False
    return None


_STATE = r"\b(?:state|city|county|district|department|authority|government|court|board|company|turnpike|route)\b"


def _taking(x: Mention) -> bool | None:
    """A contract's clause on condemnation: its heading, what follows if there is one, "the proceedings"; land that is
    taken by one who can."""
    head, tail = x.head, x.tail
    if re.search(r"tak(?:e|ing) (?!of|by|for)|condemn(?!ation)", x.what, re.I):
        if not _stands(x) or _NAY.search(head) or re.search(r"\bthan $", head) or "tak" in x.what and not re.search(
                _STATE, head, re.I) or (
                re.search(r"\b(?:house|barn|building|structure)s?\b", head + tail, re.I)):
            return False
        return None
    if re.match(r"[^.;]*\. There (?:is|are|was|were) none\b", x.t[x.b:x.b + 200]) or re.search(
            r"\b(?:right|claim|entitled|share) (?:to|in|of) (?:receive )?(?:an?|any|the) awards? (?:in|for) "
            r"(?:a )?$", head, re.I) or (
            re.match(r" (?:award would|cases)\b", tail, re.I)) or _CLOSED_CASE.match(tail) or re.search(
            r"\b(?:evidence in a|possible) $|\bnot cover (?:any )?loss\b", head) or (
            re.search(r"\bright of $", head, re.I) and re.match(" is given", tail, re.I)) or (
            re.search(r"\bpower of $", head, re.I) and re.search(r"\b(?:never|not)\b(?! hesitate)", tail, re.I)) or (
            re.search(r"\b(?:acquired|conveyed|taken|took)\b", head, re.I) and re.search(r"\b19\d\d\b", head + tail)):
        return False
    if x.e - x.s < 30 and not head.strip() and not tail.strip():
        return False
    if (re.search(r"\brights of $|\bnational security power,? or $", head, re.I) and "exercised" not in head
            or x.kind == "appraisal" and re.search(r"\b(?:definition|consideration)\b", head, re.I)):
        return False                                         # what the policy leaves out; what a value is not
    after = (re.match(r"[^.;,]*? (?:will|may)\b|", tail) or [""])[0] if head[-2:] == ", " else ""
    if re.match(r"\s*if\b(?![^;]*,[^;,]*\b(?:may|will|shall|can|intends? to)\b[^;,]*$)", head + after, re.I):
        return False
    if re.fullmatch(r"(?:[\W\d]|\b(?:section|article|paragraph|casualty|risk|of|loss|damage|destruction|taking"
                    r"|condemnation|and|or)\b)*", head, re.I) and re.match(
            r"\s*(?:and eminent domain|proceedings?)?\s*(?:$|[:.–—-]"
            r"(?!\s*yes|(?:(?!\b(?:if|should|event|shall|may|no|not|none|any)\b)[^.;])*\b"
            r"(?:has|have|is|are|was|were)\s+(?:being |recently )?"
            r"(?:beg[au]n|received(?! no\b)|tak(?:en|ing)|acquir(?:ed|ing)|pending|filed)\b))", tail, re.I):
        return False
    if re.search(r"\b(?:the|such|said|all)\s+$", head, re.I) and not re.match(
            r"[^.;]{0,60}\b(?:was|were|is|are|has|have)\b"
            r"| (?:of|for) (?:the|an?|its) (?:[\w-]+ ){0,3}(?:feet|foot|acres?|strip|corner|frontage|side|half|edge)\b",
            tail, re.I):                                     # (but "the condemnation of the front forty feet" is one)
        earlier = list(re.compile(x.pat, re.I).finditer(x.t, max(0, x.a - 900), x.a))[-9:]
        if any(supposed(x.t, *m.span()) for m in earlier):
            return False                                     # "if condemnation is begun, Buyer may defend the ..."
    return None


# the tract's own district: "zoned A-1", "Zoning district ..... M-1", "the tract is in the I-2 district"
_OWN = re.compile(rf"\bzon(?:ed|ing(?: district| of [\w ]{{3,30}}?)?)\b[ .:]{{1,40}}({_DISTRICT})"
                  rf"|\b(?:tract|property|site|land)\b[^.;\n]{{0,60}}? is in (?:the )?({_DISTRICT})", re.I)


def _district(x: Mention) -> bool | None:
    """Whether what is said of some districts is said of the tract's own, where the paper gives it: by a sentence that
    names them, or by the legend of a table of uses, "S = specific use permit"."""
    own = _OWN.search(x.t)
    sign = re.search(r"(?:^|\s)(\S{1,4}) = $", x.head)
    if sign:
        table = re.search(rf"^(?:use )?((?:{_DISTRICT} ?){{2,}})\n(?:[^\n]*\n)?data cent\w+"
                          rf"((?: \S{{1,3}}){{2,}})$", x.t, re.I | re.M)
        cells = dict(zip(table[1].split(), table[2].split())) if table else {}
        return bool(own) and cells.get(own[1] or own[2]) == sign[1]
    names = re.search(rf"\b(?:in|to|under) (?:the )?((?:{_DISTRICT}(?:,? and |, )?)+) "
                      rf"(?:districts?|only)\b", x.t[x.s:x.e])
    return (own[1] or own[2]) in re.findall(_DISTRICT, names[1]) if own and names else None


_OTHER_USE = re.compile(r"\buses? (?:that (?:is|are) )?not (?:listed|named)\b|\ban? \w+ that (?:needs|requires)\b",
                        re.I)
_WITH_PERMIT = re.compile(r"(?:[^.;]| by right[^.;]*;)*\b(?:unless|without|except|only|with|subject to|requires"
                          r"|upon)\b[^.;]*\b(?:(?<!building )permits?|SUP|CUP)\b", re.I)


def _rezoned(x: Mention) -> bool | None:
    """A use that the tract's district does not take, and not one that a permit would allow there."""
    here = _district(x)
    if "=" in x.head:
        return here
    if re.search(r"districts only|under .* only|only in the|ed to the .*districts?"
                 r"|^first (?:permitted|allowed)", x.what, re.I):
        return here is False
    need = re.match(r"required zoning: (.*?)\W?$", x.what, re.I)
    if need:
        own = _OWN.search(x.t)
        return bool(own) and (own[1] or own[2]) != need[1]
    if here is False or _OTHER_USE.search(x.head + x.what) or re.match(
            r"\W*(?:parking|signs|burning)\b", x.head, re.I):
        return False
    if re.match(r"(?:can)?not|\w+n['’]t|prohibit|inconsistent", x.what, re.I):
        row = 60 * (":" in x.head)                           # "Use requested: data center. Status in AG: prohibited"
        if re.search(r"\bnothing\b", x.head, re.I) or not re.search(
                _USE, x.t[max(0, x.s - row):x.a] + x.tail, re.I) or _WITH_PERMIT.match(x.t[x.b:x.b + 300]):
            return False
    elif _NAY.search(x.head) or _MAYBE.search(x.head) and x.what[:4].lower() != "only" or re.match(
            r"[^.;]*\b(?:was|has been) (?:approved|granted|adopted)\b", x.tail, re.I):
        return False
    return None


def _permit(x: Mention) -> bool | None:
    """A permit that is not there and is called for: "lacks a specific use permit, which is required"."""
    if "=" in x.head:
        return _district(x)
    if re.search(r"\b(?:which|that) is required\b|\bin violation\b"
                 r"|\b(?:until|before|unless) (?:one|it|the permit) (?:is|has)\b", x.tail, re.I) and (
            re.search(rf"\b(?:{NO})\b", x.head, re.I)) or (
            re.search(r"\bnot\b[^.;]*\bunless\b[^.;]*$|\bcan\b[^.;]* if [\w ]{3,30} "
                      r"(?:grants|approves) an? $", x.head, re.I)):
        return True
    if re.match(r" (?:may|might|could) be (?:required|needed)\b| is one that\b", x.tail, re.I) or re.search(
            r"\bfee\b|\bvotes? on $|\bnot provide for an? $", x.head, re.I) or re.match(
            r" (?:fee|expire)\b", x.tail) or _ELSEWHERE.search(x.tail) or _OVER.match(x.tail) or (
            re.match(rf" for (?:an?|the) (?!(?:[\w-]+ ){{0,4}}?(?:{_USE}|substation|tract|property|site"
                     rf"|land))", x.tail, re.I)):
        return False
    return None


def _by_right(x: Mention) -> bool | None:
    """A use that the tract's own district allows, with no permit of the council's; not one that it once allowed."""
    if "=" in x.head:
        return _district(x)
    if re.search(r"\b(?:was|were) (?:still )?(?:an? )?$|\b(?:houses?|agricultural uses|churches"
                 r"|no \w+ (?:in|under) which)\b[^.;]*$", x.head, re.I) or "uses that" in x.what or _WITH_PERMIT.match(
                 x.tail) or re.match(
            r" (?:uses )?(?:is|are) (?:listed|shown)\b", x.tail, re.I):
        return False
    return False if _district(x) is False else None


# a statement of what may be, or of how it goes in general: "if the load exceeds ...", "the Company may decline"
_MAYBE = re.compile(r"\b(?:if|whether|how much|should|may(?! \d)|might|the right to|allows|nothing)\b"
                    r"(?:(?!\b(?:but|so|because|since|and (?:the|your|we|it))\b)[^.;])*$|^\W*(?:where|in the event)\b"
                    r"|\ban? \w+ that is $", re.I)
# what was said is taken back
_UNDONE = re.compile(r"[^.;]*?\b(?:is|are|was|were|been) (?:\w+ )?"
                     r"(?:withdrawn|superseded|rescinded|reversed|overturned|set aside)\b",
                     re.I)
_NAY = re.compile(rf"\b(?:{NO})(?:(?! (?:but|so)\b) [\w-]+){{0,3}} $", re.I)
# "the application was": a statement with a subject of its own, whatever was denied before it
_ITSELF = re.compile(r"\b(?:the|your|this) (?:[\w-]+ ){0,2}(?:application|request|permit)s? "
                     r"(?:was|were|is|are|has been|have been) $", re.I)


def _stands(x: Mention) -> bool:
    """Whether a statement with its own verb in it is made: what follows it does not deny it."""
    t, a, b = x.t[x.s:x.b], x.a - x.s, x.b - x.s
    return not (_MAYBE.search(x.head) or _UNDONE.match(x.tail) or denied(t, a, b) and not _ITSELF.search(x.head)
            or named(t, a, b))


def _of(x: Mention, things: str) -> bool:
    """Whether a verb that by itself may be said of anything is said of one of these things."""
    return bool(re.search(rf"\b{things}.{{0,60}}$", x.head + x.what, re.I)
                or re.match(rf"(?: of| to \w+)? (?:{_MORE} ){{0,3}}?{things}", x.tail, re.I))


def _refused(x: Mention) -> bool | None:
    """A request that the utility declined; not one of others, or for something else, nor service on a condition."""
    if re.fullmatch(
            rf"{_GAVE_NOT}|.* be (?!served)\w+|(?!nothing).*available|(?:too|more) .*", x.what,
            re.I) and " you " not in x.what and not _of(
            x, rf"(?:{_LOAD}|(?:result|decision|status|outcome|remainder|rest|balance)\b)"):
        return False
    if not re.match(r"no .*(?:capacity|room)", x.what, re.I) and re.match(
            r"[^.;]*\b(?:until|unless|without)\b[^.;]*\b(?:stud(?:y|ies)|agreement|deposit|following|inspected|paid"
            r"|customer|signature)\b", x.tail, re.I):
        return False
    if re.search(r"\b(?:easement|poles)\b| by the (?:city|county|state)\b", x.head[-60:] + x.tail[:60], re.I) or (
            re.search(r"\b(?:was|were) $", x.head) and re.match(" (?:for|during) ", x.tail)) or re.search(
            r"\b(?:owner|customer|applicant) $|\breserves $", x.head, re.I) or re.search(
            r"\bif\b", x.tail) and re.match(
            "clos", x.what, re.I) or not _stands(x):
        return False
    return True


# what the customer asks for; and with what words a utility gives a figure
_WISHED = re.compile(r"\b(?:requests?|requested|asked|proposes|proposed|applicant|applications?|customer wishes"
                     r"|would (?:use|need|like)|yours is)\b", re.I)
_GIVES = re.compile(r"\b(?:can|could|draw|prepared to|will (?:provide|supply|deliver)|serve[ds]?|available|approved"
                    r"|(?<!\ba )reserve[sd]?|evaluated|(?:be|is) feasible)\b", re.I)
_OFFERS = re.compile(rf"{_GIVES.pattern}|\b(?:serving|service|supply|set aside|allott?ed|allocated|stud(?:y|ied)"
                     rf"|screening|sized|capacity|unused"
                     r"|room|firm|to spare|remains|capability|maximum|limited to|not exceed|upgrades|contract"
                     r"|(?:first|at) energi[sz]ation|brings? the total to)\b", re.I)


def _figure(x: Mention) -> bool | None:
    """Megawatts that the utility has, serves or has studied, and not what was asked for, nor another's."""
    said = x.head + x.what + x.tail
    if re.search(r"\bmeans\b|\bterm\b|\bloads? (?:are those )?(?:below|under|over) $|\bno part of (?:the )?$"
                 r"|\bwithin $|\bpeak demand\b[^.;]*\bwas $|\bwithdr"
                 r"(?:ew|awn)\b[^.;]*\boffer of $", x.head, re.I) or re.match(
            r"[^.;]{0,30}\b(?:exceeds|farm|plant|generation|battery|is (?:many|too|more))\b"
            r"| of (?:[\w-]+ )?requests\b", x.tail, re.I):
        return False
    if _WISHED.search(said):
        return None if _GIVES.search(said) else False
    if not re.search(rf"\b(?:{VERBS})\b", said, re.I):       # a table's row, under its title and its columns' heads
        said = x.t[max(0, x.s - 160):x.s] + said
    return None if _OFFERS.search(said) else False


def _dated(x: Mention) -> bool | None:
    """A day that is to come, and not the one that was asked for, nor since when a line has stood."""
    said = x.head + x.what
    if x.what[:2] == "MW":                                   # a table's row, "Stage 1   18 MW   July 2027"
        return not _WISHED.search(x.t[max(0, x.s - 160):x.a])
    if _WISHED.search(said) or re.search(
            r"\b(?:was|were|been) (?:\w+ )?(?:in(?:to)? (?:service|place|operation)|for service|energized|complete"
            r"|finished|inspected)|\b(?:is|are|any \w+) in service on\b|\bedition\b"
            r"|\b(?:defined|valid|good|expires?|terminates?|open|refund\w*|due(?! to be)|pay)\b", said, re.I):
        return False
    return None


_DONE = re.compile(r"(?: (?!not|to|must)\w+)?\W*(?:(?:is|are|was|were|has been|have been) )?"
                   r"(?:completed?|finished|found|show(?:s|ed)|evaluated|paid|received|returned|refunded|enclosed"
                   r"|applied|approved|signed|transmitted)\b|\W*will be (?:returned|refunded)\b", re.I)


def _study(x: Mention) -> bool | None:
    """A study or a deposit that is still to come, and not one that is done: "No study has been performed; one must be
    completed before service"."""
    if re.search(r"\b(?:has|have) (?:yet )?been (?:performed|completed|made|conducted|done"
                 r"|started)\b", x.tail, re.I) and (
            re.match(r"[;.,] ?(?:one|it|this|a study) (?:must|shall|will|is required"
                     r"|needs)\b", x.t[x.e:x.e + 60], re.I)) or (
            re.search(r"\bnot yet $", x.head, re.I)):
        return True
    if _DONE.match(x.tail) and not re.search(r"\b(?:until|once|when|before|after)\b", x.head, re.I) or re.search(
            r"(?<!not )(?<!yet )\b(?:completed|based on|(?<!for the )results of)\s+(?:the )?$", x.head, re.I):
        return False
    if re.match(r"(?: that)? (?:may|might|could) be (?:required|needed)\b", x.tail, re.I) or re.fullmatch(
            r"stud(?:y|ies|ied)|be modell?ed|analysis|deposits?|.*review|.*fees?", x.what + (
            re.match(" fees?", x.tail) or [""])[0], re.I) and not re.search(
            r"\b(?:requires?|required|need(?:ed|s? to)|must|(?<=\w )calls? for|due"
            r"|(?:can)?not (?:been|yet|started|begun|be waived)|(?:any|each|every) load|ha(?:s|ve) to|outstanding"
            r"|missing|pending|under way|will (?:begin|start))\b",
            x.head + x.tail, re.I) and not re.search(r"\buntil (?!(?-i:[A-Z]))(?:[\w-]+"
                                                     r" ){1,4}$", x.head, re.I) or re.search(
            r"\bto $", x.head, re.I) and not re.match(rf" (?:[\w-]+ ){{0,6}}?{_LOAD}", x.tail, re.I) or re.match(
            " (?:do|does) not have to", x.tail) or re.search(
            r"\bwhat (?:has|needs) to be $|\bcop(?:y|ies) of (?:the )?$|\btraffic $", x.head, re.I):
        return False
    return None


# a denial that was itself undone, before or behind; or of something else than the permit; or that is only asked for
_REVERSED = re.compile(r"\b(?:reversed|overturned|set aside) (?:[\w'’]+ ){0,4}(?:denial|decision)\b", re.I)
_OF_HEARING = re.compile(r" (?:(?!(?:and|without)\b)[\w-]+ ){0,8}?(?:protest|hearing|motion|claim|rumor|liability"
                         r"|knowledge)\b| (?:that|access)\b", re.I)
_ELSEWHERE = re.compile(r"\b(?:for|on|at|in) (?:the |an |a )?(?:\w+ in the )?"
                        r"(?:adjoining|neighboring|next|another|other) "
                        r"(?:tract|ranch|property|land|county|district)\b"
                        r"|\bacross the (?:road|street|highway)\b", re.I)
_ASKED_FOR = re.compile(r"\baccess\b[^.;]*$|\b(?:grounds for|(?:motion|request) to|recommend\w*|asked)\b"
                        r"(?:(?!\bbut\b|, and\b)[^.;])*$|\b(?:(?:will|shall|to) be|until) $"
                        r"|^\W*requests\b.*\bare $", re.I)
_UNTIL = re.compile(r"[^.;]*\b(?:without|(?:until|unless) (?:\w+ ){0,2}"
                    r"(?:fee|map|deed|form|plat|site plan|permit|application|change|following|applicant"
                    r"|owner))\b", re.I)


def _turned_down(x: Mention) -> bool | None:
    """A permit that was refused, or connections that are closed; not what was denied to others, nor a denial undone."""
    if "moratori" in x.what.lower():
        return None
    if re.match(r" was (?:adopted|upheld|affirmed)\b", x.tail, re.I):
        return True
    if x.what.lower() == "denial" and re.match(r"[^.;]*\n[^.;]*\bmay\b", x.t[x.b:x.b + 200], re.I):
        return False                                         # a rule's heading: "DENIAL OF APPLICATION"
    if x.what.lower() == "suspended" and not re.search(rf"\b(?:{_PERMIT}|it\b)", x.head + x.tail, re.I):
        return False                                         # "drilling was suspended for two days"
    gave = re.fullmatch(_GAVE_NOT, x.what, re.I)
    if (gave and x.what.lower() != "denied" or re.fullmatch(rf"{_CANNOT} (?:issue|grant|approve)", x.what, re.I)) and (
            not _of(x, _PERMIT) and " it " not in x.what and not (
                re.match(r"\W*(?:it|both|the (?:first|second|third|other))\b", x.head, re.I)
                and re.search(_PERMIT, x.t[max(0, x.s - 120):x.s], re.I))) or not gave and (
            _UNTIL.match(x.tail) or re.match(r"application\b.*on hold", x.what, re.I)):
        return False
    if (re.match(r"[^.;\n]{0,20}\?\s*(?:A[.:] )?(?:no|none|never|not)\b", x.t[x.b:x.b + 60], re.I)
            or _REVERSED.search(x.t, x.s, x.b + 1500) or _OF_HEARING.match(x.tail)
            or _ELSEWHERE.search(x.head + x.what + x.tail)
            or _ASKED_FOR.search(x.head) or _MAYBE.search(x.head) or _OVER.match(x.tail) or _UNDONE.match(x.tail)):
        return False
    return True if _ITSELF.search(x.head) else None


def _amount(x: Mention) -> bool | None:
    """What an acre-foot is."""
    return False if re.match(r" (?:is|equals|means)\b", x.tail, re.I) and x.what[:3].lower() == "one" else None


def _supplier(x: Mention) -> bool | None:
    """Service that the supplier promises, or can give; not what the applicant is to show."""
    if re.search(r"\b(?:applicant|developer|may)\b(?!['’])[^.;,]*$|\b(?:well|pump) $", x.head, re.I) or re.search(
            r"\b(?:notice|forms)\b", x.what, re.I) or re.match(
            r" by [^.;]{0,30}\bwells?\b|[^.;\n]*\?(?!\W*yes)", x.t[x.b:x.b + 120], re.I):
        return False
    return None


def _spacing(x: Mention) -> bool | None:
    """A well that the rules do not bind; and a limit, which is told with a "not"."""
    if re.search(r"\b(?:exempt(?:ed)? from|repealed|change (?:in|to)) (?:[\w'’]+ ){0,2}$", x.head, re.I):
        return False
    if x.what[:4].lower() == "rate" and not re.search(rf"gallons|gpm|{_ACRE_FEET}", x.what + x.tail, re.I):
        return False
    if re.search(r"\d|mile", x.what) and not re.match(_ACRE_FEET, x.what, re.I):
        said = x.head + x.what + x.tail
        return not re.search(r"\bnot limited\b|\bdid not\b|\btests?\b|\bhydrants\b|\bdeep\b"
                             r"|\bdepth\b", said, re.I) and bool(re.search(
            r"\b(?:must|shall|may|has to|cannot|not?|to be|need|requir(?:es?|ed)|rules?|caps?|minimum|maximum"
            r"|limit(?:ed|s)?|holds|restrict(?:ed|s)|capped|allow\w*|permitted)\b",
            said, re.I))
    return None


# a suit that is on file, one that has ended, and one that has nothing to do with the land
_FILED = re.compile(r"\b(?:filed|brought|pending|on file|set for|trial|docket|in litigation|subject of|seeks|open"
                    r"|active|ongoing|styled|between|settled|dismissed|in court|yes)\b", re.I)
_CLOSED_CASE = re.compile(r"(?:[^.;]*?\.\s+(?:The (?:parties|case|suit|plaintiff)|It)\b)?"
                          rf"(?:(?!\b(?:not|never|until|before|if|open|be)\b){_LETTER}){{0,200}}?"
                          r"\b(?:settled|dismissed|nonsuited|closed|resolved|ended|tried)\b"
                          r"(?!: no\b|[^.;]*\b(?:appeal|pending))|\. (?:Released|Cancelled)\b", re.I)
_NOT_OF_LAND = re.compile(r"\b(?:another (?:county|city|state)|personal injury|accident|vehicle|vendors?|rates"
                          r"|protest|nothing to do with)\b", re.I)


def _suits(x: Mention) -> bool | None:
    """"The prevailing party in a lawsuit", "may file a lawsuit"; a suit that is settled, or is over something else."""
    if re.search(r"\b(?:condemnation|prevailing party in|insured in|used?\b[^.;]{0,40}\bin|by|(?:may|shall) "
                 r"(?:file|bring)[\w ,]{0,40}) (?:an? )?$", x.head, re.I):
        return False
    after = x.t[x.b:x.b + 300]
    if re.search("commissioners", x.what, re.I) or _CLOSED_CASE.match(after) or _NOT_OF_LAND.search(
            x.head + after.split("\n")[0]) or (
            re.search(r"(?<!not )(?<!yet )\b(?:settled|dismissed|nonsuited) (?:\w+ )?$", x.head, re.I)):
        return False
    if re.match("not", x.what, re.I):
        return True
    return False if re.match(r"legal|litigation|suits?\b|original|boundary", x.what, re.I) and not (
        _FILED.search(x.head + x.what + after.split("\n")[0][:150])) else None


# the appraiser's own figure, and a figure of another kind
_VALUED = re.compile(r"\b(?:values?|valued|worth|appraised|would sell|conclu\w+|reconciled|part taken|remainder"
                     r"|compensation)\b", re.I)
_OTHER_SUM = re.compile(r"\b(?:appraisal district|assessed|tax\w*|sold|closed|under contract|prices?|asking|costs?"
                        r"|prior|previous|average|insured|fee(?! simple)|owner believes|by the county)\b", re.I)


def _valued(x: Mention) -> bool:
    """A figure that is the appraiser's conclusion, and not a sale's, the tax roll's or the contract's."""
    said = x.head + x.what + x.tail
    return bool(_VALUED.search(said)) and not _OTHER_SUM.search(said)


def _given(x: Mention) -> bool:
    """Whether what counts in the buyer's favour is given."""
    figure = x.key in ("afy", "capacity")
    if x.key == "in_service" and re.search(r"\b(?:until|before)\b", x.what, re.I) and (
            not re.search(r"\bno\s+$", x.head, re.I) or re.match(r" can be (?:promised|guaranteed"
                                                                 r"|given)\b", x.tail, re.I)):
        return True                                          # "not in service until 2030"
    if figure and re.search(r"\b(?:excess of|above|over|(?:more|greater) than|beyond|exceed\w*)\s*$", x.head, re.I):
        # "production above 1,200 acre-feet is not allowed"; but not "a study is required for any load above 75 MW"
        return bool(re.search(rf"\b(?:{NOT}|no)\b", x.head + x.tail, re.I)) or not re.search(
            r"\b(?:loads?|customers?|projects?|requests?|demands?|facilit\w+)\s+(?:\w+\s+){1,3}$", x.head, re.I)
    if x.key == "capacity" and re.match(r" (?:or (?:more|greater|larger|above)"
                                        r"|and (?:above|over|larger|greater))\b", x.tail, re.I) and (
            re.search(r"\b(?:loads?|customers?|projects?|requests?|demands?|facilit\w+)\b"
                      r"(?: \w+){0,5} $", x.head, re.I)):
        return False                                         # "loads of 75 MW or more require a study"
    if x.key == "by_right" and re.search(r"\b(?:whether|if|unclear)\b[^.;,]{0,60}$", x.head, re.I):
        return False
    if x.key == "surface_waiver" and (ENDED.match(x.tail) or re.search(r"\bsilent (?:as to|on|about)\s+"
                                                                        r"(?:\w+\s+)?$", x.head, re.I)):
        return False
    after = _NOT_GIVEN if figure else _REFUSED_AFTER
    return not (_REFUSED.search(x.head[-160:]) or after.match(x.tail) or denied(x.t, x.a, x.b))

def _ticked(x: Mention) -> bool | None:
    """Of a form's box that is not ticked, only a study that is done tells: "[ ] Study deposit paid"."""
    return x.key == "study" and bool(_DONE.match(x.tail)) if BOX.search(x.head) else None


RULES: list[tuple[str, str, str, str, str]] = [                 # paper, key, label, severity, pattern
    ("utility", "refused", "capacity refused or not available", "blocking",
     rf"\b({_CANNOT} (serv(e|ing)(?! as\b)|be served|help|assist|(carry|support|accommodate|provide|supply|do) it"
     rf"|{_SERVE}{_FOR_IT})"
     r"|(request|application|project) [^.;\n]{0,20}(cannot|will not) (go forward|proceed)"
     r"|returned without (action|review)"
     rf"|not to (serve|(supply|extend|offer|approve|(proceed|go forward) with){_FOR_IT})|{_SHUT}"
     r"|(can(not| not|['’]t)|could not|will not) be (\w+ly )?"
     r"(served|accommodated|supplied|supported|met|provided|offered|approved|granted|accepted|connected|added)"
     rf"|decline[sd]? to serve|{_GAVE_NOT}|(not|no longer|un) ?available|(connecting|serving|service){_THEN}"
     r"not (possible|feasible)"
     r"|(no|insufficient|inadequate|not (enough|sufficient|adequate)|not have|(do|does)n['’]t have|lacks?)"
     rf"( {_MORE}){{0,4}}? ({_CAPACITY}|capability to serve)"
     r"|(insufficient|not enough) (transmission|power)|no such (amount|load)"
     r"|no (part|portion) of [^.;\n]{0,30} can be"
     rf"|{_CANNOT} (enter into|sign|agree)\b[^.;\n]{{0,40}} to serve"
     rf"|clos(e|ing|ed) (the|your) (request|application|file)"
     r"|none (of [\w ]{3,30} )?(is|are) (workable|feasible|possible|practical)"
     r"|closed to (new|further) [\w ]{0,20}(loads?|requests)|no (headroom|room for ([\w-]+ )?load)"
     r"|(no ([\w-]+ ){0,2}(load|service)|none of the [\w ]{3,30}) (can|will)"
     r"|no (additional|further|new|more) loads? may|can \w+ no (additional|further|new|more) ([\w-]+ )?loads?"
     rf"|we are (full|at capacity)|(capacity|capability|transmission|(?:sub)?stations?|transformers?|feeders?|lines?"
     rf"|loops?|circuits?|systems?){_THEN}"
     r"(fully (subscribed|committed|allocated|loaded)|overloaded|insufficient|inadequate"
     r"|not (enough|sufficient|adequate)|at capacity|loaded to (its|their)|reached (its|their) ([\w-]+ )?limit"
     r"|exhausted|maxed out|spoken for|(committed|promised|allocated|reserved|under contract) (to|for) "
     r"(others?|another|earlier|[\w ]{3,40} (before|ahead of) you)|(is|are) full(?! of))"
     rf"|((load|demand|project|request){_THEN}(exceeds|beyond|(great|larg)er than|times what)"
     rf"|more ([\w-]+ )?than)\b[^.;\n]{{0,50}}?"
     r" (capacity|capability|can (supply|carry|support|handle))|too (large|big|great|much) for (the|our)"
     r"|nothing (left|available|for you|to offer)|(prohibited|barred|precluded) [^.;\n]{0,20}from serving"
     r"|not (allowed|permitted|certificated) (us )?to serve|not eligible for [\w ]{0,20}service"
     rf"|({_CAPACITY}|(service|power) available|able to serve|be added|can [^\n?]{{3,40}} serve)[^\n?:.]{{0,50}}"
     r"(:|\?|\.{3}| is)[\s.]*((A|answer|response)[.:] )?(none|no|(?-i:N)|zero|0|not (now|at this time))( MW)?"
     r"(?=[.,;]| available| at this time|\n|$))\b"),
    ("utility", "capacity", "capacity stated in megawatts", "good",
     rf"\b((?!0+ )\d{{1,4}}(\.\d+)?\)?[\s-]?|{_NUMBER} )(MW|megawatts?|MVA)\b"
     r"|\b(MW|megawatts)\)?[^\n.;\d]{0,60}(\d )? ?\b\d{2,3}\b"
     r"|\(MW\)[^.;]{0,150}?\s\d{2,3}(?=\n|$| [\d-])"),
    ("utility", "in_service", "an in-service date stated", "good",
     rf"\b({_ON}[^.;]{{0,60}}?\b{_WHEN}|{_WHEN}[^.;\n]{{0,60}}?\b({_ON}|construction of|to (complete|build) the)"
     rf"|MW( (?!(?:{VERBS}|in)\b)[^\s.;]+){{0,6}}? (?-i:[A-Z][a-z]{{2,8}}) 20\d\d"
     rf"|(served?|service|supply|provide|MW)\b[^.;\n]{{0,60}} (by|begin(s|ning)|starting|from) [^.;\n]{{0,20}}20\d\d"
     rf"|\d+\)? (months|weeks) (from|after|of) [^.;\n]{{0,40}}(agreement|signing|execution|sign)"
     rf"|(agreement|sign(ed|s)?|signing)\b[^.;\n]{{0,40}}, (allow|expect|plan on) (\w+ )?"
     rf"({_NUMBER}|\d+)[\w -]{{0,20}} (months|weeks))\b"),
    ("utility", "study", "a study or deposit required first", "minor",
     r"\b((system impact|facilities|load|interconnection|engineering|feasibility|stability|load flow|short[- ]circuit"
     r"|screening) (stud(y|ies)|analys[ei]s|cases|review)|study (deposit|agreement|process)|studied|be modell?ed"
     r"|stud(y|ies)|analysis|deposits?)\b"),
    ("water", "denied", "a permit denied or a moratorium", "blocking",
     rf"\b({_GAVE_NOT}(?! no\b)|moratori(?:um|ums|a)|suspended(?! solids)|cannot be permitted"
     rf"|close[sd]? (its system )?to new {_PERMIT}|new {_PERMIT} (is|are) closed"
     r"|no new permits(?! ([\w ]{0,25}? )?(needed|required|necessary|requested|denied))"
     r"|(not (allow|permit)|forbids?) (us|it|the [\w-]+) to (add|connect|issue|set)"
     rf"|{_CANNOT} (issue|grant|approve)|(order|notice) of denial|voted to deny|{_SHUT})\b(?! in \d+: 0)"),
    ("water", "will_serve", "a will-serve commitment", "good",
     r"\b(will[- ]serve\b(?! (as|to)\b)|service commitment"
     r"|(will|shall|can|(would|will|shall) be (glad|pleased) to"
     r"|(agree[sd]?|commit(s|ted)?|commitment|intends|ready|willing|able|prepared|position|voted [^.;\n]{0,60}?) to) "
     r"(serv(e|ing)(?! (as|to|for)\b)|(provide|supply|furnish|deliver|extend|sell) ([\w,-]+ ){0,7}?"
     r"(water(?! (level|quality|line|sample|meter|tank))|service|tract|property|project|demand|connections|gallons)"
     r"|(meet|take care of) ([\w'’-]+ ){0,3}(demand|needs))\b"
     r"|(tract|property|project|site|water|service)\b[^.;\n]{0,60}? (will|shall|can) be "
     r"(served|supplied|furnished|provided|made available)\b|water (and sewer )?service (is|are) available"
     r"|guarantees? service"
     rf"|approved,? ({_MORE} ){{0,5}}?(request for )?(service|water supply)"
     rf"|request for [\w ]{{0,20}}service (has been|was|is) approved"
     r"|entitled to ([\w-]+ )?service|service approved|(capacity|connections|gallons)\b[^.;\n]{0,60} "
     r"(reserved|set aside|allocated) for (the|your) (tract|project|property)"
     r"|(commits|reserves|allocates|sets? aside) [^.;\n]{0,40}"
     r"(capacity|connections|gallons|water|acre-feet)\b[^.;\n]{0,20} (to|for) (the|your) (tract|project|property)"
     r"|confirm[^.;\n]{0,40} (willingness|ability) to (serve|provide|supply|furnish|deliver)"
     r"|room for (you|your|the (tract|project))|(let you|you may) (connect|(tie|hook|tap) (on|in|up))"
     r"|to serve\b[^.;\n]{0,60} (will|(intends?|commits|agrees|ready|willing|prepared) to) do so"
     r"|(water|gallons)\b[^.;\n]{0,60} can (provide|supply|meet) it|will\b[^\n?:]{0,40} serve[^\n?:]{0,40}[?:]\s*yes"
     r"|service (to|available)\b[^\n?:]{0,40}[?:]\s*(yes|approved))"),
    ("water", "afy", "acre-feet stated", "good",
     rf"\b(\d[\d,]*(\.\d+)?\)?( million)?|{_NUMBER}( an?)?)[ -]?({_ACRE_FEET})\b"
     rf"|\b({_ACRE_FEET})(, 20\d\d)?\)?[^\n.;\d]{{0,40}}(:|\n|\.{{3,}})[^\n;]{{0,20}}?\b\d{{2,3}}\b"),
    ("water", "spacing", "a spacing or production limit", "minor",
     r"\b(spacing (rules?|requirements?|between)|set back \d[\d,]* (feet|ft)|(cap|limit)s? on (production|pumping)"
     r"|minimum (distance|spacing)|setbacks?|separation of|production (limits?|cap)|per[- ]acre (limit|allocation)"
     r"|allowable production"
     rf"|(wells?|drill\w*)\b{_WITHIN} ((at least|not less than|closer than|nearer than|within) "
     rf"(\d[\d,]* (feet|ft)|([\w-]+ ){{1,3}}miles?)"
     r"|\d[\d,]* (feet|ft) (off|from)|spaced)\b|(limit|hold|restrict)s? ([\w-]+ ){0,6}(to|at) \d[\d,]* "
     r"(gallons|gpm|acre-feet)|caps? ([\w-]+ )?(production|pumping|withdrawals)"
     r"|rules?( [\d.]+)? (calls? for|requires?) [^.;\n]{0,30}\d[\d,]+ (feet|ft)|(allotted|allocated) to each acre"
     r"|pump(ing|ed)\b[^.;\n]{0,40} (is|are) (capped|restricted)"
     r"|more than [^.;\n]{0,30} be (produced|pumped|withdrawn)"
     r"|\d[\d,]* feet (apart|between|[^.;\n]{0,30}between ([\w-]+ )?wells)"
     r"|one ([\w-]+ )?well [\w ]{0,20}(each|per) \d+ acres|minimum tract size"
     rf"|(production|pump(ing|ed)?|withdrawals?|withdraw|produce|rate)\b{_WITHIN}"
     r" (exceed|in excess of|(limited|restricted) to|capped at|(more|greater) than|over)\b[^.;\n]{0,40}\d"
     r"|maximum ([\w-]+ ){0,3}(production|rate)\b[^.;\n]{0,30}\d"
     rf"|({_ACRE_FEET}|per minute) (per|for each)( of the \d+)? (surface )?acres?)\b"),
    ("zoning", "rezoning", "a rezoning required", "material",
     rf"\b({_ZONE}{_THEN}(required(?! to)|necessary|needed|(to|must) be (approved|created|granted|filed)"
     rf"|the (first|next) step)|(requires?|needs?( to)?|must|ha(s|ve) to|only (after|if)|apply for|calls? for"
     rf"|first step is) (?!no\b)([\w-]+ ){{0,5}}?{_ZONE}|(needed|required)\b[^.;:\n]{{0,40}}: "
     rf"([\w-]+ ){{0,5}}?{_ZONE}|only way {_WITHIN}{_ZONE}|has no place in|falls outside"
     r"|\w+n['’]t (permitted|allowed|allow|permit|on the [\w-]+ list)"
     r"|not (an? |be |(among|one of) the )?(uses? )?(permitted|allowed|authorized)( use)?|required zoning: \S+"
     r"|not among the uses|not (allow|permit|(provide|make provision) for|list(?= data| your| such))"
     r"|not (an? )?listed(?! as an? prohibited)|prohibited uses?|prohibit(ed|s)|inconsistent with"
     r"|not (conform (to|with)|fit in)|cannot be approved|need to be zoned"
     r"|zoning (would |will )?(needs?|has|have|must) (to )?be changed"
     rf"|(permitted|allowed|(permits?|allows?) ([\w-]+ ){{0,3}}?{_USE})[^\n?:.]{{0,40}}(\?|:|\.{{3}})[\s.]*no(?! \w)"
     r"|(permitted|allowed) [^.;\n]{0,20}only in the|(confined|limited|restricted) to the [\w ,-]{1,20} districts?"
     r"|first (permitted|allowed) in the"
     rf"|districts only|under [\w ,-]{{1,20}} only|(rezon(e|ing)|zon(e|ing) change|change the zoning)\b"
     rf"((?!\bis\b)[^.;\n]){{0,80}}? for (an?|the) ([\w-]+ )?{_USE})\b"),
    ("zoning", "sup", "a specific use permit", "minor",
     r"\b((specific|special|conditional)[- ]use (permits?|approval)|(?-i:SUP|CUP)(?!-\d)"
     r"|special (permits?|permission)|use permits?|approval of an? (specific|special) use|conditional use)\b"),
    ("zoning", "by_right", "permitted by right", "good",
     r"\b((permitted|allowed) (use )?(by right|outright)|(?<== )permitted|(by|as( a matter)? of)[ -]right"
     r"|(permitted|allowed) (principal )?uses?"
     rf"|{_USE}[^.;\n]{{0,40}}? (is|are) (already )?(permitted|allowed)( (in|under|on)|(?=[.,;]))"
     rf"|(permits?|allows?) [\w ]{{0,40}} outright|(permits|allows|names|lists) [^.;\n]{{0,60}} as an?"
     rf" [\w ]{{0,20}}use|among the (uses )?(permitted|allowed)"
     rf"|(permitted|allowed)[^\n?:.]{{0,40}}(\?|:|\.{{3}})[ .]*yes"
     rf"|({_USE}|status)[^\n.;:]{{0,30}}: (P \()?(permitted|allowed)"
     rf"|((?-i:PD)|district|zoning|ordinance|code)\b[^.;\n]{{0,60}}? (permits|allows) [\"“]?(?!no\b|for\b)"
     rf"([\w-]+ ){{0,3}}?{_USE}|nothing in [^.;\n]{{0,40}} (prevents|prohibits|restricts) [^.;\n]{{0,30}}{_USE}"
     rf"|without (any )?(zoning|rezoning)|{_USE}((?!n[o'’]t\b)[^.;\n]){{0,50}}? without (a |any |further )?"
     rf"(action|approval|hearing)|{_USE}{_THEN}((needs?|requires?) no (special|discretionary|zoning) "
     rf"(approval|permit)))\b"),
    ("zoning", "moratorium", "a moratorium", "blocking",
     rf"\b(moratori(um|ums|a)|interim ordinance|suspension of ([\w-]+ ){{0,4}}?{_PERMIT}"
     rf"|(freeze|ban|halt|pause|hold) (on|to) [^.;\n]{{0,30}}{_USE}|{_SHUT})\b"),
    ("appraisal", "value", "a value stated", "good",
     r"\$\s?\d[\d,]{4,}|\$ ?\d[\d.]* million\b|\b(million|thousand)\b[\w ,-]{0,60}? dollars\b"),
    ("*", "lis_pendens", "a lis pendens or litigation", "blocking",
     r"\b(lis pendens|(open|pending) (action|case)|plaintiffs? in"
     r"|cause no\.? [\w-]+,? (in which|wherein) [^.;\n]{0,60} (claims|seeks|asserts|asks)|(is|being) litigated"
     r"|legal action|set for trial|trial (is )?set|lawsuits?|litigation|suits?|original petition|sued|suing"
     r"|trespass to try title|taken \w+ to court|(gone|went) to court|(contested|challenged) in"
     r"|ask(s|ed)? (a|the) court to (declare|order|set aside|cancel|divide)"
     r"|(brought|filed) an action [^.;\n]{0,60}(title|owner\w*|boundary|land|tract|property)"
     r"|(boundary|title|partition) (case|action)|in court over|not (yet )?been tried|has been appealed"
     r"|(?<!took )action (([\w ]{0,40} )?to (quiet|recover|cancel|rescind|set aside|partition"
     r"|establish an? (easement|right))|in the [\w ]{0,30}court)"
     r"|(dispute|case|matter|claim)\b[^.;\n]{0,60} (before|in) the [\w ]{0,30}court"
     r"|(ownership|title|deed)\b[^.;\n]{0,40} (before the|in) court|case against the (seller|owner)"
     r"|pendency of (an|the) (action|suit)|now before the [\w ]{0,30}court"
     r"|(sign|signed|issued|entered|granted) an? ([\w-]+ )?(restraining order|injunction)"
     r"|petitioned the [\w ]{0,20}court)\b"),
    ("*", "condemnation", "condemnation or eminent domain", "material",
     r"\b(condemnation(,? (or |and |by )?eminent domain)?|eminent domain|condemn(s|ing)?|(being|to be) condemned"
     r"|petition to acquire|authorized the taking|(offer|compensation|award)\b[^.;\n]{0,30} for the taking"
     r"|taking ((by|for) the|of (?!samples)([\w.,-]+ ){0,5}?(acres?|strip|parcels?))|(special|award of) commissioners"
     r"|commissioners['’] award(?! of)|three commissioners to"
     r"|(land|tract|acres?|strips?|frontage)\b[\w ]{0,20} be taken (for|by)"
     r"|(will|to|is) tak(e|ing) (?!samples|over|bids)([\w.,-]+ ){0,4}?(acres?|strip|slice|frontage|corner|feet))\b"),
]
# what is asked of a mention, by its rule: True or False, or None where another is to answer
ASKED = {"*": (_ticked,), "refused": (_refused,), "capacity": (_figure, _given), "in_service": (_dated, _given),
         "study": (_study,), "denied": (_turned_down, _moratorium), "will_serve": (wanted, _supplier, _given),
         "afy": (_amount, _given), "spacing": (_spacing,), "rezoning": (_rezoned,), "sup": (_permit,),
         "by_right": (_by_right, _given), "moratorium": (_moratorium,), "value": (_valued, _given),
         "lis_pendens": (ended, _suits), "condemnation": (_taking,)}
