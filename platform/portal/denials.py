"""
denials: whether a paper says that a thing is so.

A title commitment names the liens that were looked for, a Phase I every tank that was not seen, a letter the
moratorium that is not in force. The data room's reader (diligence.py) finds each mention by its words; this module
reads the sentence round it, in the lines of a PDF, a form or a table, and says whether the paper

  denies it         "no tax lien is of record", "not in Zone AE", "RECs: none", an item of a list under "The following
                    were not observed:" (denied, leads, heading);
  only names it     "any encroachments", "tax liens, if any" (named);
  only supposes it  "if the application is denied", "should a moratorium be adopted" (supposed).

A thing stands where the denial is of something else: "no easements other than a pipeline easement", "no house may be
built within the pipeline easement", "the lien has not been released".

These are rules about words, not an understanding of them. platform/etl/golden/dataroom_sentences.json.gz holds the
sentences they were made on, each with what it should give; test_etl.py counts what they read otherwise, and lets no
change make it more. What a paper names and the room does not count is listed with it (diligence.read), so that a
person sees it.
"""
from __future__ import annotations
import bisect, functools

import paper_patterns as re

_AND = re.compile(r"(?:\b(?:nos?\.|vols?\.|a|an|the|of|or|and|nor|no|not|any|in|on|at|to|by|for|from|with|within"
                  r"|without|is|are|was|were|be|been|as|that|this|its|their|under|over|along|across|said|such|other"
                  r"|all|former|current|existing|than|recogni[sz]ed|underground|aboveground|zones?"
                  r"|(?:has|have|had|did|does|do) (?:not|never) \w+)|[,–—/&(-])$",
                  re.I)
_ITEM = re.compile(r"(?:[•●▪◦‣·*–—☐☒☑✓✔➢»§\x7f\uf000-\uf0ff-]|(?-i:o)"
                   r"|\(?(?:\d{1,3}|[a-z]|[ivx]{1,4})[.)]|(?:items?\s+|[#\[(]"
                   r"|[a-z]-)*\d{1,2}[.-]?\(?[a-z]\b[.):\]]*)\s", re.I)
# a line's end and beginning that a figure goes over: "Volume 512, Page | 33", "June | 2028", "cannot carry | 150 MW"
_COUNTED = re.compile(r"\b(?:pages?|volume|book|cabinet|slide|section|block|lot|tract|zone|document|instrument|number"
                      r"|january|february|march|april|may|june|july|august|september|october|november|december)$",
                      re.I)
_AMOUNT = re.compile(r"\d[\d,.]*\s?(?:MW|kV|feet|foot|acres?|acre-feet|miles?|inch(?:es)?|percent|gallons?|years?"
                     r"|days?)\b", re.I)
# a line that ends in an answer is a row of a form or a table: "Homestead: No", "Drums  Not observed"
_ANSWER = re.compile(r"(?:\.{3,}\s*(?:\d+|[ivx]+)|[\w)?\]]\s+(?-i:No)|[:?]\s*no|\b(?:yes|none|n/a)"
                     r"|\b(?!(?:has|have|had|did|does|do)\b)\w+\W+not "
                     r"(?:observed|identified|found|noted|applicable))$", re.I)
_SECTION = re.compile(r"\d{1,2}(?:\.\d{1,2}){1,3}\.?\s+(?:[A-Z][a-z]|[A-Z]{3})")      # "3.1 Potential Vertical Rise"
# a section's heading, however long: "9.4 Controlled and Historical Recognized Environmental Conditions"
_HEADED = re.compile(r"\d{1,2}(?:\.\d{1,2}){1,3}\.? (?:(?:[A-Z][\w/()'’-]*,?|and|or|of|in|the|for|to|on|with)"
                     r" ?){2,14}")
_WHOLE = re.compile(r"(?:^|[\s-])(?:non|on|off|pre|acre|shrink|will|lead|right|by|of|semi|self|low|high|above|below"
                    r"|water|gas|\w+-\w+)-$", re.I)
# what stands between the halves of a sentence at a page's end: a blank line, the page's number, the name of the form
# or of the report
_FOOT = re.compile(r"(?<![.;:!?\s])\n(?:[ \t\f]*(?!.*\b(?:vol|volume|book|deed|records?|cabinet)\b)"
                   r"(?:(?:\S[^\n]{0,109}[ \t|,–—-])?page ?\d+(?: ?of ?\d+)?"
                   r"|(?:\S[^\n]{0,49})?\b(?:report|assessment|ESA|tract|survey|study|commitment)\b[^\n]{0,30}\| ?\d+"
                   r"|[–—-]? ?\d{1,3}(?: of \d+)? ?[–—-]?"
                   r"|(?:gf|commitment|file|order|job) (?:no\b|number\b|#)[^\n]{0,60}|form t-?\d+[^\n]{0,90}"
                   r"|schedule [a-d]|\(?continued\)?|commitment for title insurance"
                   r"|phase (?:i|1) (?:esa|environmental site assessment)[^\n]{0,60}"
                   r"|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]* (?:\d\d?, )?20\d\d"
                   r"|(?!page\b)\S[^\n]{0,59}(?=\n[ \t]*page \d+(?: of \d+)?\n)|)\n){1,8}"
                   r"(?=[ \t\f]*(?-i:[a-z]))", re.I)


def _goes_on(m: re.Match) -> str:
    """The line's end in place of a page's foot. A blank line, or a number by itself, stays where the line before it
    may be a whole one."""
    before = m.string[max(0, m.start() - 200):m.start()].rsplit("\n", 1)[-1]
    return "\n" if re.search("[a-z]", m[0], re.I) or len(before) >= 60 or _AND.search(before) else m[0]


# letters printed as one, hyphens and quotation marks of other kinds, and marks that are not seen
_SIGNS = {0xfb00: "ff", 0xfb01: "fi", 0xfb02: "fl", 0xfb03: "ffi", 0xfb04: "ffl", 0x19f: "ti", 0x1a9: "tt",
          0x2010: "-", 0x2011: "-", 0x2bc: "'", 0xb4: "'", 0xad: None, 0x200b: None, 0x2060: None, 0xfeff: None}
# a table's cell with an answer, or answers; and one that stands level with the middle of the words it answers
_CELL = re.compile(r"(?:yes|no|none|n/?a|unknown|(?:\d*[./])?\d{1,3}(?: miles?)?|site and adjoining(?: \w+)?"
                   r"|not (?:observed|identified|found|noted|applicable))"
                   r"(?:\s+(?:yes|no|none|n/?a|\d{1,3}(?:\.\d+)?))*", re.I)
_MIDDLE = re.compile(rf"(?m)^([^\n]{{5,120}}?)[ \t]*\n[ \t]{{8,}}({_CELL.pattern})[ \t]*\n[ \t]*"
                     rf"((?-i:[a-z(])[^\n.;:]{{0,60}}|[^\n?]{{1,60}}\?)[ \t]*$", re.I)
_CELL_APART = re.compile(rf"\n[ \t]*\n(?=[ \t]*{_CELL.pattern}[ \t]*(?:\n|$))", re.I)
# a form's box that is not ticked, and one that is; the dots of a table or of the contents, ". . . . ."
_NOT_TICKED = re.compile(r"(?:[☐□\uf0a8]|[\[(]\s?[\])])\s*(?:yes|no|unknown|n/?a)\b", re.I)
_TICKED = re.compile(r"(?:[☒☑■\uf0fd\uf0fe]|[\[(]\s?x\s?[\])])\s*(yes|no|unknown|n/?a)\b", re.I)
# a form's blanks, the mark in one of them: "Yes  X   No ___", "___ Yes  _X_ No"
_BLANK = r"((?:_*x_*|__+)(?![\w-]))"
_BLANKS = re.compile(rf"\b(yes)[ \t:]*{_BLANK}[ \t]*(no)[ \t:]*{_BLANK}|(?<!\w){_BLANK}[ \t]*(yes)\b[ \t]*{_BLANK}"
                     r"[ \t]*(no)\b", re.I)
_DOTS = re.compile(r"\.(?:[ \t]{1,3}\.){3,}")
_JOINS = re.compile(r"(?:OF|AND|OR|NOR|TO|BY|FROM|WITH|WITHIN|UPON|ALONG|ACROSS|OVER|WHICH|THAT|IS|ARE|WAS|WERE"
                    r"|AS)\s")


def _runs_on(last: str, line: str, full: float, wide: int) -> bool:
    """Whether a line goes on with the sentence of the line before it. `full`: from how many letters on a line of this
    paper is a full one; `wide`: the widest line of a part in capitals, 0 of any other part."""
    if _ITEM.match(line) or _SECTION.match(line) and (_ANSWER.search(last) or not _AND.search(last)):
        return False
    if line[0].islower():
        return True
    if (_ANSWER.search(last) and not re.match(r"#?\d", line)
            or re.search(r"\bno$", last, re.I) and re.search(r"\b(?:yes|no)$", line, re.I)):
        return False                                         # rows of a form, each with its answer
    if _AND.search(last) or line[0].isdigit() and _COUNTED.search(last):
        return True
    if last[-1] in ".;:!?" or re.search(r"\b(?:observed|found|noted|shown|required|provided)$|\? yes\b", last, re.I):
        return False
    if _HEADED.fullmatch(last):
        return False
    if _AMOUNT.match(line) and re.search(r"\b(?:can|cannot|will|would|not)\b", last, re.I):
        return True
    if len(last) >= full or last[-2:].isupper() and _JOINS.match(line):
        return True
    # in capitals a line is full where the next word had no room
    return wide > 0 and len(last) >= 20 and len(last) + 1 + len(line.split()[0]) > wide


def _marked(m: re.Match) -> str:
    """The answer that has the mark in its blank."""
    said = [a for a, x in ((m[1], m[2]), (m[3], m[4]), (m[6], m[5]), (m[8], m[7])) if x and "x" in x.lower()]
    return said[0] if len(said) == 1 else " "


def prose(text: str) -> str:
    """A paper's text with its lines' ends undone: a line of it is a sentence or several, a list's item, a heading."""
    text = _BLANKS.sub(_marked, _TICKED.sub(r"\1", _DOTS.sub("....", _NOT_TICKED.sub(" ", text))))
    text = "\n".join(x.rstrip(" \t") for x in re.split(r"\r\n?|\n", text))
    text = re.sub(r"(?<=[a-z])\ufffd(?=(?:t|s|re|ve|ll|d)\b)", "'", text)               # an apostrophe that was lost
    text = _FOOT.sub(_goes_on, re.sub("\u00ad\n[ \t]*", "", text).translate(_SIGNS))
    text = _MIDDLE.sub(r"\1 \3 \2", _CELL_APART.sub("\n", text))
    long = sorted(len(" ".join(x.split())) for x in text.split("\n") if len(x) >= 40)
    full = max(60, .8 * long[int(.9 * (len(long) - 1))]) if len(long) >= 10 else 60
    out: list[list[str]] = []
    for part in re.split(r"\n[ \t]*\n|\f", text):
        rows = [x for x in (" ".join(x.split()) for x in part.split("\n")) if x]
        wide = max(map(len, rows), default=0)
        wide = wide if len(rows) > 2 and wide >= 28 and part.isupper() else 0
        last = ""
        for line in rows:
            answer = bool(last) and last[-1] not in ".;!" and bool(_CELL.fullmatch(line))     # to the line before it
            if not (answer or last and _runs_on(last, line, full, wide)):
                out.append([line])
            elif last[-1] == "-" and (line[0].islower() or last[-2:-1].isupper() and line[:2].isupper()):
                if not (_WHOLE.search(last) or re.search(r"\b(?:in|per)-$", last, re.I)
                        and re.match(r"(?:service|place|situ|ground|kind|use|acre)\b", line, re.I)):
                    out[-1][-1] = out[-1][-1][:-1]           # a word that was parted at the line's end
                out[-1].append(line)
            else:
                out[-1] += [" ", line]
            last = f"{last} {line}:" if answer else line     # what comes after an answer is a row of its own
    return "\n".join("".join(x) for x in out)


# "no" as a denial, not as the sign of a number: "File No. 5", "Boring No 3"
_NAY = (r"(?!(?<=\w\s)(?-i:N[oO])\s#?\d[\d,]*(?:[\s.:;,)]|-\d|$)|(?-i:N[oO] \d{1,3} (?:[A-Z][a-z]|$)))no"
        r"(?![.:]| (?:more|less|fewer|greater|later|earlier|sooner) than\b| longer\b)")
# a sentence ends at a full stop, but for those of "No. 5", "Vol. 3" and the like
_ENDS = re.compile(r"(?<!\bvol)(?<!\bpg)(?<!\bnos)(?<!\binc)(?<!\bco)(?<!\bcorp)(?<!\bltd)(?<!\bst)(?<!\bapprox)"
                   r"(?<!\bsec)(?<!\bsch)(?<!\bex)(?<!\b(?-i:[Rr]ec))(?<!\byr)(?<!\brev)(?<!\be\.g)(?<!\bi\.e)"
                   r"(?<!\bu\.s)(?<!\bl\.p)(?<!\brec(?=\.\s(?:in|vol|doc|no|at|\d)))(?<!\bno(?=\.\s?#?\d))"
                   r"(?<!\b(?:gal|bbl)(?=\.\s(?-i:[a-z(])))(?<!\.)"
                   r"(?:[.!?](?=[\s)”\"]|$)|(?<=[a-z]{3})\.(?=\d{0,2} ?(?-i:[A-Z])[a-z]))|[;\n]", re.I)
# "none shows a", "no photograph shows a", "nobody we asked remembered a"
_NOBODY = (r"(?:none|no(?: [\w-]+){1,2}|(?:nobody|no one)(?: [\w'’]+){0,4}) "
           r"(?:shows?|showed|depict(?:s|ed)|mention(?:s|ed)|recall(?:s|ed)|remember(?:s|ed)|reported|saw|has seen"
           r"|kn[eo]ws? of|contain(?:s|ed))|none ha[sd](?= an?\b)")
NO = (rf"{_NOBODY}|{_NAY}|not (?:one(?! of)|a single)|negative for|zero|unaware of|denied (?:any )?knowledge of|nor"
      rf"|neither|none of|nothing|without|absence of|devoid of|lack(?:s|ing)?"
       r"|(?:is |are |was |were )?free (?:and clear )?(?:of|from)")
NOT = (r"not likely that|not|never|no longer|cannot|\w+n['’]t|unlikely(?: to| that)?"
       r"|fail(?:s|ed)? to(?! (?:disclose|report|mention|release|pay)\b)")
DENIER = re.compile(rf"\b(?:(?P<no>{NO})|(?P<not>{NOT}))(?![\w-])", re.I)
# what parts a denial from what comes after it: a verb, a word that begins another clause or takes something out
VERBS = (r"is|are|was|were|be|been|being|has|have|had|does|do|did|will|would|shall|may|might|can|could|should|must"
          r"|lies?|runs?|cross(?:es|ed)?|affects?|contains?|includes?|shows?|showed|exists?|remains?|requires?"
          r"|grants?|granted|conveys?|conveyed|reserv(?:es|ed)|encumbers?|burdens?|serves?|traverses?|bisects?")
_ELSE = (rf"{VERBS}|waives?|but|(?<!special )except\w*|however|although|though|while|whereas|which|who|whose"
         rf"|where\w*|because|since"
         r"|unless|until|if|other than|besides|apart from|aside from|save|only|then|therefore|thus|yet|subject")
_CLAUSE = re.compile(rf"\b(?:{_ELSE})\b|[:—–]", re.I)
_STOP = re.compile(rf"\b(?:{_ELSE}"
                   r"|near|around|beneath|beside|adjacent(?= to)|adjoining(?= the| a)|from|with|associated|related"
                   r"|regarding|concerning|into|upon|over|outside|along|between|behind|by|at|on(?!-)|in(?!-| area\b)"
                   r"|within|to|under|for)\b|[:—–]|\bthat (?:the|a|an|there|it)\b", re.I)
_NEW = re.compile(r"(?:,|\band|\bso)\s+(?:a|an|the|its|this|these|our|your|one|two|three|four|five|\d+|there|it"
                  r"|we)\s", re.I)
_SEEN = re.compile(r"\b(?:was|were|is|are|has been|have been|had been)\s+(?:also |readily |ever )?"
                   r"(?:observed|found|noted|identified|located(?= that\b)|seen|encountered|detected|discovered"
                   r"|revealed|reported|known|apparent|visible|present|(?:looked|searched) for)\b", re.I)
_PLACE = re.compile(r"\bin (?:effect|force|place)\b(?= that\b)|\b(?:in|on|at|within|along|across|from|during)\s+"
                    r"(?:the|this|our|said|any|available)\s+(?:[\w’'-]+\s+){1,5}?"
                    r"(?=(?:of|that would|indicating|suggesting)\b)", re.I)
_LIES = rf"(?:{VERBS}|falls?|appears?)\b"
_IN = (r"(?:\s+(?:located|situated|subject|affected|burdened|encumbered|crossed|traversed|the subject))?\s*"
       r"(?:in|within|inside|on|to|by|of|under(?: threat of)?)?")
_PART = re.compile(r"^\s*(?:part|portion|area|corner|acre)s?\b(?:\s+of\s+(?:the|this|said|any)\s+[\w’'-]+"
                   rf"(?:\s+[\w’'-]+){{0,3}}?)?\s+{_LIES}(?:\s+to\s+(?:be|lie))?{_IN}", re.I)
_WHOSE = re.compile(r"^\s*(?:(?:the|this|said|its|their|any|these|those|either)\s+)?[\w’'-]+"
                    rf"(?:\s+[\w’'-]+){{0,3}}?\s+{_LIES}{_IN}", re.I)
_NEED = re.compile(r"\b(?:need|requirement|potential|provision|allowance|reason|request|application|basis|plan"
                   r"|action)s?\s+(?:for|to|(?<=action )on (?=an?\b))\b", re.I)
_BEING = re.compile(r"\b(?:has|have|had|was|were|is|are)(?:\s+(?:ever|yet|currently))?(?:\s+(?:been|being))?\s*$",
                    re.I)
_EVER = re.compile(r"\s*(?:(?:evidence|indications?|information|records?|reason)\b[^.;:]{0,45}?\b)?"
                   r"(?:that|to (?:indicate|suggest)(?: that)?)\s+"
                   r"(?:there (?:is|are|was|were|ha[sd] been|have been)\s+)?"
                   r"(?:(?:the|an?|any|this)\s+(?:[\w’'-]+\s+){1,3}?"
                   r"(?:(?:was|were|is|are|has|have|had|been|ever|currently|previously|formerly|used|operated"
                   r"|contain(?:s|ed)?|as|for)\s+)+)?(?:the presence of )?(?:an?\s+|any\s+)?"
                   r"(?:(?:[\w-]+\s+){1,3}(?:or|nor)\s+(?:an?\s+)?)?$", re.I)
_HELPS = re.compile(r"\b(?:do|does|did|will|would|shall|should|may|might|can|could|has|have|had|was|were|is|are)"
                    r"\s*$", re.I)
# what may stand between a "not" and what it denies: finding, lying in, being subject to, and being
_SEEK = re.compile(r"^(?:\s*(?:(?:also|yet|currently|presently|otherwise|directly|immediately)\b|has|requires|find"
                   r"|found|identif(?:y|ied)|reveal(?:ed)?|observed?|encounter(?:ed)?|detect(?:ed)?|disclosed?|noted?"
                   r"|discover(?:ed)?|uncover(?:ed)?|indicated?|shown?|report(?:ed)?|located?|lie|lies|lying|fall"
                   r"|falls|situated|sit|within|inside|in|subject|affected|burdened|encumbered|crossed|traversed"
                   r"|aware|be|been|being|constitutes?|represents?|considered|contain|include|included|have|required?"
                   r"|needed|need|recommend(?:ed)?|warrant(?:ed)?|anticipated?|expect(?:ed)?|adopt(?:ed|ing)?"
                   r"|impos(?:ed?|ing)|issued?|under|listed|mapped|see|seen|depict(?:ed)?|list|suggest|exhibit"
                   r"|underlain|suspected|used(?: for)?|classified|deemed|visible|reach(?:ed)?|penetrated?|believe"
                   r"|that|enact(?:ed)?|declared?|implement(?:ed)?|institut(?:ed?)|establish(?:ed)?|placed?(?= an?\b)"
                   r"|passed|propos(?:ed|ing)|consider(?:ing)?|approved|had|ever|now|recently|formally|to date"
                   r"|plan(?:ned)?|intend|known|believed|appear|recorded|evidence|the presence|the existence|to|of|by"
                   r"|as|on|received|(?:written )?notice|an?y? party|the subject|involved|among|one of"
                   r"|placed (?:the|this) (?:\w+ )?(?:property|tract|site|land)(?= (?:under|in|within)\b)"
                   r"|meet the definition|recall|remember|mention|bring to light|turn(?:ed)? up)\b){0,6}", re.I)
_TWICE = re.compile(r"\b(?:no|not|never|n['’]t)\s*$", re.I)
_AGAIN = re.compile(r"^\s*(?:[\w’'-]+\s+){0,6}?(?:is|are|was|were|has|have|exists?|cross(?:es)?|lies?|runs?"
                    r"|affects?|burdens?|encumbers?|remains?|should be|may be used)\b", re.I)
_LIFTED = re.compile(r"\b(?:(?<!special )except\w*|other than|apart from|aside from|with the exception|but for"
                     r"|save (?:and|for))\b",
                     re.I)
# the tract, as against a part of it, its use or its neighbours: "does not affect the subject property"
_TRACT = (r"(?:(?:any (?:part|portion) of )?(?:the|this|our|your|said)\s+"
          r"(?:(?!adjoining|adjacent|other|remain|north|south|east|west)[\w-]+\s+){0,2}|subject\s+)?"
          r"(?:tract|property|land|site|premises|parcel|project|title)\b")
_AFTER = re.compile(r"(?P<gap>[^:—–]{0,90}?)\b(?:not|never|neither|no longer|\w+n['’]t|nowhere)\s+"
                    r"(?:(?:been|be|to|known|believed|expected|appear|readily|directly|currently|otherwise"
                    r"|anticipated|considered|likely)\s+)*(?:observed|found|identified|noted|encountered|detected"
                    r"|present|located|seen|reported|evident|apparent|visible|revealed|disclosed|discovered"
                    r"|(?:known|shown) to (?:exist|have been (?:used|present|installed|operated))|required|needed"
                    r"|necessary|anticipated|warranted|recommended|reached|penetrated|set|established|adopted|imposed"
                    r"|enacted|declared|renewed"
                    rf"|appl(?:y|icable)(?!\s+to\s+(?!{_TRACT}|(?:the|this|your) (?:proposed )?"
                    rf"(?:use|request|application|load|well|development)))"
                    rf"|(?:affect|cross)(?!\s+(?!{_TRACT}|or\b|and\b)\w)|exist|expected|pending|threatened"
                    rf"|in (?:force|effect|place)"
                    r"|on (?:the|this) (?:site|property|tract|land))\b"
                    r"(?!\s+(?:to (?:be|have)|an?|any)\b|(?<!required)(?<!needed)(?<!necessary)\s+to "
                    r"(?!(?:the|an?|any|its|our|this|your|date|exist|occur)\b)\w+|\s+as (?:an?|\w+ing)\b"
                    r"|\s+(?:by|to) (?:the )?(?:seller|owner|operator|user|buyer)\b|(?<=located)\s+by\b"
                    r"|\s+(?:on|in|by|from) (?:the|an?) (?:ground|field|plat|abstract|(?:\w+ )?survey"
                    r"|(?:prior|previous|earlier|(?:19|20)\d\d)\b))", re.I)
# "Easement ..., Volume 231, Page 45, Deed Records. Does not affect the subject tract.": the remark at an item's end
_REMARK = re.compile(r"(?P<gap>)(?:\s*(?:lines?\s+)?(?:easements?|rights?[- ]of[- ]way)\b)?"
                     r"(?:(?!\b(?:but|however|which|that|easements?|leases?|liens?|covenants?|reservations?|affects"
                     r"|crosses|burdens)\b|\.\s+(?!(?:do|does|not)\b)(?-i:[A-Z])[a-z])"
                     r"(?:[^;\n]|;(?=\s*(?:do |does |is |are )?(?:not|off-?site)\b))){0,300}?"
                     r"(?:\b(?:do|does)\s+not\s+(?:appear\s+to\s+)?"
                     r"(?:affect|cross|touch|burden|encumber|pertain\s+to|(?:lie|fall)\s+(?:in|within|on|upon))"
                     r"|\bno longer affects?|\blies outside(?: of)?"
                     r"|[,.(:;–—-]\s*(?:is |are )?not\s+(?:(?:located|"
                     rf"situated)\s+)?(?:(?:a\s+)?part\s+of|on|in|within|upon|applicable(?: to)?)|,\s*n/a"
                     r"|[,;(–—-]\s*(?:is |are |located )?off-?site"
                     rf"|[:–—-]\s*(?:hereby |intentionally )?deleted)(?=\s*(?:[.,;)\n]|$)|\s+{_TRACT})", re.I)
_UNLIKELY = re.compile(r"[\w’'() -]{0,60}?\b(?:is|are|was|were)\s+(?:considered\s+|very\s+|highly\s+)?"
                       r"(?:unlikely|absent|unnecessary|unneeded)\b"
                       r"(?!\s+to (?!(?:be (?:present|found)|exist|occur|affect)\b))", re.I)
# "a release from the tank was not observed": what is not observed is the release
_OF_IT = re.compile(r"(?<!evidence )(?<!indications )(?<!signs )(?<!presence )(?<!existence )(?<!records )(?<!use )"
                    r"(?<!types )\b(?:from|near|around|beneath|below|under|at|with|within|in|inside|of|(?<!as )for"
                    r"|(?<!as )to)\s+(?:(?:the|an?|this|that|these|those|its|former|closed|existing|on-?site"
                    r"|adjoining|adjacent|nearby|two|three|abandoned)\s+)*$",
                    re.I)
_HERE = re.compile(r"\b(?:on|at|in|within) (?:the|this) (?:(?:area|vicinity) of the )?(?:subject )?"
                   r"(?:property|site|tract|land)\b", re.I)
NONE = re.compile(r"(?:[\w’'() -]{0,50}?(?:[:(—–…]|\s-|\.{3,}|\?)|,(?= there))?[\s“\"]*"
                  r"(?:none(?=\s*(?:[.,;)\n]|$)| that\b|\s+(?:(?:is|are|was|were|has been|have been|to be)\s+)?"
                  r"(?:\w+ly\s+|now\s+)?(?:observed|found|identified|noted|known|reported|encountered|present|seen"
                  r"|detected|disclosed|revealed|recorded|filed|of record|adopted|enacted|imposed|pending"
                  r"|in (?:effect|force|place)|exists?|required|needed|applicable|anticipated|apparent|visible"
                  r"|evident|shown|on|within|affect\w*|at this time|to (?:my|our|the))\b(?! file\b))|nil|absent|n/a"
                  r"|no(?!\.?\s*#?\d)(?=[\s.,;)]*$|\.?\s+(?-i:[A-Z])[\w/ ()'’-]{2,50}[?:])"
                   rf"|there (?:is|are) none|no(?=\s+(?:no|none|not|n/a)\b)"
                   rf"|not (?:applicable(?! to (?!{_TRACT}))|observed|found|identified|noted|encountered|present"
                   rf"|required)(?! (?:on|in) (?:the|an?) (?:ground|field|survey|plat|map)\b))\b"
                   r"|(?:/\w{2,5}){0,2}(?:\s*\([^)]{1,20}\)|\)|\s+"
                   r"(?:identified|observed|found|sites?|lists?|listings?|on file|equipment|in (?:effect|force|place)"
                   r"|required|needed|present|pending|known|noted|reported|of record"
                   r"|on (?:the )?(?:site|property|tract))|\s+(?:or|and(?:/or)?)\s+[\w /-]{3,40}?){0,2}[\s|:=]+"
                   r"(?:(?:\d*\.\d+|\d/\d|TP|(?:\w+ )?(?:property|site)(?: (?:and|&) adjoining(?: \w+)?)?)"
                   r"(?: miles?)?[\s|]+)?(?:(?:0|NR|NA|n/a|none|no)(?:[\s|]+|$))+$", re.I)
# "a search was made for liens and leases, and none was found"
_NONE_FOUND = re.compile(r"(?:(?!\b(?:but|except|recorded|volume|releas\w*|satisf\w*|paid|width|amend\w*"
                         r"|plott\w*)\b)[^.\n]){0,140}?(?:\b(?:found|reported|saw|shows?) none\b"
                         r"|[;,:(.]\s*(?:and\s+)?(?:none|nothing) (?:(?:was|were|has been|have been|is|are) )?"
                         r"(?:found|observed|noted|identified|known|seen|of record)\b)", re.I)
_IF_ANY = re.compile(r"(?:(?!\b(?:plus|its|their|there(?:of|in|to)|and (?:the|all|any|unused|impacted|associated)"
                     r"|(?:penalt|amend|renew|exten|modif|assign)\w*|was|were|is|are|has|have)\b)[^:]){0,40}\b"
                     r"(?:if (?:any|encountered|present|found|needed|required|shown)"
                     r"|as may (?:exist|appear))\b", re.I)
_ANY = re.compile(r"\b(?:any(?! and all)|whether|if there (?:is|are|were)|should there be|in the event of)\b", re.I)
# words that deny the list they introduce: "the following were not observed:", not "the following were not released:"
_SIGHT = (r"(?:\w+ly |yet |been |be )*(?:observed?|found|find|identif(?:y|ied)|noted?|encounter(?:ed)?|detect(?:ed)?"
          r"|present|seen?|reveal(?:ed)?|discover(?:ed)?|evident|visible|exist|appl(?:y|icable)|affect|required?"
          r"|needed|necessary|adopt(?:ed)?|in effect|subject to|contain|show|include|of record"
          r"|(?:have |has )?(?:any )?(?:evidence|record|knowledge) of)")
_LEAD = re.compile(rf"\bnone of the following\b|\b(?:no|not|never|cannot|\w+n['’]t)(?: any| have)?(?: {_SIGHT})*"
                   rf"(?: (?:any|evidence|signs?|indications?|records?|of|on|at|in|the|this|site|property|tract))*,?"
                   rf" the following\b|\bthe following\b[^.;]{{0,80}}\b(?:not|never|\w+n['’]t) {_SIGHT}\b"
                   rf"|\b(?:no (?:\w+ )?(?:evidence|signs?|indications?|records?)|not {_SIGHT})"
                   rf"(?! (?:was|were|is|are) available)(?: [\w-]+){{0,8}}:$"
                   r"|\b(?:is|are|was|were|found|observed|has|have) no:$|\bthe following\b[^.;]{0,60}\babsent\b"
                   r"|\bno (?:mapped )?(?:sites|listings|facilities) were (?:found|identified)\b[^;]*\bthe following "
                   r"(?:databases|lists)\b", re.I)
# "no release of the lien", "none of the tanks", "did not disclose the lawsuit", "any closure of the tank": a thing
# told with "the" is there, whatever is denied of it, but for "not subject to the covenants". So it is with "no waiver
# of covenants"
THE = re.compile(rf"\b(?:the|this|these|those|said|its|their)\s+(?!following\b)"
                 rf"(?:(?!(?:{VERBS}|of|and|or|nor|an?|any|the|to|in|on"
                  r"|at|by|for|from|with|that|\w+(?<!ou)s)\s)[\w’'&./-]+\s+){0,4}$"
                  r"|(?P<deed>\b(?:releases?|satisfaction|payoffs?|payments?|discharge|dismissal|terminations?"
                  r"|abandonment|assignments?|foreclosure|cop(?:y|ies)|violations?|waivers?|amendments?|removal"
                  r"|closure|registration|investigation|sampling|testing|monitoring|remediation|plugging|extensions?"
                  r"|repeal)\s+of\s+(?:(?:an?|any|the)\s+)?(?:(?!of\b)[\w-]+\s+){0,2})$", re.I)
_SUBJECT = re.compile(r"\b(?:among|one of|subject to|(?:affected|burdened|encumbered|crossed) by|party to|under|in"
                      r"|within|inside|on)\s*$", re.I)
# what a rule matched is a statement of its own, and no thing
_SAYS = re.compile(r"(?:encroach(?:es|ing)?|c(?:an|ould)(?:not| not|['’]t)|unable|capacity|decline[sd]?|denied"
                   r"|suspended|will|not|permitted|allowed)\b", re.I)
# "no pending or, to Seller's knowledge, threatened condemnation", "has not, as of the date of this letter, adopted"
_AS_FAR = re.compile(r",?\s*\(?\bto (?:the )?(?:(?:best of )?[\w’']+(?: actual| best| current)? knowledge"
                     r"(?: and belief)?|(?:best |actual )?knowledge of (?:the )?\w+)\)?,?"
                     r"|,\s*(?:to date|as of [^,;]{4,50})(?:, by [^;]{5,60})?,", re.I)
_ADVERBS = re.compile(r"(?:\s*(?:also|yet|currently|presently|otherwise|directly|immediately|to)\b)*\s*", re.I)


def _under(gap: str, no: str) -> bool:
    """Whether what stands between a denial ("" for a "not") and a thing leaves the thing under it."""
    gap = _AS_FAR.sub(" ", gap)
    if no and _EVER.match(gap):
        return True                                          # "no evidence that the land was used as a landfill"
    if re.match(r"[^(]*\)", gap):
        return False                                         # "(not a survey matter) Oil and gas lease"
    gap = _PLACE.sub(" ", _SEEN.sub(" ", gap))
    if no:
        # "nothing was found of record as to judgment liens"
        gap = re.sub(r"^\s*(?:of record )?(?:as|with respect) to\b", " ", gap, flags=re.I)
        gap = (_PART if no == "no" else _WHOSE).sub(" ", gap, count=1)
    else:
        n = said.end() if (said := _SEEK.match(gap)) else 0
        words = gap[n:].split()
        if _ADVERBS.fullmatch(gap[:n]) and words and words[0].lower() not in ("a", "an", "any", "the"):
            return False                                     # "shall not exceed 50 MW", "has not released the lien"
        gap = gap[n:]
        if re.fullmatch(r",\s+(?:the\s+)?", gap):
            return False                                     # "although not observed, tanks are shown on the plan"
    if _BEING.search(gap) and not (_CLAUSE.search(_BEING.sub("", gap)) or _NEW.search(gap)):
        return True                                          # "no application has been denied"
    gap = _NEED.sub(" ", gap)
    # "does not require a rezoning, a plat or an SUP"
    gap = re.sub(r",(?= (?:an?|any) (?:[\w-]+ ){1,3}?or )", "", gap)
    listed = re.match(r"\s*(?:[\w’'-]+\s+){0,3}?of\s+(?:a|an|the)\s", gap, re.I)
    return not _STOP.search(gap) and (bool(listed) or not _NEW.search(gap + " "))


# one of a list's things, each with its article: "not a pit, a dump, a well or a tank"
_WORD = rf"(?!(?:{VERBS}|and|n?or|but|that|which|who)\b)[\w’'/()-]+"
_LIST = re.compile(rf"\b(?:(?:an?|any)(?:\s+{_WORD}){{1,6}}(?:,|(?=\s+n?or\b))(?:\s+n?or)?\s+){{1,12}}"
                   rf"(?=(?:an?|any)\s+(?:{_WORD}\s+){{0,4}}$)", re.I)
_LAST = re.compile(rf"(?:,(?:\s+{_WORD}){{1,8}}){{0,12}},?\s+n?or\b", re.I)


def alone(head: str, tail: str) -> str:
    """The words before a thing without the others of its list, where they are told by "or"."""
    m = "or " in head + tail and _LIST.search(head)
    return head[:m.start()] + head[m.end():] if m and (re.search(r"\bn?or\b", m[0], re.I)
            or _LAST.match(tail)) else head


@functools.lru_cache(maxsize=2)
def _ends(t: str) -> tuple[list[int], list[int]]:
    """Where the sentences of a paper end, and where the next ones begin: found once a paper."""
    at = [m.span() for m in _ENDS.finditer(t)]
    return [a for a, b in at], [b for a, b in at]


def bounds(t: str, a: int, b: int) -> tuple[int, int]:
    """The sentence that a passage stands in."""
    ends, starts = _ends(t)
    i, j = bisect.bisect_right(starts, a) - 1, bisect.bisect_left(ends, b)
    return max(starts[i] if i >= 0 else 0, a - 1200), min(ends[j] if j < len(ends) else len(t), b + 1200)


_REMAINS = re.compile(r"[^.;]{0,30}?(?:[,;]|\.\s)?\s*(?:but|however|although|though|and)\b,?[^.;]{0,40}?"
                      r"(?:\b(?:one|two|three|four|some|several|they|it|which)\s+(?:\w+\s+)?"
                      r"|(?:but|and)\s+(?:still\s+)?)(?:remains?|appears?|exists?|adjoins?"
                      r"|(?:are|were|was|is) (?:in place|installed|detected|shown|reported|registered|removed))\b"
                      r"|\s+(?:in|on|before|until) (?:19|20)\d\d\b", re.I)
# what is said of a thing's width, release or removal is not said of the thing: "Released: No", "Has the tank been
# removed? No"
_ITS = re.compile(r"^(?: lines?)?\W*(?:record(?:ed)? )?easements?\b"
                  r"|\b(?:widths?|locations?|depths?|routes?|extents?|elevations?|releas\w*|satisf\w*|paid|payment"
                  r"|dismiss\w*|discharg\w*|expung\w*|remov\w*|clos(?:ed|ure)|regist\w*|leak\w*|resolv\w*|plott\w*"
                  r"|lift\w*|repeal\w*|expired?|cop(?:y|ies)|amend\w*|convey\w*|floodway)\b", re.I)
# a question's or a form's answer: "Is there a moratorium? No.", "Any liens? Yes", "Drums No Storage tanks Yes"
_REPLY = re.compile(r"[^\n:?.;]{0,90}(?:\?\W*(?:(?:the )?(?:user|owner|seller|buyer|client|applicant|respondent)?"
                    r"(?:['’]s)? ?(?:a(?:nswer(?:ed|s)?)?|respon(?:se|ded|ds)|repl(?:y|ied)|indicated)[.:]?\W*)?"
                    r"(?:(?P<no>(?:no|none|n/a|not applicable)(?=\s*(?:[.,;)–—-]|\n|$)|\s+known"
                    r"|\s+(?-i:[A-Z])[\w/ ()'’-]{2,50}[?:])|(?:the \w+|it|we|they) "
                    r"(?:do|does|did|is|are|has|have) not(?=\s*(?:[.,;]|\n|$)))|\s*(?P<yes>yes)\b)"
                    r"|(?::|\s|\.{3,})\s*(?P<so>yes)\b)", re.I)
_NOTES = re.compile(r"\b[Yy]es\b|\s(?:[-/]|[•●▪])\s+(?!(?:n?or|and|including|such as|whether|i\.e|e\.g"
                    r"|either)\b)")
# "Tract 1 is not in Zone AE but Tract 2 is"
_CONTRAST = re.compile(rf"(?:(?!\b(?:{VERBS})\b)[^.;,\n]){{0,25}}?,?\s+(?:but|while)\s+"
                       rf"(?:(?!\b(?:not|no|nor|neither)\b)[^.;,\n]){{2,60}}?\s(?:is|are|does|do)\s*"
                       rf"(?:[.;\n]|$)", re.I)
_REASON = re.compile(r"\b(?:no (?:reason|indication|evidence)(?: to believe)?|nothing\b[^.;]{0,40}\b"
                     r"(?:suggests?|indicates?|shows?)|not the case)\s+(?:that|why|the|we)\b[^.;,]{0,60}$", re.I)
_SURE = re.compile(r"guarantee|warrant|assur|certif|confirm|verif", re.I)
_BUT_AFFECTS = re.compile(r"[^.\n]{0,60}(?:\b(?:but|and)|[,;])\s+(?:it\s+|does\s+|do\s+)*"
                          r"(?:affects?|appl(?:y|ies)|cross(?:es)?|burdens?|encumbers?"
                          r"|(?:was|were) (?:found|encountered|observed|reached|noted|identified|detected))\b", re.I)


def _taken_out(t: str, a: int, tail: str) -> bool:
    """Whether a thing is taken out of the denial that it stands in, or something of it: "no easements except ..."."""
    lifted = _LIFTED.search(tail)
    if not lifted or re.search(r"[,;]\s*(?:and|but)\b", tail[:lifted.start()]):
        return False
    other = re.match(r"\W*(?:(?:for|of|the|an?|one|two|three)\s+)*(de minimis|CREC|HREC|controlled|historical)",
                     tail[lifted.end():], re.I)
    return not (other and other[1][0].lower() != t[a].lower())


def _apart(t: str, a: int, gap: str, no: str, tail: str) -> bool:
    """Whether a thing begins a statement of its own behind a denial: "no line is near, so 40 MW ...", or the next
    item of the notes, with data of its own: "no homestead, federal tax lien of record"."""
    if re.search(r"(?:,|\b(?:and|so)|\bas\b[^,]*)\s+$" if t[a].isdigit() else r"\bso\s+$", gap):
        return True
    return bool(re.fullmatch(r"(?!\s*[\w-]+(?:ed|ing|paid|ble|ent)\s*,)(?:(?!\b(?:or|and)\b)[^,])*,\s+"
                             r"(?:(?!(?:or|and|nor)\b)[\w’'-]+\s+){0,3}", ("" if no else "x x") + gap, re.I)
                and _RECORDED.match(tail))


def _before(t: str, a: int, b: int, d: re.Match, head: str, tail: str, own: re.Match | None,
            near: bool) -> bool | None:
    """What the denial `d` that stands before a thing says of it: True, it is not so; False, it is; None, nothing."""
    gap, no = head[d.end():], (d["no"] or "").lower()
    if no == "neither" and not re.search(r"\bnor\b", tail) and re.match(
            r"\s*(?:\w+ )?(?:is|are|has|have) (?!(?:been )?(?:observed|found|identified|noted|present"
            r"|known)\b)", tail, re.I):
        return False                                         # "neither tank is registered": there are two
    if re.search(r",\s*but (?:(?:has|have|had|did|was|were|is|are)\s+)?$", head[:d.start()], re.I) and re.fullmatch(
            r"\s*(?:\w+\s+){0,2}(?:adopted|enacted|imposed|approved|passed|declared|found|observed|identified),\s+"
            r"(?:an?|any)\s+(?:[\w-]+\s+){0,2}", gap, re.I):
        return True                                          # "has discussed, but has not adopted, a moratorium"
    if own and own[0].lower() in ("denied", "suspended"):    # "no permit was denied or suspended"
        gap = re.sub(r"(?:\b[a-z-]+ed(?: on| upon)?(?:, or|,| or| nor)\s+)+$", "", gap, flags=re.I)
    if no == "without" and re.match(r" warrant(?:y|ies)\b", gap, re.I):
        return None                                          # "a deed without warranty, reserving all minerals"
    the = None if own else THE.search(gap)
    if the and (the["deed"] or near or not _SUBJECT.search(gap[:the.start()])) or _apart(t, a, gap, no, tail):
        return None
    if _BUILT.search(head) and re.search(r"easement|way|zone", t[a:b], re.I):
        return None                                          # "the house is not in the easement"
    if re.search(r"\b(?:constitutes?|represents?|poses?)\b" if no[:4] in ("abse", "lack")
                 else r"\band (?:constitutes|represents|poses)\b", gap, re.I):
        return None                                          # "the lack of closure represents a REC"
    if not _under(gap, no and ("whose" if no in ("none of", "neither", "nor") else "no")):
        return None
    front = head[:d.start()]
    if re.match("without|absence|lack", no) and not _SURE.search(head) and (
            re.search(r"\b(?:no|not|cannot|never|\w+n['’]t)\b(?:(?!\b(?:and|but|or)\b)[^,;:])*$", front, re.I)
            or no == "without" and re.match(r"[^,;:]*,[^;:,]*\b(?:no|not|cannot|never|unable"
                                            r"|\w+n['’]t)\b", tail, re.I)):
        return False                                         # "may not be built without a permit"
    if _TWICE.search(front) or no == "absence of" and "rec" not in t[a:b].lower() and (
            re.search(r"\b(?:not|cannot|unable to)\s+(?:confirm|verify)\s+(?:the\s+)?$", front, re.I)
            or re.match(r"[\w ]{0,30}?\b(?:cannot|could not)\s+be\s+(?:confirmed|verified)\b", tail, re.I)):
        return False                                         # "not free of", "not without"
    if re.match(r"\W*(?:except(?:ing)?\b(?! as\b)|other than|apart from|aside from|with the exception|but for"
                r"|save for)(?!.*\b(?:(?:controlled|historical) rec|(?-i:[CH]REC\b)))",
                front, re.I):
        return False                                         # "except for the gas station, no conditions"
    also = re.search(r"(,?)\s+and\s+[\w’' -]*$", gap, re.I)
    again = _AGAIN.match(tail) or re.search(r"\b(?:was|were)\b|encountered$", t[a:b], re.I)
    said = (_SEEN.search(gap) or re.search(rf"\b(?:{VERBS})\b", front, re.I)
            or also and also[1] and gap.count(",") == 1)
    if also and again and said and not re.match(r"\s*(?:that|which)\b", tail, re.I):
        return None                                          # "no wells were found and a tank is by the barn"
    return True


def _afterwards(t: str, b: int, e: int, head: str, tail: str, own: re.Match | None, near: bool) -> bool | None:
    """The same of what stands behind it: "was not observed", "does not affect the tract", "none"."""
    remark = _REMARK.match(t[b:b + 400])
    if remark:
        tail = t[b:b + 480].split("\n")[0]
    m = remark or _AFTER.match(tail)
    if m and near and (THE.search(head) or _REMAINS.match(t[b + m.end():b + m.end() + 200])):
        return False                                         # "the tank could not be located", "none, but two remain"
    # "does not affect Tract 1 but affects Tract 2"; a survey's "easement (not located)"
    if m and (_BUT_AFFECTS.match(t[b + m.end():b + m.end() + 90])
              or not near and re.fullmatch(r"\W*not located", m[0], re.I)
              and not re.match(r"\s+(?:on|in|within|upon|at)\b", tail[m.end():], re.I)
              or _ITS.search(m["gap"])
              or _OF_IT.search(head) and not re.search(r"(?:affect|apply|applicable|cross)$", m[0], re.I)):
        m = None
    if m and not own:
        gap = "" if THE.search(head) else _HERE.sub("", m["gap"])         # "tanks on the property were not observed"
        if not _STOP.search(_HELPS.sub("", _SEEN.sub(" ", gap or m["gap"]))):
            return True
    if not own and _UNLIKELY.match(tail) and not _OF_IT.search(head):
        return True
    if re.fullmatch(r"\s+(?:is|are|was|were|does|do|did) not\s*", tail) and (
            re.search(r"\b(?:but|and|while)\b", head, re.I)):
        return True                                          # "a plat is required, but a specific use permit is not"
    none = NONE.match(tail)
    if none and not _ITS.search(none[0]):
        return True
    none = _NONE_FOUND.match(t[b:b + 200])
    if none and (none[0].lstrip()[:1] == "(" or ":" in none[0] or re.search(r"\b(?:search|look|review|check|examin"
                                                                            r"|inspect)", head + none[0], re.I)):
        return True
    return None


def denied(t: str, a: int, b: int, near: bool = False) -> bool:
    """Whether the paper says of t[a:b] that it is not so. `near`: of a thing that counts beside the tract as well."""
    said = _REPLY.match(t[b:b + 160])
    if said:
        return not (said["yes"] or said["so"] or _ITS.search(said[0]))
    s, e = bounds(t, a, b)
    head, tail = alone(t[s:a], t[b:e]), t[b:e]
    if _CONTRAST.match(tail) or _taken_out(t, a, tail):
        return False
    own = _SAYS.match(t[a:b])
    if own and _REASON.search(head):
        return True                                          # "we know of no reason why we could not serve"
    if own and re.match(r"not\b|can|unable", t[a:b], re.I) and not _TWICE.search(head):
        return False                                         # "any use not listed is not permitted" denies by itself
    found = list(DENIER.finditer(head))
    # but not over the notes' next item: "No existing service / system impact study required"
    d = found[-1] if found and not _NOTES.search(head[found[-1].end():]) else None
    if d and own and re.search(r"(?:,|\b(?:and|so|as|we|event)\b)[^,]*$"
                               if own[0].lower() not in ("denied", "suspended", "will") else
                               r"(?:,|\band|\bso)\s+(?:the |an? |it )?(?!\w+ed\b|or\b|and\b)[\w-]+"
                               r"(?: (?:was|is|has been))?\s+$",
                               head[d.end():], re.I):
        return False                                         # "no line is near, so we cannot serve"
    told = _before(t, a, b, d, head, tail, own, near) if d else None
    if told is None:
        told = _afterwards(t, b, e, head, tail, own, near)
    return bool(leads(t, a, s, e)) if told is None else told


_JOINING = re.compile(rf"\b(?:{_ELSE})\b", re.I)


@functools.lru_cache(maxsize=4_096)                          # a list's rows are gone over again for each thing in it
def _own_row(row: str, marked: bool) -> bool:
    """Whether a line is one more item of a list whose items are marked, or are not."""
    if re.search(r":$|\bthe following\b", row, re.I):
        return False
    if marked:
        return bool(_ITEM.match(row))
    return not (_ITEM.match(row) or len(row) >= 90 or row[-1:] in (".", ":") or DATA.search(row)
                or _JOINING.search(row))


def leads(t: str, a: int, s: int, e: int, said: re.Pattern = _LEAD) -> str:
    """The words over a list that deny what they introduce, for a list's item that is no sentence of its own."""
    mark = re.search(r"(?:^|(?<=\n))\(?(?:\d{1,3}|[a-z]|[ivx]{1,4})\.\s*$", t[max(0, s - 7):s], re.I)
    s -= len(mark[0]) if mark else 0                         # the stop of "1." ends no sentence
    lead, colon, item = t[max(0, a - 600):a].rsplit("\n", 1)[-1].rpartition(":")
    if colon and _LEAD.search(lead.rsplit(". ", 1)[-1] + ":") and not (
            re.search(rf"\b(?:{VERBS})\b|\.\s", item + t[a:e], re.I) or _LIFTED.search(lead)):
        return lead + ":"                                    # "None of the following was observed: tanks, landfills"
    marked = bool(_ITEM.match(t[s:s + 12]))
    if (not s or t[s - 1] != "\n" or t[e:e + 1] == "." and not marked
            or _JOINING.search(re.sub(r"\b(?:which|that|where)\b.*", "", t[s + 2:e]))):
        return ""
    rows = t[max(0, s - 5000):e].split("\n")
    while len(rows) > 1 and _own_row(rows[-1], marked):
        rows.pop()
    row = rows[-1] if s - len("\n".join(rows)) < s else ""
    # ("The following restrictive covenants (…): Item No. 1 is hereby deleted" is one item of its own, over no list)
    whole = row[-1:] != ":" and (DATA.search(row) or re.search(
        r":(?:\s+\w|[a-z])", re.sub(r"\([^()]*\)", "", row), re.I))
    return row if (re.search(r":$|\bthe following\b|\bof$|^\W*(?:(?:features|items|conditions) )?not "
                             r"(?:observed|found|identified|noted|present|required)$", row, re.I)
                   and not whole and said.search(row.rstrip(".:") + ":") and not _LIFTED.search(row)) else ""


def named(t: str, a: int, b: int) -> bool:
    """Whether t[a:b] is only named: "any encroachments", "liens, if any"."""
    s, e = bounds(t, a, b)
    said = _REPLY.match(t[b:b + 160])
    if said and (said["yes"] or said["so"]):
        return False
    own = re.match(r"can(?:not|\b)|unable|capacity|decline|will|not\b", t[a:b], re.I)
    if _IF_ANY.match(t[b:e]) and not own:
        return True
    head = alone(t[s:a], t[b:e])
    asked = [m for m in _ANY.finditer(head) if not own or m[0].lower() == "whether"]
    gap = head[asked[-1].end():] if asked else ""
    return bool(asked) and not (_STOP.search(gap) or _NEW.search(gap + " ") or THE.search(gap))


SCOPE = re.compile(r"\b(?:(?:was|were|is|are)?\s*not (?:\w+ )?(?:engaged|retained|perform(?:ed)?|conducted|requested"
                   r"|include|address|suspected|a concern|an issue|assessed|evaluated|surveyed|sampled|tested"
                   r"|included|addressed|investigated|part of|within the scope)"
                   r"|(?:out(?:side)?|beyond)(?: of)?(?: (?:the|its|our|this))? scope|non-scope"
                   r"|excluded from)\b", re.I)
_RECORDED = re.compile(r"(?! (?:was|were|is|are|has|have)\b|[^.;]{0,60}?\b(?:n?or|included)\b)[^.;:,]{0,50}?"
                       r"(?:,? (?:in |per |under )?\b(?:vol(?:ume)?|page|doc(?:ument)?|instrument|clerk|cabinet)\b"
                       r"|\b(?:recorded|reserved|filed|of record|(?:along|across) the))", re.I)
_BUILT = re.compile(r"\b(?:houses?|homes?|dwellings?|barns?|sheds?|garages?|buildings?|structures?|improvements?"
                    r"|(?:north|south|east|west)\w* (?:part|portion|half|[\d.,]+ (?:acres|feet)))\b"
                    r"(?:(?!\band\b)[^,;]){0,30}\b(?:in|within|inside|on)\s+(?:(?:the|a|an|any)\s+)?$", re.I)
DATA = re.compile(r"\b(?:vol(?:ume)?|pages?|doc(?:ument)?|instrument|clerk|file(?= (?:no\b|num|#|\d))|cabinet|slide"
                  r"|plat|recorded|o\.?p\.?r|d\.?r|bk|pg|those of)\b|\d{4,}|\d+\s?/\s?\d+", re.I)
# "if the application is denied, ...", "should a moratorium be adopted, ...": what is told is what would follow
_WOULD = re.compile(r"(?:(?:^\W*(?:[\d.]+\s+)?(?:\w+:\s*|[\w ]{3,30}\.\s+)?|[(;:,]\s*"
                    r"|\b(?:and|or|but|may|terminate|contract|agreement|appeal|advise|customer|that|you|us)\s+)"
                    r"(?P<if>(?<!you )should(?! (?:know|note)\b)|in case|in the event(?: that)?|when|where|upon)"
                    r"|(?<!you asked )(?<!asked us )(?<!letter asked )\b(?:whether|if|unless))\b"
                    r"(?:,? (?:at any time )?(?:prior to|before|at|after) [\w ]{3,25},)?"
                    r"(?P<gap>(?:(?!\b(?:and|but|so)\b)(?:[^.;,]|,(?=[^.;]*\bor\s+$)))*)$", re.I)
_FACT = re.compile(r"denied|suspended|cannot|unable|capacity|not\b|condemnation|eminent", re.I)
_MAY_BE = re.compile(r"\b(?:may|can|could|might)\s+be\s+(?:[\w-]+(?:,| or)\s+){0,3}$|\bin the [\w ]{1,20} being $"
                     r"|\bwho(?:se)? (?:[\w-]+ )?(?:is|are) $", re.I)


def supposed(t: str, a: int, b: int) -> bool:
    """Whether t[a:b] is only what a condition supposes, and not told as a fact."""
    s, e = bounds(t, a, b)
    head, tail = alone(t[s:a], t[b:e]), t[b:e]
    c = _WOULD.search(head)
    if c and not (DATA.search(tail) and re.search(r"\d", tail)) and (
            _SAYS.match(t[a:b]) or not THE.search(c["gap"])) and (
            (c["if"] or "").lower() not in ("when", "where", "upon") or _FACT.match(t[a:b])
            or re.match(r"\s*(?:is|are) (?:encountered|found|present)\b", tail, re.I)):
        return True
    return bool(re.match(r"denied|suspended", t[a:b], re.I) and _MAY_BE.search(head))


# a heading's text that says there is none; a line of the contents
_NOTHING = re.compile(r"\s*(?:(?:there (?:is|are|was|were)|[^.\n:]{0,40}?\b"
                      r"(?:has|have|found|identified|revealed|saw)) none\b(?! of)"
                      r"|[^.\n:]{0,40}?\bnot (?:reveal|identify|find) any\b(?! \w)|not in effect\b|inactive\b"
                      r"|no (?:evidence|indications?|signs?|such)\b"
                      r"|the (?:subject )?(?:property|site|tract)(?: (?:and|or) adjoining \w+)? (?:is|was|were) not "
                      r"(?:listed|identified|found)\b)", re.I)
# "None were identified other than the pit at the gin" tells of one
_OTHER = re.compile(r"[^.;\n]{0,80}\b(?:other than|except(?: for)?|apart from) (?:an?|the) "
                    r"(?!(?:\w+ )?(?:de minimis|historical|controlled|(?-i:[CH]REC)))", re.I)
_CONTENTS = re.compile(r"\.{4,}[\s.]*(?:\d+|[ivx]+)?\s*$|^\d+\.\d[\d.]*\s[^.,;:]{5,80}\s\d{1,3}$", re.I)
# a register's own account: "The TCEQ maintains a database of registered storage tanks"; and a place, or a number,
# that makes it one of the tract
REGISTER = re.compile(r"\b(?:maintain|keep|compile|publishe)s?\b.*\b"
                      r"(?:databases?|inventor(?:y|ies)|lists?|registr(?:y|ies)|records|maps?) (?:of|which|that)\b"
                      r"|\b(?:databases?|inventor(?:y|ies)|lists?|registr(?:y|ies)|records|maps?|viewer) (?:\w+ )?"
                      r"(?:contains?|(?:is|are) maintained|(?:was|were) (?:reviewed|searched))\b"
                      r"|^\W*[\w ]+ (?:is|are) regulated\b", re.I)
PLACED = re.compile(r"\b(?:the|this|our) (?:\w+ )?(?:site|property|tract|land|owner|ranch|lease)\b"
                    r"|\b(?:adjoin\w*|one|two|three|four|five|six|several|north|south|east|west|feet|miles?)\b", re.I)
_LISTS = re.compile(r"\s+(?:databases?|lists?|inventor|registr)")
_TITLE = re.compile(r"(?:/\w+)?\)?(?: \((?-i:[A-Z]{2,5}s?)\))?(?: status)?(?:[.:]| [–—-](?= the\b))\s+", re.I)


def _none_under(pat: str, t: str, a: int, b: int, at: int, inline: bool, end: int) -> bool:
    """Whether the text at `at`, under the heading that names t[a:b], denies the thing where it next names it."""
    found = (x for x in re.compile(pat, re.I).finditer(t, at, end if inline else at + 400)
             if not _LISTS.match(t[x.end():x.end() + 12]))
    m = next(found, None)
    if not m:
        return False
    s, e = bounds(t, *m.span())
    if not denied(t, *m.span()) and not ("asbestos" in pat and SCOPE.search(t[s:e])):
        return False
    if re.search(r"\b(?:other|additional|further)\b[^.;]{0,30}$", t[s:m.start()], re.I):
        return False                                         # "Tanks: two, by the barn. No other tanks were found"
    thing = re.escape(t[a:b].rstrip("s)").split()[-1])
    return s <= at + 1 or not (inline or re.search(rf"\b{thing}", t[at:s], re.I))


_SENTENCE = re.compile(rf"\b(?:{VERBS}|represents?|constitutes?|fail(?:s|ed)|discloses|indicates|reveals|confirms"
                       r"|needs|encroach(?:es|ed)|cannot|\w+n['’]t)\b", re.I)


_ANYTHING = re.compile(r"\W*(?:\w{1,3}[.)]\s+)?any\b", re.I)
# a row with a thing of its own: "Oil and gas leases of record: none" is no answer to "Easement to Sample Coop."
_ROW_OF = re.compile(r"\W*(?:\w{1,3}[.)]\s+)?[\w’'(),/ -]{0,40}?\b(leases?|liens?|easements?|covenants?|restrictions?"
                     r"|tanks?|[ua]sts?|landfills?|wells?|moratori\w+|minerals?|encroachments?|fences?|gaps?|gores?"
                     r"|pipe ?lines?|litigation|suits?|condemnation|judgments?|asbestos)\b"
                     r"[\w’'(),/ -]{0,40}?(?::|\.{3,}|\?)", re.I)


def heading(pat: str, t: str, a: int, b: int) -> str:
    """"none" where t[a:b] is a heading over words that say there is none; "name" in a line of the contents or of the
    acronyms; "" where it is neither."""
    top, end = t.rfind("\n", max(0, a - 120), a) + 1, t.find("\n", b, b + 200)
    end = len(t) if end < 0 else end
    if not top and a > 119 or end - b > 199:
        return ""
    if (_CONTENTS.search(t[top:end]) or t[a:b].isupper() and re.match(rf"[\s:=–—-]+(?:{pat})", t[b:b + 60], re.I)
            or re.fullmatch(rf"\W*(?-i:C?REC|HREC|UST|AST|L?PST|ACM|PVR)s?[\s:=(–—-]+(?:{pat})"
                            rf"(?:[- ]containing (?:building )?materials?)?\W*", t[top:end], re.I)):
        return "name"
    here = _TITLE.match(t[b:b + 14])                         # "Moratorium. There is none."
    at = b + here.end() if here else end + 1
    line = t[top:end] if not here and t[end - 1] == "." else ""      # a whole sentence is no heading over the next
    if _SENTENCE.search(line or (t[top:b] if here else "")) or line.count(" ") > 5 and not (
            _ANYTHING.match(line)):
        return ""                                            # "This represents a recognized environmental condition."
    if at - top > 90 or _CLAUSE.search(t[top:a] + t[b:at - 1].rstrip(": ")) or DENIER.search(t[top:a]) or (
            DATA.search(t[top:at]) or re.search(r"\d|\b(?:yes|present|removed)\b", t[b:at], re.I)):
        return ""
    row = None if here else _ROW_OF.match(t[at:at + 90])
    if row and row[1].lower().rstrip("s") not in t[top:end].lower():
        return ""
    while (said := t[at:bounds(t, at, at + 1)[1]]) and REGISTER.search(said) and not PLACED.search(said):
        at += len(said) + 2
    if _NOTHING.match(t[at:at + 80]) or NONE.match(t[at:at + 80].split("\n")[0]):
        return "" if _OTHER.match(t[at:at + 160]) else "none"
    if re.search(r"\b(?:observed|found|noted|reported)\b", t[b:at], re.I):
        return ""
    return "none" if _none_under(pat, t, a, b, at, bool(here), end) else ""
