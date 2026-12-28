"""Phase I reports: the rules that find what they tell, and what tells a finding from a mention (diligence.py)."""
import functools

import paper_patterns as re
from denials import (DENIER, NO, NONE, NOT, PLACED, REGISTER, SCOPE, THE, VERBS, alone, bounds, denied, heading,
    leads)
from paper_mentions import Mention, ended, given, is_so, suits, taking, wanted

# A Phase I speaks of tanks, waste and wells in common words: the rules take the word, and _tank, _waste and _well look
# round it for what makes it a tank of fuel, waste that was dumped, a well for oil or gas
_UST = (r"(?-i:[UA]ST[sS]?|L?PST)|(?:(?:(?:leaking|registered|buried|petroleum|fuel|gasoline|diesel"
        r"|(?:heating|used|waste|crude) oil|(?:under|above[- ]?)ground) ){1,4}"
        r"|(?<!stock )(?<!water )(?<!septic )(?<!propane ))(?:storage )?tanks?"
        r"(?! (?:batter|truck|car\b|trailer|dam\b)|-)|(?:fuel|gasoline|diesel) storage(?! tank)"
        r"|(?:under|above)ground storage(?= (?:for|of) (?:fuel|gasoline|diesel))")
_TRASH = (r"(?:trash|garbage|refuse|rubbish|junk|(?<!(?:woody|flood|storm) )debris|rubble"
          r"|broken (?:concrete|asphalt|brick)|(?<!hazardous )waste(?![ -](?:rock|water|oil|management)))")
_THINGS = (r"(?:tires|shingles|appliances|refrigerators|mattresses|furniture|carpet|drums|(?<!trash )cans|bottles"
           r"|slag|fly ash|(?:spent|foundry) sand|(?<!tank )batteries|car bod(?:y|ies))")
_SCRAP = r"(?:metal|scrap(?: iron)?|glass|ash(?:es)?|bricks?|tin|wire|lumber|roofing|plastic|paper|concrete|steel)"
_LANDFILL = (r"landfill(?:s|ed|ing)?|(?:sanitary|land) fills?|burial (?:pits?|trench(?:es)?|cells?)"
             rf"|dump(?:s|ed|ing)?(?: (?:sites?|areas?|grounds?|{_TRASH}))?(?! (?:truck|trailer|bed|station|valve))"
             rf"|(?:(?:{_TRASH} )?disposal|burn|{_TRASH}) (?:pits?|areas?|sites?|grounds?|trench(?:es)?|piles?|heaps?"
             r"|cells?|fields?|facilit(?:y|ies)|disposal)|ash (?:pits?|piles?|heaps?)"
             r"|un(?:authorized|permitted) (?:\w+ )?sites?|bur(?:y|ied|ying) (?:the|an?|his|their) "
             r"(?:demolished|(?:[\w-]+ ){0,2}(?:house|barn|building|cars?|trucks?|machinery))"
             r"|(?:(?:torn|knocked) down|broken up|demolished|bulldozed|razed)[, ]+(?:and |then ){0,2}"
             r"(?:buried|covered|pushed in(?:to)?)|(?:pushed|threw|thrown|tossed|dozed|shoved) "
             r"(?:(?!any)[\w,'’-]+ ){0,9}?(?:over|down|in(?:to)?) (?:[\w-]+ ){0,3}"
             r"(?:bank|gully|ravine|draw|creek|ditch|sinkhole|hole|pit|quarry)"
             r"|used (?:\w+ )?(?:to (?:dispose|get rid) of|for (?:the )?disposal)"
             r"(?! (?:\w+ )?(?:waste ?water|effluent|sewage))"
             rf"|{_TRASH}|{_THINGS}|{_SCRAP}(?:,? (?:and )?(?:[\w-]+ )?{_SCRAP}){{1,5}}")
_OILGAS = (r"(?:(?:oil|gas|plugged|abandoned|orphan|producing|injection|disposal|inactive|horizontal|shut[- ]in)"
           r"(?:,? (?:and|or))? ){0,4}(?<!water )(?<!monitor )(?<!monitoring )(?<!\bas )well(?:s|bores?)?"
           r"|plugged and abandoned|(?-i:P&A)|well ?heads?|dry holes?|(?:oil|gas) tests?|pump ?jacks?|pumping units?"
           r"|tank batter(?:y|ies)|flow ?lines?|heater[- ]treaters?"
           r"|(?:mud|slush|reserve|drilling|brine|saltwater|evaporation|unlined) pits?"
           r"|(?:drill(?:ing)?|rig|well) (?:pads?|sites?|locations?)"
           r"|(?<=drilled )(?:one|two|three|several|a couple(?: of)?|a(?= (?:dry |deep )?hole))"
           r"(?: (?:dry |deep )?holes?)?|plugged(?=,? (?:in |on )?\d)|saltwater disposal(?: wells?)?|(?-i:SWDs?)"
           r"|wildcats?(?= (?:was |were )?drilled)|42-\d{3}-\d{5}")
_ACM = (r"asbestos(?:[- ]containing (?:building )?materials?)?|lead(?:[- ]based|[- ]containing)? paint"
        r"|lead (?:\w+ ){0,3}(?:in|on) (?:the )?(?:\w+ )?paint|(?-i:P?ACM[sS]?|LBP)|transite(?: (?:siding|panels?))?"
        r"|chrysotile|amosite|paint\w* (?:[\w.'’-]+,? ){0,9}?lead")
_PHASE_1 = r"(?:phase (?:I|1|one)|ESA|report)"
# the name of a thing in the paper's own terms, its scope or its table of what was looked for
_TERM = re.compile(r"\b(?:the (?:terms?|word)|terms? (?:such as|like)|(?:is|are|as) defined|definitions?|means?"
                   r"|purpose|objectives?|goal|in accordance with|to (?:identify|evaluate|assess|determine|address)"
                   r"|identif(?:ying|ication)|for the presence|potential for|acronyms?|abbreviations?|E ?1527"
                   r"|user of this|practice|to (?:learn|find out))\b", re.I)
_DEFINED = re.compile(r"\s*(?:\(?C?H?RECs?\)\s*)?(?:(?:is|are)\s+(?:[\w-]+\s+){0,3}?"
                      r"(?:presence|releases?|conditions?|terms?|C?H?RECs?|recogni[sz]ed|those|any)\b"
                      r"|(?:is|are) [“\"]|means?\b|refers? to\b|(?:exists? )?(?:only )?(?:where|when)\b"
                      r"|(?:is not (?:the same|necessarily)|does not mean|would|may|requires?)\b"
                      r"|[:=—–-]\s*(?:\(\d\)\s*)?(?:the presence of"
                      r"|(?:an? )?(?:(?:(?:previous|past) )?release (?:of|or|cleaned|that has been)"
                      r"|(?:historical )?recogni[sz]ed|REC that))\b)", re.I)
# "a controlled recognized environmental condition refers to a REC that ...", "ASTM defines a REC as"
_OF_TERM = re.compile(r"\W*(?:[\d.]+\s+)?(?:an?\s+)?(?:(?:astm|the (?:standard|practice))\b[^.]*\bdefines?"
                      r"|(?:[“\"]?(?:controlled|historical)[”\"]?\s+)?"
                      r"(?:recogni[sz]ed environmental conditions?|C?H?RECs?)(?:\s*\(C?H?RECs?\))?"
                      r"\s*(?:is|are|means?|refers? to|(?:is [“\"]\w+[”\"] )?\((?!s\))|[:=—–-]))"
                      r"\s*(?:an?|the)?\s*$", re.I)
_TERMS = r"(?:(?:controlled|historical|recogni[sz]ed environmental conditions?|\(?C?H?RECs?\)?|and|or|,)\s*)*"
# all three by their names are what the standard knows, or a table's columns: "a REC, a CREC, or an HREC"
_EACH = re.compile(r"\bRECs?,? (?:an? )?CRECs?,? (?:and |or )?(?:an? )?HRECs?\b(?! were)")
_NO_COUNT = re.compile(r"(?:^|[,;(/&]|\band|^(?!.*REC)[\w ]+:) ?0 $")            # "2 RECs, 0 CRECs"
_COUNT_0 = re.compile(r"[ :=(–—-]+(?:0\b(?!\.)|zero\b|nil\b)", re.I)       # "RECs 0, CRECs 1"
# what an assessment looks for, weighs or has yet to say: "to identify RECs", "whether the shop is a"
_WEIGHED = re.compile(r"\b(?:identify(?:ing)?|regarding|with respect to|likelihood of|existence of|other than|include"
                      r"|ability to \w+|(?:opinions?|questions?(?: \w+){0,3}?) (?:about|on|of))\s+(?:any )?"
                      r"(?:C?H?RECs?,? (?:and |or )?)*$|\bwhether (?!or not)[^.;,]{0,120}\ban?\s+(?:\w+\s+)?$"
                      r"|\bwhen an?\s+$|^\W*the (?:practice|standard)\b[^.;]*\b(?:not|requires?)\b[^.;]*$"
                      r"|^\W*for an? $|^\W*under [^,.;]{3,40}, an? [^.;]*$|\bdefines?\b[^.;]*$"
                      rf"|\b(?:lists?|name|describe|report) (?:all|each|any) {_TERMS}$", re.I)
# "does not rise to the level of a REC", "has not identified a REC, a CREC or", "is not, in our opinion, a", "might be
# called a", "neither the shop nor the barn is a"
_NO_SUCH = re.compile(rf"\b(?:(?:rather than|instead of|dropped as|withdrawn as) (?:an? )?"
                      rf"|(?:{NOT}) (?:\w+ )?(?:rise|amount|qualif|meet|reach|call|class|consider|regard|treat|view"
                      rf"|deem"
                      r"|list|carr|flag|think|believe|support|agree)\w*"
                      r"(?: (?!(?:but|and|while|although)\b)[\w’'-]+)"
                      rf"{{0,16}} |(?:{NOT}) (?:\w+ )?be (?:an? )?|(?:{NOT}),[^.;:,]{{3,40}}, (?:\w+ ){{0,2}}"
                      rf"(?:an? )?|(?:{NOT}) (?=.*\bC?H?RECs?\b)(?:\w+ ){{1,3}}?{_TERMS}"
                      rf"|isn['’]t (?:the|this|that)\b[^.;]* an? "
                      r"|(?:would|could|might|may) (?:\w+ )?(?:have been|be|become) (?:\w+ )?(?:as )?(?:an? )?"
                      r"|(?:none|neither)\b(?:(?!\bbut\b)[^.;:])*\b(?:is|are|was|were|be|as) (?:an? )?)$", re.I)
# the same of all that was found: "nothing that would be classed as a REC", "no finding is a REC"
_HOLDS = r"(?:(?!\b(?:(?<!that )(?<!would )(?:is|was|are|were)|and|but|other than|except|doubt)\b)[^.;,:])"
_FOUND = r"(?:findings?|conditions?|matters?|items?|issues?|observations?)"
_NOTHING_LIKE = re.compile(rf"(?<!with )(?<!has )(?<!have )(?<!had )\b(?:nothing|no (?:\w+ )?{_FOUND}"
                           rf"|none of (?:the|these|our) (?:\w+ )?{_FOUND})\b{_HOLDS}{{0,80}}?"
                           r"\b(?:is|are|was|were|be|call|class|r[io]ses?|amounts?|constitutes?|represents?|qualif\w+"
                           rf"|meets?|report)\b{_HOLDS}{{0,50}}$|\bnothing\b[^.;]*\bleads? us to [^.;,]{{0,40}}$"
                           r"|\b(?<!is )(?<!are )(?<!was )not\b[^.;]*\b(?:(?:would|could) (?:be )?(?:call|class"
                           r"|consider|regard)|that (?:meets?|qualif))\w*\b[^.;]{0,40}$"
                           r"|\b(?:no|nothing)\b[^.;]*\bof the (?:kind|sort)\b[^.;]{0,40}$"
                           r"|\bnot (?:lead to|result in) any\b[^.;]{0,30}$", re.I)
_BY_OTHERS = re.compile(r"\b(?:previous|prior|earlier|[12]\d{3})\b[^.;]*(?:\.\s+It\b[^.;]*)?$", re.I)
_MENDED = re.compile(r"\b(?:no further action|(?:soil|drums|tanks?)\b[^.]{0,60}\b(?:was|were) removed"
                     r"|has since been|cleaned up)\b", re.I)
_BEARS = re.compile(r"\b(?:is|are|was|were|be|as|remains?|poses?|meets? the definition of|the)\s+"
                    r"(?:(?:also|therefore|thus|likewise)\s+)?(?:an?\s+)?$", re.I)
_CONDITIONS = re.compile(r"\b(?:revealed|identified|represents?|constitutes?|considered)\b", re.I)
_HIT = re.compile(r"\b(?:one|two|three|four|five|several|\d+|it|site|property|tract)\b[^.;\n]{0,60}?\b"
                  r"(?:is|are|was|were) (?:also )?(?:listed|identified|found|mapped|shown|located|registered)\b"
                  r"|\bthere (?:is|are|was|were) (?!no\b|none\b)\w+", re.I)


@functools.lru_cache(maxsize=2)
def _databases(t: str) -> int:
    """Where a radius map report comes to say what each database holds: the last part of a Phase I's papers."""
    at = t.upper().find("\nGOVERNMENT RECORDS SEARCHED")
    return at if at >= 0 else len(t)


@functools.lru_cache(maxsize=2)
def _unmapped(t: str) -> list[tuple[int, int]]:
    """Where a radius map report lists the databases that had nothing to map."""
    return [m.span() for m in re.finditer(r"DATABASES WITH NO MAPPED SITES[\s\S]{0,30000}?"
                                          r"(?=\n\W*(?:DATABASES WITH|SURROUNDING SITES|MAPPED SITES|UNMAPPABLE"
                                          r"|ORPHAN|EXECUTIVE SUMMARY)|$)", t)]


# an interview's question and what is answered: "Any fuel tanks? A. There was one", "RECs identified (Yes/No): No"
_ASKS = re.compile(r"\n?[^\n?.;]{0,120}(?:\?|\.(?= (?-i:Answer|Response))|(?=\((?:yes|y) ?/))\W*"
                   r"(?:(?-i:A|Answer|Response)[.:]\s+|(?:he|she|they|the \w+) (?:said|says|answered),? (?:that )?)?"
                   r"(?:\(?(?:yes|y)\b[\s_]*(?P<yes>(?<=_)x)?x?[\s_]*[/|]?\s*(?:no|n)\b[\s_]*"
                   r"(?P<no>x)?[\s_]*\)?:?\s*)?(?:(?:(?:to|as far as) [^.;,?]{3,30}|in the \w+|well|oh), )?", re.I)
_YES = re.compile(r"(?-i:Y)\b|(?:yes|yeah|sure|[1-9]|two|three|several|(?!n)\w+ (?:were|was|did|is|are|does)(?=,|$)"
                  r"|there(?:['’]s| (?:is|are|was|were))(?! no)|(?:only |just )?(?:the (?:[\w'’]+ ){0,3})?one"
                  r"|(?:people|folks) (?:throw|dump)\w*|(?:(?!(?:not|never|if|\w+n['’]t)\b)[\w'’]+ ){1,3}?"
                  r"(?:had|remember|recall|know of|took|pulled|dug|plugged|filled|removed|found|names?|lists?)"
                  r" (?:\w+ )?(?:them|it|both|one|two|some|an?))\b", re.I)
_NAYS = re.compile(r"(?-i:N)\b|(?:[\w'’]+ ){0,3}?(?:0|no|none|not|nothing|zero|\w+n['’]t)\b"
                   r"(?! (?:sure|known?|certain|recall|remember|say|tell)\b)", re.I)


def _reply(t: str, b: int) -> tuple[bool | None, str, bool]:
    """What is answered to the question that a thing, which ends at `b`, stands in; the answer's words; and whether it
    is a question that takes nothing for granted, which by itself tells nothing."""
    asks = _ASKS.match(t[b:b + 200])
    if not asks:
        return None, "", False
    answer = re.split(r"[.;\n]", t[b + asks.end():b + asks.end() + 160])[0]
    if asks["yes"] or asks["no"]:
        return bool(asks["yes"]), answer, True
    if _WHY.search(re.split(r"[.;?\n]", t[max(0, b - 200):b])[-1]):
        return None, answer, False
    return True if _YES.match(answer) else False if _NAYS.match(answer) else None, answer, "?" in asks[0]


# a question that takes the thing for granted: "When were the tanks removed?", "Why is the gin a REC?"
_WHY = re.compile(r"\b(?:when|where|how(?! many)|why|who|what (?:was|were|happened|does it|RECs)|which)\b", re.I)
# an abbreviation and its words, in a list of them: "AST, aboveground storage tank; ACM, …", "T = tank"
_SPELLED = re.compile(r"(?:^|[.;:,(\n]\s*|\band )[“\"]?((?-i:[A-Z][A-Z&/]{1,6}|[A-Z](?=\s*=)))s?[”\"]?\s*"
                      r"(?:[:=,(–—-]+|means)?\s*[“\"]?((?:[\w'&/-]+ ){0,6}?[\w'&/-]+)"
                      r"(?=[”\"]?\)?\s*(?:[.;\n]|$|,? (?:and )?(?-i:[A-Z][A-Z&/]+s?\b)))",
                      re.I)


def _spelled(x: Mention) -> bool | None:
    """An abbreviation that is spelled out, and what it stands for."""
    for m in _SPELLED.finditer(x.t, max(0, x.a - 60), x.b + 80):
        words = re.findall(r"(?!(?:and|of)\b)\b[a-z]\w*", m[2].lower())
        short, by, rest = m[1].lower(), iter(m[1].lower()), iter(m[2].lower())
        if m.start() <= x.a and x.b <= m.end() + 1 and all(w[0] in by for w in words[:2]) and all(
                c in rest for c in short if c.isalpha()):
            return False
    return None


# what is said of such conditions under their heading: that there are none, or nothing yet
_NONE_YET = re.compile(r"[^.;\n]*?\b(?:(?P<no>(?:^|(?:there (?:is|are|was|were)|has|have) )none"
                       r"|(?:identified|revealed|found) no\w*|not (?:indicate|reveal|identify|find|show) (?:any|such)"
                       r"|^no (?:such )?conditions?)\b|(?:will be|to be) (?:completed|determined|provided)"
                       r"|^this section)\b(?!.*\b(?:other than|except)\b)", re.I)


def _beneath(t: str, s: int, e: int) -> re.Match | None:
    """What the first sentence under a heading, t[s:e], says to the effect that there are none, or that it is not
    known."""
    return _NONE_YET.match(t[e:e + 300].lstrip(" .:\n")) if e - s < 200 and _TITLED.fullmatch(t[s:e]) else None


_N = r"N(?=\s*(?:$|[;,|]|[A-Z]))"                            # a form's "N", and no word that begins with it
# "RECs: to be determined", "REC: N", "a REC could exist", "a REC, but we disagree"
_NOT_YET = re.compile(rf"[ :=–—-]{{1,3}}(?:TBD|pending|see|to (?:be|follow))\b|\W{{1,3}}{_N}"
                      r"| when it\b| (?:could|may|might) (?:be present|exist)\b|,? had any\b"
                      r"|[^.;]{0,40}\bbut (?:we|I) (?:do not (?:think|believe|agree)|disagree)\b")


def _term(x: Mention) -> bool | None:
    """What "recognised environmental condition" means, or what the assessment was for."""
    head, tail = x.head[-300:], x.tail[:300]
    if _beneath(x.t, x.s, x.e):
        return False
    said, _, asked = _reply(x.t, x.b)
    if asked:
        return bool(said)
    means = _OF_TERM.match(x.head) or _DEFINED.match(tail) and re.fullmatch(
        r"\W*(?:[\d.]+\s+)?(?:an?)?\s*(?:[“\"]?(?:controlled|historical)[”\"]?\s*)?", x.head, re.I) or re.match(
        r" [–—-] (?:(?:past |likely )?release\b|REC that\b)", tail) or (
        re.search(r"\bC?H?REC [–—-] $", head) and tail[:6] == " that ")
    where = re.fullmatch(rf"{_TERMS}\(?", x.head, re.I) and re.match(
        rf"\W*{_TERMS} are (?:discussed|described|listed|presented|summarized) in\b", tail, re.I)
    named_so = _TERM.search(head + " " + tail[:60])
    more = re.search(r"\b(?:additional|other|further)\s+$", head, re.I) and re.match(
        r" (?:could|may|might)\b", tail, re.I)
    if means or where or more or named_so and not _CONDITIONS.search(head) and not _BEARS.search(head):
        return False
    if (_WEIGHED.search(head) or _NO_SUCH.search(head) or _NOTHING_LIKE.search(head) or _COUNT_0.match(tail)
            or _NO_COUNT.search(head) or _EACH.search(head[-20:] + x.what + tail[:40]) or _NOT_YET.match(tail)
            or re.search(r"\b(?:former|was an?) $", head) and re.match(r"[^.;]{0,60}\b(?:now|no longer)\b", tail)
            or re.search(rf"\b{re.escape(x.what)} (?:classification|finding|status)[^.;]{{0,30}}"
                         r"\b(?:withdrawn|removed|changed)\b", x.t[x.a:x.b + 400], re.I)):
        return False
    if re.search(r"\b(?:absence|lack) of [^.;]*\b(?:represents?|constitutes?|makes?|considered) (?:[\w-]+ ){0,6}$",
                 head):
        return True                                          # "the lack of any closure report represents a REC"
    # another report's, and what became of it: "named one REC, ... The soil was removed"
    before = x.t[max(0, x.t.rfind("\n", 0, x.s) + 1, x.a - 500):x.a]
    return False if _BY_OTHERS.search(before) and _MENDED.search(x.t[x.b:x.b + 500]) else None


_TRACT = r"\b(?:the|this) (?:subject )?(?:property|tract|site)\b"


def _database(x: Mention) -> bool | None:
    """A register's name: "the UST database was reviewed", "the inventory of closed landfills has no entry"."""
    if re.search(r"\b(?:database|inventory|list|registry|index|map) of (?:(?!the\b)[\w-]+ ){0,3}$",
                 x.head, re.I) and re.match(r"[^.;]{0,60}\b(?:(?:was|is) (?:\w+ )?"
                                            r"(?:checked|searched|reviewed|consulted|kept|maintained)"
                                            r"|(?:shows?|has|lists?) none?)\b", x.tail, re.I):
        return False
    if re.match(r"(?:/\w+)?\)?(?: \([^)]{2,20}\))?(?:,?\s+(?:(?:and|or|and/or)\s+)?(?-i:[A-Z]{2,5})s?)*\s+"
                r"(?:databases?|lists?(?! (?:an?|one|two|\d+)\b)|inventor(?:y|ies)|registr(?:y|ies)|program|finder)\b"
                r"(?![^.;]*\s(?:yes|[1-9]\d?)\s*$| (?:shows?|lists?|includes?|has) (?!no\b)[^.;]*?"
                rf"\b(?:on|within|beside) {_TRACT})", x.tail, re.I) and (
            not re.search(r"(?<!not )\b(?:listed|identified|included|registered|appears?)\s+(?:on|in)\s+(?:the\s+)?"
                          r"(?:\w+\s+){0,2}$", x.head, re.I)):
        return False
    return None


def _register(x: Mention) -> bool | None:
    """A register's own account of what it lists; what was looked for, and not said to be found."""
    t, s, e = x.t, x.s, x.e
    if x.a > _databases(t) or any(a <= x.a < b for a, b in _unmapped(t)):
        return False
    if REGISTER.search(t[s:e]) and not (
            PLACED.search(t[s:e]) or THE.search(x.head) or _HIT.search(t[e:e + 300].split("\n")[0])):
        return False
    if (re.search(r"\b(?:(?:reviewed|searched|inspected|examined|checked) for"
                  r"|to (?:identify|evaluate|assess|determine"
                  r"|locate))\b[^;]*$", x.head, re.I) and not THE.search(x.head)
            and not re.search(r"\b(?:found|observed|identified|located|shown?)\b", x.tail, re.I)):
        return False
    return None


# what is said of asbestos where none is told: a survey for it, a ban, what was taken out
_NOT_LEFT = re.compile(r"(?: (?:and|or) (?:lead[\w -]{0,12}|mold|asbestos))?,? "
                       r"(?:survey|sampl|inspect|test|notif|disclos|dispos)\w*\b"
                       r"(?![^.;]*\b(?:found|identified|confirmed|reported|detected|(?<!none )positive)\b(?! none))"
                       r"|[^.;]{0,30}\b(?:no longer used|had ended|left out|means|(?:went|hauled|sent) to)\b"
                       r"|(?![^.;]*(?<!none )\b(?:remain|still|left in))(?:(?!\b(?:no|not|never)\b)[^.;]){0,60}?\b"
                       r"(?:was|were|been) (?:\w+ )?(?:banned|phased out|removed|abated|taken out"
                       r"|disposed of)\b", re.I)
_SHOWN = re.compile(r"\b(?:contain\w*|positive|present|presumed|assumed|suspect\w*|detected|identified|found|observed"
                    r"|friable|remains?)\b(?=\W+\w)", re.I)


def _asbestos(x: Mention) -> bool | None:
    """Outside the assessment's scope, as it mostly is, and not told as seen; or not sampled."""
    if re.search(rf"\b(?:{NO}|{NOT})\b[^.;]*\b(?:(?:sampl|test|survey|analy[sz]|assess|evaluat|inspect|check)\w*"
                 rf"(?: [\w ]{{0,30}})? (?:for|of)|suspected of containing)\s+(?:\w+\s+){{0,2}}$", x.head, re.I):
        return False
    if not re.search(r"\w", x.head + x.tail) and re.match(            # "Asbestos", and under it "Not sampled."
            r"[\W\d]*(?:(?:was|were|is|are) )?not (?:sampled|assessed|surveyed|tested|evaluated|included)\b",
            x.t[x.b:x.b + 60], re.I):
        return False
    if (_NOT_LEFT.match(x.tail) or re.match(r"\W+(?:it|both|all|they) (?:was|were|ha\w+ been) (?:\w+ )?(?:removed"
                                            r"|taken out|abated)\b", x.t[x.e:x.e + 90], re.I)
            or re.search(r"\b(?:excludes? [^.;]*|(?:removed|abated|(?<!be )cleared of) (?:(?:all|the|its) )*"
                         r"|less likely to \w+ |no [^.;]*(?:with respect to|regarding|due to|to (?:be|contain)) )$",
                         x.head, re.I)):
        return False
    if re.search(r"\b(?:survey|sampl|test|analy[sz]|inspect|check|screen)\w* for "
                 r"(?:the presence of )?$", x.head, re.I):
        said = re.search(r"\b(?:(?P<no>no(?:ne|thing|t)?) (?:\w+ ){0,3}?)?"
                         r"(?:found|detected|positive|percent|contain\w*)\b|%", x.t[x.b:x.b + 250], re.I)
        if not said or said["no"]:
            return False
    if re.fullmatch(r"(?:[\W\d]|(?-i:[A-Z]{2,}\b))*", x.head) and re.match(r"[\w ,/()-]{0,50}: ", x.tail):
        # "Asbestos: The house dates from 1990. No suspect tile ..."
        under = x.t[x.b:x.b + 500].split("\n")[0]
        no = re.compile(rf"{DENIER.pattern}|\bnone\b", re.I)
        if no.search(under) and not any(_SHOWN.search(no.split(y)[0]) for y in under.split(". ")):
            return False
    if (SCOPE.search(x.head + " " + x.tail) or leads(x.t, x.a, x.s, x.e, SCOPE)) and not re.search(
            r"\b(?:observed|found|identified|detected|contains?|presumed|suspect|present|left in place|siding|tiles?"
            r"|insulation|abatement)\b", x.head[-60:] + x.what + x.tail[:60], re.I):
        return False
    return None


_CODED = re.compile(r"(?<!\S)(?-i:N (?:[A-Z][^.:;]*)?)$")


def _answered(x: Mention) -> bool | None:
    """What a form or an interview answers, by a letter or in words. A question by itself tells nothing."""
    rows = re.match(r"\?((?:\n[^\n]{8,120}\b(?:yes|no)\b[^\n]{0,20}){1,40})", x.t[x.b:x.b + 2000], re.I)
    if rows:                                                 # the last column, "Asbestos?", of a table
        return bool(re.search(r"\byes\b(?!.*\bno\b)", rows[1], re.I))
    said, answer, asked = _reply(x.t, x.b)
    if answer or asked:
        sort = {"ust": _tank, "oilgas": _well}.get(x.key, lambda _: None)
        if THE.search(x.head) and re.match(r" (?:\w+ )?(?:removed|tested|plugged|registered|closed)\b", x.tail):
            return sort(x) is not False                      # "Were the tanks removed? No, they are still there."
        if said:
            return not (_far(answer) or sort(x) is False
                        or re.search(r"\b(?:stock|water|septic|propane)\b", answer, re.I)
                        or x.key in ("acm", "landfill")
                        and re.search(r"\b(?:taken out|removed|abated|hauled)\b", answer, re.I))
        return False if said is False or asked else None
    if (re.match(rf" ?[:=–-] ?{_N}", x.tail) or len(x.tail) < 120 and re.fullmatch(
            r"(?!.*(?-i:\bY(?:es)?\b))[^.:;?]{0,60}\s(?:(?-i:N[oO]?)|[–—-])(?: \([^)]*\)| \|)?", x.tail, re.I)
            or re.match(r"[\w ,/()&-]{0,50}: (?:none|nothing|unknown|not?\b)", x.tail, re.I) and re.fullmatch(
                r"\W*(?:[a-z/()-]+(?: [a-z/()-]+){0,3}, )*(?:[a-z-]+ ){0,2}", x.head, re.I)
            or _CODED.search(x.head[-200:]) and re.search(r"(?-i:\bN) ?[=:–-] ?no", x.t, re.I)):
        return False
    return None


# a heading: a section's number and a few words, or words that all begin with a capital
_TITLED = re.compile(r"\W*(?:\d{1,2}(?:\.\d{1,2}){1,3}\.?\s+[^.;:\n]{3,90}"
                     r"|(?-i:(?:[A-Z(&/–-][\w/&,'’()–-]*|[a-z]{1,3})(?:\s+|$)){1,8})")


def _titled(x: Mention) -> bool | None:
    """A heading over a paragraph tells nothing by itself: the paragraph does. Nor does a table's column title."""
    said = x.t[x.s:x.e]
    if len(said) > 300:
        return None
    if re.search(r"\b(?:Map ID|Distance)\b", said) and not re.search(rf"\d|\b(?:{VERBS})\b", said):
        return False
    if not _TITLED.fullmatch(said) or said.isupper() and re.search(rf"\b(?:{VERBS})\b", said, re.I):
        return None                                          # ("TWO USTS WERE OBSERVED NEAR THE BARN" is no heading)
    under = re.match(r"[.:]?\s+((?-i:[A-Z“])[^.;\n]{25,400})[.;]", x.t[x.e:x.e + 420])
    if not under or not re.search(rf"\b(?:{VERBS})\b", under[1], re.I):
        return None                                          # a list's item, a table's row
    return None if not DENIER.search(under[1]) and re.match(
        r"\W*(?:one|two|three|several|some|\d+)\b|.*\b(?:was|were) "
        r"(?:found|observed|seen|noted)\b", under[1], re.I) else False


# words before a thing that only speak of it: "the rules require that", "such as", "this section covers" (but not "the
# report describes two"), "we cannot rule out"
_GENERAL = re.compile(r"\b(?:rules?|laws?|practice|standard|regulations?|ordinance|lease|state|ASTM) "
                      r"(?:[\w-]+ ){0,2}?(?:requires?|lists?|treats?|prohibits?|exempts?|defines?|forbids?"
                      r"|appl(?:y|ies)|does not (?:allow|permit))\b[^.;]*$"
                      r"|\b(?:such as|for example|suppose|e\.g\.,?|typical example is|concern where|means(?! that)"
                      r"|experience (?:in|with)|indemnif\w*|harmless|require[sd]? that (?:all|any|each)) [^.;]*$"
                      r"|\b(?:rules?|laws?|ordinance|regulations?|penalties) (?:on|for|against|about) (?:\w+ ){0,2}$"
                      r"|[”\"] (?:includes?|refers? to) [^.;]*$|\bthe word [“\"]$"
                      r"|\b(?:cannot|could not) (?:rule out|exclude)\b[^.;]*$"
                      r"|\b(?:section|interview|checklist|form|questionnaire|report|appendix) "
                      r"(?:covers?|covered|discuss\w*|address\w*|concerns?|describes?|lists?) "
                      r"(?:(?!(?:an?|the|two|three|several) |\d)[^.; ]+ )*$", re.I)
_ASKED_ABOUT = re.compile(r"\b(?:ask\w* (?:[^.;]{0,40}\b)?|would know )"
                          r"(?:about|for (?:\w+ )?(?:files?|records?) (?:on|of)) [^.;]*$", re.I)
_SOUGHT = re.compile(r"\b(?:(?:look|search|prob|survey|check|review|inspect|examin|record)\w*(?: [^.;]{1,40})? for"
                     r"|directed at|to (?:identify|evaluate|assess|determine|locate|look for))\b"
                     r"(?:(?!\b(?:shows?|showed|found) (?!no))[^;])*$", re.I)
_PLANNED = re.compile(r"\b(?:(?:planned|propose[sd]|would expect)(?! for)|plans? (?:calls? for|to|shows?)"
                      r"|(?:will|shall) (?:have|include|need|install|agree|drill)"
                      r"|(?:applied|application|permission) (?:for|to)) (?:[\w,.'’-]+ ){0,5}$", re.I)
_TO_BE = re.compile(r"\b(?:planned|proposed|future) (?:\w+ )?$", re.I)                    # "the proposed landfill"
_NO_SIGN = re.compile(rf"\b(?:{NO})\b[^.;]{{0,60}}\b(?:signs?|evidence|indications?|records?) that\b"
                      r"[^.;]{0,40}$", re.I)


def _line(x: Mention) -> str:
    """What stands before a thing in its line, from the last full stop."""
    return x.t[max(0, x.a - 700):x.a].rsplit("\n", 1)[-1].rsplit(". ", 1)[-1]


def _spoken_of(x: Mention) -> bool | None:
    """What is looked for, asked about, planned, or spoken of in general."""
    head, line = x.head[-300:], _line(x)
    last = head[-120:]
    if (_GENERAL.search(head) or _TO_BE.search(last) or _ASKED_ABOUT.search(head) and not re.search(
            r"\bthere (?:was|were|is|are) (?!no\b|any\b)|\byes\b", x.t[x.b:x.b + 200], re.I)
            or re.search(r"^\W*\w+(?:ion|al|ure|ing) of (?!the )(?:[\w-]+ ){0,2}$", head) and re.match(
                r"[^.;]{0,90}\bis required (?:by|under)\b", x.tail) or not re.search(r"\w{3}", head) and re.match(
                r" (?:are (?:discussed in|the subject of)|can|may(?! be present))\b", x.tail)):
        return False
    if THE.search(last) or re.search(r"(?<!not )(?<!none was )(?<!none were )\b"
                                     r"(?:found|observed|identified|located|shown?|noted|seen"
                                     r"|there (?:was|were) (?!no))\b(?! no)", x.tail[:300], re.I):
        return None
    return False if (_SOUGHT.search(head) or ":" in line and _SOUGHT.search(line.replace(";", ","))
                     or re.match(r"[^.;]{0,90}\b(?:was|were) (?:sought|looked for)\b", x.tail, re.I)
                     or _PLANNED.search(last) or _NO_SIGN.search(head[-160:])) else None


# what was never made, turned out to be something else, may be there or cannot be ruled out
_NEVER = re.compile(r"(?:(?!, (?:and )?(?:one|two|another)\b)[^.;]){0,90}?\b"
                    r"(?:(?:never|not) (?:been )?(?:installed|built|drilled|put in|any)"
                    r"|no \w+ \w+ (?:ever )?(?:drilled|installed|built)"
                    r"|no (?:signs?|evidence|records?) of (?:one|any)|(?:turned out|proved) to be"
                    r"|(?:cannot|could not) be (?:ruled out|excluded)|returned nothing"
                    r"|(?:is|was) an? (?:\w+ )?(?:error|mistake)|(?:mapped|plotted|listed) in error"
                    r"|none \w+ (?:on|within|next to)|are (?:exempt|regulated|common))\b"
                    r"| (?:is|are|was|were|ha\w+ been) (?:planned|proposed)\b| would (?:have to|need to|be)\b"
                    r"| in (?:the|this) (?:county|region|state) (?:is|are)\b"
                    r"|[^.;]{0,30}? (?:(?:is|are) (?:prohibited|possible)"
                    r"|(?:may|might|could) (?:also )?(?:exist|be "
                    r"(?:present|found|buried|encountered|drilled)))\b", re.I)
# "the site does not adjoin a", "is not on or within 500 feet of any"
_NOT_NEAR = re.compile(rf"\b(?:{NOT}) (?:\w+ ){{0,3}}?(?:adjoin\w*|abut\w*|near|next to|beside|adjacent to|close to"
                       r"|within [\w, ]{3,20} of) (?:an?|any|the) (?:[\w-]+ ){0,5}$"
                       r"|\bnever (?:\w+ ){1,4}(?:an?|any) (?:[\w-]+ ){0,3}$"
                       r"|\bno (?:[\w-]+ ){0,2}(?:anomal|feature|object)\w*[^.;]{0,60} (?:an?|any) (?:[\w-]+ ){0,3}$"
                       r"|\bnot, [^.;,]{3,40}, an? (?:[\w-]+ ){0,3}$", re.I)


def _never_there(x: Mention) -> bool | None:
    """What was never on the tract, or is only thought possible."""
    head, line = x.head[-300:], _line(x)
    return False if (
        _NEVER.match(x.tail) or re.search(r"\b(?:(?:can|could|may|might) be|(?:tried|attempted) to) $", head, re.I)
        or re.match(r"[^.;\n]{0,60}[.;:] there \w+ none\b", x.t[x.b:x.b + 90], re.I)
        or _NOT_NEAR.search(head)
        or re.search(r"\bnone of [^.;]*$", head, re.I) and re.match(
            rf"[^.;]{{0,40}}\b(?:on|within|near) (?:it\b|{_TRACT})", x.tail, re.I)
        or re.match(r"\W*should\b", line, re.I) or re.match(r"\W*had\b", line, re.I) and re.match(
            r" (?:ever )?been\b", x.tail, re.I)) else None


# what puts a thing off the tract and its neighbours: "0.4 mile east", "1,100 feet north of the site", "six blocks west"
_FAR = re.compile(r"\b(?:nearest|closest)\b[^;\n]{0,60}?\d ?mi(?:les?)?\b"
                  r"|\b(?:miles?|mi|(?<=\w )blocks|(?<=\d,\d{3} )(?:feet|ft))\b[^.;\n]{0,25}?"
                  r"\b(?:(?:north|south|east|west|down|up)\w*|[nsew][ew]?|away|from|off|out)\b"
                  r"(?: (?:of|from) (?P<of>[^.;,\n]{3,30}))?"
                  r"|\bwithin (?:\w+[ -]){1,4}miles?\b|\b(?:(?:up|down) the (?:road|highway)|(?:in|toward) town)\b"
                  r"|\b(?:on the (?:other|far) side of|across) (?:the )?(?:county|town|city|river|lake)\b(?! road)"
                  r"|\b(?:in (?:the next|another)|(?:some|else)where in the) county\b|\b(?:well|far) outside\b"
                  r"|\bon (?:(?:his|their|the) |an)other (?:property|tract|ranch|farm)\b"
                  r"|\bnot (?:adjacent|adjoin|contiguous|touch)|\b(?:two|three) tracts (?:to the|away)\b", re.I)
_BESIDE = re.compile(r"\b(?:adjoin|adjacent|neighbor|next door|across (?:the|from))", re.I)
_NO_MATTER = re.compile(r"\bunlikely\b|\bnot? [^.;]{0,40}?\b(?:RECs?|recogni[sz]ed|concern|likely|expected|considered"
                        r"|threat)\b", re.I)


def _far(said: str) -> bool:
    return any(not re.search(r"\bwithin\b[^.;]{0,25}$", said[:m.start()], re.I) and (
        not m["of"] or re.search(r"\b(?:site|property|tract|land|line|boundary|here)\b", m["of"], re.I))
        for m in _FAR.finditer(said))


def _matters(x: Mention, after: str) -> bool:
    """Whether what the paper says after it names a thing calls it a recognised environmental condition."""
    pat = next(r[4] for r in RULES if r[1] == "rec")
    return any(is_so(ASKED, "phase1", "rec", pat, x.t, m)
               for m in re.compile(pat, re.I).finditer(x.t, x.a, x.a + len(after)))


def _elsewhere(x: Mention) -> bool | None:
    """What lies at a distance from the tract counts only where the paper says that it matters for it."""
    t, said, before = x.t, x.head[-300:] + x.what + x.tail[:300], x.t[max(0, x.s - 400):x.s]
    entry = [m.start() for m in re.finditer(r"(?:^|\n)\W*(?:map|site|facility|LPST|no)\b\W?"
                                            r"(?: ?(?:id|no)\b\.?)? ?#?[A-Z]?\d", before, re.I)]
    if entry and not re.search(r"\n\W*(?:\d{1,2}|[a-z])[.)]\s", before[entry[-1]:] + x.head[:9], re.I):
        before = before[entry[-1]:]                          # "Map ID 2, a store, 0.19 mile east", its tanks under it
    elif x.s > 2 and t[x.s - 1] != "\n" and (re.match(r"\W*(?:its?|the|these)\b", x.head + x.what, re.I)
                      or "beyond it" in x.head + x.tail[:80]):
        before = t[bounds(t, x.s - 2, x.s - 2)[0]:x.s]
    else:
        before = ""
    then = re.match(r"[.;] (?:it|they|both|(?:all|each|none) of them) (?:is|are|was|were|lies?|turned out)\b[^.;\n]*",
                    t[x.e:x.e + 200], re.I)
    after = re.split(r"\n(?!\W*(?:it|they|these|(?:this|the) (?:is|store|station|tanks?|facility|site|property"
                     r"|release|represents|constitutes)|based"
                     r"|because|given)\b)|\n\W*(?:map|site|facility)\b", t[x.a:x.b + 400], flags=re.I)[0]
    if not (_far(said) or _far(before) or then and _far(then[0])
            or x.key == "ust" and _BESIDE.search(before + said) and _NO_MATTER.search(after)):
        return None
    return None if _matters(x, after) else False


# the words that make a tank one for fuel, a well one for oil or gas; and the ones that make it another
_FUEL = re.compile(r"\b(?:fuel(?:s|ing)?|gasoline|diesel|kerosene|petroleum|unleaded"
                   r"|(?:crude|heating|used|waste|motor|lube|hydraulic) oil"
                   r"|(?:gas|oil|crude)(?=\W{1,3}(?:tanks?|pump|station)\b)|(?:service|filling) stations?|truck stop"
                   r"|bulk plant|pump islands?|dispensers?|(?:fill|vent) (?:caps?|pipes?|ports?|lines?)"
                   r"|(?:old|stale|sold|sells?) gas|(?-i:[UA]STs?|L?PST)"
                   r"|(?:fed|feeds?|suppli\w+|for) (?:the|an?|its) (?:\w+ )?(?:furnace|boiler|generator|burner)"
                   r"|filled (?:\w+ ){0,2}with (?:sand|concrete|grout|foam))\b", re.I)
_STORED = re.compile(r"\b(?:(?:under|above|below|in-)[- ]?ground|buried|storage|(?-i:[UA]/?G)|(?:un)?registered"
                     r"|in place|\d[\d,]*[- ](?:gal(?:lons?)?|barrels?|bbls?)|out of service|(?:in|out of) the ground"
                     r"|grade|leak\w*|tanks? (?:(?:was|were|ha\w+ been) )?"
                     r"(?:removed|pulled|dug up|excavated|taken out|hauled off|came out)"
                     r"|(?:removed|pulled|dug|took) (?:(?:out|up|the|its|an?|two|three|old) )+tanks?"
                     r"|tank (?:hold|pit)|(?:line|tightness) tests?)\b", re.I)
_WET = r"(?:(?:rain|waste)?water|windmill|livestock|cattle|septic|sewage|propane|butane|fertilizer|milk)"
_OILY = re.compile(r"\b(?:(?<!heating )(?<!used )(?<!waste )(?<!motor )(?<!fuel )(?<!transformer )oil"
                   r"(?! (?:tank|stain|drum|filter))|gas wells?|railroad commission|(?-i:RRC|P&A|API|SWD)|dry hole"
                   r"|pump ?jack|saltwater|brine|tank batter|flow ?line|producing|orphan|wildcat|duster|still pump"
                   r"|battery\b|shut[- ]in|injection|horizontal|blew out|blow-?out|crude|gathering"
                   r"|(?:barrels|mcf) (?:a|per) day)", re.I)
_WATERY = re.compile(r"\b(?:water|domestic|irrigation|livestock|cattle|house|aquifer|monitor(?:ing)?|(?-i:MW)"
                     r"|hand-dug|windmills?|gpm)\b", re.I)


def _tank(x: Mention) -> bool | None:
    """Whether a "tank" is one for fuel; a leaking petroleum tank's case that is another tract's."""
    what = x.what.lower()
    if x.what in ("PST", "LPST"):
        return None if _matters(x, x.t[x.a:x.b + 400].split("\n")[0]) or re.match(
            r"[^;\n]{0,30}\((?:on[- ]site|(?:the )?subject property)\)"
            rf"| (?:\w+ )?(?:on|at) {_TRACT}", x.tail, re.I) or re.search(
            rf"\b{_TRACT} (?:is|was)\b[^.;]{{0,60}}$", x.head, re.I) else False
    # "Diesel storage: 2 x 10,000 gal", but not in drums
    if re.fullmatch(r"(?:fuel|gasoline|diesel) storage", what):
        return None if re.search(r"\d gal", x.tail) and not re.search(r"\b(?:drums?|cans?)\b", x.tail, re.I) else False
    if "tank" not in what:
        return None
    if re.match(r" (?:rules?|records?|registrations?|regulations?|permits?)\b"
                r"| [io]n (?:the (?:bed|back) of )?\w+ (?:pickup|truck|tractor)\b", x.tail, re.I) or re.search(
            r"\b(?:truck|tractor|vehicle|trailer|car)(?:['’]s)? (?:fuel |gas )?$", x.head, re.I):
        return False
    if not re.fullmatch(r"(?:storage )?tanks?", what):       # "underground tank", but not one "for rainwater"
        return False if re.match(rf"[^.;,]{{0,20}}\b(?:for|of|holds?|contain\w*) "
                                 rf"(?:\w+ )?{_WET}\b", x.tail, re.I) else None
    said = x.t[x.s:next(re.compile(r"(?<!\bgal)(?<!\bbbl)[.\n]\s|$").finditer(x.t, x.b)).start()]
    under = re.search(rf"{_FUEL.pattern}|\b(?P<wet>{_WET})\b", x.t[x.e:x.b + 250], re.I) if not (
        re.search(r"[a-z]{3}", x.head + x.tail, re.I)) else None
    if under and under["wet"]:                               # "Storage Tanks", and in the table "Potable water"
        return False
    if _FUEL.search(said):
        return None
    if re.search(rf"\b{_WET}\b", said, re.I):
        return False
    near = x.t[max(0, x.a - 250):x.b + 250]
    return None if _STORED.search(said) or _FUEL.search(near) or re.search(
            r"\b(?:leak|well ?head)", near, re.I) else False


def _well(x: Mention) -> bool | None:
    """Whether a well is one for oil or gas; the wells of a county."""
    said, what = x.t[x.s:x.e], x.what.lower()
    # "Wells", and under it "Two windmills"
    if what == "wells" and not re.search(r"[a-z]{3}", x.head + x.tail, re.I):
        said = re.split(r"[.\n]", x.t[x.e + 1:x.e + 200].lstrip())[0]
        if _WATERY.search(said) and not _OILY.search(said):
            return False
    if re.search(r"\b(?:septic|storm ?water)\b", said, re.I) or "head" in what and _WATERY.search(said) and (
            # "well drained", "may well be"
            not _OILY.search(said)) or re.search(r"\blandfill $", x.head, re.I) or what == "well" and not (
            re.match(r" (?:(?:No\. ?|#)?\d|casing|site|pad)", x.tail)
            or re.search(r"\b(?:an?|the|one|this|no|old)\s+(?:[\w-]+\s+){0,2}$"
                         r"|(?:\bNo\. ?|#)\d+ (?:\w+ )?$", x.head, re.I)):
        return False
    if x.head[-8:].lower() == "drilled " and "well" not in what:            # "Sample Oil drilled two holes"
        return None if _OILY.search(x.t[max(0, x.a - 250):x.b + 90]) and not _WATERY.search(said) else False
    if re.fullmatch(r"(?:plugged |abandoned )*wells?|plugged(?: and abandoned)?|p&a", what) and not (
            _OILY.search(said)) and (_WATERY.search(said) or not re.search(r"\b(?:plugged|abandoned)\b", said, re.I)
                                     and not re.search(rf"{_OILY.pattern}|\b(?:operator|commission(?! on))\b",
                                                       x.t[max(0, x.a - 250):x.b + 250], re.I)):
        return False
    return False if re.search(r"\bin (?:the |this )?(?:[\w-]+ ){0,5}(?:county|region|state)\b", said, re.I) and not (
        PLACED.search(said)) or re.search(r"\d,\d{3} (?:\w+ ){0,3}$", x.head + what.split("well")[0]) else None


# how waste is dumped, and where; how it is got rid of as it should be
_THROWN = re.compile(r"\b(?:bur(?:y|ied|ying)|burned|threw|thrown?|push\w*|dozed|discarded|pil(?:es?|ed)|heaps?"
                     r"|mounds?|windrows?|cell|rid of|sticking out|exposed|(?:brought|turned|plowed|dug) up"
                     r"|left (?:in|on|behind)|fill(?:ed)? (?:[^.;]{3,40} )?with|used (?:the|an?) [^.;]{3,30} for"
                     r"|covered over|covers? (?:the|[^.;]{0,20}\bacres?)|(?:feet|yards|loads) of|under there"
                     r"|stockpil\w*|(?:evidence|signs) of [^.;]{0,30}disposal|used (?:as fill|to fill)"
                     r"|a depth of)\b", re.I)
_SPOT = re.compile(r"\b(?:gully|ravine|draw|creek|ditch|pits?|holes?|sinkhole|trench(?:ed)?|quarry|woods|trees|bank"
                   r"|borings?|feet (?:thick|deep))\b", re.I)
_HOUSE = re.compile(r"\b(?:buildings?|house|barns?|sheds?|shop|(?<!trench )walls?|floors?|roofs?|fences?)\b", re.I)
_HAULED = re.compile(r"(?!.* but )[^.;]{0,60}?\b(?:(?:has|have|had|was|were) (?:since )?(?:been )?(?:hauled|removed"
                     r"|cleaned up)|(?:hauled|taken|picked up|collected) (?:off |away |to |weekly))\b", re.I)


def _waste(x: Mention) -> bool | None:
    """Whether waste lies where it was dumped or buried; a landfill that waste is hauled to; what was taken away."""
    alone = re.fullmatch(rf"({_TRASH})(?: disposal)?|{_THINGS}|(?P<scrap>{_SCRAP}\b.*)", x.what, re.I)
    # its own sentence, and the ones beside it that deny nothing
    if alone:
        beside = [y for y in re.split(r"[.;\n]\s", x.t[max(0, x.s - 150):x.s] + "\n " + x.t[x.e + 1:x.b + 150])
                  if alone[1] and not re.search(rf"{DENIER.pattern}|\bnone\b", y, re.I)]
        said = DENIER.split(re.split(r"\bbut\b", x.head)[-1] + x.what + x.tail)[0]
        if not any(_THROWN.search(y) or _SPOT.search(y) and not (alone["scrap"] and _HOUSE.search(y))
                   for y in [said, *beside]) or re.search(
                r"\b(?:rip-?rap|erosion control|silage|litter)\b", said + x.t[x.e:x.e + 60], re.I) or re.match(
                r" (?:ordinance|rules?|permits?|collection|pick-?up|service|haul\w*|contractor|company)\b",
                x.tail, re.I):
            return False
    if re.match(r"(?:push|thr|toss|doz|shov)", x.what, re.I) and re.search(
            r"\b(?:brush|cedars?|trees|limbs|stumps|soil|dirt|rocks?|gravel)\b[^.;]*$", x.head + x.what, re.I):
        return False                                         # what grew or lay there: "cedar was pushed into the draw"
    if (re.search(r"\b(?:tak|haul|send)\w*\s(?:\w+\s){0,3}$", x.head, re.I) and re.match(
                r" (?:away|off|to (?:the |an? )?(?:[\w'’-]+ ){0,3}"
                r"(?:landfill|dump|station|town|city|county))\b", x.tail, re.I)
            or _HAULED.match(x.tail) or re.match(r" (?:gas (?:is|can|may)|questions?)\b", x.tail, re.I)
            or re.search(r"^landfill|facilit", x.what, re.I) and re.search(
                r"\b(?:haul|truck|sen[dt]|t(?:ake|ook)|transport|dispos|went)\w*\b[^.;]{0,80}?\b(?:to|at|in) "
                r"(?:(?:an?|the|their) )?(?:[\w'’-]+ ){0,4}$", x.head, re.I)):
        return False
    return None


def clear(pat: str, t: str, m: re.Match) -> bool:
    """Whether a mention that is not so says that there are no recognised environmental conditions."""
    if concluded(t, m):
        return True
    none = _beneath(t, *bounds(t, *m.span()))
    if none:
        return bool(none["no"])
    under = re.sub(r"^\W+", "", t[m.end():m.end() + 80]).split("\n")[0]
    return heading(pat, t, *m.span()) == "none" and bool(
        NONE.match(under) or re.search(r"\b(?:found|identified|revealed) none\b"
                                       r"|\bnot (?:reveal|identify|find) any\b", under))


# "no other conditions", "is not a REC", "cannot guarantee", "the seller stated", "the 2015 report": not this
# assessment's own conclusion
_NOT_CLEAN = re.compile(r"\b(?:none of (?:the|these|them)\b(?! following)|constitutes?|represents?|consider(?:ed)?"
                        r"|meet|(?:is|are)(?: not|n['’]t)|cannot|no longer|guarantee\w*|warrants?|warrant(?:y|ies)"
                        r"|certainty)\b|\b(?:be|been|as|(?:is|are|was|were) neither"
                        r"|(?:call|class|consider)(?:ed)?(?: \w+){0,2}) an? $"
                        r"|^\W*(?:is|was) [^.;?]* (?:an?|one of the) $"
                        r"|\bneither\b[^.;]*\b(?:is|are|was|were) (?:an? )?$"
                        r"|\bno[tr]?\s+(?:an?\s+)?(?:(?:other|additional|further|new)\s+[^,.;]{0,20})?$(?<!\bno )"
                        r"|\b(?:user|owner|seller|occupant|tenant)s?\b[^,.;]{0,60}$"
                        r"|\b(?:notice|knowledge) of (?:any )?$|\bexpect\w* [^,.;]{0,60}$"
                        r"|\b(?:previous|prior|earlier|[12]\d{3})\b[^,.;]{0,30}\b"
                        r"(?:report|assessment|ESA)s?\b[^.;]{0,60}$"
                        r"|\b(?:(?:previous|prior|earlier) phase \w+|draft|by others)\b[^.;]{0,60}$", re.I)


def concluded(t: str, m: re.Match) -> bool:
    """Whether a denial of recognised environmental conditions is the assessment's own ("revealed no …")."""
    a, b = m.span()
    s, e = bounds(t, a, b)
    if _NOTHING_LIKE.search(t[s:a]) or _COUNT_0.match(t[b:b + 20]) or _NO_COUNT.search(t[s:a]):
        return True
    if re.match(r"\W*the (?:report|ESA)\b", t[s:a], re.I) and re.search(
            r"\b(?:previous|prior|earlier) ", t[max(0, s - 300):s], re.I):
        return False                                         # what another report concluded
    if re.match(r"[^.;]*(?:;| (?:and|nor)\b)[^.;]{0,40}\b(?:no others?"
                r"|none (?:exists?|(?:is|was|were) (?:present|found|identified)))\b", t[b:b + 200]):
        return True                                          # "is not a REC, and no others were found"
    asked = _reply(t, b)[0] is False and re.search(r"^\W*REC|\b(?:any|f[io]u?nd|identified|there"
                                                   r"|RECs)\b", t[s:e], re.I)
    return bool(asked or denied(t, a, b)) and not (_NOT_CLEAN.search(re.split(r",\s+(?:and|but)\s", t[s:a])[-1])
            or re.match(
        r"[^.;]{0,60}?\b(?:cannot|could not|does not mean|(?:in|by) (?:the|an?) "
        r"(?:previous|prior|earlier|(?:19|20)\d\d))\b", t[b:e], re.I))


RULES: list[tuple[str, str, str, str, str]] = [                 # paper, key, label, severity, pattern
    ("phase1", "rec", "a recognised environmental condition", "material",
     r"(?<!historical )(?<!historic )(?<!historically )(?<!controlled )"
     r"(\brecogni[sz]ed environmental conditions?( \((?-i:RECs?)\))?|\b(?-i:REC(?:[sS]|\d)?)\b(?!['’]D))"),
    ("phase1", "crec", "a controlled recognised environmental condition", "material",
     r"\b(controlled recogni[sz]ed environmental conditions?( \((?-i:CRECs?)\)|\b)|controlled (?-i:RECs?)\b"
     r"|(?-i:CREC(?:[sS]|\d)?)\b)"),
    ("phase1", "hrec", "a historical recognised environmental condition", "minor",
     r"\b(historic(?:al|ally)? recogni[sz]ed environmental conditions?( \((?-i:HRECs?)\)|\b)"
     r"|historic(?:al)? (?-i:RECs?)\b|(?-i:HREC(?:[sS]|\d)?)\b)"),
    ("phase1", "ust", "an underground storage tank", "material",
     rf"\b({_UST})\b"),
    ("phase1", "landfill", "a landfill, dump or disposal area", "material",
     rf"\b({_LANDFILL})\b"),
    ("phase1", "oilgas", "oil and gas wells or pits on or near the site", "material",
     rf"\b({_OILGAS})\b"),
    ("phase1", "acm", "asbestos or lead-based paint", "minor",
     rf"\b({_ACM})\b"),
    ("phase1", "clean", "no recognised environmental conditions", "good",
     rf"\b(clean (?:{_PHASE_1}|bill of health)|{_PHASE_1} (?:is|was|came (?:back|out|in)) clean)\b"),
    ("*", "lis_pendens", "a lis pendens or litigation", "blocking",
     r"\b(lis pendens|pending litigation|lawsuits?)\b"),
    ("*", "condemnation", "condemnation or eminent domain", "material",
     r"\b(condemnation(,? (or |and |by )?eminent domain)?|eminent domain)\b"),
]
# what is asked of a mention, by its rule: True or False, or None where another is to answer
ASKED = {"rec": (_spelled, _term, _database), "crec": (_spelled, _term, _database),
         "hrec": (_spelled, _term, _database),
         "ust": (_spelled, _answered, _titled, _database, _register, _spoken_of, _never_there, _tank, _elsewhere),
         "landfill": (
                 _spelled, _answered, _titled, _database, _register, _spoken_of, _never_there, _waste, _elsewhere),
         "oilgas": (_spelled, _answered, _titled, _database, _register, _spoken_of, _never_there, _well, _elsewhere),
         "acm": (_spelled, _answered, _titled, _database, _spoken_of, _asbestos), "clean": (wanted, given),
         "lis_pendens": (ended, suits), "condemnation": (taking,)}
