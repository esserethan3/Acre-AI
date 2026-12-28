"""Surveys and soil reports: the rules that find what they tell, and what tells a finding from a mention
(diligence.py)."""
import functools
import itertools

import paper_patterns as re
from denials import DENIER, VERBS
from paper_mentions import MOST, NO_ACCESS, Mention, access, encroachments, ended, suits, taking

# of a survey and a soil report: the rest of a word and one more of the sentence (over the stops of "3.5", "N. of line"
# and "BLDG."), unless that denies or begins another statement; a measure; a side of the tract; a line of its; the
# tract; a road; an easement
_SAME = (r"[^\s;.]* (?:(?!(?=[abchinuw])(?:no[rt]?|none|never|neither|cannot|without|if|whether|unless"
         r"|(?:and|but|while) (?:the|an?|there|it)|had (?:it|any))\b)"
         r"(?:[^\s;]*[^\s;.]|(?:[nsew]|bldg|conc)\.|[^\s;]+\.(?= (?-i:[\da-z(]|(?:It|They)\b))) )")
_FEET = (r"(?:(?<![\d.°'’])\d[\d.]*(?: ?(?:to|and|-|–) ?\d[\d.]*)?[½¼¾]?|[½¼¾]"
         r"|\b(?=[a-z-]+[ -](?:f[eot]|inch|vara))(?:an?|one|two|three|four|five|six|seven|eight|nine|ten|eleven"
         r"|twelve|\w+teen|\w+ty|several))[ -]?(?:(?:feet|foot|inch(?:es)?|varas?)\b|ft\b\.?|['’\"])")
_SIDE = r"(?:(?:north|south|east|west)(?:erly|ward)?\b|[nsew]\b\.?)"
_LINE = (r"(?:(?:the|said|our|their|its|an?|any|common|true|adjoining|prop(?:erty\b|\.)|boundary|deed|record|lot"
         r"|tract"
         rf"|title|lease|patent|survey(?:ed)?|marked|section|division|rear|back|side|{_SIDE}) ){{0,4}}"
         rf"(?:(?:lines?|boundar(?:y|ies))\b|p\.?l\b)")
_LAND = (r"(?:(?:the|our|this) (?:(?:subject |surveyed )?(?:tract|property|land(?! of))|(?:subject|surveyed) lot)"
         r"|the subject(?! (?:to|of|matter)))\b")
_ROAD = (r"(?:(?:an?|any|the|either|public|county|state|farm|dedicated|open) ){0,4}"
         r"(?:road(?:way)?s?|streets?|highways?|rights?[- ]of[- ]way|r\.?o\.?w\b\.?|way)(?!\w)")
_EASEMENT = r"(?:(?!(?:of|from|no|and|or|to|by)\b)[\w'’-]+\.? ){0,5}?(?:easement|right[- ]of[- ]way|r\.?o\.?w)\b"
# what is built; whose it is; what lies beyond a line
_WORKS = (r"\b(?:eaves?|roofs?|awning|overhang|canopy|porch|decks?|patio|steps|slab|foundation|footings?|walls?|floor"
          r"|balcony|cornice|berm|barns?|sheds?|cabins?|\w*houses?|homes?|residence|dwelling|garage|carport"
          r"|\w*buildings?|bldg\.?|shop|trailer|pens?|corral|sign|billboard|structures?|improvements?|following items"
          r"|drive(?:way)?s?|pavement|asphalt|parking|curb|headwall|embankment|septic (?:tank|field)|drain field"
          r"|blind|dam|dock|pad|trough|pivots?|enclosure|pump ?jack|battery|tanks?|vat|pool|containers?|gravel"
          r"|well(?:head|s)?(?! (?:in|out|be|past)))(?!\w)")
_OWNER = (r"\b(?:(?:adjoin\w*|neighbor\w*)(?! (?:says?|said|told|asked|leases?|rents?|uses?)\b)|next door"
          r"|(?:belong(?:s|ing)? to|built by) (?!the seller)"
          r"|(?:pavement|asphalt) of (?:the )?(?:county|farm|state|city)"
          r"|(?:county|state|city|railroad|company)['’]s (?:\w+ )?(?:asphalt|pavement|road|track|ditch|embankment)"
          rf"|(?:business|church|house|farm|ranch|lot|tract|property|owner) to the {_SIDE}"
          rf"|of (?:others|the (?:\w+ )?(?:addition|subdivision)))\b")
_BEYOND = (r"(?:(?:the )?land of (?:the )?|(?:(?:the|our|this|an?|said|subj(?:ect|\.)|surveyed) ){1,2})"
           r"(?:others|tract|property|subject(?! (?:to|of|matter))|land|lot|road|street|alley|adjoin\w*|neighbor\w*"
           r"|next|right[- ]of[- ]way)\b")
_WIDE = rf"(?:{_FEET}|\d[\d.,]*[ -]?(?:acres?|ac)\b)"
_BUILT_OVER = (
    rf"{_WORKS}(?:{_SAME}{{0,16}}?\(?|\n(?:{_FEET} )?)(?:"
    rf"(?:over|across|astride|beyond|past|outside|cross(?:es|ed|ing)?) {_LINE}"
    rf"|{_FEET}(?: (?:over(?: it)?|beyond)(?=\W*(?:\n|$)|[,;.)]| for\b| at\b)"
    rf"| (?:into|inside|out over|out in) {_EASEMENT})|onto (?:us\b|{_BEYOND})"
    rf"|(?:in|inside|within|into|over) {_EASEMENT}|on the (?:adjoiner['’]s|wrong) side of\b"
    rf"|(?:overhangs?|straddles?|trespass(?:es)?) (?:on |over |onto )?(?:{_LINE}|{_BEYOND})"
    rf"|(?:hangs?|juts?) (?:out )?(?:over|into) (?:{_LINE}|(?!the lot\b){_BEYOND}))"
    rf"|\b(?:part|portion) of (?:[\w-]+ ){{0,4}}?{_WORKS}{_SAME}{{0,12}}?(?:lies|sits|stands|extends|is) "
    rf"(?:on|over|within) {_LAND}|\b(?:part|portion|corner|end) of (?:[\w-]+ ){{0,4}}?{_WORKS}{_SAME}{{0,6}}?"
    rf"(?:outside|off|beyond) (?:of )?{_LAND}|\bbuilt (?:into|over) {_EASEMENT}"
    rf"|\b(?:part(?:ly|ially)|half) (?:on|in|over|outside)(?: of)? (?:and\b|{_BEYOND}"
    r"|the \w+['’]s (?:land|property|right-of-way))"
    rf"|\b(?:projects?|protrudes?|leans|reaches|extends?) "
    rf"(?:(?:\w+ ){{0,4}}?{_FEET} (?:beyond|past)|{_SIDE} of) {_LINE}|{_FEET} (?:into|inside) {_EASEMENT}"
    rf"|{_FEET} (?:(?:over|across|beyond) {_LINE}|onto {_BEYOND}"
    rf"|into (?:his|(?:the )?(?:air ?space|neighbor|adjoin))\b"
    r"|outside (?:of )?(?:its|their) (?:\w+ )?(?:easement|right-of-way))"
    rf"|\b(?:on|onto|upon|into) {_LAND} by (?:\w+ ){{0,4}}?{_FEET}|\bover {_LINE}\? ?(?:A\. )?yes\b"
    r"|\b(?:laid|built|lies|runs) outside (?:of )?(?:its|their) (?:[\w-]+ ){0,2}?(?:easement|right-of-way)\b"
    r"|\bin part outside (?:of )?(?:the|its|their) (?:[\w-]+ ){0,4}?(?:tract|lot|site|easement|right-of-way)\b"
    rf"|\b(?:the|(?:property|boundary|common|{_SIDE})) lines? (?:passes|runs?|cuts?|goes) (?:under|through) "
    rf"(?:\w+ ){{0,3}}?{_WORKS}|{_OWNER}{_SAME}{{0,16}}?(?:on our side\b|inside {_LINE}"
    rf"|(?:takes? up|occup(?:y|ies)|covers?) {_WIDE} of {_LAND}|overhangs? {_FEET}"
    rf"|(?:on|over|into|inside|within|across)(?: the (?:[\w-]+ ){{0,2}}?(?:bounds|limits|corner|edge|part) of)?"
    rf" {_LAND})")
_FENCE = (r"\b(?:fence[sd]?|fnc\.?)(?: ?lines?| corners?| posts?)?(?!\w)"
          r"(?: between (?:[\w'’-]+ ){1,5}?and (?:[\w'’-]+ ){0,2}?[\w'’-]+(?= ))?")
_ALONG = _SAME.replace("(?!", "(?!fe?nc)(?!", 1)             # the same, as far as the next fence
_ASTRAY = (
    rf"{_FENCE}{_ALONG}{{0,18}}?\(?(?:(?:(?:off|outside|inside|over|back from|across|beyond|past|(?:re)?crosses)"
    rf"(?: of)?|{_SIDE} of) {_LINE}|{_FEET}\s(?:\([^)\n]{{1,20}}\) )?"
    rf"(?:(?:off|from|outside|inside|over|short)(?: of)? {_LINE}"
    rf"|(?:back |{_SIDE} )?of (?:it\b|ours\b|{_LINE}|the right-of-way)"
    rf"|(?:off|in(?:side)?|out(?:side)?|over|left|right|apart|from each other|(?:to the )?{_SIDE})"
    rf"(?=\W*(?:\n|$)|[,;.)]| at\b)|(?:in(?:side|to)?|on(?:to)?|over on|within) (?:the neighbor|{_LAND}))"
    rf"|on(?:to)? us\b|on the (?:wrong|neighbor['’]s) side\b|misses (?:the (?:\w+ )?corner|{_LINE})"
    rf"|(?:(?:not|never) (?:\w+ ){{0,2}}?(?:follow|match|mark|on|with|along|conform to)|follows? neither|is not)"
    rf" {_LINE}|not on ours\b|encroach(?:es|ed|ing)?\b|off (?:it )?(?:by )?as much as\b|not where\b"
    rf"|{_FEET} too far {_SIDE}|(?:bows|bulges|swings|veers) (?:out|in|away|off)\b"
    rf"|(?:out|in|off) {_FEET} (?:at|near)\b|(?:takes? in|holds?|leaves|cuts off) (?:\w+ ){{0,3}}?"
    rf"(?:{_WIDE}|strip|triangle|part|corner|acres?)[^.;\n]{{0,30}}?"
    r" (?:of the (?:tract|adjoin|neighbor)|on the (?:wrong|other|neighbor['’]s) side|outside)"
    r"|(?:leaves|(?:deviates?|departs?|wanders?|meanders?|angles|bears off|var(?:y|ies)|differs?)\b"
    rf"{_SAME}{{0,9}}?(?:from|across|along|sides? of)) (?:{_LINE}|it\b))"
    rf"|\b{_LINE} (?:\w+ ){{0,3}}?(?:is|lies|runs|falls|stands) (?:[\w-]+ ){{0,4}}?{_FEET} "
    rf"(?:(?:to the )?{_SIDE} of|inside|outside|beyond|from) (?:(?:the )?(?:\w+ ){{0,2}}?fence|it)\b"
    rf"|\b{_LINE} (?:is|lies|runs) (?:{_SIDE}|inside|outside)(?: of)? the (?:\w+ ){{0,2}}?fence\b"
    rf"|\b(?:it|they) (?:stands?|is|are|lies?|runs?) (?:\w+ ){{0,2}}?{_FEET} (?:\w+ ){{0,2}}?"
    rf"(?:from|of|off|inside|outside|over) {_LINE}|(?:{_FENCE} and (?:{_LINE}|the deed)"
    rf"|{_LINE} and (?:the )?fence){_SAME}{{0,5}}?(?:apart|part by|not (?:coincide|agree|match))\b"
    rf"|{_FENCE} on (?:the )?(?:lines?|boundary)\W+no\b|\bbetween the fence and {_LINE}"
    rf"|\bfences? (?:relative to|with respect to|from) {_LINE}: (?:[^\n]{{0,80}}?(?<![.\d]))?[-–+]?[1-9][\d.]*"
    rf"(?:['’,]| f)|(?:\b(?:offsets?(?: to|,)|from {_LINE} to) (?:the )?fence|\bfence\b[^\n]{{0,60}}?\boffsets?)\b"
    r"[^\n]{0,120}?(?<![.\d])[1-9]\d*\.\d"
    rf"|\bfences?[.:] (?:[^\n]{{0,60}} )?{_SIDE}(?::| [–-]) (?!0?\.)(?=[1-9]){_FEET} (?:{_SIDE}|in|out|off|over)\b")
_DEEDS = (r"\b(?:deeds?|descriptions?|tracts?|surveys?|lines?|calls?|land"
          r"|boundar(?:y|ies)(?! (?:stones?|markers?|pins|posts|signs)))\b")
_GAP = r"(?:gaps?|gores?|overlaps?|hiatus(?:es)?|vacanc(?:y|ies))"
_APART = (
    r"\bbetween (?:them|[^.;\n]{0,40}?\b(?:lines|deeds|surveys|tracts|descriptions))\b[^.;\n]{0,30}?\b"
    r"(?:strip|sliver|triangle|wedge|void)\b|\b(?:strip|sliver|triangle|wedge|void)\b"
    r"(?:[^.;:\n]|\.(?=\d)){0,60}?\bbetween (?:them\b|the two\b"
    r"|[^.;\n]{0,50}?\b(?:tracts?|deeds?|lines?|surveys?|sections?|descriptions?|propert(?:y|ies)|land)\b)"
    r"|\b(?:strip|sliver|land between)\b(?:[^.;\n]|\.\d){0,90}\b"
    r"(?:in dispute|in neither|(?:to|by) both|both (?:\w+ ){0,3}?(?:include|cover|claim)|unknown (?:title|owner)"
    r"|no (?:known |record )?owner|(?:not|never) (?:been )?(?:conveyed|included|described))\b"
    rf"|\b(?:{_GAP}|conflicts?)\b{_SAME}{{0,7}}?"
    r"(?:between (?:[\w'’-]+ ){1,3}(?:surveys?|tracts?|addition|subdivision)\b"
    r"|(?:in|at|with|along|between|on)(?: the \w+ side of)? "
    r"(?:them\b|(?:(?:the|said|our|their|its|a|two|subject|common|adjoining|property|deed|called|senior|[\d.]+-acre"
    r"|(?:north|south|east|west)(?:erly)?) ){0,4}(?:boundar(?:y|ies)|lines?|adjoiners?|deeds?|tracts?"
    r"|surveys?(?! plat)|descriptions?|addition|subdivision)\b))"
    r"|\b(?:boundary|deeds?) (?:calls? )?(?:gaps?|overlaps?|conflicts?)\b|\b(?:areas?|acres|strip|land) in conflict\b"
    rf"|\bhiatus\b|\bgores?\b|{_WIDE}(?: wide)? {_GAP}\b|\b{_GAP}\b{_SAME}{{0,6}}?{_WIDE}"
    rf"|{_DEEDS}{_SAME}{{0,12}}?(?:(?:overlaps?|fail to meet|disagree|(?:miss|pass) each other)\b"
    rf"|(?:do|does|did) not (?:meet(?! at (?:a )?right)|fit|join|close on|reach {_LINE})\b"
    r"|do not (?:quite )?touch(?=\W*$|[.,;:])"
    rf"|(?:falls?|ends?|stops?|comes?) {_FEET} short|separated by (?:a distance|{_FEET})|{_FEET} apart\b"
    rf"|leaves? (?:out )?(?:an? )?(?:{_FEET} )?(?:strip|sliver|gore|triangle)\b)"
    r"|\bwhich (?:our|their|the \w+) deed (?:also (?:takes|covers|includes)"
    r"|(?:takes in|covers|includes) (?:also|too))\b|\b(?:in|by|of|from|under|within|outside) "
    r"(?:neither|both|either|(?:nobody|no one)['’]s)(?: of)?(?: the)?(?: two)? "
    r"(?:deeds?|descriptions?|conveyances?)\b|\b(?:neither|both|no|(?:nobody|no one)['’]s) (?:owner['’]s )?"
    r"(?:deeds?|papers|descriptions?|owners)\b"
    rf"{_SAME}{{0,6}}?(?:(?:include|cover|describe|take|claim|convey)s?|carries|touches)\b|{_FEET} between them\b"
    r"|\bnot (?:described|covered|conveyed|included|appear) (?:in|by) any (?:\w+ )?(?:deed|description|conveyance)\b"
    rf"|\b(?:deed|description|calls?|senior \w+)\b{_SAME}{{0,9}}?{_FEET} into (?:the land of )?(?:the )?"
    rf"(?:adjoin|neighbor|subject)|\b(?:deed|description|section|addition|plat)\b{_SAME}{{0,6}}?"
    rf"(?:include|cover|describe|take)s?\b{_SAME}{{0,9}}?(?:of (?:{_LAND}|what (?:our|your|the) )|also within\b)"
    rf"|{_WIDE}{_SAME}{{0,12}}?also (?:inside|within|in) (?:our|the (?:subject|surveyed|deed))\b"
    rf"|{_SIDE} (?:line|boundary){_SAME}{{0,3}}?(?:falls?|lies?|is|plots?) (?:{_FEET} )?"
    rf"(?:inside|within|into|over|on) {_LAND} by\b|\bbetween them (?:(?:lies|is|are) )?(?:an? \w+ of )?"
    rf"(?:\w+ )?{_WIDE}|{_FEET} {_SIDE} of (?:ours|theirs)\b|{_FEET} of (?:ground|land) between\b"
    r"|\b(?:both|each) (?:owners?|part(?:y|ies)) (?:has|have|holds?)\b[^.;\n]{0,20}\btitle to "
    r"(?:it|(?:the|that) strip)\b"
    rf"|{_WIDE} (?:falls?|lies?) between(?=\W*$|[.,;])|{_WIDE} of the (?:called |subject )?tract "
    rf"(?:is|are) claimed by\b|{_WIDE} in (?:doubt|dispute|question)\b"
    r"|\bgap\b[^.;\n]{0,30} and an overlap\b"
    rf"|\bplat\b{_SAME}{{0,9}}?overlaps? {_LAND}"
    r"|\bthe two (?:(?:deeds|lines|surveys|tracts) )?do not (?:come together|meet|fit|join|touch)(?=\W*$|[.,;:])"
    r"|\bnot share a (?:common )?(?:line|boundary)\b|\blaps? (?:by|for|over|onto|ours|theirs|the|our|their)\b"
    rf"|\b(?:cover|include|describe|claim)s? the same {_WIDE}")
_CUT_OFF = (
    rf"\bland[- ]?locked|\bnot (?:abut|adjoin|front|touch|reach|border)(?: (?:on|to|upon))? {_ROAD}"
    r"|\b(?:touch|reach|adjoin|abut|front)(?:e?s)?(?: on)? no (?:\w+ )?(?:road|street|highway)\b"
    rf"|\bnot (?:contiguous|adjacent|connected) (?:to|with) {_ROAD}|\bnot on(?:to)? a public (?:road|street|way)\b"
    rf"|\bnearest (?:public|open) (?:road|street|highway)\b(?:[^.;\n]|\.\d){{0,40}}?(?:{_FEET}|\bmiles?\b)"
    r"|\b(?:tract|property|land|it) (?:is|lies)\b[^.;\n]{0,30} from the nearest (?:public |county )?road\b"
    rf"|\b(?:(?:cut|shut) off|(?:tract|property|land|it) is separated) from {_ROAD}"
    r"|\bcannot be (?:reached|entered)\b[^.;\n]{0,20} (?:except|but|save) (?:over|across|through)\b"
    rf"|\bnot (?:served|reached) by {_ROAD}|\bno (?:\w+ )?(?:means|right) of access\b"
    r"|\bno (?:evidence|record|proof) of (?:an? )?(?:right of|legal|recorded|public) (?:access|way)\b"
    r"|\b(?:public|legal|recorded) access (?:was|is) not\b"
    r"|\b(?:is|are) without (?:(?:any|road|public|legal) )?(?:access|frontage)\b"
    r"|\b(?:no|not have) (?:road |street |public )?frontage\b(?! on the (?:rail|creek|river|lake))"
    r"|\bfrontage\b[^.;:\n]{0,30}: ?(?:none|0(?!\.[1-9]))\b"
    r"|\bmust cross (?:\w+ ){0,3}?(?:ranch|land|tract|property|pasture)[^\n]{0,60}?\bno (?:\w+ )?easement\b"
    r"|\bnone of the (?:\w+ )?roads\b[^.;\n]{0,50}?\b(?:comes?|touch|reach|adjoin|serve)"
    r"|\bno(?:t an?)? (?:(?:public|legal|recorded) )?(?:road|street|way|outlet)\b"
    r"(?: that| of record|,[^,.;\n]{0,30},[\w ]{0,12})? "
    r"(?:abuts|touches|reaches|adjoins|serves|comes|into|in\b(?! the)|out|(?:at|to) (?:the|an?|this|our|it)\b)"
    r"|\broads?\W+none (?:touch|reach|adjoin|serve)"
    rf"|\bno[rt]?\b{_SAME}{{0,7}}?(?:road|easement|way|route|track|means|connection|outlet)\b{_SAME}{{0,12}}?"
    rf"(?:to|from|with) (?:{_ROAD}|(?:f\.?m|c\.?r|s\.?h|u\.?s)\b\.? ?\d)"
    r"|\bno (?:recorded )?easements? (?:for|of|providing|giving) access\b"
    rf"|\b(?:no (?:part|side)|none of the (?:\w+ )?sides) of (?:the|its) "
    rf"(?:tract|property|land|boundary)\b[^.;\n]{{0,20}}? (?:with|on|touches|adjoins) {_ROAD}"
    r"|\bno public access\b(?! (?:easement|road|to the (?:lake|river|creek|water)))|\bno (?:means of )?ingress\b"
    r"|\begress\W+none\b|\bneither (?:physical|legal|record)\b[\w ]{0,20}\baccess\b"
    r"|\bnothing\b[^.;\n]{0,60}\b(?:shows?|gives?|grants?)\b[^.;\n]{0,20}\b(?:way|access)\b"
    r"|\black(?:s|ing| of)? (?:any |an? )?(?:recorded |legal |public )?"
    r"(?:access|frontage|easement for (?:the |a )?(?:\w+ )?(?:road|access|lane))\b"
    r"|\baccess\b(?! easements?| restrict| control| gates?)[^;:\n]{0,50}?"
    r"(?:(?:\?| [–—-]) ?none|: ?(?:(?:\w+ ){0,3}none|not?\b(?! restrict))|\bnot found)"
    r"|\b(?:access|(?:front|touch|reach|adjoin|abut|drive)\b[^.;:?\n]{0,30}\b(?:road|street|highway|right-of-way)"
    r"|road adjoins)\b[^.;:?\n]{0,50}(?:\?|\.{3,}) ?(?:A\. )?no\b"
    r"|\bno (?:recorded )?right\b[^.;\n]{0,30}? to (?:use|cross|pass|reach)\b"
    rf"|\baccess\b{_SAME}{{0,15}}?(?:permission|permissive|leave of)\b"
    r"|\baccess\b[^;\n]{0,120}\b(?:without an?y?|has no) (?:recorded )?easement\b"
    rf"|\bnothing\b[^.;\n]{{0,30}} (?:ties|connects) (?:it|the (?:tract|property|land)) (?:to|with) {_ROAD}"
    r"|\bonly (?:way in|access|road(?! (?:on|in)\b)|by)\b[^.;\n]{0,40}?\b"
    r"(?:permission|private|leave|(?:across|over|through) (?:the |an? )?(?:[\w-]+ ){0,3}?"
    r"(?:lands?|ranch|pasture|others|adjoin\w*|neighbor\w*))\b"
    r"|\b(?:road|lane|drive|trail|track)\b(?:[^\n.]|\.\d){0,90}?\b(?:across|over|through|crosses)\b[^\n]{0,60}?\b"
    r"(?:others|adjoin|neighbor|called)[^\n]{0,100}?\b(?:no(?:t [^\n.;]{0,60}\ban)? (?:recorded )?"
    r"(?:easement|instrument|agreement)|nothing (?:of|on) record)\b"
    rf"|\b(?:road|lane|street|(?:recorded|access) easement)\b{_SAME}{{0,9}}?(?:ends?|stops?)\b{_SAME}{{0,16}}?"
    rf"(?:(?:short|{_SIDE}) of|{_FEET} from) {_LAND}"
    r"|\b(?:surrounded|bounded on all sides)\b[^.;\n]{0,15} by (?:lands? of others|(?:other )?private(?:ly owned)?"
    r" (?:land|property))\b")
_HUNDRED = (r"(?:\b(?:100|(?:one[- ])?hundred)[- ]?(?:year|yr\.?)"
            r"|(?<![\d.])\b(?:1|one)(?:[- ]percent|%)(?:[- ](?:annual[- ])?chance|(?= flood)))")
_FLOODED = (
    rf"(?:\b(?:flood(?:ed|ing|s)|under water|inundated) (?:in|by|during|from) (?:the |an? )?{_HUNDRED}"
    rf"|{_HUNDRED} (?:flood(?: ?plain)?|plain|line)|\bflood ?(?:plain|way)s?"
    rf"|\b(?:special )?flood(?:[- ]prone| hazard)(?: areas?)?"
    r"|\bbase flood(?! elev)|(?-i:\bSFHA)|(?<=[a-z] )(?-i:AE?|AH|AO|VE?) zone"
    r"|\b(?:marked|labeled) [\"“](?-i:AE|AH|AO|VE))\b"
    r"(?! (?:administrator|office|ordinance|development permit|(?:boundary )?maps?|layer|regulations?|rules))")
_WIRES = (
    r"\b(?<!water )(?:pipe ?lines?(?!(?-i: Co))|lines? of (?:[\w-]+ ){1,3}"
    r"(?:(?:oil|gas|power|pipe ?line)(?= co)|poles)|(?:gas|oil|crude|flow|gathering|products?|power|high|transmission"
    r"|distribution|electric|saltwater|voltage|pole|co-?op(?:erative)?(?:['’]s)?|(?:single|three)-phase(?: \w+)?)"
    r" lines?|powerlines?|(?:voltage|power) wires?|wires? on (?:\w+ )?poles|power poles"
    r"|(?:underground|buried) (?:electric|power)|overhead (?:electric|power|utility|lines?|wires?)"
    r"|electric,? (?:\(?overhead\)?|cable)|h-frames?|(?-i:O\.?H\.?E\b\.?)"
    r"|transmission (?:towers?|corridor|easements?|right[- ]of[- ]way)|high[- ]pressure (?:natural )?gas"
    r"|gas (?:pipe|main)|pipes?,? (?:[\w-]+,? ){0,14}?carry(?:ing)? (?:natural |crude )?(?:gas|oil)"
    r"|\d+[- ]?(?:inch|[\"”]) (?:(?!water|sewer|irf|north|south|east|west)[\w-]+ ){0,2}?lines?)(?!\w)"
    r"|\b\d[\d.]*(?:[- ]?kV|,000[- ]volts?)\b")
# of a soil report alone: more than an inch; what buried rubbish is; rock in the ground, and not what is laid of it
_INCHES = (r"(?:(?:[2-9]|1\d)[\d.]*|1\.[1-9]\d*|1(?= ?[½¼¾])|\b(?:two|three|four|five|six))[ -]?"
           r"(?:[½¼¾]|\d/\d)?(?:[ -]?(?:inch(?:es)?|in)\b|[\"”])")
_TRASH = (r"(?:debris|rubble|trash|bottles|brick\w*|(?:broken|waste) concrete|garbage|junk|glass|ashes|tin|lumber"
          r"|wire|tires?)\b")
_RUBBISH = rf"(?:{_TRASH}|(?:concrete|asphalt|wood|metal)\b)"
_ROCK = (r"\b(?<!crushed )(?<!base )(?:bedrock|(?:cap)?rock|ledge|limestone|sandstone|shale|chalk|granite)\b"
         r"(?! (?:base|gravel|fragments?|riprap|blocks?|screenings|spoil|pads?|crushers?))")
_CLAY = r"\b(?:clays?|soils?|subgrade)\b"
_SWELLS = (
    rf"\b(?:expansive|swelling|fat|reactive|active|high(?:ly)?[- ]?plastic(?:ity)?) (?:[\w-]+ )?{_CLAY}"
    rf"|{_CLAY}{_SAME}{{0,6}}?(?:(?:highly|very|are|is) (?:expansive|reactive|active|plastic)"
    rf"|(?<!for )swell(?:s|ing)?(?! (?:po|pr|te))|expands?|heaves)\b"
    rf"|{_CLAY} (?:(?:will|can) (?:move|heave|lift|shrink)|heave)\b"
    r"|\b(?:heave|movement|rise) \(in\.\)\W{1,3}(?:[2-9]|1\.[1-9])|\bhigh[- ](?:plasticity|shrinkage|(?-i:PI))\b"
    r"|\bvery plastic\b|(?-i:\bCH\b)(?![-&./\d])|\bgumbo\b|\b(?:potential )?vertical (?:rise|movement)"
    r"|(?-i:\bPV[RM]\b)|\bshrink[- /]swell\b"
    rf"|\bshrink\w*\b{_SAME}{{0,13}}?(?:swell(?:s|ing)?|expands?)\b|\bswell\w*\b{_SAME}{{0,3}}?shrink\w*"
    r"|\bhigh for (?:expansion|swell)|\b(?:expansion|swell|heave)\W{1,3}(?:very )?(?:high|severe)\b"
    r"|\b(?:swell|volume change|heave|expansion|movement) potential\b|\bvolume changes?\b"
    r"|\bpotential (?:for|to) (?:swell|heave|shrink|expan)\w*|\bswell pressures?\b[^.;\n\d]{0,20}\d"
    r"|\bswell(?:ed|ing)?\b[^.;\n\d]{0,20}(?:\d[\d.]* ?(?:to|-|–) ?)?(?:[2-9]|\d\d)[\d.]* ?(?:%|percent)"
    r"|\bswell(?: tests?)?\b(?:(?!moist|water|densi|compact|optimum)[^;\n]){0,40}?(?<![\d.])(?:[2-9]|\d\d)"
    r"(?:\.\d+)? ?(?:%|percent)|\bswell,? \(?(?:%|percent)\)?(?=\s*\n)|\blinear extensibility\b[^\n;]{0,40}?\bhigh\b"
    r"|\bheave\b[^\n]{0,120}?\bresults? (?:is|are|was|were) \d"
    r"|\b(?:percent (?:free )?swell|swell,? \(?(?:percent\b|%))[^.;\n\d]{0,40}(?:\bB-\d+ )?(?:[2-9]|\d\d)\b"
    rf"|\b(?:slabs?|floors?)\b{_SAME}{{0,6}}?(?:will|to|may|can|could|would) (?:heave|lift)\b"
    rf"|\b(?:movements?|heave|moves?|rises?)\b{_SAME}{{0,12}}?{_INCHES}(?! of)"
    rf"|{_INCHES} of (?:rise|heave|movement|swell)\b|\bTex-?124-?E\b[^;\n]{{0,60}}?{_INCHES}"
    rf"|\b(?:lift|heave) (?:the|an?) (?:\w+ )?(?:slab|floor|pavement)s?\b"
    r"|\b(?:plasticity ind(?:ex|ices)|(?-i:PIs?))\b(?:[^.;\n\d]|\d+(?= (?:feet|ft))){0,40}"
    r"(?:\d\d(?: ?(?:to|and|-|–) ?))?(?:3[5-9]|[4-9]\ds?)\b"
    r"|\b(?:liquid limits?|(?-i:LL))\b[^.;\n\d]{0,40}(?:\d\d(?: ?(?:to|and|-|–) ?))?[5-9]\d\b")
_FILLED = (
    r"\b(?:undocumented|uncontrolled)(?: (?:[\w-]+ )?fills?)?\b"
    r"|\b(?:uncompacted|un-?engineered|non-?engineered|random|old|existing|loose|soft|debris-laden|rubble|trash"
    r"|dumped|man-?made)(?:,? [\w-]+)? fills?\b|\bmade ground\b"
    r"|\bfills? (?:material )?of (?:unknown|variable|mixed)\b|\bfill (?:is|was) (?:very )?(?:loose|soft)\b"
    rf"|\bfills?\b(?::|{_SAME}{{0,10}}?(?:with|of|contain(?:s|ing)?)) (?:[\w/-]+,? ){{0,9}}?{_RUBBISH}"
    rf"|\bfill\b{_SAME}{{0,4}}?{_TRASH}|\blayers? of (?:[\w-]+ ){{0,2}}?{_TRASH}"
    rf"|\b{_RUBBISH} (?:[\w-]+ ){{0,2}}?in (?:the|this|existing) (?:\w+ )?fill\b"
    rf"|\b(?:borings?|pits?|(?-i:[A-Z]{{1,3}}-\d+))\b{_SAME}{{0,10}}?"
    rf"(?:brought up|turned up|found|met|passed through|went through|stopped|ended) (?:[\w-]+,? ){{0,10}}?{_TRASH}"
    rf"|{_FEET}:? (?:(?!(?:from|to|the|long|wide|high|off|away)\b)[\w/-]+,? ){{0,4}}?{_TRASH}"
    rf"|{_FEET} of loose material\b|\bburied (?:[\w-]+ )?{_TRASH}"
    rf"|\b{_TRASH}{_SAME}{{0,6}}?(?:(?:buried|exposed|found|met|encountered|in the ground)\b"
    rf"|{_FEET} (?:deep|thick)\b)"
    r"|\b(?:trash|garbage|farm|old) (?:pits?|dump|landfill)\b|\b(?:trash|garbage) trench\b"
    r"|\bdumped (?:clay|soil|spoil|dirt|material)|\bare not natural\b"
    r"|\b(?:pushed|dozed|dumped) into (?:the|an?) (?:\w+ )?(?:draw|gully|pit|hole|pond|tank|ditch|low)\b"
    rf"|\b(?:soil|spoil|fill)\b{_SAME}{{0,10}}?(?:(?:end-)?dumped|never compacted)\b"
    rf"|\bspoil\b{_SAME}{{0,8}}?(?:spread|wasted)\b|\b(?:(?:back)?filled|leveled|raised)\b{_SAME}{{0,8}}?"
    rf"(?:with (?:whatever\b|(?:[\w-]+,? ){{0,6}}?(?:{_TRASH}"
    r"|(?:spoil|loose|dirt|waste)\b))|without control\b)"
    rf"|\b(?:fill(?:ing|ed)?|embankment|pad|overburden|material)\b{_SAME}{{0,10}}?"
    rf"(?:no (?:records?|testing|documentation|(?:\w+ )?data)"
    r"|(?:not|never) (?:been )?(?:compacted|tested|placed under)"
    r"|without (?:control|records|testing|compaction|engineering)|nobody knows|not known|unknown)\b"
    r"|\b(?:fill(?:ed)?|embankment)\b[^\n]{0,140}?\b(?:(?:no|nobody|neither)\b[^.;\n]{0,40}?\b"
    r"(?:records?|paper|notes|tests?|testing|reports?)|(?:source|origin|history) is (?:unknown|not known)"
    r"|(?:nobody|no one)(?= (?:told|knows|can|could)))\b"
    r"|\b(?:origin|history|source|age)\b[^.;\n]{0,40}\bfill\b[^.;\n]{0,30}\b(?:unknown|not known)\b"
    r"|\b(?:when|how|who)\b[^,.;\n]{0,20} the (?:existing |old )?fill\b|\bno evidence that the (?:back)?fill was\b"
    r"|\b(?:no|nobody kept an?) records?\b[^.;\n]{0,40}?\b(?:fill|pad)\b")
_WATER = r"\b(?:(?:ground ?)?water(?![- ](?:contents?|lines?|mains?|cement|meters?|used))|seep(?:age|s))\b"
_WATERS = (
    rf"{_WATER}{_SAME}{{0,10}}?(?:encountered|observed|measured|met|struck|hit|found|noted|noticed|seen|recorded|rose"
    r"|stood|was standing|seeped|c[ao]me up|(?:c[ao]m(?:e|ing)|r[au]n(?:ning)?|flow(?:ed|ing))(?: from the \w+)? in"
    r"(?:to)?|(?:fed|entered|filled) (?:the |both |all )?(?:\w+ )?(?:holes?|borings?|pits?))\b"
    rf"|\b(?:encounter(?:ed)?|found|hit|met|struck|had|made|measured|filled with) (?:the |free |perched )?{_WATER}"
    rf"|(?:\b(?:ground ?)?water (?:levels?|table|depths?)|\bdepths? to {_WATER}|\bground ?water|\bseepage|\bwater at"
    rf"|\b(?:(?:first|free|static|standing) water|static level))\b{_SAME}{{0,10}}?{_FEET}"
    rf"|\bwater {_FEET} (?:down|deep)\b|\bwater level{_SAME}{{0,5}}?elevation \d|{_FEET} to (?:ground ?)?water\b"
    rf"|{_FEET} (?:under|below) the (?:ground ?)?water (?:table|level)\b|\bwet (?:at|below|from) {_FEET}"
    r"|\bgw[lt]?\b\W*\d|\bwater is shallow\b|\b(?:ground ?water|gwl)\W*(?:(?:ft|feet)\)?)?[:=] ?\d"
    r"|\bwater \((?:ft|feet)\)|\bwater: (?:(?:at|from|met)\b|ATD \d)"
    r"|\bground ?water\b[^\n]{0,30}?(?:\[x\]|☒|☑) (?:at|yes|met)\b"
    r"|\b(?:sands?|gravels?|layer|seams?)\b[^.;\n]{0,20} (?:carr(?:y|ies)|makes?|yields?) water\b"
    r"(?! (?:to|down|away|off))|\b(?:ground ?water|water[- ]level) "
    r"(?:observations?|readings?|depths?|measurements?|conditions?)\b|\bdepths? to (?:ground ?)?water\b"
    r"|\bwater (?:at|during|while|after) (?:drilling|completion|\d\d)\b"
    r"|\bpiezometers?\b(?:[^.;\n]|\.(?=\d)){0,60}?(?:\breads?|\bft|\bfeet)\b|\bwater[- ]bearing\b"
    r"|\b(?:saturated|wet) (?:sand|gravel)s?\b|\bsands?\b[^.;\n]{0,40}?\b(?:saturated|wet|full of water|with water)\b"
    r"|\bhigh water table\b|\bwater in (?:boring )?(?-i:[A-Z]{1,3})-?\d|\bshallow (?:ground ?)?water\b"
    r"|\bperched (?:ground ?)?water\b|\bwater table\W+(?:is )?(?:shallow|high)\b")
_ROCKS = (
    rf"\brock (?:excavation|removal)\b|{_ROCK} (?:outcrops?|is (?:very )?shallow)\b|\bbedrock\b|\bhard rock\b"
    rf"|(?-i:\b(?:LIMESTONE|SANDSTONE|SHALE|CHALK))[,:]|{_ROCK}{_SAME}{{0,10}}?"
    rf"(?:encountered|found|met|hit|reached|cored|crops? out|ripped|blasted"
    r"|in (?:all|every|each|most|both|(?!none)\w+ of) (?:\w+ ){0,3}?(?:borings?|holes?|pits?))\b"
    rf"|(?:\b(?:encountered|uncovered|met|reached|found|hit|struck|penetrated|cored|because of|stopped by|into|in|on"
    rf"|on top of|over|then)|(?:{_FEET}|\b(?:shelf|ledges?|seams?)) of) (?:the |a |boulders and |hard, )?"
    rf"(?:(?!(?:and|or|above|below)\b)[\w-]+ ){{0,2}}{_ROCK}"
    rf"|\b(?:saw|hammer|rip|blast|excavate|break|dig)(?:ging|ping|ing)? (?:through |into )?(?:the )?{_ROCK}"
    rf"|\bexpect\b{_SAME}{{0,6}}?{_ROCK}|{_ROCK}{_SAME}{{0,5}}?"
    rf"(?:(?:at|below|from|within|starts?|begins?) (?:about )?{_FEET}|at the surface\b"
    r"|\d[\d.]* ?(?:(?:to|-|–) ?\d[\d.]* ?(?:feet|ft)|(?:feet|ft) (?:down|deep|thick))\b)"
    rf"|{_FEET}\s+{_ROCK}|\b\d\d? ?(?:-|–|to) ?\d\d?:? (?:(?!inch)[\w-]+ ){{0,2}}?{_ROCK}"
    rf"|\b(?:under|below|beneath) \d[\d.]* (?:feet|ft) of {_SAME}{{0,4}}?{_ROCK}"
    rf"|\b(?:top of|depth to|shallow to) (?:the )?{_ROCK}"
    r"|\brock[- ](?:saws?|hammers?|teeth|trenchers?|augers?|breaking)\b|\brippers\b|\bhoe[- ]?rams?\b|\bblasting\b"
    r"|(?-i:\bRQD\b)|\bcore barrel\b|\baugers? (?:would|could) not\b|\bauger refusal\b|(?-i:\bAR) @"
    r"|\brefusal depths?\b")
_PIERS = (
    r"\bpiers?\b|\bcaissons?\b|\b(?<!mine )shafts\b|\b(?:micro-?)?pil(?:es?|ings?)\b(?! of)|\bdeep foundations?\b"
    r"|\b(?:drilled(?:[- ]and[- ]underreamed)?|straight(?:-sided)?|under-?reamed|belled) (?:shafts?|footings?)\b"
    r"|\b(?:concrete|each) shafts?\b"
    r"|\bskin friction\b|\bsocketed\b|\bfoundations? (?:will|shall|must|should|are to) be drilled\b")
_LOW = re.compile(r"(?:(?!\b(?:reduc\w*|exceeds?|above|allowable|limit|compared|but)\b"
                  r"|\d\s*(?:to \d|-?inch|[½¼¾]))[^;]){0,60}?"
                  r"(?:[:=<≤]|\b(?:less than|under|below|up to|about|approximately|of|is|be|from|at))\s*"
                  r"(?:(?:[½¼¾]|\d/\d|0?\.\d+)\s*(?:to|-|–)\s*)?"
                  r"(?:an?|one|[½¼¾]|\d/\d|half|0?\.\d+|1(?:\.0+)?)[ -]?(?:half )?(?:an )?(?:inch(?:es)?\b|in\.)"
                  r"(?!\s*to|[^.;]*(?<!/)\b(?:[2-9]|1\d)[ -]?inch)", re.I)
# a table's row "B-1  25  Not encountered  Dry": what stands behind the boring's name and depth; and a dry one's cell
_BORING = re.compile(r"\b(?-i:[A-Z]{1,3})-?\d+ \d+(?:\.\d+)?((?: (?!(?-i:[A-Z]{1,3})-?\d+ \d)[^ \n]+)*)", re.I)


@functools.lru_cache(maxsize=2)
def _low_rise(t: str) -> bool:
    """Whether a paper gives its potential vertical rise as an inch or less, and nowhere as more or as high."""
    table = re.search(r"\b(?:PVR|vertical rise)\W*\((?:in|inches)\.?\)\n"
                      r"((?:\S+[^\n]* \d*\.?\d+(?:\n|$)){1,40})", t, re.I)
    if table:
        return max(float(row.split()[-1]) for row in table[1].split("\n") if row) <= 1
    said = [t[m.end():m.end() + 140]
            for m in itertools.islice(re.finditer(r"vertical rise|\bPVR\b", t, re.I), MOST)
            if not re.search(r"\breduc\w*[^.;]{0,30}$", t[max(0, m.start() - 60):m.start()], re.I)]
    return any(map(_LOW.match, said)) and not any(re.match(
        r"[^.;\n]{0,80}?(?<!/)\b(?:high|moderate|excessive|(?:[2-9]|[1-9]\d|1\.[1-9]\d*|1 ?[½¼¾])"
        r"(?:\s*(?:to|-|–)\s*[\d.]+)?[ -]?inch)",
        x, re.I) for x in said)


# "if rock is met", "wherever fill might be uncovered", "should the owner choose piers"
_IF = re.compile(r"(?:\b(?:if|unless|whether|wherever|whenever)|(?:^\W*|[,;] )(?:should|where|when))\b"
                 r"(?:[^;:.,]|,(?! (?:the|an?|it|we|our)\b))*$", re.I)
_MET = re.compile(r"[^;:.]{0,60}?\b(?:is|are|be) (?:\w+ )?(?:met|encountered|found|uncovered|exposed|reached|present"
                  r"|chosen|used|needed)\b", re.I)
# "Potential vertical rise is the ability of a soil to swell"; the sheet that explains the signs of a log
_EXPLAINS = re.compile(r"\b(?:rise|movement|PVR|heave|index|swell)\)? (?:is|means|refers to) "
                       r"(?:the(?! main)|an?|defined|used)\b"
                       rf"(?!.*{_INCHES})|\binorganic (?:clays|silts)\b", re.I)


def _supposed_of(x: Mention) -> bool:
    """Whether a statement that a rule matched whole hangs on a condition, or only names its subject."""
    return bool(re.match(r"[^.;:?\n]{0,80}\?(?![^.]{0,60}\byes\b)", x.t[x.b:x.b + 160], re.I)
                or _IF.search(x.head) and _MET.match(x.what + x.tail[:80]) or re.search(
        r"\b(?:not (?:asked|cover|include)|looked for|asked for|sometimes|sections? [\d.]+ (?:\w+ )?with|deals with"
        r"|(?:neighboring|adjoining|next) (?:site|tract)|(?:may|might|could) (?:contain|encounter|meet)"
        r"|plot)\b[^.;]*$|\bnot (?:to be )?of concern\b[^.;]*:[^.;]*$", x.head, re.I) or re.match(
        r"[^;:.]{0,40}?,? (?:if (?:any|met|encountered|found|present|selected|required)|should (?:there be )?any"
        r"|(?:was|were) (?:looked|searched|checked) for)\b", x.tail, re.I) or re.match(
        r"\s+this section (?:has been|is|was) (?:left out|omitted|deleted)\b|[.:]? none (?:was|were)\b"
        r"| (?:considerations?|discussion|evaluation)\W*(?:\n|$)"
        r"|[^.\n]{0,80}\b(?:none of (?:them|these)|but we found none"
        r"|(?:beyond|outside|not (?:part of|in)) (?:the|our|this) (?:scope|work|proposal))\b"
        r"|[^;:.]{0,30}? (?:is|are) (?:common|found) in (?:many|most|parts"
        r"|(?:the|this) (?:\w+ )?(?:area|part|county|region))\b"
        r"|[^\n]{0,90}\b(?:no need for (?:it|them)|none is needed)\b", x.t[x.b:x.b + 120], re.I))


def _clay(x: Mention) -> bool | None:
    """Clay that swells little: "low plasticity", a potential vertical rise of an inch or less."""
    if re.match(r"(?: clays?| soils?| material)? (?:shall|should|must|may) not be\b| for fat\b"
                r"| liner\b", x.tail, re.I) or re.search(
            r"\b(?:little|slight|low|less than|(?:an|one) inch|too \w+ to|settle\w*|walls?|that is placed)\b"
            r"|^soil that\b", x.what, re.I) or re.search(
            r"\b(?:walls?|settle\w*|trucks?|water)\b[^.;]*$", x.head, re.I) and re.match(
            r"mov|rise|heave|\d", x.what, re.I):
        return False
    if re.search(r"\b(?:low|little|negligible|slight|minimal)\s+$|\bis for $"
                 r"|(?-i:\b[A-Z]{2}) for $", x.head, re.I) or re.match(
            r"(?:[^.;]{0,40}?(?:\b(?:is|to be|are)|:)| \.{2,60})\s+(?:essentially |considered |very )?"
            r"(?:low|negligible|nil|zero|0(?!\.)|slight|minimal|none to)\b"
            r"(?!\s+to\s+(?:moderate|medium|high))", x.tail, re.I):
        return False
    if re.fullmatch(r"swell,? \(?(?:%|percent)\)?", x.what, re.I):       # the last column of a table
        return any(float(cell) >= 2 for cell in re.findall(
            r"(?m)^\W*(?:boring )?(?-i:[A-Z]{1,3})-?\d+\b.* (\d+(?:\.\d+)?)$", x.t[x.b:x.b + 1500], re.I))
    if re.match(r"potential f", x.what, re.I) and re.match(
            r" (?:was|were) (?:studied|evaluated|checked)(?:$|,)", x.tail, re.I):
        return False
    said = not re.match(r"(?:expansive|swelling|fat|reactive|active|high|gumbo|potential vertical|PV"
                        r"|CH)", x.what, re.I)
    bare = re.sub(r"\b(?:without|unless|if)\b[^.;]{0,30}?\b(?:treat\w*|done|remov\w*"
                  r"|improve\w*)\b", "", x.head, flags=re.I)
    if _EXPLAINS.search(x.t[x.s:x.e]) or _supposed_of(x) or said and _UNSAID.search(bare):
        return False
    if re.match(r"(?:plasticity|liquid|PI|LL)\b", x.what, re.I) and (_TASK.search(x.head) or re.search(
            r"\b(?:select|imported|unsuitable|reject\w*)\b", x.head, re.I) or re.search(
            r"\b(?:shall|should|must|less|below|under|not|maximum)\b", x.what, re.I)):
        return False                                         # what is to be brought, or taken away
    if re.fullmatch(r"[\W\d]*", x.head + x.tail) and _low_rise(x.t):
        return False                                         # "Expansive Soils", over a rise of an inch or less
    if re.search(r"rise|PV[RM]", x.what, re.I) and not re.search(
            rf"{_INCHES}|\breduc", x.head + x.what, re.I) and not re.search(
            r"[\d½]|\binch|\b(?:high|large|severe|excessive|significant|considerable)\b", x.t[x.b:x.b + 400], re.I):
        return False                                         # a rise named, and nowhere measured
    if "PVR" in x.what and re.match(r"[^.;:]{0,30}\binches\W|\W+(?:in\.\W+)?\d", after := x.t[x.b:x.e + 60]) and max(
            map(float, re.findall(r"(?<![\w.-])\d+(?:\.\d+)?(?![\w-]|\.\d)", after)), default=9) <= 1:
        return False                                         # "PVR, inches: Building A 0.4, Building B 0.6"
    if re.search(r"rise|PVR|movement", x.what, re.I) and (
            re.search(r"(?:\b(?:0?\.\d+|1(?:\.0)?|one|half)|[½¾])[- ]inch (?:as the )?$", x.head, re.I)
            or _LOW.match(x.tail) and not re.search(r"\breduc\w*[^.;]{0,30}$", x.head, re.I)
            or not re.search(r"\d\s*(?:inch|to\b|[½¼¾\"–]|in\.)", x.what + x.tail[:80]) and _low_rise(x.t)):
        return False
    return None


def _old_fill(x: Mention) -> bool | None:
    """Fill of which nobody has a record; not what is to be brought, or was placed and tested."""
    if re.match(r"(?:when|how|who)\b", x.what, re.I):
        return bool(DENIER.search(x.head))
    if re.match(r"[^.;]{0,40}\bmiles?\b", x.tail, re.I):
        return False
    if _supposed_of(x) or re.search(r"\bclear of (?:an? )?(?:old )?$", x.head, re.I) or re.match(
            r"fill(?:ing)? (?:the|an?y?|all|each)\b", x.what, re.I) or re.search(
            r"\bfree of\b|\bto be (?:placed|used|brought|put|made|built)\b|\b(?:should|shall|will|may) be\b"
            r"|\bthat (?:is|are)\b", x.what, re.I) or re.search(
            r"\b(?:select|structural|general|imported|engineered|controlled|new) $", x.head, re.I) or re.search(
            r"\b(?:needed|required|yet|until)\b|\bnot be (?:allowed|permitted|used"
            r"|left)\b", x.what + x.tail[:60], re.I):
        return False
    if re.match(r"[^.;]{0,30}\b(?:was|were) (?:placed|compacted|tested)\b[^.;]*\b(?:inspection|observation|tests?"
                r"|suitable|passed)\b", x.tail, re.I) and not DENIER.search(x.tail):
        return False
    if not re.search(r"\b(?:no|not|neither|nobody|without|never|unknown|with|of)\b", x.what, re.I):
        return None
    return not (_UNSAID.search(x.head) or _TASK.search(x.head) or _PLAN.search(x.what) or re.match(
        r"(?:back)?filled", x.what, re.I) and re.search(
        r"\b(?:borings?|holes?|trench(?:es)?|piezometers?)\b", x.head, re.I) or re.match(
        r"[^.;]{0,30}\b(?:not be|not (?:allowed|permitted|acceptable))\b", x.tail, re.I))


def _borings(x: Mention) -> bool | None:
    """What the borings met, and what is to be built on: "groundwater encountered: dry"; "piers were considered, and
    are not warranted"."""
    if _supposed_of(x):
        return False
    if x.key != "piers":
        return (_water if x.key == "groundwater" else _hard)(x)
    if re.search(r"\b(?:rather than|instead of|in lieu of)\s+(?:\w+\s+){0,2}$"
                 r"|\b(?:old|existing|present) [^.;]{0,40}\b(?:stands?|sits?|rests?|is|are|be) on (?:\w+ ){0,2}$"
                 r"|\b(?:scope|boat|bridge|fishing|elevators?|defined|fence|posts?"
                 r"|no (?:call|case|place|reason))\b[^.;]*$|\baway with the need for |\bleave |\bnot see how "
                 r"|\badvise against (?:\w+ )?|\bhouse\b[^.;]{0,30}\bhad (?:an? )?|\bnot recommended\)?: "
                 r"|\b(?:dam|stone|brick|sheet|spoil|brush|debris|(?:top)?soil|dirt|rock|trash"
                 r"|wood)[ -]$", x.head, re.I):
        return False
    if re.search(r"\b(?:do|does|did|would|should) not \w+ (?:\w+ ){0,3}$|\bwhat (?:is|are) (?:an? )?$", x.head, re.I):
        return False
    if re.match(r" (?:drilling )?contractors?\b| (?:of|from) the (?:old|carport|house|gate|porch)\b"
                r"|(?:,| and| or) (?:footings|slabs|mats|walls|posts?)\b| \w+: n/a"
                r"|[- ]and[- ]beam (?:house|home|structure)\b|[^.;]{0,40}\b"
                r"(?:(?:considered|evaluated)\b[^.;]*\b(?:not|set aside)|need not|(?:ruled|left) out|dropped"
                r"|(?:bridge(?! crane)|lake|creek|river|elevators?|defined)\b"
                r"|would (?:have to\b|(?:only )?be (?!(?:the )?(?:best|better|most|recommend|suit)))"
                r"|[^.;]{0,30}\bwere priced\b|[^.;]{0,20}\bonly if\b|[^.;]{0,20}\bwould\b[^.;]*\bbut\b"
                r"|(?:(?!\b(?:recommend|should|will)\b)[^.;])*\b(?:not|none (?:is|are)) "
                r"(?:the right|call|need|requir|warrant|discuss)\w*)",
                x.tail, re.I):
        return False
    return False if re.search(r"\b(?:looked at|considered|compared"
                              r"|evaluated)\b[^.;]*$", x.head, re.I) and not re.match(
        r"(?![^.;]*\bbut\b)[^.;]*\brecommend", x.tail, re.I) else None


def _hard(x: Mention) -> bool | None:
    """Rock in the way of the auger; not what a pier is to stand in, nor the rock of the county's hills."""
    if re.match(r"augers? \w+ not", x.what, re.I):
        return True
    if "barrel" in x.what and not re.search(r"\b(?:changed|switched|went|advanced|took)\b", x.head, re.I):
        return False
    rows = re.findall(r"(?m)^\W*(?:boring )?(?-i:[A-Z]{1,3})-?\d+\b(.*)$", x.t[x.b:x.b + 1500], re.I)
    if re.match(r"top|depth", x.what, re.I) and rows and all(
            re.search(r"\bn\.?[eor]\b|\bno(?:ne|t)?\b|--|>", r, re.I) for r in rows):
        return False                                         # a table's column "Top of rock (ft)" over "n.e." alone
    return False if re.search(r"\b(?:may|might|could|that (?:is|are))\b", x.what, re.I) or re.search(
        r"\bbefore (?:encountering|reaching) $|\b(?:quarry|miles?)\b[^.;]*$|\bnot (?:for|of|on) $"
        r"|\b(?:unit price|bearing|founded|socketed|(?<!we )drilled|penetrate|embedded|friction|casing)\b"
        r"(?:[^.;]|\.\d)*$", x.head, re.I) and re.match(r"in|bedrock|penetrate", x.what, re.I) or re.match(
        r"[^.;]{0,40}\b(?:not known|miles? (?:away|off|to the|north|south|east|west)"
        r"|not (?:be )?(?:allowed|permitted|needed)|did not|not reached|(?:hills|county|region))\b"
        r"| is (?:defined|the (?:total|sum|ratio))\b", x.tail, re.I) else None


def _water(x: Mention) -> bool | None:
    """Water in the ground; not rain in a ditch, an aquifer far below, nor a table where every boring was dry."""
    if re.match(r"[^.;,]{0,40}?(?:[:=]\s*dry\b| (?:them|it) dry\b| to be below\b|\bin none of\b"
                r"|\b\d{3,} (?:feet|ft)\b)", x.tail, re.I) or re.search(
            r"\b(?:may|might|could|can|should|shall|to be|aquifer|lake|river|creek|ponds?)\b|\b\d{3,}[- ](?:feet|ft)",
            x.what, re.I) or re.search(
            r"\b(?:surface|rain|storm|drilling|ponded|movement of|flow of) $"
            r"|\b(?:creek|ponds?(?! site)|tank|ditch)\b(?:(?! (?:told|we|boring)\b)[^.;])*$", x.head, re.I):
        return False
    if re.search(r"\blevels? (?:shown |noted )?on the (?:boring )?logs?\b(?![^.;]*\d)", x.what + x.tail, re.I):
        return False
    if re.match(r"water (?!level|table)", x.what, re.I) and re.match(
            r"[^.;]{0,30}\b(?<!along the )(?:ditch|creek|pond|tank|street|gutter)\b", x.tail, re.I):
        return False
    if re.search(r"\[x\]|☒|☑", x.what, re.I):
        return True
    title = re.search(r"(?:observation|reading|depth|measurement|condition)s?$|\bdepths? to (?:ground ?)?water$"
                      r"|^water (?:at|during|while|after) (?:drilling|completion|\d\d)$"
                      r"|^water \(\w+\)$", x.what, re.I)
    # a table's column "Groundwater observed (ft)" over nothing but "Dry" and "Not encountered"
    if not title and (not re.match(r"[^.;\n]{0,40}?\((?:ft|feet)\.?\)|\s*(?:\n|$)"
                                   r"|[^.\n]{0,40}, in feet", x.tail, re.I)
                      or x.t[x.e:x.e + 1] == "." and re.search(rf"\b(?:{VERBS})\b", x.head + x.what, re.I)):
        return None
    under = x.t[x.b:x.b + 1500]
    if re.match(r"\n\W*(?:boring )?(?-i:[A-Z]{1,3})-?\d", under, re.I):      # the table's last column
        return any(re.search(r"\d", cell) for cell in re.findall(
            r"(?m)^\W*(?:boring )?(?-i:[A-Z]{1,3})-?\d+\b.*? (\S+(?: (?:ft|feet))?)$", under, re.I))
    top = re.split(r"\b(?-i:[A-Z]{1,3})-?\d", under, flags=re.I)[0]
    rows = _BORING.findall(under) if re.search(r"(?<!water )\bdepth\b(?! to)", x.head + top, re.I) else re.findall(
        r"(?m)^\W*(?:boring )?(?-i:[A-Z]{1,3})-?\d+\b(.*)$", under, re.I)
    if not rows:
        return bool(re.match(r"[ :]*(?:\((?:ft|feet)\))?[ :]*\d", x.tail, re.I) or re.search(
            r"\b(?-i:[A-Z]{1,3})-?\d+:? \d", under[:160])) if title else None
    return any(re.search(r"\d", re.sub(r"\bcaved? (?:in )?at \S+", "", row)) for row in rows)


# what stands before a statement that a rule matched whole and leaves it unsaid: "no", "whether"; "shall", "is to show"
_ON = (r"(?:(?!\b(?:but|except|while|which|where|(?:,|and) (?:the|an?|our|its|two))\b"
       r"|, (?:the|an?|it|we|our) )[^;:.])*$")
_UNSAID = re.compile(r"\b(?:no|none|nor|neither|nothing|never|not|cannot|\w+n['’]t|without|any|whether|if|unless)\b"
                     + _ON, re.I)
_TASK = re.compile(r"(?:\b(?:should(?! be (?:assumed|expected|noted|considered))|shall"
                   r"|(?:will|to|may|can) (?:show|locate|plot|report|state))"
                   r"|(?:^|:)\W*(?:show|locate|plot|report|state))\b" + _ON, re.I)
_PLAN = re.compile(r"\b(?:(?:is|are) to be|will|shall|should|must|may|might|could|can|would)\b", re.I)
# what was there and is no more
_GONE = re.compile(r"[^.;]{0,80}?\b(?:(?:has|have) (?:since )?been|was|were|is|are) (?:now |since |later )?"
                   r"(?:removed|torn down|taken (?:away|down|up|off)|demolished|burned|moved|dug up|relocated"
                   r"|resolved|released|closed|eliminated|rebuilt)\b"
                   r"|[^;\n]{0,160}?(?:(?:\s[–—-]|\.) released"
                   r"|\bline (?:was|has) (?:since |afterwards |later |been )?moved|\bthe release (?:in|of|is)"
                   r"|\bno longer (?:exists?|there)|\b(?:is|are) (?:now |since )?gone|\bno line was ever laid)\b"
                   r"|[^.;]{0,80}?\b(?:burned|collapsed|fell (?:down|in)|blew (?:down|away)|until \d{4})\b", re.I)
_MOVED = re.compile(r"\b(?:has|have) (?:since )?(?:moved|removed|torn down|taken down)\b[^.;,]*$"
                    r"|\b(?:tore|took|pulled) (?:out|down|up)\b[^.;,]*$|\bformer(?:ly)? $", re.I)
# what lies off the tract: "on the far side of the road", "700 feet off the tract", "north of our north line"
_OFF_IT = re.compile(
    rf"[^.;\n]{{0,80}}?(?:[.;] (?:it|they|both|all)\b[^.;\n]{{0,40}}?)?"
    rf"(?:\b(?:on|across|in|along) the (?:adjoining|neighboring|next|far|other|opposite"
    rf"|(?:land|property|tract) of (?:the |an )?(?:adjoin|neighbor|others))|\bnext door\b"
    rf"|\b(?:is|lies|runs) across the (?:river|road|highway|creek)\b"
    rf"|\bon the (?:property|tract|land|ranch) to the {_SIDE}|\bmiles? (?:off\b|to the |from |{_SIDE})"
    rf"|{_FEET} to the {_SIDE}(?=[.;,]|$)|\b(?:outside|off|beyond|from|{_SIDE} of)(?: of)? {_LAND}"
    rf"|\b(north|south|east|west) of (?:the|our|its) \1 (?:\w+ )?line\b"
    rf"|\bin (?:the )?(?:(?:road |street )?right[- ]of[- ]way|(?:road |bar )?ditch|streets?)\b"
    rf"|\b(?:on|along) the {_SIDE} side of (?:the )?(?:\w+ )?(?:road|street|highway)\b"
    rf"|\b(?:do|does) not (?:come|enter|touch|cross|reach|extend)\b|\bnone of them (?:(?:is|are) on|enters?)\b"
    rf"|:\s*(?:outside|off)\b)", re.I)


def _outside(x: Mention) -> bool | None:
    """A flood zone that the tract lies outside of, or was taken out of; what the name of Zone X says of others."""
    if not DENIER.search(x.head) and re.search(
            r"\b(?:outside|out of|above|removed\b[^.;]{0,40}\bfrom|(?:nearest|formerly|minimal)\b[\w ]{0,30}?)"
            r"(?: of)?(?: the (?:limits|boundar\w+|area) of)?(?: the| a| any)?"
            r"(?: zones? \S+ (?:and|or))? ?$", x.head, re.I):
        return False
    if re.search(r"\b(?:500|0\.2)\S*[ -](?:year|yr\.|percent|annual[- ]chance) $|\blevees? from (?:the )?$"
                 r"|\bnot (?:in|within)\b[^;,]* or the $|\bno (?:part|portion)\b[^;,]*\bby the $", x.head, re.I):
        return False
    if re.search(r"\b(?:wholly|entirely) (?:with)?in zone x\b(?!,? "
                 r"(?:and|but|except))", x.t[max(0, x.s - 160):x.e], re.I):
        return False
    if _GONE.match(x.tail) or _OFF_IT.match(x.t, x.b) or re.search(
            r"\bhad been (?:\w+ )?(?:in|within) (?:the )?$|\bno "
            r"(?:land|area|ground)\b[^.;,]{0,20}$", x.head, re.I) or re.match(
            r" with average depths? of less than| (?:is|means) (?:an? )?(?:zone|area)\b"
            r"|[^.;]{0,60}?\b(?:is|are) (?:words?|terms?|names?)\b"
            r"|(?: fringe)?(?: \(\w+\))?[ :–-]*(?:0(?:\.0+)?(?:%| (?:ac(?:res?)?\b|percent))"
            r"|not (?:determined|shown|checked))", x.tail, re.I):
        return False
    return False if re.search(r"\b(?:any|all|no)\b[^.;]*$", x.head, re.I) and re.match(
        r"[^.;]*\b(?:requires?|must|shall)\b", x.tail, re.I) or re.search(
                r"\b(?:n?either|nor) the $", x.head, re.I) and (
        re.match(r"[^.;]{0,60}\b(?:touch|cross|enter|reach|affect|lie|extend)", x.tail, re.I)) else None


_PUT_UP = rf"{_WORKS}|\b(?:built|set|placed|put|thrown up|erected|poured|installed)\b"


def _over_line(x: Mention) -> bool | None:
    """What a survey finds built over a line; not what was moved, nor what stands on its owner's own land."""
    if x.kind != "survey":
        return None
    after = x.t[x.b:x.b + 120]
    if _GONE.match(x.t, x.b) or _MOVED.search(x.head) or re.search(r"\bnone as to [^.;]*$", x.head, re.I) or re.match(
            r"(?: ?[:–-] ?|\n\w+: )(?:no(?:ne)?|see note)\b| (?:note|item)s? (?:deleted|removed)\b"
            r"|[^\n.;:]{0,60}\n(?:[^\n]{0,60}\n)?\W*(?:\w{1,2}[.)] )?none\b", after, re.I):
        return False
    if x.what[:4].lower() == "encr":                     # "this survey shows all visible encroachments"
        return False if _TASK.search(x.head) or re.search(
            r"\bshows? all (?:visible |apparent )?$|\bdefines? an? $|\bto know about\b[^.;]*$"
            r"|\bdeals with $", x.head, re.I) or re.match(
            r"[\"”] means\b|[^.;]{0,60}\b(?:(?:is|are) to|shall|should|must) be (?:shown|noted|listed|located)\b"
            r"|[^.;]{0,80}\bare excepted\b",
            x.tail, re.I) else None
    if _UNSAID.search(x.head) or _TASK.search(x.head) or _PLAN.search(x.what) or re.search(
            r"\b(?:once|formerly|used to|opens?|faces|well (?:beyond|past|outside)"
            r"|(?<!outside )its (?:own )?(?:\w+ )?(?:easement|right[- ]of[- ]way))\b", x.what, re.I):
        return False
    said = x.head + x.what
    if x.what.endswith("beyond") and re.search(r"\d{3,} ?\w+ beyond", x.what):
        return False
    if x.what.endswith("over it") and not re.search(r"\b(?:lines?|boundary)\b", x.t[max(0, x.s - 150):x.b], re.I):
        return False
    if re.match(_OWNER, x.what, re.I):                       # his barn on the tract, and not his cattle
        return None if re.search(_PUT_UP if not re.search(r"\bfence", said, re.I) else _WORKS, said, re.I) and (
            not re.search(r"\b(?:tore|took) (?:out|down)\b", said, re.I)) else False
    if re.match(r"part|half", x.what, re.I) and not re.search(_PUT_UP, x.head, re.I) or re.match(
            r"on ", x.what, re.I) and not re.search(rf"{_OWNER}|\btheir\b", x.head, re.I):
        return False
    if re.match(rf"{_FEET} (?:beyond|into|inside)\b", x.what, re.I) and not re.search(
            _WORKS, x.t[max(0, x.s - 200):x.a], re.I):
        return False
    if re.match(rf"(?:projects?|protrudes?|leans|reaches|extends?|onto|upon|into)\b|{_FEET}", x.what, re.I):
        return False if re.search(r"\b(?:fences?(?! and)|(?<!the )lines?|platted|contours?|survey|search\w*|trees?"
                                  r"|limbs?|creek|crew|we)\b", x.head, re.I) or (
            re.search(r"\broads?\b", x.head, re.I) and not re.search(_OWNER, x.head, re.I)) else None
    measure = rf"\b(?:part\w*|portion|corner|edge|end)\b|{_FEET}"
    return False if re.search(r"\b(?:trees?|oaks?)\b", x.what, re.I) or (
        "side of" in x.what and re.search(_OWNER, x.head, re.I)) or (
        "outside" in x.what and not re.search(measure, said, re.I)) or (
        re.match(r"drive|pavement|parking|curb|headwall", x.what, re.I)
        and not re.search(rf"{_FEET}|{_OWNER}", said + x.tail[:60], re.I)) else None


def _fences(x: Mention) -> bool | None:
    """Where the fence of the tract's own line stands, and not one round a yard or across the tract."""
    if (_UNSAID.search(x.head) or _TASK.search(x.head) or _PLAN.search(x.what) or _GONE.match(x.tail)
            or re.search(r"\b(?:cross|yard|interior)[ -]$|\b(?:will|shall|to|may) (?:build|put|set|move)\b[^.;]*$",
                         x.head, re.I)
            or re.search(r"\b(?:graves?|cemetery)\b", x.head + x.what, re.I)
            or re.match(r"fences? (?:around|of (?:the|an?))\b|.*\bwithin (?!the|our|this)|fence posts\b.*\bapart$"
                        r"|fence and \S+ f",
                        x.what, re.I)
            or re.match(r"(?: \w+)? (?:of|around) (?:the|an?) (?:\w+ )?"
                        r"(?:pens?|yard|corral|house|barn|garden|well|tank)\b",
                        x.tail, re.I)):
        return False
    if re.match(r"(?:it|they)\b", x.what, re.I) or x.what[-3:].lower() == " it":
        said = re.findall(r"\b(fence|shed|barn|house|pole|pipe|well|road|building|monument|pin|rod)", x.t[
            max(0, x.s - 200):x.a].lower())                  # what "it" is
        if said[-1:] != ["fence"] and "fence" not in x.what.lower():
            return False
    return True if re.search(r"\b(?:not|never|neither)\b|\bno$", x.what, re.I) else None


def _gaps(x: Mention) -> bool | None:
    """Land that two descriptions leave out, or both take in; not what was settled, nor two sheets of a plat."""
    unsaid = _UNSAID.search(x.head)
    if re.search(r"\bleaves? |\b(?:owner|in neither)$", x.what, re.I) and not unsaid:
        return True
    if _GONE.match(x.tail) or _MOVED.search(x.head) or re.search(
            r"\b(?:wire|water) $|\bno (?:statement|opinion)\b[^.;]*$", x.head, re.I) or re.search(
            r"\b(?:easements?|right of way|sheets?|halves|match ?line)\b", x.head[-15:] + x.what + x.tail[:60],
            re.I) or (
            re.match(r"(?: for [^.;,]{0,20})? in (?:the|an?) (?:\w+ )?(?:fence|records?)\b"
                     r"|[^.;]{0,80}\bare excepted\b|[^.;]{0,60}\bmiles? (?:away|from|north|south|east|west)\b",
                     x.tail, re.I)):
        return False
    if re.search(r"(?:^|[.:] )\W*(?:if|should|whether)\b[^.;]*$", x.head, re.I):
        return False
    if re.match(rf"(?:{_FEET} )?between them\b", x.what, re.I) and not re.search(
            r"\b(?:deeds?|surveys?|lines?)\b(?!.*\b(?:fence|pipeline|building|barn|well|road|tank)s?\b)",
            x.t[max(0, x.s - 200):x.a], re.I | re.S):
        return False
    if "apart" in x.what and re.search(
            r"\bfence", x.head + x.what, re.I) or "not " in x.what and x.what[:4] != "deed" and re.search(
            r"\broad\b[^.;]*$", x.head, re.I) or re.search(
            r"\b(?:strip|ground|land|deeds?|descriptions?)\b(?!.*\bapart$)", x.what, re.I) and re.search(
            r"\b(?<!that the )(?:fence|(?:road|street|creek|river)s?|right-of-way|ditch|pavement|track|trees"
            r"|brush)\b",
            x.what + x.tail[:60], re.I):
        return False
    if re.search(r"\b(?:neither|both|either|no|(?:nobody|no one)['’]s) (?:of )?(?:the )?(?:two )?(?:owner['’]s )?"
                 r"(?:deeds?|papers|desc|conv)", x.what, re.I):
        # "neither deed describes the strip", and not "both deeds call for the same stone"
        piece = re.search(rf"\b(?:strip|sliver|triangle|wedge|piece|area|(?:land|ground) between)\b|{_WIDE}",
                          x.t[x.s:x.e], re.I)
        return bool(piece) and (bool(DENIER.search(x.head)) if re.search(r"\beither\b", x.what, re.I) else not unsaid)
    if re.search(r"\b(?:not|never|fail) (?:been |quite |come|meet|fit|join|touch|close|to|share|reach|conveyed"
                 r"|included|appear)", x.what, re.I):
        return not unsaid
    if re.search(r"\b(?:include|cover|describe|take|claim)s?\b", x.what, re.I) and re.search(
            r"\b(?:of|same)\b", x.what) and not re.search(_OWNER, x.t[max(0, x.s - 200):x.e], re.I):
        return False                                         # the easement's own deed, or the tract's
    return None


def _cut_off(x: Mention) -> bool | None:
    """A way to the road that a survey did not find; not a house that the crew could not go into."""
    if x.kind != "survey":
        return None
    if (re.search(r"\b(?:crew|we|party) (?:had|have|was|were)\b[\w ]*$", x.head, re.I) and "access" in x.what
            or re.search(r"\b(?:crew|party)\b|\b(?:which|and) is (?:entered|reached)\b", x.what, re.I)
            or re.search(r"\b(?:needed|required)\b", x.what + x.tail, re.I)
            or "right" in x.what and re.search(_OWNER, x.head + x.what, re.I)
            or re.match(r" (?:burdens|crosses|affects)\b", x.tail, re.I)
            or re.match(r"tract|property|land\b", x.what, re.I)
            and re.search(r"\b(?:on|of|in) (?:the |this )?$", x.head, re.I)
            or re.search(rf"\b(?:used to be|formerly|once) $|{_WORKS} (?:do|does) $", x.head, re.I)):
        return False
    if x.what[:4].lower() == "nor " or re.search(
            r"\bwithout (?:it|that|this)\b[^.;]*$", x.head, re.I) and not _PLAN.search(x.head):
        return True
    # "but its south line is that of the county road": the way that it has after all
    after = re.match(r"[^.;,]*?(?:\bbut|[.;,]|\band)([^.;]{0,160})", x.t[x.b:x.b + 300])
    if after and re.search(r"\b(?:road|street|highway|FM|easement)\b", after[1], re.I) and re.search(
            r"\b(?:adjoins|fronts|abuts|touches|bounds|has|reached|entered|line is|way in"
            r"|runs to)\b", after[1], re.I) and (
            not re.search(r"\b(?:no(?:t|ne|body)?|nearest|across|over|through|private|permission|leave|others"
                          r"|neighbor)\b",
                          after[1], re.I)):
        return False
    return True if re.match(r"(?:road|lane|street)\b", x.what, re.I) and not _UNSAID.search(x.head) else None


def _lines_shown(x: Mention) -> bool | None:
    """A surveyor's words that pipelines were not looked for, or that a line lies beside the tract."""
    if re.match(r"(?: lines?)? (?:lies?|is|are|runs?) (?:located |situated )?(?:[\w.]+ feet )?"
                r"(?:(?:north|south|east|west)(?:erly)?|outside) of (?:the|this) (?:subject )?"
                r"(?:tract|property|site|land)\b|[^.;]{0,30}\b(?:but|and) (?:is |are |do |does )?not "
                r"(?:on|within|across|cross|enter) (?:the|this) (?:subject )?(?:tract|property|site|land)\b"
                r"|[^.;]{0,20}: ?0\b|[^.;]{0,20}\bwhere (?:there are )?any\b"
                r"| (?:was|were|is|are) (?:to have|planned|proposed)\b"
                r"|(?: that)? (?:will|would|may) be (?:needed|required|built)\b"
                r"|[^.;]{0,20} (?:was|were) looked for\b", x.tail, re.I):
        return False
    if _GONE.match(x.t, x.b) or _OFF_IT.match(x.t, x.b) or re.search(
            r"\bnearest\b[^.;]*$|\bletters? $|(?:^\W*|\b(?:will|to|may|can) )(?:locate|show|bury|lay|build)\b[^.;]*$"
            r"|\bnot look for\b[^.;]*$|\b(?:adjoining|neighboring|next) "
            r"(?:tract|property|land|section)\b[^.;]{0,30}? (?:is|has)\b[^.;]*$"
            r"|\bon the (?:adjoining|neighboring|next) \w+\b[^.;,]*$", x.head, re.I) or (
            x.what[0].isdigit() and re.search(r"\b(?:water|sewer|irrigation)\b", x.t[x.s:x.e], re.I)) or (
            x.what[:3].lower() == "gas" and re.search(r"\b(?:house|propane|service|stove)\b", x.t[x.s:x.e], re.I)):
        return False
    if x.what[:4].lower() == "pipe" and x.tail[:7] == " compan" and re.search(r"\b(?:by|from) the $", x.head, re.I):
        return False
    if re.match(r"(?:(?!\baffects?\b)[^\n]){0,160}?\b(?:do|does) not affect\b", x.t[x.b:x.b + 200], re.I):
        return False                                         # "pipeline easement, Vol. 9, Pg. 1. Does not affect."
    return False if x.what.lower() == "pipelines" and "cross" not in x.tail and re.search(
        r"\b(?:does not address|no (?:statement|excavations?)|not furnished|may exist|existence"
        r"|utilities shown, including)\b[^;]*$",
        x.head, re.I) else None


def _legend(x: Mention) -> bool:
    """A line of a survey's legend: "OHE = OVERHEAD ELECTRIC", "-G- GAS LINE", "PL  PIPELINE"."""
    if re.match(r"[^\n.]{0,40}\.{3,} ?no(?:ne)?\b", x.t[x.b:x.b + 160], re.I):
        return True                                          # a checklist's row: "Pipeline markers ....... No"
    rows = x.t[max(0, x.s - 1500):x.a].split("\n")
    for row in reversed(rows):                               # a short row under the word itself
        if re.match(r"\W*(?:legend|symbols|abbreviations|definitions)\b", row, re.I):
            return True
        if len(row) > 60 or row[-1:] == "." and not row.isupper():
            break
    if re.match(r" ?= ?[a-z]", x.tail, re.I) or x.kind == "geotech":
        return bool(re.match(r" ?= ?[a-z]", x.tail, re.I) or re.search(r"(?-i:\b[A-Z]{1,4}) = $", x.head))
    m = re.fullmatch(r"\W*(?:legend:?\s*)?(?P<short>(?-i:[A-Z][A-Z/.&]{0,5}))\s*"
                     r"(?P<sign>[=:–—-]*)\s*", x.head, re.I)
    if not m or re.search(rf"\d|\b(?:{VERBS})\b", x.tail, re.I):
        return False
    letters = iter(x.what.upper())                           # does the abbreviation stand for the thing?
    return bool(m["sign"]) or m["short"][0] == x.what[0].upper() and all(
        c in letters for c in m["short"] if c.isalpha())

def _keyed(x: Mention) -> bool | None:
    """A drawing's legend tells of no line on the ground."""
    return False if _legend(x) else None


RULES: list[tuple[str, str, str, str, str]] = [                 # paper, key, label, severity, pattern
    ("survey", "encroachment", "an encroachment shown", "material",
     rf"\bencroach(?:es|ed|ments?|ing)?\b|\bencr\.|{_BUILT_OVER}"),
    ("survey", "gap", "a gap, overlap or hiatus at a boundary", "material", _APART),
    ("survey", "no_access", "no access shown", "blocking", rf"\b({NO_ACCESS})\b|{_CUT_OFF}"),
    ("survey", "fence", "a fence off the line", "minor", _ASTRAY),
    ("survey", "flood", "a flood zone shown", "minor",
     r"(?<!north )(?<!south )(?<!central )\bzone(?:s|\(s\))?"
     r"(?: designations?(?: of)?)?"       # but the State's grid's
     r"(?: on (?:the )?(?:tract|property))?(?::| ?\.{2,60})?"
     r"(?: [“”'‘’\x22]?(?-i:[BCDX])[“”'‘’\x22]?(?: \((?:un)?shaded\))?(?:,? and|,? or| &|,))* ?"
     r"[:(–-]? ?[“”'‘’\x22]?(?-i:AE?|AH|AO|A\d\d?|VE?)\b(?!\W{1,3}(?:agricultur|soil))"
     rf"|{_FLOODED}"),
    ("survey", "line_crossing", "a pipeline or power line crossing shown", "minor",
     _WIRES),
    ("geotech", "expansive", "expansive clay — a stiffened or pier foundation", "material",
     rf"(?<!non[- –])(?<!non -)(?<!low-)(?:{_SWELLS})"),
    ("geotech", "fill", "undocumented fill", "material", _FILLED),
    ("geotech", "groundwater", "groundwater encountered in the borings", "minor", _WATERS),
    ("geotech", "rock", "rock excavation", "minor", _ROCKS),
    ("geotech", "piers", "drilled piers recommended", "minor", _PIERS),
    ("*", "lis_pendens", "a lis pendens or litigation", "blocking",
     r"\b(lis pendens|pending litigation|lawsuits?)\b"),
    ("*", "condemnation", "condemnation or eminent domain", "material",
     r"\b(condemnation(,? (or |and |by )?eminent domain)?|eminent domain)\b"),
]
# what is asked of a mention, by its rule: True or False, or None where another is to answer
ASKED = {"*": (_keyed,), "encroachment": (encroachments, _over_line), "gap": (_gaps,),
         "no_access": (access, _cut_off), "fence": (_fences,), "flood": (_outside,),
         "line_crossing": (_lines_shown,), "expansive": (_clay,), "fill": (_old_fill,), "groundwater": (_borings,),
         "rock": (_borings,), "piers": (_borings,), "lis_pendens": (ended, suits), "condemnation": (taking,)}
