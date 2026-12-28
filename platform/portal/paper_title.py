"""Papers of title: the rules that find what they tell, and what tells a finding from a mention (diligence.py)."""
import functools

import paper_patterns as re
from denials import DATA, DENIER, NO, NOT, THE, bounds, leads, supposed
from paper_mentions import NEAR, NO_ACCESS, STRUCK, Mention, access, encroachments, given, wanted

# What title papers say, in parts. Up to 80 letters of one sentence: a rule with that bound is read again from the first
# comma of what it matched and does not tell.
_ON = r"(?:[^.;\n]|\.(?=\d)){0,80}?"
_ROAD = r"(?:(?:public|dedicated|open|county) )?(?:road|street|highway|right[- ]of[- ]way)s?"
_OURS = r"(?:the|this|your|our|said)"
# a tract that no road reaches: it touches none; nobody has granted a way to it; it is entered by leave alone
_NO_ROAD = (rf"(?:{NOT}|neither|nor)(?: (?!that\b|whether\b)\w+){{0,3}}? (?:adjoin|abut|front|touch|reach|border"
            rf"|accessible)\w*(?: (?:up)?on| from| by)? (?:an?|any) {_ROAD}"
            rf"|(?:{NOT}) show (?:an?|any) {_ROAD} (?:touch|adjoin|reach|serv)ing"
            rf"|(?:adjoins|abuts|fronts on|touches) no {_ROAD}|no {_ROAD} (?:adjoins|touches|reaches|serves|leads to)"
            rf"|(?:no|without|lacks) (?:any )?(?:road )?frontage (?:up)?on (?:an?|any) {_ROAD}"
            r"|(?:surrounded|enclosed)\b[^.;\n]{0,30}?\bby (?:"
            r"(?:the|lands?|property|tracts|of|owned|by) ){0,4}others?"
            r"|(?:entered|reached|accessible) only (?:by boat"
            r"|(?:through|over|across|from|by crossing)\b[^.;\n]{0,40}?\b"
            r"(?:neighbou?r\w*|ranch|others?|adjoin\w*|pasture))")
_NO_WAY = (r"(?:no|nothing|without|(?:not|\w+n['’]t) (?:find|any))\b[^.;\n]{0,60}?\b"
           r"(?:ingress(?: (?:and|or) egress)?|way (?:in|out)|outlet to|right of access|means of access"
           r"|(?:easement|way)\b[^.;\n]{0,50}? (?:for its benefit|in its favor)"
           r"|(?:gives?|grants?|granting|lets?|allows?|entitles?)\b[^.;\n]{0,40}? (?:road|access|cross)"
           r"|(?:right|means|permission) (?:to|of) (?:use(?! the surface)|cross|reach(?:ing)?|pass(?:age)?"
           r"|get(?:ting)?))|(?:given|granted) (?:nobody|no one) an? (?:right|easement)"
           r"|only (?:entry|entrance|way (?:in|to)|approach|access)\b[^.;\n]{0,80}? "
           r"(?:owns|owned by|belong\w*|across (?:the |a |our )?neighbou?r\w*|by (?:boat|water))"
           r"|\w+n['’]t (?:have )?any (?:(?:legal|recorded|public) )?access"
           r"|(?:through|across|over) [^.;\n]{0,40}\b(?:pasture|land|ranch|place)\b[^.;\n]{0,40}\.\s[^.;\n]{0,40}\b"
           r"(?:no paper|nothing (?:in writing|on paper|of record))"
           r"|no way to (?:reach|get to|enter|drive to) (?:the|this|our|your)"
           r"|no (?:\w+ )?easements? (?:leads? to|serves?|reach(?:es)?)"
           r"|no easement\b[^.;\n]{0,30}? (?:between|intervening)"
           r"|(?:only|merely) (?:permissive|oral|verbal|informal) access"
           r"|access\b[^.;\n]{0,40}? (?:land|tract|property) has none"
           r"|(?:no one|nobody|never) (?:ever )?(?:got|obtained|had|been given|signed) (?:an? |any )?"
           r"(?:\w+ )?easement from|(?:been |always )cross(?:ed|ing) (?:(?:the|his|her|their|a) )?[\w’'-]+ "
           r"(?:land|field|pasture|place|ranch|property|tract)"
           r"|(?:road|lane|track|drive) (?:that |which )?(?:belongs to|is owned by) "
           r"(?:somebody|someone|others|(?:the|a) (?:neighbou?r|stranger))"
           r"|never had an? (?:road|way in|outlet)(?! (?:across|over|through|on))"
           r"|(?:want|absence) of (?:(?:an?|legal|recorded) ){0,2}(?:right of )?access"
           rf"|access\b[^.;\n]{{0,40}}? (?:{NOT}) (?:been |be )?"
           rf"(?:established|shown|documented|granted|secured|of record)"
           r"|cut (?:\w+ ){0,3}?off from (?:the|any) (?:\w+ )?(?:road|highway)"
           r"|(?:access|entered|reached|go)\b[^.;\n]{0,60}? (?:by|under) (?:the |an? )?"
           r"(?:(?:permission|leave|courtesy|good ?will|sufferance) of|(?:oral|verbal|revocable) )"
           r"|access\b[^.;\n]{0,60}? (?:permissive|revocable)|access is (?:by|over) an? unrecorded"
           r"|(?:road|lane|drive)\b[^.;\n]{0,60}? for which (?:nothing|no (?:easement|paper|grant)) "
           r"(?:was|is|has been) (?:ever )?(?:recorded|signed|given|found)"
           rf"|(?:lets|allows) (?:{_OURS} )?(?:seller|owners?|us|him|them) (?:to )?(?:use|cross) "
           rf"(?:it|the (?:\w+ )?road)"
           r"|access(?: of record| to an? public (?:road|street))?\s?(?:[:?–—-]|\.{2,})[\s.]{0,9}"
           r"(?:none|no(?=\W*(?:\n|$))|yes[\W_]{0,7}no[\W_]{0,5}x\b)|access (?-i:N)(?=\s*(?:\n|$))")
# a debt or a judgment that stands against the land or the seller
_DEBT = r"(?:them|(?:the )?(?:taxes|cost|balance|amount|price|work|labor|unpaid|assessments?))"
_LIEN = (r"deeds? of trust(?! records)|no liens (?:but|except|other than) (?:for )?(?:the|that|those)"
         r"(?! (?:lien )?(?:of |for )?(?:current|taxes|standby))"
         r"|(?-i:D/T|DT)\b(?:,? (?:to|dated|from)\b|[^.;\n]{0,50}?\$)|(?-i:DOT)\b(?: dated\b|[^.;\n]{0,50}?\$)"
         r"|(?:vendor['’]?s?|owelty|paving|assessment|support|hospital|m ?& ?m|first|second|unreleased) liens?"
         r"|(?:one|two|three|four|five|several) (?:[\w’'-]+ )?liens\b|lien affidavits?"
         r"|affidavit\b[^.;\n]{0,60}? claim(?:s|ing) \$|(?:affidavit|notice|claim|transfer|note)(?: claiming)? "
         r"(?:of |and |an? |that ){1,2}(?:tax )?lien|lien (?:(?:up)?on (?:the|this|all|our|your) (?:[\w.,-]+ ){0,2}"
         r"(?:land|tract|property|acres|ranch|farm|place)|against|in favor of|to (?:the )?(?-i:[A-Z])\w*"
         rf"|of (?:the )?(?!(?:insured|(?:jan|febr)uary|march|april|may|ju(?:ne|ly)|(?:sept|octo|nov|dec)\w*ber)\b)"
         rf"(?-i:[A-Z])\w*|(?:held|filed|claimed) by|(?:retained|reserved|created|given) in|for (?:\$|{_DEBT})"
         rf"|remains)"
         r"|following liens|(?<=\$)[\d,.]+ (?:open|unreleased|not released)|liens?\? (?:A\W+)?(?:yes|one|two)"
         r"|(?:put|placed|filed|holds|claims|has|gives? (?:it|them)) an? (?:[\w’'-]+ ){0,2}lien"
         r"|liens?: (?=[^\n]{0,60}(?:\$|\b(?:loan|note|mortgage|credit)\b))|liened|lien ?holders?"
         r"|(?:[\w’-]+['’]s|its|their) lien(?! (?:rights|waivers?|claimant|department))"
         r"|(?:stands|given|held|pledged) as (?:security|collateral) for"
         r"|mortgage(?:d|s)? (?:to|held by|in favor of|of \d{4}|dated|recorded|still|remains)"
         r"|loans?\b[^.;\n]{0,20}? on (?:the|this) (?:land|tract|property)"
         r"|(?:note|loan|debt)\b[^;\n]{0,40}\bsecured by (?:(?:the|this|our|your) (?:land|tract|property)"
         r"|[\d.,]+ acres)|(?:unpaid|unsatisfied|outstanding) judgments?|judgment (?:debtor|creditor)"
         r"|judgment (?:for|of) [^.;\n]{0,40}?\$|(?:took|has|holds|recovered) (?:an? )?judgment"
         rf"|judgments?\b{_ON}\b(?:against (?:the (?:seller|land|tract|property|(?:record )?owner)|(?-i:[A-Z])\w*)"
         r"|in favor of)|(?:judgment|was|been) abstracted|abstracted (?:in|on)"
         r"|attache[sd] to (?:all|the|this)(?: [\w-]+){0,4} (?:land|tract|property)"
         r"|posted (?:the \w+ )?for (?:foreclosure|sale (?:on|at the) "
         r"(?:january|february|march|april|may|ju(?:ne|ly)|august|\w+ber|tuesday|the first|courthouse))"
         r"|foreclosure (?:sale )?(?:is |has been )?(?:set|posted|scheduled)"
         r"|notice of (?:foreclosure|(?:substitute )?trustee['’]?s sale)|substitute trustee(?!['’]?s)"
         r"|liens\W{0,3}\n\W*\d+\W+[^\n]*\$|section 12\.007|notice of pendency"
         r"|(?:claim|affidavit|notice)\b[^\n]{0,90}? chapter 53"
         r"|(?:m ?& ?m|mechanic['’]?s?|judgments?|tax|support|liens)\s?: ?[1-9]\d?(?= ?\()")
_BUILDING = (r"(?:buildings?|house|barn|shed|shop|garage|warehouse|walls?|fence|dock|sign|eaves?|roof|drive(?:way)?"
             r"|slab|patio|porch|canopy|tank|hangar|paving|parking lot|pump house|pens?|columns?|anchors?|carport"
             r"|deck|pool|trailer|mobile home|culvert|foundation|pavement|balcony|silo|corral|stable|billboard|bridge"
             r"|ramp|steps)")
# a boundary, and not a water line
_LINE = r"(?<!water )(?<!sewer )(?<!power )(?<!gas )(?<!electric )(?<!transmission )(?:lines?|boundary)"
_WAY = r"(?:easements?|esmts?|rights?[- ]of[- ]way|r\.?o\.?w\.?|r/w)"
# over the place of the instrument in the records: "easement dated ..., recorded in Volume 470, Page 25, for a ..."
_DATED = rf"{NEAR}(?:\b(?:recorded|volume|document)\b{NEAR.replace('80', '140')})?"
_PIPE = (r"(?:pipe[- ]?lines?(?! (?:road|street|avenue|lane|drive)\b)|lines? of pipe|gas (?:lines?|transmission)"
         r"|(?<!and )(?<!& )gas company|(?-i:Gathering)|gathering (?:lines?|systems?)|midstream|products? line"
         r"|crude[- ](?:oil|lines?|transport\w*)|carbon dioxide|flow ?lines?|transport\w*(?: of)? (?:oil|gas))")
_GRID = (r"(?:(?<!gas )(?<!water )transmission(?! of (?!electric))|electric(?:al)? (?:line|transmission)|power lines?"
         r"|oncor|aep|cps energy|centerpoint|lcra|electric coop|(?:single|double|two)[- ]circuits?"
         r"|[\d,]+[- ]?(?:kV|kilovolt|volt)|high[- ]voltage|high[- ]?lines?|electric towers?)")
_LAY = r"right to (?:lay|build|place|construct|erect|operate|maintain|run)\b[^.;\n]{0,60}?"
# what an easement serves, before the word, and behind it: for whom, and for what
_SERVES = (r"(?:utility|drainage|access|(?:ingress(?: and |[-/ ]))?egress|road(?:way)?"
           r"|water(?: ?(?:line|main|meter))?|sewer|telephone|communications?|cable(?: television| TV)?|blanket"
           r"|fiber[- ]optic|aerial|lift station|channel|canal|ditch|distribution|sanitary control"
           r"|irrigation(?: canal)?|electric(?:al)?(?: facilit(?:y|ies))?(?! line))")
_HOLDER = (r"(?:telephone|telegraph|cable|communications?|water (?:supply|control|district)|utility|drainage"
           r"|electric co-?op(?:erative)?|the city)")
_FOR = (r"(?:water (?:line|main|pipe ?line)|(?:sanitary |storm )?sewer|drainage|cable|telephone|lift station|ingress"
        r"|access|passage|road(?:way)?|channel|canal|utilities|distribution)")
# the rows under a heading, up to the next one in capitals
_ROWS = r"(?!\.)\W{0,3}\n(?:(?!(?-i:[A-Z][A-Z ,&]{3,40}\W*\n))[^\n]{0,200}\n){0,5}?[^\n]{0,60}?"
# minerals by a word that does not say whose they are: _minerals looks for that round it
_PLAIN = (r"(?:(?:minerals|royalty)(?! (?:ltd|llc|inc|company|endorsement|partners)\b)"
          r"|oil(?:,| and|, and| &| or) gas(?! (?:and mineral |mineral )?leases?\b)|O\.?&? ?G\.?&? ?M(?!\.? leases?)"
          r"|royalties|coal|lignite|hydrocarbons|caliche|sand and gravel)")
# a lawsuit that is not over, and land that a public body is taking
_SUIT = (r"(?:(?:suits?|case(?! files?\b)|action(?! items?\b)|appeal|litigation|petition|cause no\. ?[\w-]+)\b"
         r"(?:[^.;\n]|\.(?= \d)){0,90}?\b(?:pending(?! the)|on the docket|before the|(?:is|been) on file"
         r"|(?:still|is|are) (?:open|active|alive)|not been (?:tried|decided)|will be (?:tried|heard)"
         r"|set (?:for (?:trial|the)|on the)|awaiting trial|no trial date|on appeal"
         r"|(?:was|were|been) (?:filed|brought|commenced|begun))"
         r"|pending (?:(?!condemnation)\w+ ){0,3}(?:suit|case|action|appeal|divorce)|sued|(?:is|are|anyone) suing"
         r"|(?:filed|brought) (?:(?!condemnation)[\w-]+ ){0,4}(?:suit|action)\b(?! to condemn)"
         r"|pendency of (?:an? )?(?:suit|action)|asks? the court to(?! appoint)"
         r"|suit (?:against|with) [^.;\n]{0,40}? over the (?:fence|line|boundary|land|title)"
         r"|(?:suit|action) (?:for specific performance|under)|while the (?:case|suit) goes on|section 12\.007"
         r"|(?:suit|action) to (?:partition|quiet|cancel|set aside|rescind|reform|establish|remove)"
         r"|(?:boundary|title|partition) (?:suit|case|action)(?! (?:in|of) \d| items?\b)"
         r"|served with (?:an? |the )?(?:petition|citation|suit)"
         r"|petition (?:which |that )?(?:asks|claims|seeks|alleges)|notice\b[^.;\n]{0,80}? in cause"
         r"|in (?:litigation|court over)|being litigated|litigation (?:over|about|between|with|among)"
         r"|trespass to try title|declaratory judgment|(?:petition|application)\b[^.;\n]{0,40}? (?:to|for) (?:the )?"
         r"(?:quiet|partition|set aside)|plaintiffs?\b[^.;\n]{0,60}? (?:claim|ask|seek)s?"
         r"|v\. [^\n]{0,80}\n(?:[^\n]{0,80}\n){0,2}?[^\n]{0,40}?status\W{1,3}(?:open|pending|active)"
         r"|suits?(?: \w+){0,3}\s?[:?.] (?:A\d{0,3}\. )?(?:yes|one)|suits\W{0,3}\n[^\n]{0,20}?cause\b)")
_TAKE = (r"(?:(?:will|to) (?:\w+ or )?condemn|condemn if (?:necessary|need)|being condemned|(?:is|are) condemning"
         r"|(?:state|county|city|department|district|authority|commission)\b[^.;\n]{0,80}?\btak(?:e|ing)"
         r"(?: (?:the|an?|about|another))?(?:(?: (?:(?:north|south|east|west)\w*|front|creek|[\d.,]+)){0,3} "
         r"(?:acres?(?!-)|feet (?:along|off|of (?:the|our|your) (?:land|tract|property|front))|strip|frontage|bottom)"
         r"| (?:land|property) (?:needed|required|for)| (?:it|them)(?! (?:up|over|on|in|to)\b))"
         r"|(?:proposed|planned) taking|possession and use agreement|special commissioners"
         r"|commissioners (?:(?:were|have been) )?appointed(?! an?\b)|commissioners\b[^.;\n]{0,40}? award(?:ed)?"
         r"|landowner['’]s bill of rights|amount of the award)")
# a denial in short, for what is looked for again and again in a long paper
_NAY = r"(?:n['’]t|\b(?:not|never|neither))"
_ENDED = re.compile(r"(?:(?!\b(?:not|never|but|and|will|shall|must|be|to the extent)\b)[^.;]){0,60}?\b"
                    r"(?:was|were|has|have|is|are)\s+(?:been\s+|fully\s+"
                    r"|(?:satisfied|abandoned|paid|settled) and\s+)*"
                    r"(?:released|expunged|terminated|expired|satisfied|vacated|dismissed|withdrawn|cancell?ed"
                    r"|paid (?:off|in full)|bonded (?:around|over))\b"
                    r"(?!\s+(?:as to|in part|only|upon|when|if))"
                    r"|(?:(?!\b(?:not|never|but|and|will|shall|must|be|if|when|until)\b)[^.;]){0,60}?"
                    r"(?:\s(?:expired\b|(?:terminated|ended|lapsed)\b(?=\s+(?:in|on|by)\b|\s*(?:[.;,]|$)))"
                    r"|\bwas (?:released|terminated|dismissed) when\b)", re.I)
_FORM = re.compile(r"following restrictive covenants? of record itemized below"
                   r"(?:\s*\((?:we|the company) must (?:either )?insert specific recording data or delete this"
                   r" exception\.?\))?[:.]*(?P<data>[\s\S]{0,400}?)(?=\n\s*\(?(?:2|3|b)[.)]|$)", re.I)
_RIGHTS = re.compile(r"rights|interest|estate|^oil", re.I)
# what goes with the land that is sold: "the mineral rights are included in the sale"
_SOLD = re.compile(r"[^.;]{0,40}?\b(?:(?:is|are|be) (?:also )?included\b"
                   r"|(?:will|shall|to) (?:also )?(?:be )?(?:includ|convey|pass|transfer|go)"
                   r"|(?:pass|go|run|convey)(?:es)? with\b|owned by (?:the )?seller)", re.I)
_CONVEYED = re.compile(r"\b(?:convey|includ|pass|transfer|own|sold|go with)\w*", re.I)
_NOTICE = re.compile(r"may not be covered by the policy|unwilling to insure title"
                     r"|exclusion or exception to the minerals|obligation to determine the ownership"
                     r"|optional endorsements|insures? against damage", re.I)
_BLANKET = re.compile(r"all leases, grants, exceptions,? or reservations of coal, lignite, oil, gas,? and other "
                      r"minerals|there may be leases, grants, exceptions,? or reservations of mineral", re.I)


# (but "deleted to the extent they violate 42 USC 3604(c)" deletes nothing)
_GONE_BEFORE = re.compile(r"\bnone of record\b|\bdeleted\b(?! (?:to the extent|as to|upon|if|insofar))", re.I)


def _form_covenants(x: Mention) -> bool | None:
    """The State's form of a commitment: "1. The following restrictive covenants of record itemized below": they are
    there where recording data follow, and not where the item is deleted."""
    f = _FORM.search(x.t, max(0, x.a - 80), x.b + 700)
    if not f or not f.start() <= x.a < f.end() or _GONE_BEFORE.search(x.t[f.start("data"):max(x.a, f.start("data"))]):
        return None
    data = re.split(r"\bnone of record\b", f["data"], maxsplit=1, flags=re.I)[0]
    # (but "deleted to the extent they violate 42 USC 3604(c)" deletes nothing)
    gone = re.search(r"\bdeleted\b(?! (?:to the extent|as to|upon|if|insofar))",
                     re.sub(r"[^.]*\brace\b[^.]*", "", data), re.I)
    return bool(DATA.search(data)) and not gone


# who keeps the minerals: before the word, and behind it
_KEEP = (r"(?:reserv\w*|retain\w*|except(?:s|ed|ing)?|withh[eo]ld\w*|held (?:back|on to)|ke(?:ep|eps|pt)"
         r"|sever(?:ed|s|ance)|sav(?:es|ing))")
_ROOM = r"(?:(?!\b(?:easements?|way|pipe\w*|leases?|roads?|company|right to)\b)[^;\n]){0,80}?"
_KEPT = re.compile(rf"\b{_KEEP}\b{_ROOM}$", re.I)
_OWNERS = re.compile(r"\b(?:owners?|holders?) of (?:(?!own|land)[\w%-]+ ){0,5}$|(?-i:\bMD\b) (?:[\w/]+ ){0,3}$"
                     r"|\b(?:undivided|perpetual|non-?participating)\b[^,;]{0,40}? interest in "
                     r"(?:the |all |and to )*$|(?<!seller )(?<!grantor )\b(?:owns?|holds?) (?:an? )?"
                     r"(?:undivided )?[\d/.%]+ (?:of |percent |the |all )*$"
                     r"|\b(?:heirs|others|third part(?:y|ies)|the state|royalty company"
                     r"|(?:former|prior|earlier) owners?|grantors?|parties"
                     rf"|sisters?|brothers?|children|family)\W{{1,2}}(?:which |who )?(?:still )?"
                     rf"(?:owns?|holds?|claims?|ha(?:s|ve))\b(?! no\b){_ROOM}$"
                     r"|\b(?:outstanding|\d/\d+(?:th|ths)?|one[- ]\w+th|term|perpetual) "
                     r"(?:and |of |the |outstanding )*$|(?<!be )\b(?:sold|conveyed|deeded)(?: off| away)? "
                     r"(?:(?:all|half|most|the|of|his|her|their|its|[\d/]+) )*$"
                     r"|\bsurface and (?:an undivided )?(?:[\d/.%]+|half|\w+-\w+) (?:percent )?of (?:the |all )*$"
                     r"|\bonly (?:[\d/.%]+|half|one[- ]\w+|an? \w+) (?:percent )?of (?:the |all )*$", re.I)
_LEFT = re.compile(rf"(?:\s*\n|[^\w\n]*){_ROOM}\b(?:{_KEEP}(?! (?:no|none|neither)\b)|outstanding|undivided"
                   rf"|(?:owned|held) by|belongs? to|vested in"
                   r"|(?:sold|went|deeded|conveyed|left|devised|passed) (?:them )?(?:in \d+ )?to"
                   r"|conveyed in (?:volume|document))\b(?! (?:the |our |one )?(?:same |present )?"
                   r"(?:seller|grantor|owner of the surface|owner|buyer|you|purchaser)\b)"
                   r"|\W*(?:will )?(?:stay|remain)(?:s|ed)? (?:with|in) (?!the (?:land|surface|tract|buyer))"
                   r"|\W{1,3}(?:the )?(?:seller|grantor|surface owner) (?:0|none)\b|\W{1,3}to the state\b", re.I)
# "Minerals: Example Ranch Ltd., 25 percent; ..."
_SHARES = re.compile(r"\s?(?::|\.{3,})\s[^;\n]{0,60}?(?<![\d.])(?:\d\d?(?:\.\d+)? ?(?:%|percent)|\d/\d+)", re.I)
# "Conclusion: the seller holds all of the minerals"
_WHOLE = re.compile(rf"\b(?:seller|grantor|you|buyer) (?:now |will )?(?:holds?|owns?|gets?) (?:all|100 ?%|the whole) "
                    rf"(?:of )?(?:the )?(?:minerals?|oil|it|them)\b(?![^.;\n]*\b{_KEEP}\b)", re.I)
_GO = r"(?:convey(?!anc)|includ|pass|transfer|sell|sold|carr|cover|insur|own(?!er)|have\b|come to)\w*"
_NOT_SOLD = re.compile(rf"(?:{_NAY}|\bno|\bnor)\b[^,;]{{0,50}}?\b{_GO}\b[^,;]{{0,40}}@"
                       rf"|@[^,;]{{0,30}}?\bnot (?:be )?{_GO}|\bno (?:\w+ )?@[^,;]{{0,30}}?\b{_GO}"
                       rf"|\b(?:excluding|without|less) (?:[\w,]+ ){{0,3}}@"
                       r"|\b(?:gets?|receives?|acquires?|buys?|takes?) (?:no|none of the) @", re.I)


def _minerals(x: Mention) -> bool | None:
    """The form's notice on minerals and its exception of them by rote; minerals that go with the land sold."""
    if _NOTICE.search(x.t[x.s:x.e]) or any(
            m.start() <= x.a < m.end() for m in _BLANKET.finditer(x.t, max(0, x.a - 120), x.b + 40)):
        return False
    if _between(_WHOLE, x.t, x.e, len(x.t)) and not re.search(r"\b(?:if|whether|unless)\b", x.tail, re.I):
        return False
    if re.match("surface", x.what, re.I) and re.search(r"\b(?:leas\w+|rent\w*|tenant|grazing"
                                                       r"|hunting)\b", x.t[x.s:x.e], re.I):
        return False                                         # "the hunting lease is of the surface only"
    if re.search(r"\bno $", x.head, re.I) and re.match(r"[^.;]{0,60}?\b(?:has|have|was|were) (?:ever )?(?:been )?"
                                                      r"(?:created|reserved|severed|sold)\b", x.tail, re.I):
        return False
    if re.search(
            r"\bno (?:[\w-]+ )?severance of (?:the |any )?$|\bleases? of the surface (?:or|nor|and) (?:the )?$",
            x.head, re.I) or x.what[:3].lower() == "oil" and (
            re.search(r"\bleases? (?:for|of|covering) (?:all )?(?:the )?"
                      r"(?:(?:coal|lignite|sulphur),? )*$", x.head, re.I)):
        return False                                         # "no severance of the mineral estate"; a lease of them
    if re.match(r"[^.;]*\bwithout (?:any )?(?:exception or )?reservations?\b(?! of)", x.tail, re.I):
        return False
    if re.match(r"\s*(?:(?:owned|held) by (?:the )?(?:seller|grantor)|to (?:be )?convey(?:ed)?)\W+"
                r"(?:0 ?%|0(?:\.0+)? percent|none|zero)|\W+none (?:is |are )?"
                r"(?:owned|held|conveyed|to be conveyed)\b", x.tail, re.I):
        return True                                          # "mineral estate owned by seller: 0%"
    if re.search(r"\b(?:conveys?|sells?|sold)\b(?:(?!\bexcept)[^.;])*\b(?:together with|including)\s+"
                 r"(?:all\s+|of\s+|the\s+)*$",
                 x.head, re.I):
        return False                                         # "conveys the property, together with all oil and gas"
    if re.search(r"\bfor (?:the|his|her) (?:[\w’'-]+ )?life\b[^\n]{0,200}?\bdied\b"
                 r"|\b(?:came|went|deeded|sold|conveyed|bought) (?:\w+ ){0,4}back\b"
                 r"|\b(?:(?:conveyed|sold|deeded|assigned|left) "
                 r"(?:it|them|(?:the|their|his|her|its) (?:minerals|interest|share))"
                 r"|(?:it|they) (?:came|passed|went)) to (?:the seller|you|the (?:surface owner|owner of the))\b"
                 r"|\b(?:was|were|has been|have been) (?:conveyed|sold|deeded|assigned) to "
                 r"(?:the seller|you|the buyer)\b(?!['’]s)|\b(?:reverted|reunited|merged with the surface)\b"
                 r"|\bin one ownership\b|[;(,] ?expired\b|\b(?:is|are) (?:now )?(?:one|whole) again\b"
                 r"|\b(?:again|both) in one\b|\b(?:struck|deleted|taken out)\b"
                 r"|(?:^|\bminerals?)(?: estate| rights)? (?:will |have |has )?(?:go|pass|come|stay)"
                 r"(?:e?[sd])? with the (?!seller|grantor)|\b(?:it|they|reservation|royalty) (?:has |had )?"
                 r"(?:ran out|expired|ended)\b|\breservation\b[^.;]{0,40}? is over\b"
                 r"|^ to the (?:surface owner|owner of the)\b", x.tail + "".join(_beside(x, 2)), re.I):
        return False                                         # what the surface's owner has again
    if re.match(r"\W*(?:it|they|the seller) (?:got|gets?|owns?|ha(?:s|ve|d)|holds?)"
                r" none\b", "".join(_beside(x, 1)), re.I):
        return True
    if re.match(r"\s*\?\W*(?:A\W+)?no\b", x.t[x.b:x.b + 40], re.I) and re.search(
            r"\b(?:own|convey\w*|include|get)\b", x.head, re.I):
        return True                                          # "Do you own the minerals? No."
    clause, tail = (re.split(r"[,;] (?:and|but|so that|while) ", y) for y in (x.head, x.tail))
    clause, tail = clause[-1][-160:], tail[0][:200]
    if re.search(rf"\b{_KEEP}\s+(?:no|none of|neither)\s+(?:[\w-]+ ){{0,2}}$|\bright to (?:except|add)\b"
                 r"|\b(?:wherever|whenever|where|when|if|whether) (?:the |your )?$"
                 rf"|\b(?:would(?: have)?|(?:would like|wants?|asks?|asked|proposed|offered) to)"
                 rf" {_KEEP}\b", clause, re.I) or (
            re.match(r"[^.;]{0,40}?\b(?:not|never) (?:been )?(?:severed|separated|cut off|reserved)\b"
                     r"| (?:is|are) (?:now )?(?:leased|under lease)\b", x.tail, re.I)):
        return False
    plain, kept = re.fullmatch(_PLAIN, x.what, re.I), _KEPT.search(clause)
    if plain and _NOT_SOLD.search(clause + "@" + tail):
        return not supposed(x.t, x.a, x.b)
    before = clause[:kept.start()] if kept else clause if re.match("reserv", x.what, re.I) else ""
    if re.search(rf"\b(?:no|none of|neither|{NOT})\b[^,;:]{{0,70}}$"
                 rf"|\bwithout (?:(?!warrant)\w+ ){{0,2}}$", before, re.I):
        return False                                         # "none of the former owners kept any of the minerals"
    if plain:
        left = _LEFT.match(x.t[x.b:x.b + 200])
        return None if x.what.lower() == "minerals" and _SHARES.match(x.t, x.b) or kept or _OWNERS.search(
                clause) or left and not re.search(
                r"\b(?:no|none|not|never)\b[^,;]{0,30}$", left[0][:-9], re.I) else False
    if re.fullmatch(r"mineral owners?", x.what, re.I) and (re.match(r":[^;\n]{0,60}\b100(?:\.0+)? ?"
                                                                    r"(?:%|percent)", x.t[x.b:x.b + 90], re.I) or
            re.search(r"\b(?:from|if|unless|until|whether|any|(?<!belongs )to|with|(?<!all )of|for|binds?) "
                      r"(?:the |all )?$", clause, re.I)
            or re.match(r" (?:may|can|could|might)\b", x.tail, re.I) or x.t[x.e:x.e + 1] == "?"):
        return False
    if re.search(r"\b(?:100 ?%|all) of (?:the )?$", clause, re.I) and re.match(
            rf"[^.;]{{0,30}}?\b{_GO}\b[^.;]{{0,20}}\b(?:buyer|you|purchaser|grantee)\b", tail, re.I):
        return False
    if re.match(r"reservation \w+", x.what, re.I) and re.search(r"\b(?:oil|mining)$", x.what) and not re.search(
            r"\b(?:no|any|without)\b[^.;]{0,30}$", x.head, re.I):
        # "the reservation says that he may not enter to drill for oil"
        return True
    if re.search(r"\bnone of (?:the )?$", x.head, re.I) and re.match(rf"\s(?:is|are|will be) {_GO}", x.tail, re.I):
        return True
    if _RIGHTS.search(x.what) and (_CONVEYED.search(tail[:60]) or _CONVEYED.search(clause[-60:])
                                   or re.search(r"\bwithout\s+(?:the\s+)?$", x.head, re.I)):
        near = clause[-70:] + " " + tail[:60]              # a sale without the minerals is what is looked for
        return not _SOLD.match(x.tail) or bool(
            re.search(rf"\b(?:{NOT}|no|without|reserv\w*|retain\w*|except\w*|exclud\w*)\b", near, re.I))
    return None


def _ended(x: Mention) -> bool | None:
    """An instrument that was released, or expired; an item that was taken off the list."""
    if re.match(r"\W*(?:\w{1,4}\.\s+)?(?:intentionally |hereby )?(?:deleted|omitted)\b", x.head, re.I):
        return False
    after = x.t[x.b:x.b + 160].split("\n")[0]
    if re.search(r"\bno release\b|\bnot (?:yet )?(?:been )?released\b", after, re.I):
        return None                                          # "the lease has expired; no release of record"
    if re.match(r"[;,.] (?:it|this|which) (?:was|has been|is) (?:since )?"
                r"(?:released|terminated|abandoned|satisfied)\b",
                after, re.I):
        return False
    released = re.search(r"\ba (?:full )?release of (?:the |an? |said )?$", x.head, re.I) and re.match(
        r"[^.;,]{0,12}?\s(?:was|has been) (?:recorded|filed)\b", x.tail, re.I)
    if (_ENDED.match(x.tail) or STRUCK.match(x.tail) or released) and not re.search(
            rf"\b(?:{NO}|{NOT}|until|unless|upon|if|when|once|after|whether|evidence|proof|requires?"
            rf"|request\w*)\b", x.head, re.I):
        return False
    return None


# a title paper's instrument that has ended: "Paid; release recorded", "- satisfied", "160.0 released 1986"
_GONE = (r"(?:(?:since|now|later) )?(?:released|paid|satisfied|terminated|cancell?ed|expired|dismissed|lapsed|let go"
         r"|discharged|vacated|ended|surrendered|closed|foreclosed in)\b"
         r"(?![:?]| (?:liens?|items?|leases?|it|by the|(?:the |that |only )?(?:part|portion|north|south|east|west))\b"
         r"|[^.;\n]*(?:\b(?:as to(?! (?:all|the whole))|in part|only|at closing)\b|[:?] ?no\b))")
_NO_LONGER = r"no longer (?:subject to|binds?|touch(?:es)?|burdens?|covers?|affects?|attache?s?)"
# not at once, and not under a word that makes it a wish, a duty or a thing to come
_SAID = (r"(?:(?!\bno\b(?! (?:longer|further)|\. ?\d)|\b(?:nobody|none|neither|nor|never|not|\w+n['’]t|until|unless"
         r"|when|if|must|should|will|be|partial|requires?|asks?|asked|would)\b)(?:[^.;\n]|\.(?= ?\d)))")
_WHOLLY = r"(?! (?:as to(?! (?:all|the whole))|in part|only|at closing|by the terms)\b)"
_HERE_GONE = re.compile(rf"(?:|[^.;]{{0,160}}?(?:[,(]\s?|\s[–—-]\s?|\d\s))\W{{0,3}}{_GONE}"
                        rf"|[^.;]{{0,60}}?\b(?:{_NO_LONGER}|of no (?:further )?(?:force|effect))\b"
                        r"|\s*[:?–—-]\s*none\b(?! of)"
                        rf"|{_SAID}{{0,90}}\b(?:which|that|and|is|are|was|were|has|have|went)\b{_SAID}{{0,60}}\b"
                        rf"(?:released|removed|set aside|struck|paid off|reversed|withdrawn|surrendered|given up"
                        rf"|lapsed|r[au]n out|let (?:it |them )?go|discharged|dismissed|dormant"
                        rf"|(?:ended|expired|terminated) (?:in|on)|quitclaimed|barred|expunged)\b{_WHOLLY}",
                        re.I)
_THEN_GONE = re.compile(rf"\W*(?:(?:(?:it|this|that|they|both|all|each) )?"
                        rf"(?:(?:the \w+ )?(?:was|were|has|had|have|has been|have been|is) )?)?{_GONE}"
                        rf"|\W*(?:[^.;]{{0,200}}?, (?:and|but) )?{_SAID}{{0,200}}"
                        rf"(?:\breleases?\b[^.;]{{0,40}}\b(?:of record|recorded|on file|filed)\b"
                        r"|\brecorded (?:(?:a|its|the) )?(?:release|quitclaim|termination)\b|\blapsed\b"
                        r"|\b(?:g[ia]ve[ns]? (?:it|them) up|let (?:it|them) go)\b"
                        r"|\b(?:released|terminated|cancell?ed|surrendered|abandoned|dismissed|withdrew) "
                        r"(?:the|its|their|this|that|his) (?:[\w-]+ )?"
                        rf"(?:easement|lease|lien|right[- ]of[- ]way|rights|claim|judgment|covenants|restrictions"
                        rf"|suit|case|petition)\b{_WHOLLY}"
                        r"|\b(?:every one|each|all|both)(?: of them)? (?:has|have|had) a release\b"
                        r"|\bhas released (?:it|them)\b|\b(?:the|its|their|this) "
                        r"(?:rights?|easement|lease|term|suit|case|(?:[\w-]+ ){0,2}(?:years|period)) (?:has |have )?"
                        r"(?:ended|died|r[au]n out|(?:is|are) over)\b"
                        rf"|\b{_NO_LONGER}\b|\bno further (?:force|effect)\b"
                        rf"|\blien is (?:merged|(?:then |now )?at an end)\b)"
                        rf"|\W*[^.;]*\b(?:frees all of (?:the|our)|takes (?:it|them) off (?:the|our)"
                        r"|has no (?:force|effect)|our (?:tract|land) is [^.;]{0,30}?\b(?:let go|released))\b", re.I)
_UNSURE = re.compile(rf"\b(?:{NO}|{NOT}|until|unless|upon|if|when|once|before|whether|evidence|proof|requires?"
                     rf"|confirm|must|should|will|shall|has to|to be)\b", re.I)
# an instrument on other land, a debt of another person
_ELSEWHERE = re.compile(rf"{_NAY} (?:describe|cover|touch|reach|affect|include|extend to|attach to)\w* "
                        rf"(?:any (?:part )?of )?"
                        r"(?:the|this|our|your) (?:[\d.,]+ acres|land|tract|property)\b|\bnever owned any\b"
                        r"|\bbelongs? to (?:the )?(?:section|lots?|subdivision|tract|adjoining|neighbou?r\w*"
                        r"|platted)\b|\b(?:covers?|is|are|was|were|lies?|against|on)(?: on| in)? "
                        r"(?:his|her|its|their|the seller['’]s) other\b"
                        r"|(?<!\w )\bthe seller['’]s other (?:land|ranch|farm|tract|property)\b"
                        r"|\b(?:and|but) not (?:on |against )?(?:the|this|our|your) (?:land|tract|property)\b"
                        r"|\bnot (?:a )?part of (?:the|this|our|your) (?:sale|purchase)\b"
                        r"|\b(?:is|are|was|were|lies?) (?:on|against) the "
                        r"(?:one|other|next|adjoining|neighbou?r\w*)\b"
                        r"|\b(?:is|on|of|in) (?:another|a different|the next) "
                        r"(?:subdivision|survey|tract|property|ranch|farm)\b"
                        r"|\b(?:deed|lease|reservation|easement) (?:of|on|in) the "
                        r"(?:adjoining|adjacent|neighbou?ring) (?:section|survey|tract|land)\b"
                        r"|\b(?:indexed|listed|shown)\b[^.;]{0,40}? (?:by mistake|in error)\b"
                        r"|\bfor the (?:\w+ )?(?:tract|land|property) to the (?:north|south|east|west)\b"
                        r"|[\"“][^\"”\n]{2,60}[\"”],? (?:shall )?means?\b", re.I)
_OUTSIDE = re.compile(r"\bnothing to do with (?:the|this|our|your|his|her|their) (?:land|tract|property)\b"
                      r"|\bnot (?:a )?part of (?:the|this|our|your) (?:land|tract|property)\b"
                      r"|\b(?:does|do) not (?:touch|cross|reach|burden) (?:it|us)\b"
                      r"|\b(?:presumed (?:paid|released|satisfied)|not carried forward|(?<!not )barred(?=\W*$| by))\b"
                      rf"|{_NAY} one of them\b|\b(?:has|have) no such\b", re.I)
_STILL = re.compile(r"\bno release\b|\bnot (?:yet )?(?:been )?released\b|(?<!none )\bunreleased\b", re.I)
_TAKEN_OFF = re.compile(r"\b(?:removed|deleted|dropped|released|cleared|taken off|expired)\b", re.I)
_LATER = re.compile(r"\b(?:not|never|until|unless|must|before|if|when|to be|will|should|requires?)\b", re.I)
# "No contractor has filed an affidavit of lien", "None of the former owners kept any part of the minerals"
_NOBODY = re.compile(r"(?:^|[,;:]|\b(?:and|that|but|so)\b)\W*(?:no|none of|neither|nobody)\b"
                     r"(?:(?!\b(?:but|because|unless|until|except|other than)\b)[^,;:]){0,60}?"
                     r"(?P<did>\b(?:has|have|had) (?:ever )?(?:filed|recorded|signed|claimed|granted|given|placed"
                     r"|made)\b(?: [\w-]+){0,4})?\s*$", re.I)
_MADE = re.compile(r"(?:reserv|retain|kept|keeps|except|waive|sued)", re.I)
# "the company released its easement", "an expired lease"
_FREED = re.compile(r"(?:\b(?:release[sd](?: to(?: [\w-]+){1,4})?|terminated|cancell?ed|dropped|withdrew|dismissed"
                    r"|abandon(?:s|ed)?|paid off|wiped out|(?:releas|terminat|cancell?|dismiss|discharg|expung"
                    r"|vacat)ing) (?:the|its|their|this|that) (?:[\w’'-]+ ){0,3}"
                    r"|\b(?:expired|released|terminated|former) (?:"
                    r"(?!(?:owners?|ha[ds]|have|is|was)\b)[\w’'-]+ ){0,2}"
                    r"|\b(?:releases|surrenders|relinquishes|quitclaims)\b[^.;]{0,90}? "
                    r"(?:right|interest|claim)s?\b[^.;,]{0,60})$", re.I)
_NOT_MADE = re.compile(r"[^.;]{0,60}?\b(?:(?:has|have|had|was|were|is|are) (?:not|never)|but never) (?:yet |ever )?"
                       r"(?:been )?(?:signed|executed|granted|filed|recorded|agreed|acquired|reserved|severed|cut off"
                       r"|brought)\b(?! until)", re.I)
_PAPER_OF = re.compile(r"\b(?:releases?|satisfaction|terminations?|waivers?|cop(?:y|ies)|assignments?) of "
                       r"(?:[\w’'-]+ ){0,4}$", re.I)


@functools.lru_cache(maxsize=4)
def _next(x: Mention, room: int = 300) -> list[str]:
    """The sentences that begin within `room` letters behind a mention's own, each with the stop before it."""
    at, said = x.e, []
    while at < min(len(x.t), x.b + room):
        end = max(bounds(x.t, at, at + 1)[1], at + 1)
        said.append(x.t[at:end]); at = end
    return [y for y in said if re.search(r"\w", y)]


def _beside(x: Mention, n: int) -> list[str]:
    """The next n sentences of the same line: what stands on another is said of another item of the list."""
    said = _next(x)
    return said[:next((i for i, y in enumerate(said) if y[0] == "\n"), len(said))][:n]


def _till(x: Mention, n: int) -> int:
    """Where the nth sentence of the same line behind a mention's own ends."""
    at = x.e
    for said in _next(x)[:n]:
        if said[0] == "\n":
            break
        at = x.t.index(said, at) + len(said)
    return at


@functools.lru_cache(maxsize=8)
def _spots(rx: re.Pattern, t: str) -> list[tuple[int, int]]:
    """Where a pattern stands in a paper: found once a paper."""
    return [m.span() for m in rx.finditer(t)]


def _between(rx: re.Pattern, t: str, a: int, b: int) -> bool:
    return any(a <= i and j <= b for i, j in _spots(rx, t))


# what was only looked for; what a lien or an easement is; what the next sentence takes back
_LOOKED = re.compile(r"\b(?:look|search|check|books?)\w*\b[^.;]{0,90}?\bfor\b(?:(?!\b(?:found|but)\b)[^.;])*$", re.I)
_GENERAL = re.compile(r"\s(?:usually|often|normally|generally|commonly|always|rarely|seldom|lasts|gives|becomes|lets"
                      r"|allows|means|arises|attaches|may|can|is (?:kept|an?|the|what|created|given))\b",
                      re.I)
_TAKEN_BACK = re.compile(r"\W*(?:it|that|this|they) (?:is|are|was|were|does|do|did)(?: not|n['’]t)"
                         r"(?=:| (?:so|true|such|the case|correct|right)\b|\W*$)"
                         r"|\W*(?:it|that|this) (?:is|was) (?:an? )?(?:error|mistake|wrong|incorrect)\b"
                         r"|\W*we (?:now )?withdraw (?:it|that|the)\b"
                         r"|(?![^\n]*\b(?:releas|terminat|assign|exten|renew|amend|waive|width))[^\n:]*\b"
                         r"(?:there(?: is|['’]s| are) (?:none|no such)|there (?:are|is)n['’]t any|shows? none"
                         r"|(?:our|this) (?:\w+ )?(?:side|part|tract|land|lot) has no(?:ne)?"
                         r"|none (?:is |are )?(?:on file|of record))\b", re.I)
# "A surface waiver is a paper in which the owner of the minerals gives up ..."
_PLAINLY = re.compile(r"\W*(?:an? (?:[\w-]+ ){1,4}(?:is|means) an? "
                      r"(?:paper|document|notice|instrument|claim|right|agreement|promise|lawsuit)"
                      r"|(?:A\W+)?it is a (?:paper|notice|claim))\b(?! (?:recorded|dated|filed|of|by|signed))"
                      r"|[^.;?]*\bwhat (?:is|are) (?:an? )?[\w ,-]{0,40}$", re.I)
_TOPIC = re.compile(r"\b(?:an? (?:word|note|book|article) (?:on|about)|called|titled|entitled"
                    r"|form of(?: the| an?)?)\W*$", re.I)


def _looked_for(x: Mention) -> bool:
    return bool(_LOOKED.search(x.head[-400:])) and not re.search(r"\bfound (?!no)", x.tail, re.I)


def _insured(x: Mention) -> bool:
    """An endorsement's printed words."""
    return bool(re.search(r"\binsures\b[^\n]{0,60} against loss\b[^\n]*\Z", x.t[max(0, x.a - 460):x.a], re.I))


def _row(x: Mention) -> str:
    """The line that a mention stands on."""
    end = x.t.find("\n", x.b)
    return x.t[x.t.rfind("\n", 0, x.a) + 1:end if end >= 0 else len(x.t)].strip()


def _not_here(x: Mention) -> bool | None:
    """What a paper describes, looks for or asks about; what lies on other land or is another's debt."""
    here, then = x.t[max(x.s, x.a - 400):min(x.e, x.b + 400)], _beside(x, 2)
    if x.key != "encroachment" and _between(_ELSEWHERE, x.t, x.s, _till(x, 1)) or re.match(
            r"[^\n]{0,40}? (?-i:N)\s*(?:\n|$)|:\s*(?-i:N)\b(?!\W*\d)", x.t[x.b:x.b + 60]):
        return False                                         # "Severed minerals   N"
    if re.match(r"[^\n$]{0,60}\$\s?0(?:\.00)?(?![\d,.])|:?\s+0\s*(?:\n|$)", x.t[x.b:x.b + 80]) or re.search(
            r"_{4,}", x.t[x.s:x.e]) or (
            x.key != "minerals" and re.fullmatch(r"[A-Z ]*(?: \([a-z ]+\))?", _row(x)) and "PENDENS" not in _row(x)):
        return False                                         # "Payoff, first lien $0.00"; a form; an instrument's name
    if re.match(r"\s(?:search|index|check|records?)\b(?![^.;]*\bfound (?:one|two|an?)\b"
                r"|[^.;]*\bfind in (?:it|them) (?:one|two|an?)\b)"
                r"|\s?(?:notices |liens )?are (?:indexed|recorded|filed) (?:by|when)\b"
                r"|[^\n]{0,40}?\byes[\W_]*no[\W_]*x\b", x.tail, re.I) or _PLAINLY.match(here):
        return False                                         # "Minerals severed: Yes __  No X"
    if re.match(r"(?:(?!\b(?:yes|releas\w*|satisf\w*|paid)\b)[^\n:?]){0,60} (?-i:No)[ |–—-]*"
                r"(?:\n|$)", x.t[x.b:x.b + 80], re.I):
        return False                                         # "Pipeline easement, 1949   No   -"
    if any(map(_TAKEN_BACK.match, then)) or re.search(
            r"\b(?:an?|any) (?:tract|section|land) (?:where|on which|whose)\b[^.;]*$", x.head, re.I):
        return False
    if _TOPIC.search(x.head[-40:]) or re.search(
            r"\bno (?:other )?(?:[\w’',-]+ ){0,8}$", x.head[-120:], re.I) and re.match(
            r"[^.;]*?\bmay (?:affect|be)\b", x.tail, re.I):
        return False                                         # "no lis pendens may affect the tract"
    if re.match(r"(?-i:Y|Yes|YES) (?-i:Any)\b", _row(x)):
        return True                                          # "Y  Any lawsuits ... affecting the Property"
    if re.search(r"\bif any\b", x.what, re.I) or x.key != "encroachment" and _insured(
            x) or x.key != "lis_pendens" and re.search(
            r"\b(?:power|authority) to\b[^.;]*$", x.head, re.I):
        return False                                         # "power to secure it by a deed of trust"
    if THE.search(x.head[-160:]):
        return None
    if _insured(x):
        return False
    if _looked_for(x):
        return False
    if re.fullmatch(r"\W*an? ", x.head, re.I) and _GENERAL.match(x.tail) and not (
            DATA.search(here) or re.search(r"\b(?:company|city|county|LLC|LP|Inc)\b", here, re.I)):
        return False
    if x.t[x.e:x.e + 1] == "?" and re.match(r"\W*(?:is|are|was|were|has|have|does|do|did|can|could|may|will"
                                            r"|would)\b", x.head, re.I) and not (
            re.match(r"\W*(?:A\w{0,3}\W+)?(?:it|they|there|one|two)\b|.*\byes\b", "".join(then), re.I | re.S)):
        return False                                         # a question alone
    return False if x.t[x.e:x.e + 1] == "?" and re.search(
        rf"\b(?:{NO}|{NOT}|none|releas\w+|expired|ended)\b", "".join(then), re.I) and not re.search(
        r"\byes\b", "".join(then), re.I) else None


def _dropped(x: Mention) -> bool | None:
    """An instrument of a title paper that was released since or taken off the list, or that nobody has made."""
    top = x.t.rfind("\n", 0, x.a) + 1
    over = leads(x.t, x.a, top, min(top + 9, x.a), _TAKEN_OFF)
    if _TAKEN_OFF.search(over) and not _LATER.search(over) or re.search(
            r"(?:^|\n)[^\n\d]*\bnot (?:to )?affect[^\n\d]*:\n(?:\W*\w{1,3}[.)] [^\n]*\n)*$", x.t[max(0, top - 900):top],
            re.I) or re.search(r"(?:^|\s)0 (?:[\w’'-]+ ){0,3}$", x.head[-90:]):
        return False
    after = _next(x)
    row = next((i for i, y in enumerate(after) if y[0] == "\n"
            and not re.match("(?:RE|Re|Subject): ", _row(x))), len(after))
    here = [y for y, z in zip(after[:row], after[1:] + [""]) if z[:1] != "?"][:3]
    head = x.head[-160:]
    if _between(_OUTSIDE, x.t, x.s, _till(x, 2)):
        return False
    if _between(_STILL, x.t, x.b, _till(x, 3)):
        return None
    if re.match(r"(?:RE|Re|Subject): ", _row(x)) and "".join(_next(x, 900)).count("tem ") < 3 and _NOT_SHOWN.search(
            "".join(_next(x, 900))):
        return False
    if _HERE_GONE.match(x.tail) and not (_UNSURE.search(head) or re.search(r"\bpartial\b", head, re.I)) or any(
            map(_THEN_GONE.match, here)) or after and after[0][0] == "\n" and (
            re.match(rf"\W*{_GONE}|\n[^\n]{{0,60}}\brelease of (?:the )?same\b", x.t[x.e:x.e + 90], re.I)):
        return False
    if re.match(rf"[^\n]{{0,80}}\|\s?(?:\w+ and )?{_GONE}", x.t[x.b:x.b + 120], re.I):
        return False                                         # a table's last cell
    if re.search(r"\b(?:Released|Expired|Paid|Terminated|Dismissed|Satisfied|Cancell?ed): $", head) or (
            re.search(r"(?<!no )(?<!partial )\b(?:release|satisfaction|termination|cancellation) of "
                      r"(?:[\w’'&.-]+ ){0,4}$", head, re.I)
            and re.match(rf"(?:(?!\b(?:{NO}|{NOT})\b)[^\n;]){{0,90}}?\b(?:received|in hand)\b"
                         rf"|{_SAID}{{0,60}}\b(?:is|was|were|are|been) "
                         rf"(?:document|recorded|of record|on file|filed"
                         rf"|sent (?:to the (?:county )?clerk|for recording))\b",
                         x.tail, re.I) or re.search(
                r"\b(?:release|satisfaction|termination|cancellation) of "
                r"(?:[\w’'-]+ ){0,4}$", head, re.I) and here and re.match(
                r"\W*(?:it|that) (?:is|was|has been) (?:recorded|filed|of record|on file)\b", here[0], re.I)):
        return False                                         # "The release of the lien is Document No. 2021-008812"
    if re.search(r"\b(?:has|have|had|was|were)(?: also| since| now)? (?:recorded|filed) (?:(?:an?|its|the|full) )*"
                 r"(?:release|satisfaction)s? of (?:[\w’'-]+ ){0,3}$"
                 r"|\b(?:found|recorded)\b[^.;\n]{0,40}: [^.;]{0,60}\brelease of (?:[\w’'-]+ ){0,3}$", head, re.I):
        return False
    if re.search(r"\b(?:released|abandoned|surrendered)\b", x.what, re.I) and not DENIER.search(x.what):
        return False
    nobody, freed = _NOBODY.search(head), _FREED.search(head)
    if nobody and (nobody["did"] or _MADE.match(x.what)) or freed and not (
            _LATER.search(head[:freed.start()]) or re.search(r"\b(?:no|nothing)\b", head[:freed.start()], re.I)):
        return False
    if _NOT_MADE.match(x.tail) and not _PAPER_OF.search(head):
        return False
    return None


# "RE: Item 10(h), road easement", and below it "The item will be dropped"
_NOT_SHOWN = re.compile(r"\b(?:we (?:will|do|shall|need) not (?:show|except to) (?:it|them)"
                        r"|(?:it|item|exception|requirement) (?:will|need) not (?:be shown|appear)"
                        r"|(?:item|exception|requirement) (?:has been|is|was|will be) (?:now )?"
                        r"(?:dropped|withdrawn|removed|deleted|waived|taken (?:off|out)))\b", re.I)
# a way in that the next words give all the same, and what a sentence that names an easement and gives none says
_WAY_IN = re.compile(r"\beasement|\bright of way\b|\bfeet (?:on|along)\b"
                     r"|\bbut (?:it )?(?:fronts|abuts|adjoins)\b", re.I)
_NO_WAY_IN = re.compile(rf"\b(?:{NO}|{NOT}|nobody|if|unless|until|must|should|would"
                        rf"|be (?:signed|granted|given|obtained|executed)|requires?|recommend|refused?|expired|ended"
                        rf"|oral)\b", re.I)


def _unreached(x: Mention) -> bool | None:
    """No road to a tract: not where the next words give it another way in, nor of what would be, or of a neighbor."""
    if re.match(r"no need\b", x.what, re.I) or re.search(
            r"\bwould\b[^.;,]*$|\b(?:if|whether) (?:[\w’'-]+ ){1,4}$|\blook(?:s|ed)? $|\bnot (?:left $|mean\b)"
            r"|\b(?:restrictions|limits?) on $|\b(?:cures?|cured) the $"
            r"|\b(?:neighbou?r\w*|adjoining|remainder|remaining|retained)\b[^.;]{0,60}$"
            r"|\btract to the (?:north|south|east|west) (?:is )?$"
            r"|\b(?:pond|lake|creek|barn|house|building|fence|shed|well) (?:does )?$", x.head, re.I) or re.match(
            r"\s+(?:codes?|cards?|crosses|burdens|(?:over|across) (?:the|this) (?:land|tract|property)\b(?! of\b)"
            r"|until\b|to (?:and from )?(?:the|any) (?!public|roads?|highway|street|land|tract|property|county|state"
            r"|\w+ acres))",
            x.tail, re.I) or re.search(r"cross$", x.what, re.I) and re.match(
            r" (?:the|this|our|your) (?:land|tract|property)\b", x.tail, re.I) or re.search(
            r"\b(?:gives?|grants?|allows?|lets?|entitles?) (?:the |an? |any )?"
            r"(?:neighbou?r\w*|public|tenants?|lessees?|others)\b"
            r"|\baccess to (?:the |our |its )?(?:\w+ )?(?:index|books?|records?|files?|docket|vault"
            r"|website)\b", x.t[x.a:x.e], re.I):
        return False                                         # "no easement for ingress and egress crosses the land"
    if re.search(r"road|street|highway|way|frontage|others?$|outlet|locked", x.what, re.I) and any(
            _WAY_IN.search(y) and not _NO_WAY_IN.search(y) for y in [x.tail] + _beside(x, 9)):
        return False                                         # "does not abut a public road. An easement connects it"
    return True if re.match(r"(?:no|nothing|not|never|neither|nor)\b", x.what, re.I) and not (
        supposed(x.t, x.a, x.b)) else None


def _sought(x: Mention) -> bool | None:
    """An easement or a lease that is asked for, advised or offered, and not there yet; an easement off the tract."""
    if re.search(r"\b(?:vol(?:ume)?|doc(?:ument)?|cabinet)\b", x.tail, re.I):
        return None
    before = x.head[-160:] if re.match(rf"{_WAY}(?!\w)", x.what, re.I) else x.head[-160:] + re.sub(
            r"[\w-]+$", "", x.what)
    if re.search(r"\boff (?:the|this|our|your) (?:tract|land|property)\b", x.t[x.s:x.e], re.I):
        return False
    return False if re.search(
        r"\b(?:recommend|suggest|request(?! to insure)|requir|offer|ask|seek|want|need|negotiat|obtain|buy(?!er)"
        r"|condemn|propos)\w*\b[^.,;]{0,60}?\b(?:an?|any|new|one) (?:(?!(?:the|its|that)\b)[\w.’'-]+ ){0,6}$"
        r"|\boption (?:to take|for|on) (?:[\w-]+ ){0,5}$"
        rf"|{_NAY} (?:come across|find|found|see|seen|locate) (?:an?|any) (?:[\w-]+ ){{0,5}}$"
        r"|\b(?:sought|proposed|future)(?: by (?:the )?\w+)?:? (?:[\w-]+ ){0,3}$"
        r"|\b(?:will|would|may|might|must|should)(?: have to)? (?:need|require|want|sign|grant|give|dedicate) "
        r"(?:[\w-]+ ){0,5}(?:(?:[\w-]+ ){0,9}and an? (?:[\w-]+ )?)?$",
        before, re.I) or re.match(
        r"[^.;,]{0,60}?\b(?:be|is being) (?:signed|executed|granted|obtained|acquired|negotiated"
        r"|selected)\b", x.tail, re.I) or re.search(
        r"\b(?:has|have) (?:not|never) signed it\b", "".join(_beside(x, 1))) else None


def _served(x: Mention) -> bool | None:
    """The easement of a pipeline or of a transmission line, which has a right of access or a holder of its own."""
    theirs = re.search(rf"(?<!water )(?<!water)\b(?:{_PIPE}|{_GRID})\b", x.t[x.s:x.e], re.I)
    if theirs and not re.match(r"easements ?[.:]", x.what, re.I) and (re.match(rf"blanket|{_WAY}", x.what, re.I)
            or re.search(r"\btransmission (?:and|or|and/or) $", x.head, re.I)):
        return False
    return False if re.search(r"\b(?:thence|beginning)\b", x.head, re.I) or re.search(
        r"\bway of (?:[\w-]+ ){0,4}(?:road|street|highway)$|\bof the public\b"
        r"|\bask(?:s|ed)? for\b", x.what, re.I) or (
        re.match("strip", x.what, re.I) and re.search(r"\bin fee\b", x.tail, re.I)) else None


def _wired(x: Mention) -> bool | None:
    """The gas line of a "transmission company"."""
    said = x.t[x.s:x.e]
    return False if re.search(r"\btransmission (?:company|corporation|partners|llc|lp)\b", said, re.I) and re.search(
        rf"\b{_PIPE}\b", said, re.I) and not re.search(r"\b(?:electric\w*|power|towers?)\b|\d ?(?:kV|kilovolt|volt)",
                                                      said, re.I) else None


def _piped(x: Mention) -> bool | None:
    """A city's or a district's water or sewer line."""
    said = x.t[x.s:x.e]
    return False if re.search(r"\b(?:water|sewer) (?:pipe ?)?line", said, re.I) and re.search(
        r"\b(?:city|town|district|supply|municipal)\b", said, re.I) else None


def _bound(x: Mention) -> bool | None:
    """A deed's own limit on the use of the land, and not a lease's or an easement's; the policy's printed words."""
    said = x.t[x.s:x.e]
    if re.search(r"\binsur(?:es|ed)\b|\bendorsement\b|\bcovenant that restricts\b", said, re.I):
        return False
    if re.search(r"\bbe used\b", x.what, re.I) and not re.search(
            r"\b(?:land|tract|property|premises|lots?|acres|parcel|reserve|site|it|they|surface|ground"
            r"|part)\b", x.head, re.I) or (
            re.match(r"restricted", x.what, re.I) and re.search(r"\b(?:traffic|vehicles?|parking"
                                                                r"|trucks?)\b", said, re.I)):
        return False                                         # "the earnest money shall be used for"
    if re.search(r"\bbe (?:(?:sub)?divided|cut up|used|leased|fenced)\b|prohibit|forbid|limit|restricts|restricted to"
                 r"|^(?:no|agreed|covenanted|promised)\b|\bbut$", x.what, re.I):
        if re.search(r"\b(?:easement|strip|lease|license|zoning|ordinance|permit|contract)\b", said, re.I):
            return False
        if re.search(r"\b(?:nothing|not) that(?: \w+){0,3}$", x.what, re.I) or re.search(
                r"\bbefore closing\b", said, re.I):
            return False
        if DENIER.search(x.what) or re.search(r"\b(?:no|any) part of [^.;]{0,30}$", x.head, re.I):
            return not supposed(x.t, x.a, x.b)
    return None


def _over_line(x: Mention) -> bool | None:
    """A building over a line: not where nobody may put one, or none stands any more."""
    said = x.t[x.s:x.e]
    if any(re.search(r"\b(?:torn|took|taken|pulled) (?:it |them )?down\b|\bmoved\b"
                     r"|\b(?:was|were|been) (?:since )?(?:removed|torn (?:out|up)"
                     r"|taken (?:out|up|away))\b", y, re.I) for y in [x.tail] + _beside(x, 1)):
        return False
    if re.match(r"[^.;]*\b(?:was|were|been) (?:cured|resolved|settled)\b", x.tail, re.I):
        return False
    if re.match("encroach|protrusion", x.what, re.I):
        return None
    if re.match(r"(?:sign|fence|drive|dock)\b", x.what, re.I) and re.search(
            r"\b(?:to|will|must|shall|should|may|can|would|not|and|or) $", x.head, re.I):
        return False                                         # "must sign off on the easement"
    if re.search(r"\b(?:the|this) (?:land|tract)$", x.what, re.I) and not re.search(
            r"\b(?:partly|adjoining|adjacent|neighbou?r\w*|next|other|railroad['’]s)\b", said, re.I):
        return False
    if re.search(r"\b(?:along|down|follow\w*|at|near) (?:the|our|your) (?:\w+ )?$", x.head, re.I):
        return False
    if re.search(r"\b(?:inside|on|over) (?:your|our|this|the)(?: subject)? "
                 r"(?:tract|land|property)$", x.what, re.I) and not re.search(
            r"\b(?:partly|adjoining|adjacent|neighbou?r\w*|railroad['’]s)\b", x.t[x.s:x.b], re.I):
        return False
    return False if re.search(r"\b(?:no|none|neither|nor|not|never|prohibits?|forbids?|may|must|shall|would|if"
                              r"|if any)\b[^.;]{0,50}$", x.head, re.I) or DENIER.search(x.what) else None


# a lien or a judgment against another of the same name; one that a bond stands in for
_OTHERS = re.compile(r"\b(?:(?:same|similar) (?:sur)?names?|strangers? to|never (?:in|held|had) title"
                     r"|not our (?:party|seller)|different (?:person|company|date of birth)"
                     r"|(?:indexed|filed) (?:in error|by mistake)|wrong county"
                     r"|(?<!no )bond (?:to [\w ]{1,30} )?(?:(?:is|was|has been) (?:filed|recorded)|stands)"
                     r"|filed a bond|free of the lien)\b",
                     re.I)


def _owed(x: Mention) -> bool | None:
    """The buyer's own loan to come, a judgment that is only asked for or is another's; the policy's own words."""
    if x.what.lower() == "lis pendens":
        return None
    if re.match(r"no liens|liens?\?", x.what, re.I):
        return True                                          # "no liens but the seller's bank's"
    head = x.head[-160:]
    if _between(_OTHERS, x.t, x.s, _till(x, 2)) and not re.search(
            r"\b(?:must|requires?|required|furnish|until)\b", x.t[x.s:_till(x, 2)], re.I):
        return False
    if re.search(r"\b(?:will|shall|would|may|is to)\b[^.;]{0,40}\b(?:an?|its|any|new) (?:\w+ ){0,2}$"
                 r"|\bloan policy\b[^.;]*$|\b(?:shall|will|must)\b[^.;]*\b"
                 r"(?:release|cure|pay|discharge|remove|satisfy)\b[^.]{0,20}\b(?:every|each|all)\b"
                 r"(?:(?!\bthe\b)[^.])*$", x.head[-300:], re.I) or (
            re.match(rf"{_ON}\b(?:will (?:carry|retain|be (?:signed|given))|to be insured)\b", x.tail, re.I)
            or re.search(r"\breleases? and discharges? (?:the|said|this) (?:land|property|tract)\b"
                         r"|\b(?:buyer|purchaser)['’]s (?:new )?(?:lender|bank|loan)\b"
                         r"|\btax\w*\b[^.;\n]{0,60}? not yet due\b|\b(?:not|never) "
                         r"(?:been )?abstracted\b", head + x.what + x.tail[:160], re.I)):
        return False
    if re.match(r"attache|abstracted|was|been", x.what, re.I) and not re.search(
            r"\b(?:judgments?|liens?|debt)\b", x.t[max(0, x.s - 200):x.e], re.I) or (
            re.search(r"security|collateral", x.what, re.I) and not re.search(
                r"\b(?:land|tract|property|acres|ranch|farm|place|lot)\b", x.t[x.s:x.e], re.I)):
        return False                                         # "the title was abstracted in 1923"
    if re.match(r"(?:judgment|took|has|holds)\b", x.what, re.I) and (
            "condemnation" in x.what.lower() or re.match(r"(?:took|has|holds)\b", x.what, re.I)
            and re.search(r"\bseller $", head)
            or re.search(
            r"\b(?:asks?|prays?|sues?) for (?:an? )?(?:\w+ )?$|\bin (?:the|our|my|his|your) (?:\w+ )?$", head, re.I)
            or re.search(r"\bnot against (?:our|the) seller\b", x.tail, re.I)):
        return False
    return False if re.search(r"\bmortgage, $|\bno exception (?:for|as to) $|\bwas sold\b[^.;]{0,90} under the $"
                              r"|\breconveys\b[^.]*$", head, re.I) else None


# a lease of the surface
_OTHER_LEASE = re.compile(r"\b(?:solar|wind|farm\w*|grazing|pasture|hunting|deer|hay|surface lease|ground|billboard"
                          r"|advertising|sign|tower|house|office)\b", re.I)


def _drilled(x: Mention) -> bool | None:
    """A lease of the surface, where the words that are met do not name the minerals themselves."""
    if re.search(r"^(?!.*\b(?:furnish|provide|requires?|need|must)\b).*\baffidavit of"
                 r" non-?production\b", x.t[x.s:x.e], re.I | re.S):
        return False
    if re.search(r"(?:on|in force|continues)$", x.what) and not re.search(
            r"\b(?:oil|gas|drill\w*|wells?|minerals?)\b", x.t[max(0, x.s - 300):x.e], re.I):
        return False
    return False if _OTHER_LEASE.search(x.t[x.s:x.e]) and not re.search(
        r"\b(?:oil|gas|minerals?|coal|lignite|uranium|HBP|O ?& ?G)\b", x.what, re.I) else (
        True if x.what.endswith("not been drilled") else None)


def _taking(x: Mention) -> bool | None:
    """A contract's clause on condemnation: its heading, what follows if there is one, "the proceedings"."""
    head, tail = x.head, x.tail
    if re.search(rf"\b(?:testif\w+|experience|expert)\b[^.;]*$|^\W*(?:\w+ )?sale \d[^.;]*$"
                 rf"|{_NAY} (?:[\w-]+ ){{0,5}}(?:by|for an?) $",
                 head, re.I):
        # an appraiser's cases; "does not take land by eminent domain"
        return False
    if re.search(rf"\b(?:power|right|authority) (?:to )?$|\bno (?:\w+ )?"
                 rf"(?:plan|proposal|notice|threat)s?\b[^.;]{{0,40}}$|{_NAY} (?:\w+ ){{0,3}}$"
                 r"|\b(?:house|building|structure)\b[^.;]{0,40}$", head, re.I) and re.search(
            r"condemn|tak", x.what, re.I) and not re.search("condemnation", x.what, re.I):
        return False                                         # "no plan by the State to take the creek bottom"
    if re.search(r"\b(?:was|were) (?:deeded|conveyed|sold)\b[^.;]* in lieu of $|\b(?:bill|statute)\b[^.;]*$"
                 r"|\bjudgment (?:in|of) $", head, re.I) or (
            re.match(r"[^.;]{0,20} but\b[^.;]*\b(?:nothing|no|not|never)\b|[^.;]*\bnot (?:covered|insured)\b"
                     r"| of (?:the |an? )?(?:\w+ ){0,2}(?:barn|house|building|structure)\b"
                     r"|[^.;]*\b(?:excepted|excluded) from the (?:[\d.,]+|land|tract)\b", tail, re.I)):
        return False
    if not tail.strip() and re.search(r"^\W*notices? of $|\bha(?:s|ve) (?:the |no )?"
                                      r"(?:power|right)s? of $", head, re.I):
        return False                                         # "Some water districts have the power of eminent domain"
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
    if re.search(r"\b(?:the|such|said|all)\s+$", head, re.I) and not re.match(r"[^.;]{0,60}\b(?:was|were|is|are|has"
                                                                              r"|have)\b", tail, re.I):
        earlier = list(re.compile(x.pat, re.I).finditer(x.t, max(0, x.a - 900), x.a))[-9:]
        if any(supposed(x.t, *m.span()) for m in earlier):
            return False                                     # "if condemnation is begun, Buyer may defend the ..."
    return None


# a suit that has nothing to do with the land
_OTHER_SUIT = re.compile(r"\b(?:nothing to do with|unrelated to|(?:does|do) not (?:concern|involve|affect|touch)"
                         r"|land is not|in another county|not our seller|another matter)\b", re.I)


def _suits(x: Mention) -> bool | None:
    """"The prevailing party in a lawsuit", "may file a lawsuit"; a suit over other land, or one that is over."""
    if re.search(r"\b(?:prevailing party in|by|(?:may|shall|could|right to) "
                 r"(?:file|bring|commence|enforce)[\w ,]{0,40}) (?:an?|any)?\s*$|\b(?:threaten\w*|talk of) (?:an? )?$"
                 r"|^\W*in 1[89]\d\d\b", x.head, re.I) or (
            re.match(r"\s(?:once|twice|before)\b", x.tail)):
        return False
    if re.search(r"\byes$", x.what, re.I):
        return True
    if _looked_for(x):
        return False
    if re.fullmatch(r"lis pendens|pending litigation|lawsuits?", x.what, re.I):
        return None
    if x.kind != "title" and not re.search(r"\b(?:tract|land|property|site|parcel|boundary|seller|owner|title|acres"
                                           r"|ranch|farm)\b",
                                           x.t[x.s:x.e], re.I):
        return False
    if re.search(r"condemn|eminent domain|special commissioners", x.t[max(0, x.s - 200):x.e], re.I):
        return False                                         # that is told as a taking
    weak = re.match(r"(?:case|action|appeal|petition|application)\b", x.what, re.I)
    if weak and (re.search(r"\bin (?:that|this|which|any|such|either) $", x.head, re.I) or not re.search(
            r"\b(?:courts?|trial|tried|judges?|jury|(?:law)?suits?|plaintiffs?|defendants?|cause|title|partition"
            r"|heirs?|quiet|rescind|set aside|judgment|sued|deed)\b|\bv\. ", x.t[max(0, x.s - 160):x.e], re.I)):
        return False                                         # "the pending order", "the petition to create a district"
    if any(map(_OTHER_SUIT.search, [x.t[x.s:x.e]] + _beside(x, 2))):
        return False
    if any(re.search(r"\b(?:settled|dismissed|nonsuit(?:ed)?|dropped|final judgment|affirmed|ended|agreed judgment"
                     r"|was tried|judgment was entered)\b", y, re.I) and not DENIER.search(y)
           for y in [x.tail] + _beside(x, 1)):
        return False
    return True if re.search(r"\bnot been\b|\bno trial\b|\bno\. ?\d", x.what, re.I) and not DENIER.search(
            x.head) else None


def _unwaived(x: Mention) -> bool:
    """A surface that the owners of the minerals may give up, or are asked to, or gave up for a time that is over."""
    if re.search(r"\b(?:may|shall|will|can) ?not\b", x.what, re.I) and (
            not re.search(r"\b(?:minerals?|oil|royalty|heirs|reservation)\b", x.head, re.I)
            or re.search(r"\b(?:lessees?|leases?) (?:that |which )?$", x.head, re.I)):
        return True                                          # "the lessee may not use the surface"
    if not re.search(r"\w", x.head + x.tail) and x.what[-1] in "rRsSeE" and not DATA.search("".join(_next(x)[:1])):
        return True                                          # a heading alone
    return bool(re.search(r"\b(?:notice|inspection|survey)\b", x.what, re.I) or re.search(
        r"\bno (?:\w+ )?(?:instrument|paper|document|agreement|deed|owner)\b[^.;,]{0,80}$"
        r"|\b(?:no|none of the) (?:[\w-]+ )?rights? (?:to|of|in|over)\b[^.;,]{0,20}$"
        r"|\b(?:nobody|no one|none|neither)(?: [\w’'-]+){0,7} $", x.head, re.I) or re.search(
        r"_{4,}", x.t[x.s:x.e]) or "(form)" in _row(x) or _TOPIC.search(x.head) or _PLAINLY.match(x.t[x.s:x.e])
                or re.search(
        r"\b(?:may|might|could|will|would|should|must)(?: \w+){0,2} $|^(?!.*\bagree[sd]?\b[^.;]{0,30}\bto $).*\bto $"
        r"|\b(?:furnish|provide|deliver|need)\b[^.;]{0,40}$"
        r"|\b(?:if|unless|until|whether|before|once)\b[^.;,]{0,60}$", x.head, re.I) or re.match(
            r"[^.]{0,80}?\b(?:no longer (?:correct|true|in (?:force|effect))|to be deleted|will be deleted)\b",
            x.tail + "".join(_beside(x, 1)), re.I))

def _waived(x: Mention) -> bool:
    """Whether the minerals' owner has given up the surface."""
    if (_ENDED.match(x.tail) or re.search(r"\bsilent (?:as to|on|about)\s+(?:\w+\s+)?$", x.head, re.I)
            or _unwaived(x)):
        return False
    return given(x)


RULES: list[tuple[str, str, str, str, str]] = [                 # paper, key, label, severity, pattern
    ("title", "no_access", "no access of record — landlocked", "blocking",
     rf"\b({NO_ACCESS}|no (recorded |record |known )?easements? (for|of|providing) access|land[- ]?locked"
     rf"|{_NO_ROAD}|{_NO_WAY})\b"),
    ("title", "lien", "a lien, judgment or lis pendens", "blocking",
     r"\b(lis pendens|judgment liens?|(federal )?tax liens?|abstracts? of judgment"
     r"|(mechanic|laborer|materialm[ae]n)['’]?s?['’]?"
     r"(?:(?:,| and| or| &|, and|, or) (?:mechanic|laborer|artisan|contractor|materialm[ae]n)['’]?s?['’]?){0,4}"
     rf" liens?|{_LIEN})\b"),
    ("title", "pipeline_easement", "a pipeline easement", "material",
     rf"\b{_PIPE}\b(?:{NEAR}\b|[^.;\n]{{0,60}}\. (?:the|its) (?:[\w’'-]+ )?){_WAY}(?!\w)"
     rf"|\b{_WAY}(?!\w){_DATED}\b{_PIPE}\b|\b{_LAY}\b{_PIPE}\b|\bpurpose: (?:[\w-]+ ){{0,3}}pipe ?lines?\b"
     rf"|\bpipe ?lines?: [^\n]{{0,80}}?\b(?:volume|document)\b"
     rf"|\b(?:easements|encumbrances)(?:{_ROWS}|\. [^\n]{{0,140}}?)\b{_PIPE}\b"
     r"|\b(?:gas|oil|pipe ?line) company['’]s (?:[\w-]+ )?(?:lines?|grant)\b"
     rf"|\bgrant\b[^.;\n]{{0,40}}? to (?:an? )?{_PIPE} company"
     rf"|\bpipe ?line company\b[^\n]{{0,120}}?\b(?:(?:its|has an?|holds an?) (?:[\w-]+ ){{0,2}}{_WAY}(?!\w)"
     rf"|right to lay\b)"),
    ("title", "transmission_easement", "a transmission-line easement", "material",
     rf"\b{_GRID}\b(?:{NEAR}\b|[^.;\n]{{0,60}}\. (?:the|its) (?:[\w’'-]+ )?){_WAY}(?!\w)"
     rf"|\b{_WAY}(?!\w){_DATED}\b{_GRID}\b|\b{_LAY}\b{_GRID}\b"
     rf"|\bpurpose: (?:[\w-]+ ){{0,3}}((?<!gas )transmission|power lines?)\b"
     rf"|\b(?:electric|power) company['’]s towers\b|\beasements{_ROWS}\b{_GRID}\b"),
    ("title", "minerals", "a mineral reservation or severed mineral estate", "material",
     r"\b(mineral (reservations?|interests?|estates?|rights|deeds?|severance|owners?|ownership|fee)|executive rights?"
     r"|reserv(ed?|es|ations?|ing) (of )?(all )?(the )?(oil|gas|minerals)|oil,? gas,? (and|&) (other )?minerals"
     rf"|royalty (interests?|deeds?)|non-?participating royalty|NPRI|surface(?: estate| rights)? (?:only|alone)"
     rf"|only the surface|mineral classified|reservation\b[^.;\n]{{0,90}}?\b(?:oil|mining)"
     rf"|res\.? (?:all |[\d/]+ )?(?:of )?(?:min|OGM|O ?& ?G)|{_PLAIN})\b"),
    ("title", "surface_waiver", "a surface-use waiver on the minerals", "good",
     r"\b(surface (use )?waivers?|waivers? of surface (use|rights)"
     r"|(?:waiv(?:e|es|ed|er)|relinquish(?:es|ed|ment)?|releas(?:e|es|ed)|quitclaim(?:s|ed)?|g[ia]ve(?:s|n)? up"
     r"|(?:agree(?:s|d)?|covenant(?:s|ed)?|b(?:ou|i)nds? (?:themselves|itself))\b[^.;\n]{0,90}?\b"
     r"(?:not|never|neither)"
     rf"|(?:may|shall|will|can) ?not (?:go|enter|come|use|drill|occupy|disturb))\b{_ON}"
     r"\b(?:surface rights|(?:use(?: of)?|over|on|up|upon|rest of|rights? (?:to|in|of)) the surface"
     r"|(?<!damage to )(?<!damages to )the surface(?! (?:casing|water|owners?|tenants?|leases?)\b)|go on the land"
     r"|the top [\d,]+ feet)|(?:stay|keep) off (?:of )?the (?:surface|land)"
     r"|surface(?: rights| use)?(?: of (?:the|said|this) (?:land|tract|property))?"
     r"(?: (?:is|was|are|were|has|have)(?: been)?(?: hereby| expressly| forever)?)?"
     r" (?:waived|released(?! from)|relinquished))\b"),
    ("title", "restrictions", "restrictive covenants or deed restrictions", "material",
     r"\b(restrictive covenants?|deed restrictions?|declarations? of (covenants|restrictions)|use restrictions?"
     r"|covenants,? (?:and )?(?:conditions|restrictions)|CC ?& ?Rs?"
     r"|(?:protective|recorded) (?:covenants|restrictions)|deed covenants?"
     r"|covenants?,? (?:that |which )?(?:is to |are to )?(?:runs?|running) with the (?:land|property|title)"
     r"|omitting any covenants?|(?:covenants|restrictions) (?:run|bind|expire|forbid|prohibit|limit|keep)"
     r"|(?:covenants|restrictions) (?:(?:extend|apply) to|cover|govern) (?:this|your|our)"
     r"|subject to (?:the |its |certain )?(?:[\w’'-]+ )?(?:covenants|restrictions|declaration(?! of))"
     r"|(?:declaration|covenants|restrictions)\b(?:[^.;\n]{0,30}? (?:allows?|permits?)"
     r"|[^.;\n]{0,80}? (?:successive (?:terms|periods)|automatically (?:renew|extend)\w*))"
     r"|(?:covenants|restrictions)(?: (?:recorded|filed|contained|set out|set forth|shown))?"
     r"(?: (?:in|of record|on|under))?(?:\W{1,3}|\W{0,3}\n[^\n]{0,60}?\b| as to [^.;\n]{0,50}?\b)"
     r"(?:vol(?:ume)?|doc(?:ument)?|cabinet|yes|(?-i:Y)|the (?:plat|deed))|restrictions were recorded"
     r"|restrictions, [\w ,]{0,30}?\b(?:shown|set out|contained|created) (?:on|in|by) the (?:plat|deed)"
     r"|(?:shall|may) (?:not |never |ever )?be used (?:only |solely )?(?:for|as)(?! any)"
     r"|covenant that\b[^.;\n]{0,60}?\bwill (?:not|never) be used"
     r"|(?:land|tract|property|title) (?:(?:shall|will|is to)(?: \w+){0,2} (?:revert|return|(?:come|go|pass) back)"
     r"|goes back to)|takes the (?:land|tract|property) back"
     r"|(?:violations? of|compl(?:y|ies) with) the (?:restrictions|covenants|declaration)"
     r"|(?:deed(?! of trust)|covenants?|declaration|plat)\b[^.;\n]{0,60}?\b"
     r"(?:prohibits?|forbids?|bars?|restricts?|limits? (?:the (?:use|height|number|land|tract|property)|use|building"
     r"|construction|what)|(?:nothing|no use) but)|for (?:agricultural|residential|single[- ]family|industrial"
     r"|commercial|park|church|school|farm|public) (?:use|purposes) (?:only|until|and no)"
     r"|restricted (?:by [\w ]{1,20} )?to (?:[\w-]+ ){0,3}(?:residen\w+|agricultur\w+|drainage|park|open space)"
     r"|no (?:owner|lots?|tract|parcel|well|buildings?|structures?|residence|dwelling|animals?|trade|business"
     r"|part of the \w+|junk ?yard|landfill)\b[^.;\n]{0,60}?\bshall"
     r"|(?:may not|shall not|can ?not|can['’]t) be (?:(?:sub)?divided|cut up|leased|fenced|built)"
     r"|no (?:\w+ ){1,3}(?:may|shall) (?:ever )?be (?:operated|built|erected|placed|kept|sold|carried on) (?:up)?on"
     r"|(?:agreed|covenanted|promised)\b[^.;\n]{0,90}?\bno (?:\w+ ){1,3}(?:would|will|shall|should) (?:ever )?be \w+ "
     r"(?:up)?on)\b"),
    ("title", "og_lease", "an oil and gas lease of record", "material",
     r"\b(oil,? (and |& )?gas(,? (and |& )(other )?minerals?)? leases?|mineral leases?"
     r"|leases? (for|of) (all )?(the )?((coal|lignite|sulphur),? )*oil,? (and |& )?gas|O ?& ?G(?: ?& ?M)? leases?"
     r"|(?:coal|lignite|uranium) leases?|held by (?:production|(?:the )?(?:[\w&.-]+ ){0,3}unit)|HBP"
     r"|(?:paid[- ]up|producing) lease|royalty checks?|in(?:side)? its primary term|leased for (?:oil|gas|minerals)"
     r"|(?:royalt(?:y|ies)|unit|well sites?)\b[^.;\n]{0,90}? under (?:the|an?|our) lease"
     r"|(?:keeps?|kept|holds|holding) the (?:\w+ )?lease (?:alive|in force|open)"
     rf"|leases? (?:of|on|for|covering) (?:(?:all|the|of) ){{0,3}}(?:minerals?|oil|coal|lignite)"
     rf"|lease\b[^;\n]{{0,90}}?\bfor oil"
     r"|(?<!to )leases?\b(?:(?!\b(?:released|expired|ended|terminated|not)\b|n['’]t\b)[^.;\n]){0,60}?\b"
     r"(?:primary term|royalty(?! company)|of the minerals|held by|no (?:well|tank)s?"
     r"|(?:by|of|for|with|in) production|pool(?:ed|ing|s? them))|leases?\b[^.;\n]{0,60}? not been drilled"
     r"|lease\b[^.;\n]{0,40}? by [^.;\n]{0,40}?\bmineral owners?"
     r"|lessee\b[^.;\n]{0,40}? (?:producing well|drilled|drilling)"
     r"|the lease (?:goes on|continues|is (?:still )?in force)"
     r"|(?:oil|energy|petroleum) company\b[^\n]{0,90}?\bits lease"
     r"|(?:minerals?(?: estate)?|oil and gas)\b[^.;\n]{0,40}?\b(?:leased|under (?:an? )?lease)"
     r"|(?:leased?|under lease)\b[^.;\n]{0,30}? (?:to|with) "
     r"(?:an? operator|(?:(?-i:[A-Z])[\w&.’'-]+ ){1,3}(?:oil|energy|operating|petroleum|exploration|resources"
     r"|production))|(?:oil|energy|operating|petroleum) \w+(?:, \w+)?, lessee"
     r"|(?:lessee|leases?(?: of record)?)[,:] [^\n]{0,40}?\b"
     r"(?:oil|gas|energy|operating|petroleum|exploration|production)"
     r"|leases?\b[^.;\n]{0,30}? (?:produces?|producing))\b"),
    ("title", "encroachment", "an encroachment", "material",
     r"\b(encroach(es|ed|ments?|ing)?|protrusion of|overhangs? the"
     rf"|{_BUILDING}\b{_ON}\b(?:(?:partly|half) on (?:us|{_OURS}|the neighbou?r['’]s)"
     rf"|(?:over|across|beyond|onto|past)\b[^.;\n]{{0,30}}?\b(?:{_LINE}|neighbou?r\w*|adjoining|land|tract)"
     rf"|(?:cross(?:es|ed|ing)?|straddl(?:es?|ing)|astride) (?:[\w’'-]+ ){{0,3}}{_LINE}"
     rf"|(?:on|onto|into) (?:our|your) side|on both sides of the (?:\w+ )?line"
     rf"|{_LINE},? (?:and )?(?:on|onto|into) (?:the |our |your )?(?:adjoin\w*|neighbou?r\w*|land|tract)"
     rf"|cross(?:es|ed|ing)? (?:the|our|your) (?:[\w-]+ ){{0,3}}(?:of the )?(?:land|tract)"
     r"|(?:in|into|inside|within|over|on)(?! \S+ (?:feet|foot) of)\b(?:(?!\bby\b)[^.;\n]){0,30}?\b"
     r"(?:easement|strip|right[- ]of[- ]way|overlap)"
     rf"|(?:inside|into|onto|on|over) (?:your|our|this|the)(?: subject)? (?:tract|land|property)"
     r"|(?:inside|into|over|onto|across)\b[^.;\n]{0,30}? by [\w. -]{1,20}(?:feet|inches)"
     r"|(?:feet|foot|inches) (?:over|across|beyond|past) it)"
     rf"|(?:feet|foot|inches) (?:over|across|beyond|past) (?:the|our|your) (?:[\w’'-]+ ){{0,3}}{_LINE}"
     rf"|{_BUILDING}\b[^.;\n]{{0,40}}? (?:extends|projects|reaches|runs) [\d.]+ ?"
     rf"(?:feet|foot|inches|['’]) [^.;\n]{{0,20}}?\bof (?:the )?line"
     r"|(?:neighbou?r|railroad)['’]s (?:[\w-]+ ){1,3}(?:stands?|sits?) on (?:the|our|your) (?:tract|land|property)"
     r"|(?:neighbou?r\w*|adjoin\w*|adjacent)\b[^.;\n]{0,40}?\bfence (?:encloses|takes in)"
     r"|\bfence (?:encloses|takes in) [^.;\n]{0,40}? (?:neighbou?r\w*|adjoin\w*)"
     rf"|(?:part|portion|corner|half) of (?:the |an? )?(?:[\w’'-]+ ){{0,3}}{_BUILDING}\b{_ON}\b"
     rf"(?:on|over|onto|into) (?:[\w’'-]+ ){{0,3}}"
     r"(?:land|tract|property|lot|side)"
     rf"|{_BUILDING}\b[^\n]{{0,90}}?\bit (?:runs|stands|sits|extends|reaches) (?:\w+ )?(?:over|on|onto|across) "
     rf"(?:[\w’'-]+ ){{0,4}}"
     r"(?:next|adjoining|neighbou?r['’]s) (?:tract|land|property|lot))\b"),
    ("title", "easement", "a utility, drainage or access easement", "minor",
     rf"\b({_SERVES}(?: line)?(?:(?:,| and| &) \w+)? (?:easements?|esmts?)"
     rf"|{_WAY}(?!\w){_DATED}(?:\b(?:to|of|in favor of|for) |[,:(–—-] ?)(?:[\w’'&.-]+,? ){{0,5}}?"
     rf"(?:{_HOLDER}|{_FOR})|rights? of ingress and egress over(?! the surface)"
     rf"|(?:easements|encumbrances)(?:{_ROWS}|\. [^\n]{{0,140}}?)\b(?:{_HOLDER}|{_FOR})"
     rf"|purpose: (?:[\w-]+ ){{0,3}}(?:{_FOR})|easements[\s.:]{{1,60}}(?:yes|(?-i:Y))\W{{1,3}}[^\n]{{0,40}}?"
     rf"(?:{_HOLDER}|{_FOR})|laying of (?:[\w-]+ )?(?:utilities|sewers?)"
     rf"|easements(?::| ?\.{{3,}}) (?!no)[^\n.;]{{0,60}}?\b(?:{_HOLDER}|{_FOR})"
     r"|right to (?:enter|lay|build|place|construct|maintain|run)\b[^.;]{0,220}?\b"
     r"(?:distribution|telephone|water|sewer|drainage) (?:lines?|mains?|cables?|ditch(?:es)?|pipes?)"
     rf"|access (?:is )?(?:by|over|through|across|under)\b[^.;\n]{{0,80}}?\beasement"
     rf"|a (?:drainage ?)?way (?:[\w-]+ ){{1,3}}(?:feet|foot)"
     rf"|(?:right|privilege) of passage\W{{1,3}}(?:over|along|across|through)"
     rf"|strip (?:for|to) (?:[\w’'&.-]+ ){{0,3}}?(?:{_HOLDER}|{_FOR})|(?:right to|may) come and go(?! until)"
     rf"|easement (?:passes|goes|runs) with the (?:land|tract)|{_WAY}(?!\w)[^.;\n]{{0,80}}? to (?:reach|get to)"
     rf"|rights? (?:of others )?to (?:use (?:the|our|your) (?:\w+ )?(?:lane|road)|(?:\w+, )?drain)"
     rf"|(?:overhead|water|sewer|telephone|distribution) lines?\b[^.;\n]{{0,90}}?\b{_WAY}(?!\w)"
     r"|(?:co-?op(?:erative)?|city|district|(?:telephone|water|cable|power|electric) (?:company|corporation))['’]s "
     r"(?:[\w-]+ ){0,3}easement(?! forms?\b)|(?:(?:telephone|utility|water|cable) company"
     r"|cooperative)\b[^.;\n]{0,80}? (?:its|under an?) easement"
     rf"|{_HOLDER}\b[^.;\n]{{0,50}}? (?:has|holds|owns|keeps) (?:[\w-]+ ){{0,8}}?{_WAY}(?!\w))\b"
     r"|(?-i:\bP\.?U\.?E|(?:\b\d+['’]?|[Ff]oot|[Ff]t\.?) ?U\.?E)\b"),
    ("*", "lis_pendens", "a lis pendens or litigation", "blocking",
     rf"\b(lis pendens|pending litigation|lawsuits?|{_SUIT})\b"),
    ("*", "condemnation", "condemnation or eminent domain", "material",
     rf"\b(condemnation(,? (or |and |by )?eminent domain)?|eminent domain|{_TAKE})\b"),
]
# what is asked of a mention, by its rule: True or False, or None where another is to answer
ASKED = {"no_access": (_not_here, access, _unreached), "lien": (_not_here, _ended, _dropped, _owed),
         "pipeline_easement": (_not_here, _ended, _dropped, _sought, _piped),
         "transmission_easement": (_not_here, _ended, _dropped, _sought, _wired),
         "minerals": (_not_here, _minerals, _ended), "surface_waiver": (wanted, _waived),
         "restrictions": (_not_here, _form_covenants, _ended, _dropped, _bound),
         "og_lease": (_not_here, _ended, _dropped, _sought, _drilled),
         "encroachment": (_not_here, encroachments, _dropped, _over_line),
         "easement": (_not_here, _ended, _dropped, _sought, _served),
         "lis_pendens": (_not_here, _ended, _suits, _dropped), "condemnation": (_not_here, _taking, _dropped)}
