#!/usr/bin/env python3
"""
sentence — how far, where, and what it does not want: the parts of a search sentence that have to be read whole.

Each rule of criteria.parse() knows the words for one requirement. Until 2026-12-29 each looked for its words alone, and
what stood round them was lost: "no rail access" asked for rail, "no highway within 2 miles" for a highway within two
miles, "not in Travis County" for Travis County, "no less than 300 acres" for 300 acres at most; and "at least 2 miles
from a highway" was dropped without a word. This module reads the sentence first, and aims at three things:

  * what is said with a "no" is not read as asked for;
  * the opposite is read only where the index can answer exactly that: "no highway within 2 miles" is a tract at least
    two miles from one, "not vacant" a tract with a building;
  * what cannot be told is named as not read, in the sentence's words (its numbers in figures: "0.5 mile").

The sentence is first said again in the few forms that the rules know ("we've ruled out sewer", "sewer is off the table"
and "sewer? pass" as a "no" ahead of it; "nothing outside Bell County or under 20 acres" as two), and then each rule
asks for its thing. It reaches as far as its lists of words: the ways to say "no" (_NO, _AVOIDS, _SAID, _LIGHTS,
_OUTRIGHT, _UNASKED), the things (THINGS, RID, USES, _KINDS) and the places (REGIONS, the counties, the cities). A new
way of refusing may still be read as asked for, and a wish of which no list knows a word ("absentee owners") go
untold: of 200 sentences that an AI agent wrote without sight of the rules, 13 were read as their opposite in some part
(59 before this module) and 33 lost some part without a word (110). Those causes were mended afterwards; the next writer
will find others.

    s = Sentence("300 acres, no rail line within 2 miles, not in Travis County, no sewer needed")
    s.far.berth          {"rail": 2.0}
    s.kept_out           [("not in Travis County", ["Travis"])]
    s.asks(r"sewer")     None: it is not asked for, and is named as not read
"""
from __future__ import annotations
import functools, json, os, types
from typing import NamedTuple
import kept_patterns as re

ROOT = os.path.dirname(os.path.abspath(__file__))
CITIES = os.path.join(ROOT, "data", "overlays", "cities.geojson")
COUNTIES = os.path.join(ROOT, "platform", "app", "tx", "counties.geojson")
_DFW = ["Dallas", "Tarrant", "Collin", "Denton", "Rockwall", "Kaufman", "Ellis", "Johnson", "Parker", "Wise", "Hunt"]
REGIONS = {
    "dfw": _DFW, "dallas-fort worth": _DFW, "dallas": _DFW, "fort worth": _DFW, "metroplex": _DFW,
    "houston": ["Harris", "Fort Bend", "Montgomery", "Brazoria", "Galveston", "Liberty", "Waller", "Chambers",
                "Austin"],
    "central texas": ["Travis", "Williamson", "Hays", "Bell", "Bastrop", "Caldwell", "Burnet", "Comal", "Guadalupe",
                      "McLennan", "Milam", "Lee"],
    "austin": ["Travis", "Williamson", "Hays", "Bastrop", "Caldwell", "Burnet"],
    "san antonio": ["Bexar", "Comal", "Guadalupe", "Kendall", "Medina", "Wilson", "Atascosa"],
    "permian": ["Midland", "Ector", "Martin", "Howard", "Andrews", "Reeves", "Ward", "Pecos", "Loving", "Winkler",
                "Glasscock", "Upton"],
    "panhandle": ["Potter", "Randall", "Carson", "Moore", "Hutchinson", "Gray", "Deaf Smith", "Hale", "Lubbock"],
    "rio grande valley": ["Hidalgo", "Cameron", "Willacy", "Starr"],
    "east texas": ["Smith", "Gregg", "Harrison", "Rusk", "Cherokee", "Anderson", "Henderson", "Nacogdoches", "Angelina",
                   "Wood", "Upshur"],
    "gulf coast": ["Harris", "Brazoria", "Galveston", "Chambers", "Jefferson", "Matagorda", "Calhoun", "Nueces",
                   "San Patricio", "Victoria"],
    "hill country": ["Bandera", "Blanco", "Burnet", "Comal", "Edwards", "Gillespie", "Hays", "Kendall", "Kerr",
                     "Kimble", "Llano", "Mason", "Medina", "Real", "Travis", "Uvalde"],
    "i-35 corridor": ["Bexar", "Comal", "Hays", "Travis", "Williamson", "Bell", "McLennan", "Hill", "Ellis", "Dallas",
                      "Denton", "Cooke"],
}
NUM = r"(\d[\d,]*(?:\.\d+)?)"


def number(s) -> float:
    return min(float(str(s).replace(",", "")), 1e12)         # (four hundred nines are more than a float can hold)


# -- the words --
# What the index holds a distance to: the words for it, its column, how many miles out its layer is searched, its name.
# ("an interstate exit" is the exit alone, so the exit stands before the interstate; in "a highway 300 acres" the
# number is not the highway's)
_OWN = r"(?![\d,.]*\d|\s*%|\s*(?:to|-)\s*\d|\s*-?\s*(?:acres?|ac|miles?|mi|mw|mgd|kv|feet|ft|years?)\b)"
THINGS = {
    "transmission": (r"(?:(?:\d{2,3}[\s-]*)?kv|high[- ]voltage|hv|transmission)"
                     r"(?:\s+(?:electric|transmission|power))?(?:\s+lines?)?"
                     r"|(?:power|overhead|electric)\s?lines?|grid",
                     "parcel.grid_hv_m", 25.0, "a high-voltage transmission line"),
    "substation": (r"(?:electric(?:al)?\s+|power\s+)?substations?", "parcel.substation_m", 25.0, "a substation"),
    "exit": (r"(?:(?:freeway|interstate|highway|ih?-?\d{1,3}[cew]?)\s+)?(?:exits?|interchanges?)",
             "parcel.interchange_m", 25.0, "a freeway exit"),
    "interstate": (rf"interstates?(?:\s+(?:highways?|\d{{1,3}}[cew]?{_OWN}))?|freeways?|ih?-?\d{{1,3}}[cew]?",
                   "parcel.interstate_m", 25.0, "an interstate"),
    "highway": (r"(?:(?:state|us|u\.s\.)\s+)?(?:highways?|hwys?)" + rf"(?:\s+\d{{1,4}}{_OWN})?",
                "parcel.highway_m", 25.0, "a state highway"),
    "rail": (r"rail(?:roads?|ways?)?(?:\s+(?:lines?|tracks?|spurs?))?", "parcel.rail_m", 25.0, "a rail line"),
    "airport": (r"airports?", "parcel.airport_m", 15.5, "a public-use airport"),
    "fiber": (r"fiber(?:[- ]optics?)?(?:\s+(?:lines?|cables?))?", "parcel.fiber_m", 6.2, "a fiber-served block"),
    "pipeline": (r"(?:(?:oil and gas|natural[- ]gas|gas|crude(?: oil)?|oil|products?)\s+)?pipelines?",
                 "parcel.pipeline_m", 15.5, "a mapped pipeline"),
    "hospital": (r"hospitals?", "parcel.hospital_m", 100.0, "a hospital")}
_EACH = re.compile("|".join(rf"(?P<{k}>(?<![\w-])(?:{v[0]})(?![\w-]))" for k, v in THINGS.items()))
_THING = "(?:" + "|".join(v[0] for v in THINGS.values()) + r")(?![\w-])"
_THE = (r"(?:(?:an?|the|any|all|every|its|nearest|closest|major|existing|mapped|active|nearby|public(?:-use)?|other)"
        r"\s+){0,6}")
_LIST = (rf"(?<![\w-]){_THE}{_THING}(?:\s*(?:,\s*(?:and\s+|or\s+|nor\s+)?|/|\b(?:and/or|and|or|nor)\s+)"
         rf"(?:(?:no|without)\s+)?{_THE}{_THING})*")
# how much: at least, at most (never the end of another word: "tree cover 30 miles from Temple")
LEAST = (r"(?:(?<![\w-])(?:at[ -]?(?:the )?least|min(?:imum)?\b\.?(?: of)?|over|above"
         r"|(?:more|larger|bigger|greater) than(?: or equal to)?|exceeding|upwards of|in excess of)|>=?|≥)")
MOST = (r"(?:(?<![\w-])(?:at (?:the )?most|max(?:imum)?\b\.?(?: of)?|under|below"
        r"|(?:less|fewer|smaller|lower) than(?: or equal to)?|up to|as (?:much|many) as|capped at|upper limit(?: of|"
        r" is)?|limit(?:ed to| of| is))"
        r"|<=?|≤)")
# the same behind its number, but no word that belongs to what follows it: "300 acres max slope 5%"
_ITS = r"(?:slopes?|grades?|flood\w*|tree)\b"
OR_LESS = (r"\s*(?:or (?:less|fewer)(?! than)|(?:or|and) (?:less|under|below|smaller|lower)(?=\s*(?:$|[,;.)]|"
           rf"(?:and|or|but|with|in|near|within|at|for|on|no|not|outside|from|of|per)\b|{_ITS}))"
           rf"|max(?:imum)?\b(?!\.?\s*(?:\$?\d|{_ITS}|price|budget|cost|value|assessed|distance|canopy))"
           r"|at (?:the )?most|tops)\b(?!\s*(?:of\s*)?\$?\d)")
# how far: nearer than, farther than
_NEARER = rf"(?<![\w-])(?:within|inside(?: of)?|(?:closer|nearer) than)|(?:a (?=m))?{MOST}"
_FARTHER = rf"(?<![\w-])(?:(?:farther|further) than|beyond|outside(?: of)?)|(?:a (?=m))?{LEAST}"
_FAR = (rf"(?:(?P<cmp>{_NEARER}|{_FARTHER})\s*(?:the\s+)?)?{NUM}\s*(?P<plus>\+|(?:or more"
        rf"|plus)(?=\s+mi))?\s*-?\s*(?:miles?|mi)\b\.?"
        r"(?:\s+(?P<tail>or more|or farther|or further|or less|or closer"
        r"|plus(?=\s+(?:away|from|of)\b|\s*(?:$|[,;.]))))?(?:\s+away)?")
_HERE = r"(?:(?:the|this|my|our)\s+)?(?:tract|property|site|land|parcel|ranch|center|it)\b"
_ONES = "one two three four five six seven eight nine ten eleven twelve".split()
_COUNT = {w: n for n, w in enumerate(_ONES, 1)} | {"fifteen": 15} | {w: 10 * n for n, w in enumerate(
    "twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
# a number in words: "twenty-five", "two hundred and fifty", "a thousand", "one thousand five hundred"; or a small one
_TENS = rf"(?:{'|'.join(list(_COUNT)[13:])})(?:[- ](?:{'|'.join(_ONES[:9])}))?"
_SMALL = rf"(?:{_TENS}|{'|'.join(list(_COUNT)[:13])})"
_BIG = (rf"(?:(?:(?:an?|{_SMALL}) hundred|(?:an?|{_SMALL}) thousand(?: {_SMALL} hundred)?)"
        rf"(?:(?: and)? {_SMALL}\b(?! hundred| thousand))?|{_TENS})")


# how surely a thing is said, which changes nothing: "not really in Travis County", "nothing at all under 300 acres"
_SURE = (r"(?:really|definitely|certainly|absolutely|probably|simply|actually|honestly|frankly|truly|presently|surely"
         r"|currently|preferably|ideally|hopefully|obviously|clearly|basically|essentially|literally|seriously"
         r"|unfortunately|also|ever|even|still|yet|now|today|here|there|anywhere|somewhere|again|either|otherwise"
         r"|please|at all|at this (?:time|point)|in any way|in fact|of course|(?:for|to) (?:us|me|this)|by any means"
         r"|under any circumstances?|in the slightest|(?:supposed|meant|going|allowed|permitted) to)")
# how far it holds, which may leave it open: "not entirely in Travis County", "not particularly flat"
_HEDGE = (r"(?:(?!(?:only|hilly|supply|assembly|early|costly|friendly|ugly|july|fly|apply|reply|rely|\w*family)\b)"
          r"[a-z]+ly|right|quite|too|so|very|always)")


# a "no", and what may stand between it and its thing
_NO = (r"\b(?:no|not|never|neither|nor|nothing|none|nowhere|zero|without|avoid(?:s|ing)?|exclud(?:e|es|ing)"
       r"|except(?:ing)?|barring|absent|exclusions?|sans|absence of|opposed to|(?:free|clear) (?:of|from)|cannot"
       r"|lack(?:s|ing)?(?: of)?|(?:rather|other) than|instead of|minus|skip(?:ping)?"
       r"|(?:any|every)(?:thing|where| use)? but|omit(?:ting)?|drop(?:ping)?|ignor(?:e|ing)|reject(?:ing)?"
       r"|remov(?:e|ing)|eliminat(?:e|ing)|(?:leav(?:e|ing)|rul(?:e|ing)|stay(?:ing)?|keep(?:ing)?|filter(?:ing)?"
       r"|screen(?:ing)?|weed(?:ing)?) out(?: of)?|(?:far |well |stay(?:ing)? |keep(?:ing)? |far )?away from|far from"
       r"|(?:keep(?:ing)?|leav(?:e|ing)) (?:me|us|it|them|things?|everything|anything) out of"
       r"|(?<!from )scratch(?:ing)?|nix(?:ing)?|(?:cross|strik)(?:e|ing)? (?:off|out)|(?:aside|apart) from|save for"
       r"|all but|stop (?:sending|showing|giving|emailing|texting|pitching|listing|including)(?: me| us)?"
       r"|a long way from|disqualify(?:ing)?|get(?:ting)? rid of|pass(?:ing)? on|forget(?:ting)?(?: about)?|\w+n't)")
_FILL = (r"(?:\s+(?:that|show|send|me|too|both|an?|the|any|all|i|we|it|be|being|to|want|wants|need|needs"
         r"|located|lying|sit|lie|is|are|anything|everything"
         r"|land|tracts?|parcels?|sites?|property|properties|mapped|active|major|existing|nearby|other))*")
# ("with" begins a wish of its own, but not in "not happy with")
_WITH = (r"with\b" + "".join(rf"(?<!\b{x} with)" for x in (
    "land", "place", "places", "tract", "tracts", "site", "sites", "parcels", "anything", "property", "properties",
    "ones")) + r"(?<!happy with)(?<!okay with)(?<! ok with)(?<!fine with)(?<!comfortable with)(?<!pleased with)"
         r"(?<!satisfied with)(?<!impressed with)(?<!thrilled with)(?<!familiar with)(?<!concerned with)")
# between a "no" and its thing: "nothing that's in Bell County", "don't show me any tracts within"
_SAYS = (r"that|which|it|is|are|be|has|have|having|with|to|go|going|pay|paying|want|show|give|send|consider"
         r"|include|lie|lying|sit(?:s|ting)?|located|situated|currently|look(?:ing)?|buy(?:ing)?|do|we|i|me|us"
         r"|interest(?:ed)?|in|at|those|these|them|ones?"
         r"|for|of|an?|the|any|anything|everything"
         r"|anywhere|something|land|acreage|tracts?|being|considering|other|new|big|small|large|good|more|such"
         r"|parcels?|sites?|lots?|property|properties|ranch(?:es)?|listings?|deals?|farms?|ranchland|holdings?|dirt"
         r"|locations?"
         rf"|ground|places?|pieces?|spreads?|blocks?|touch|accept|take|stuff|things?|options?|results?|into|after"
         rf"|{_SURE}")
_SAID = rf"(?:\s+(?:{_SAYS}))*"
# and a comparison: "nothing much under 300 acres", "we won't pay a penny over $5 million"
_SAID_OF = (rf"(?:\s+(?:{_SAYS}|{_HEDGE}|much|way|far|a lot|an? (?:penny|dollar|cent|dime|acre|hair|touch)"
            rf"|spend(?:ing)?"
            r"|willing|able|afford|listed|priced|valued|sized|asking(?: prices?)?|prices?))*")
_LIGHTS = (r"(?:non|more|densely|overly|an?|the|any|all|our|my|its|in|on|near|along|off|beside|by|at|of|for|under"
           r"|with|to|from|be|being|is|are|it|there|they|we|i|do|does|have|has|having|wants?|wanting|looking|care"
           r"|matter|about|too|very|so|that|needs?|needed|necessarily|requir(?:e|es|ed|ing)|heavily|mostly|mainly"
           r"|partly|entirely|completely|fully|really|already|currently|direct|good|existing|current|new|nearby"
           r"|available|located|zoned|used|mapped|state|major|land|tracts?|sites?|parcels?|adjacent|next|close"
           r"|touching|bordering|crossed|within|inside|show|give|me|us|see|places?|spots?|locations?|listings?|stuff"
           r"|things?"
           r"|deals?"
          rf"|property|properties|anything|{_SURE}|{_HEDGE})")
_LIGHT = rf"(?:\s+{_LIGHTS})*"
_MUST = r"(?:\b(?:do|does|is|are|must|should|can|will|would)\s+)?"
_NO_AHEAD = re.compile(rf"(?:(?:{_MUST}{_NO}(?!\s+(?:only|just)\b)|\boutside(?: of)?)\b(?P<light>{_LIGHT})"
                       rf"|\bnon)[\s-]*$")
_NO_LIST = re.compile(rf"(?:{_NO}\b(?:\s+(?!(?:and|but|with|plus)\b)[\w'/-]+|\s*,){{1,9}}\s+(?:or|nor)\b"
                      # "avoid creeks and homes"
                      r"|\b(?:without|avoid(?:ing)?|exclud(?:e|ing)|skip|omit|(?:free|clear) (?:of|from))"
                      r"(?:\s+(?!(?:and|but|with|plus|recent)\b)[\w'/-]+){1,3}\s+and\b)"
                      rf"(?:\s+(?:public|city|county|municipal|community|private)\b)?{_LIGHT}\s*$")
# what matters nothing
_IDLE = r"(?:neither here nor there|irrelevant|immaterial|beside the point)"
_ASIDE = r"(?:without (?:any )?(?:exceptions?|fail|question)|at all costs|no ifs,? ands,? or buts)"
# what is far: "not too far outside Austin", "without being a long way from Waco"
_FAR_OFF = (r"(?:(?:(?:too|very|that|all that|so|really|real) )?far"
            r"|(?:an? )?(?:long|great|good|fair) (?:ways?|distance))")
# (and "not far outside the city limits" is still outside them)
_FAR_FROM = (rf"(?:{_FAR_OFF} (?:away |off |out )?from|(?:(?:stay|keep|get)(?:t?ing)? )?(?:(?:way|well) )?away from"
             rf"|(?:{_FAR_OFF}|way|well|much) (?:outside(?: of)?|out of)"
             r"(?! (?:of )?(?:the |any |an? )?(?:big )?(?:city|cities|towns?|limits|etj|municipal)\b))")
_LOATH = re.compile(r"\b(?:without|(?:hat|dislik)(?:e|es|ing)|(?:sick|tired|weary|leery|afraid) of)"
                    r"(?: (?:being|getting|going|having|to|be|go|get|have|it|its|us|when|that|is|are|it's|that's"
                    rf"|land|anything|tracts?|sites?))* {_FAR_FROM}")
# "too far from Austin won't work" ("far from Austin is fine" asks for nothing, and is told)
_FAR_IS = re.compile(
    rf"\b(?:being )?{_FAR_FROM} (?P<x>(?!(?:and|or|but|with|in|near)\b)[a-z][\w'.-]*"
    r"(?: (?!(?:and|or|but|with|in|near|is|are|too|not)\b)[a-z][\w'.-]*){0,3}),?"
    r"(?:(?: (?:is|are|would be|will be)|'s)"
    r"(?:(?P<fine> (?:also |perfectly |just |totally )?(?:fine|ok|okay|good|great|acceptable|welcome"
    r"|no (?:problem|issue|big deal|worry|concern)|not an? (?:problem|issue|deal ?breaker|concern)))"
    r"| (?:an? )?(?:deal ?breaker|no[- ]go|problem|issue|non-?starter|out|no|not (?:ok|okay|acceptable|an option)))"
    r"| (?:won't|will not|wouldn't|would not|doesn't|does not|can't|cannot) (?:work|do|fly|cut it|be considered))\b")
# either will do: "with or without buildings", "inside or outside the city limits", "sewer or no sewer"
_WHERE_SO = r"(?: (?:with|being|be|to|go|going|it's|it|is|if|that|how|we're|we|they|are))*"
_EITHER = re.compile(
    r"\b(?:with(?: or | and |/)without|without (?:or|and) with|whether or not|whether(?=(?: [\w'-]+){1,8}? or not\b)"
    rf"|whether(?=[^,;.]{{1,80}}\b{_IDLE}\b)"
    r"|(?:\w+n't|do not|no need to) (?:filter|screen|search|sort|select|judge) (?:on|by|for)"
    r"|(?:regardless|irrespective) of(?: whether| if)?|no matter(?: if| whether| what| how)?|no preference (?:on|for"
    r"|about|as to|regarding)|(?:\w+n't|(?:do|does|would) not) (?:mind(?: if| whether)?|(?:matter|care) (?:if|whether"
    r"|about))"
    # "need not be in Travis County", "doesn't have to be wooded", "don't exclude the floodplain"
    r"|(?:needs? not|needn't|(?:\w+n't|(?:do|does) not) (?:need|have) to|no (?:need|reason) to"
    r"|not (?:required|necessary) to"
    r"|not necessarily)(?: (?:be|have|lie|sit|located|under|outside(?: of)?|out of|exclude|avoid|skip|omit|reject"
    r"|remove|(?:rule|leave|filter|screen) out)\b)*"
    r"|(?:\w+n't|not|never) (?:exclud(?:e|ing)|skip(?:ping)?|omit(?:ting)?|avoid(?:ing)?|ignor(?:e|ing)"
    r"|forget(?:ting)?(?: about)?|overlook(?:ing)?|miss(?:ing)?|neglect(?:ing)?|(?:rul|leav)(?:e|ing) out)"
    # "tired of looking in Travis County", "we hate homes"
    r"|(?:\b(?:not|never|no longer|\w+n't) )?\b(?:hat(?:e|es|ing)|dislik(?:e|es|ing)"
    r"|(?:sick|tired|weary|wary|leery|afraid|scared|fed up|done|finished|through) (?:of|with)"
    r"|(?:had|have|got) enough(?: of)?|(?:burned|burnt|outbid)(?= in\b)|already (?:have|own|hold)(?: land)?"
    r"|(?:have|has|got|bring(?:ing)?) (?:our|my|their|its) own|could care less(?: about| if| whether)?"
    r"|indifferent (?:to|about)|un(?:interested in|concerned (?:with|about|by))|never ?mind(?: about)?)\b"
    r"|in(?:side)?(?= (?:the |an? )?(?:city limits|etj) or (?:out(?:side)?|not)\b)"
    r"|(?:in(?:side)?|within) or out(?:side)?(?: of)?|out(?:side)?(?: of)? or (?:in(?:side)?|within)"
    r"|(?<!-)(?:([\w-]+(?: [\w-]+)?) or (?:no|not|without)(?= \1\b)|([\w-]+) or(?= (?:un|non[- ]?)\2\b))"
    # "don't mind being far from Austin", "regardless of the distance from Waco", "fine being a long way from town"
    rf"|(?:ok|okay|fine|comfortable|happy)(?={_WHERE_SO} {_FAR_FROM}))"
    rf"(?:{_WHERE_SO} (?:{_FAR_FROM}|far (?:it|that|they|the \w+) (?:is|are|lies|sits) (?:away )?from"
    r"|(?:the )?distance (?:from|to)))?")
_BOTH = re.compile(r"\b(?:(?:flat|level) or (?:hilly|rolling|sloping|sloped|steep|rough|rugged|hills)"
                   r"|(?:hilly|rolling|sloping|sloped|steep|rough|rugged) or (?:flat|level))\b")
# a refusal in the words that every rule knows: "nothing in", "avoid tracts within" and "it can't be in" are "not in",
# "no tracts with" is "without"; and two refusals are a wish: "nothing without sewer", "nothing outside Bell County"
_REFUSED = [(re.compile(rf"(?<!\bor ){_MUST}\b(?:no|not|never|nothing|nowhere|avoid(?:ing)?|exclud(?:e|ing)"
                        rf"|skip(?:ping)?|omit"
                        rf"|(?:rul|leav)(?:e|ing) out|cannot|\w+n't){_SAID}\s+(?:{word})\b"
                        rf"(?!\s*[\d<]|\s+(?:an?|{_SMALL})[ -](?:half|quarter|mile|hour|minute))"), said)
            for word, said in (("without|lack(?:s|ing)?(?: of)?", "with"),
                               (r"(?:(?:stay|keep) )?(?:outside(?: of)?|beyond|out of)", "in"),
                               (_FAR_FROM, "near"),
                               ("within|inside(?: of)?|in", "not in"), ("with|having|containing|crossed by", "without"),
                               ("near|close to", "not near"))
            ] + [(re.compile(r"\b(?:nothing|nowhere) (?:but|except|other than)\b(?: in\b)?"), "in")]
# "sewer is not needed", "homestead ok", "wooded or not"
_NOUN = (r"(?:\s+(?:service|access|connections?|hookups?|lines?|taps?|frontage|land|ground|terrain|use|transmission"
         r"|zoning|exemptions?|cover|limits))?")
_WAYS = rf"(?:(?:be|that|just|{_SURE}|{_HEDGE})\s+)*"
_UNASKED = (rf"{_NOUN}(?:\s+(?:is\s+|would be\s+)?(?:preferred|nice(?: to have)?|desirable|an? (?:plus"
            rf"|bonus)|available)"
            r"\b,?(?:\s+but)?)?"
            rf"(?:\s+(?:(?:is|are|was|were|will|would|may|might|should|has|have)\s+)?{_WAYS}(?:(?:not|never|no longer"
            rf"|hardly|barely|scarcely|\w+n't)\s+{_WAYS}(?:been\s+)?"
            r"(?:needed|required|necessary|wanted|available|present|relevant|important|essential|critical|mandatory"
            r"|ok|okay|allowed|an? (?:must|concern|issue|problem|priority|requirement|need|factor|option"
            r"|deal ?breaker|big deal))|(?:do(?:es)?\s+not|\w+n't)\s+(?:really\s+)?matter|makes? no difference"
            rf"|(?:(?:is|are)\s+)?{_IDLE}\b"
            r"|or\s+(?:not|without)(?=\s*(?:$|[,;.\d]|(?:and|but|with)\b))|no matter (?:needed|required|necessary)"
            r"|optional|unnecessary|unneeded|irrelevant|unavailable|excluded|wasted on (?:us|me)"
            r"|overkill(?: for (?:us|me|this))?|an? waste(?: on (?:us|me))?"
            r"|(?:an? )?(?:non[- ]?(?:issue|factor)|moot(?: point)?)|no (?:issue|big deal|concern)|beside the point"
            r"|whatever|prohibited|a (?:deal ?breaker|no[- ]go)|no(?=\s*(?:$|[,;.]))"
            r"|(?:perfectly |also |totally )?(?:ok|okay|fine|acceptable|allowed|welcome))\b"
            # "rail access, not required", "sewer (optional)", "sewer: no"
            r"|\s*[,(:?-]\s*(?:not (?:needed|required|necessary|essential|important|critical|an? must)|(?:or )?not?"
            r"|optional|who cares|whatever|(?:doesn't|does not) matter|(?:don't|do not) care"
            r"|(?:(?:we|i) )?(?:don't|do not|won't|never)(?: really| actually)? "
            r"(?:need|require|use|care (?:about|for))(?: (?:it|that|one|any|them|those))?"
            r"|no (?:preference|matter|need))\)?(?=\s*(?:$|[,;.]|(?:and|but)\b)))")
_NO_AFTER = re.compile(_UNASKED)
# "no ag exemption needed" refuses none
_NEEDED = _NOUN + r"\s+(?:(?:is|are)\s+)?(?:needed|required|necessary)\b"
# a "no" ahead of these is theirs: "no floodway within 5 miles of a highway" is two requirements
_BOUND = (r"(?:flood\w*|plain|wetlands?|habitat|aquifer|zones?|etj|limits|homesteads?|buildings?|structures?|trees"
          r"|zoning|improvements?|restrictions?|hoa|easements?|minerals?|neighbors?|exemptions?|valuation|appraisal"
          r"|leases?|\w*attainment|parks?|pipelines?|lines?|recharge|count(?:y|ies))\s*$")

# what a sentence may ask to be rid of, and whether nobody would ask for it ("no floodplain and wetlands" is without
# both)
RID = {
    "flood": (r"flood(?!way)(?:[- ]?plains?|[- ]?zones?|ing|[- ]hazard(?: areas?)?)?", True),
    "floodway": (r"floodways?", True),
    "wetlands": (r"wetlands?", True),
    "habitat": (r"critical habitat", True),
    "protected": (r"(?:protected|public|conservation|park)\s*(?:land|area|ground)s?\b"
                  r"|park\b(?!-|\s+(?:road|rd|row|street|st|avenue|ave|drive|dr|blvd|boulevard|lane|place|city"
                  r"|and ride)\b)", True),
    "edwards": (r"edwards(?! plateau)(?: aquifer)?(?: recharge| contributing| transition)?(?: zone)?", True),
    "nonattainment": (r"non-?attainment(?: areas?)?", True),
    "pipelines": (r"(?:(?:oil and gas|natural[- ]gas|gas|crude|oil) )?pipelines?(?: easements?)?", False),
    "line": (r"(?:(?:transmission|power|hv|high[- ]voltage|overhead|electric)\s*)+lines?(?: crossings?| easements?)?",
             False),
    "city limits": (r"(?:municipal|city)\s*limits|(?:city|cities|towns?)"
                    r"(?=\s*(?:$|[,;.]|(?:and|or|nor|but|with|on|near|for|at|that|within|so|because|since|as|where"
                    r"|while|if|though|please|to|is|are|only|preferred|preferably|ideally|would|should|works)\b))",
                    False),
    "etj": (r"etjs?\b", False),
    "homestead": (r"homesteads?(?: exemptions?)?", False),
    "structures": (r"(?:buildings?|structures?|improvements?)\b"
                   r"(?!\s+(?:(?:houses|homes|an?|our|my|anything)\b|restrict|code|permit|moratori|district|limit"
                   r"|setback|height|requirement|pad"
                   r"|envelope|lots?\b"
                   r"|value|nearby|next door|on (?:adjoining|adjacent|neighbou?ring)))", False),
    "ag": (r"(?:ag(?:ricultural)?[ -](?:exempt(?:ion)?|valuation|appraisal|use)|open[ -]space|1-d-1|rollback)\b"
           r"(?!\s+(?:requirement|dedication|easement|land\b))", False)}
# what may stand between a number and its acres
_GROUND = (r"contiguous|usable|useable|net|gross|total|flat|level|wooded|timbered|cleared|open|raw|vacant|undeveloped"
           r"|unimproved|developable|buildable|deeded|surveyed|continuous|mostly|heavily|adjoining|good|prime|rural"
           r"|dry|high|unrestricted|industrial|residential|commercial|agricultural")
# acres of a part, and no size of the tract: "less than 5 acres of wetlands", "with a 10 acre lake"
_PART = re.compile(rf"{MOST}\s*{NUM}[ -]?acres? (?:of|in) (?:the )?(?:flood\w*|wetlands?)|\b{NUM}[ -]?acres? of"
                   rf" (?:ponds?|lakes?)\b"
                   rf"|\b(?:an? |into ){NUM}[ -]?acre (?:stock )?(?:ponds?|lakes?|tanks?)\b"
                   rf"|\binto {NUM}[ -]?acre \w+\b")
_LOTS = re.compile(rf"(?<![\w.,$-]){NUM}\+?[ -]acre (?:(?:home|building|house) ?)?(?:lots|sites|homesites|ranchettes"
                   r"|estates|pads|parcels)\b")
# a size that is not wanted, and none that is: "not a 300 acre tract", "not between 100 and 300 acres"
_NOT_SO_MANY = re.compile(rf"(?<!\bor ){_MUST}{_NO}{_SAID_OF}\s+(?:(?:exactly|between|around)\s+)?{NUM}"
                          rf"(?:\s*-?\s*(?:acres?|ac))?(?:\s*(?:and|to|-)\s*{NUM})?\s*-?\s*(?:acres?|ac)\b"
                          r"(?:\s+(?:tracts?|range|parcels?|sites?|lots?|minimum)\b)?")
_FREE = (r"\b(?:no|zero|without|avoid(?:s|ing)?|exclud(?:e|es|ing)|free (?:of|from)|clear of|away from|out of|off"
         r"|outside(?: of)?|beyond|(?<!matter )non-?|skip(?:ping)?|omit(?:ting)?|rul(?:e|ing) out|leav(?:e|ing) out"
         r"|(?:not|\w+n't) (?:want|have|contain)"
         r"|(?:neither|nor)(?: (?:in|on|near|over|under))?|(?:not(?! (?:every|all|entirely|fully|completely)\b)"
         r"|nowhere)(?: (?:in|on|over|inside"
         r"|crossed by|near|under|touching|affected by|subject to|be in))?)\s*"
         r"(?:(?:an?|the|any|all|every|city's|a city's|mapped|designated|regulatory|existing|fema|epa|special"
         r"|100-?\s?year|1%)\s+){0,6}")
USES = {
    "data_center": (r"data[- ]?(?:cent(?:er|re)|hall|campus)(?:e?s)?\b|hyperscale\w*|server farms?\b"
                    r"|\bdc (?:site|campus|land|development|developer|operator|project|load)s?\b"
                    r"|\bai (?:(?:training|compute|computing|inference) )?(?:campus|cluster|compute|center|centre"
                    r"|facility|factory)\b"),
    "industrial": (r"industrial\b|manufactur(?!ed (?:home|hous))\w+|(?<!church )(?<!to )plants?\b|warehous\w+"
                   r"|distribution\b|logistics\b|cold storage\b|(?:truck|laydown|container|pipe|equipment) yards?\b"
                   r"|truck(?:ing)? (?:terminal|depot)s?\b|(?:processing|blending|assembly|fabrication|production"
                   r"|recycling|bottling|packaging|chemical) (?:facility|facilities)\b"
                   r"|(?:giga)?factor(?:y|ies)\b"),
    "residential": (r"residential\b|master[- ]planned(?: communit(?:y|ies))?|subdivisions?\b"
                    r"|(?:(?:mobile|manufactured|tract) )?(?:homes|housing)\b|home ?(?:sites?|builders?)\b"
                    r"|(?:single|multi)[- ]?family\b(?: (?:residential )?(?:homes?|housing|houses?|lots?|subdivisions?"
                    r"|units?|developments?|residen\w+)\b)?|apartments?\b(?: complex(?:es)?\b)?"
                    r"|town ?(?:homes|houses)\b"
                    r"|communit(?:y|ies)\b(?! (?:water|sewer|wastewater|\uE000))"),
    "land": (r"investments?\b|land bank\w*|(?<!to )(?<!that )(?<!could )(?<!can )(?<!won't )(?<!don't )hold\b"
             r"(?! (?:water|up|on|cattle|enough|still)\b)|(?<=\bto )hold\b"
             r"(?=\s*(?:$|[,;.]|(?:for|long|as|and|until|onto|but|with|without|in|near|under|within|outside)\b))"
             r"|holding\b(?! (?:pond|tank|pattern)s?\b)"
             r"|appreciation\b|(?:land |pure )?speculation\b|sit on\b(?= (?:it|for)\b|\s*(?:$|[,;.]))")}
# "no power plants", "no gated communities": two words that a rule knows, and one thing
_FIRST = (r"(?:(?:residential|residence|industrial|gated|hoa|power|gas|chemical|sewer|sewage|waste ?water"
          r"|water|treatment"
          r"|vacant)\s+)")
_SECOND = (r"(?:subdivisions?|communit(?:y|ies)|homes?|homesteads?|houses|housing|plants?|warehouses?"
           r"|distribution centers?|buildings?|structures?|parks?|rail spurs?)\b")
# The kinds of thing that a list said with a "no" may name. Over a comma a list keeps to its kind: "no floodplain, sewer
# or water service" asks for the last two, and "no rail, sewer or water service" is without all three.
_KINDS = {
    "use": rf"{_FIRST}{{1,3}}{_SECOND}|" + "|".join(USES.values()),
    "rid": "|".join(v[0] for v in RID.values()) + (
        r"|zoning|(?:deed )?restrictions?|covenants?|hoas?\b|easements?|neighbors?\b|trees?\b(?! cover)|houses?\b"
        r"|leases?\b|minerals?\b|wells?\b|muds?\b|pids?\b|liens?\b|hills?\b|creeks?\b|ponds?\b|landfills?"
        r"|refiner(?:y|ies)|feedlots?|(?:utility|drainage) easements?"),
    "service": (r"(?:(?:(?:public|municipal|utility|city|county|community) )?(?:sewer|wastewater|(?<!strong"
                r" )(?<!good )water)"
                r"(?: (?:service|lines?|ccn))?\b(?! potential)|utilities|electricity|power\b(?! lines?)"
                r"|fiber(?: (?:service|optics?|access))?\b"
                r"|rail(?:road)?(?:[ -]served| (?:access|service|spurs?|sidings?|frontage|tracks?|lines?))?\b"
                r"|(?:highway|interstate|road)(?: (?:access|frontage))\b)(?: available\b)?"),
    "look": (r"flat\b|level\b|wooded|timbered|forested|treed|cleared|vacant|unimproved|improved|rolling|hilly"
             r"|steep(?: slopes?| grades?)?|landlocked|gated|fenced|zoned\b|woods\b|timber(?:land)?\b|wet\b|swampy"
             r"|marshy|(?:open )?pasture(?:land)?\b|open (?:land|ground|fields?|prairie)\b|cropland|farmland"
             r"|ag(?:ricultural)?[ -]exempt(?= land\b)")}
_ONE = re.compile("|".join(rf"(?P<{k}>\b(?:{v}))" for k, v in _KINDS.items()))
# (a thing with an amount of its own is none of the list: "no wetlands, floodplain under 10%")
_WHERE = r"(?:in|inside|on|near|under|within)"
_ADJ = r"(?:nearby|adjacent|adjoining|surrounding|neighboring|direct|major|state)"
_ITEM = (rf"(?:{_WHERE}\s+)?(?:(?:an?|the|any|all|mapped|designated|regulatory|existing|heavily|very|too"
         rf"|{_ADJ})\s+){{0,6}}"
         r"\b(?:" + "|".join(_KINDS.values()) + rf")\b(?!(?:\s+zones?)?\s+(?:{MOST}|{LEAST})\s*\d)")
# what one can be outside of, and the verbs that refuse a whole list
_AROUND = re.compile("|".join(RID[k][0] for k in ("flood", "floodway", "wetlands", "habitat", "protected", "edwards",
                                                  "nonattainment", "city limits", "etj")))
# "no city sewer", "no bnsf rail access": what else may stand between a "no" and its thing: up to six words, but no
# thing of its own, nor many of one ("no trailers sewer available")
_NO_FAR = re.compile(rf"{_MUST}{_NO}(?!\s+(?:only|just|doubt|later)\b)\b(?:\s+(?:(?!{_WITH}){_LIGHTS}\b"
                     rf"|(?!(?:and|or|nor|but|plus|that|which)\b|{_WITH}|(?:{'|'.join(_KINDS.values())})|{_THING}"
                     rf"|\w{{3,}}[^suia']s\b)"
                     r"[\w'][\w'/-]*)){1,6}\s+\uE000$")
_JOIN = r"(?:\s*,\s*(?:(?:and|or|nor)\s+)?|\s*/\s*|\s+(?:and|or|nor)\s+)"
_ITEMS = rf"{_ITEM}(?:{_JOIN}{_ITEM})*"
_NOS = re.compile(rf"(?P<lead>(?:{_MUST}{_NO}(?!\s+(?:only|just)\b)|\boutside(?: of)?|\bbeyond|\bout of"
                  rf"|\baway from)\b{_LIGHT}\s+)(?P<list>{_ITEMS})(?P<on>{_JOIN})?")
_UNNEEDED = re.compile(rf"(?P<list>{_ITEMS})(?P<tail>{_UNASKED})")
_NOBODY = re.compile("|".join(rf"(?:{v[0]})" for v in RID.values() if v[1])
                     + r"|zoning|(?:deed )?restrictions?|covenants?|hoas?|liens?")
# A city's name with one of these a few words behind it is another thing's: "Austin Bergstrom airport", "Houston
# County".
_ON = (r"(?:except|exclud\w+|avoid\w*|minus|other|for|with|that|within|under|and|or|but|at|no|not|in|near|on|over"
       r"|between|which|having|without|where|outside"
       r"|inside|along|plus|out|held|owned|flat|zoned|served|to|is|are|by|from|less|more)\b")
_AFTER_CITY = (rf"(?![\w'-])(?!(?:\s+(?!{_ON})[\w'-]+){{0,3}}"
               r"\s+(?:airports?|field|count(?:y|ies)|isds?|schools?|lakes?|rivers?|creeks?|reservoirs?|dams?|bay"
               r"|ports?|bases?|forts?|universit(?:y|ies)|colleges?|hospitals?|stations?|parks?|malls?|landfills?"
               r"|refiner(?:y|ies)|mines?|quarr(?:y|ies)|highways?|hwys?|roads?|loops?|lines?|exits?|interchanges?"
               r"|basins?|aquifers?|ranch|springs)\b(?!\s+(?:frontage|access)\b))")


# -- where --
@functools.lru_cache(maxsize=1)
def _places() -> dict:
    """{name: (lon, lat, population)} of every city and town, read once a process: the file is 16 MB."""
    out = {}
    try:
        with open(CITIES, encoding="utf-8") as fh:
            for f in json.load(fh)["features"]:
                p = f.get("properties") or {}
                try:
                    pop = float(p.get("POP2022") or p.get("POP2020") or 0)
                except (TypeError, ValueError):
                    pop = 0
                g = f["geometry"]; rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
                pts = [q for poly in rings for q in poly[0]]
                name = str(p.get("NAME") or "").strip().lower()
                if name and (name not in out or pop > out[name][2]):
                    out[name] = (sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts), pop)
    except OSError:
        pass
    return out


@functools.lru_cache(maxsize=1)
def cities() -> types.MappingProxyType:
    """The places of 5,000 or more, read-only, since every caller shares it."""
    return types.MappingProxyType({name: at for name, at in _places().items() if at[2] >= 5000})


@functools.lru_cache(maxsize=1)
def _small_towns() -> tuple:
    """The smaller places' names, as a pattern, and the same without those that are words ("Happy", "Early")."""
    names = [x for x in _places() if x not in cities() and x not in REGIONS] or ["\0"]
    words = set("bells blanket blossom buffalo cactus carbon china combine cool cottonwood cove domino early earth"
                " easton fairfield frost happy hart hooks impact industry jolly junction lawn meadow midway miles"
                " mustang novice onalaska orchard panhandle paradise plains poetry point ranger retreat rice rule"
                " sanctuary spur staples sundown tool trinity turkey uncertain van wells west wink winters".split())
    return tuple("(?:" + "|".join(re.escape(x) for x in sorted(some, key=len, reverse=True)) + ")"
                 for some in (names, [x for x in names if x not in words] or ["\0"]))


@functools.lru_cache(maxsize=1)
def county_names() -> tuple:
    """The counties' names, read once a process, as a tuple, since every caller shares it."""
    try:
        with open(COUNTIES, encoding="utf-8") as fh:
            return tuple(f["properties"]["name"] for f in json.load(fh)["features"])
    except OSError:
        return ()


@functools.lru_cache(maxsize=1)
def _names() -> tuple:
    """The names of the counties, of the REGIONS and of the cities, each as a pattern, the longest first."""
    return tuple("(?:" + "|".join(re.escape(x) for x in sorted(names, key=len, reverse=True)) + ")"
                 for names in ([c.lower() for c in county_names()] or ["\0"], REGIONS, cities() or ["\0"]))


_AND = r"(?:\s*,\s*(?:(?:and|or)\s+)?|\s+(?:and|or)\s+)"
# the counties whose names say other things as well: "not real flat", "not over the Trinity"
_WORDS = {"live oak", "red river", *("bee bell brown camp coke crane edwards falls fisher foard frio gray hale hall"
                                     " hill hood hunt king knox lamb lee liberty limestone mills orange real rusk"
                                     " sterling titus trinity ward wise wood young").split()}


@functools.lru_cache(maxsize=1)
def _plain() -> str:
    """The pattern of a county's name that is no city's, no region's and no other word: "never Tarrant"."""
    return "(?:" + "|".join(sorted((c.lower() for c in county_names() if c.lower() not in cities()
                                    and c.lower() not in REGIONS and c.lower() not in _WORDS), key=len,
                                   reverse=True)) + ")"


def _one_way(t: str) -> str:
    """The sentence with its places said one way: "Ft. Worth", "Dallas/Fort Worth", "Bell & McLennan Cos.",
    "counties: Bell, Falls", "Harris County is out", "the Austin ETJ", "near but not in Austin"."""
    county, region, city = _names(); every = rf"(?:{region}|{county}|{city})\b"
    t = re.sub(rf",?\s*\bif not (?=(?:in |near )?(?:the )?{every}|more\b|bigger\b|larger\b)", " or ",
               re.sub(r"\bwhy not\b", " ", t))
    t = re.sub(rf"\b(?:no thanks?(?: you)?|nope|no way|no go|hard no)(?:\s*[,:]|\s+(?:to|on|for|in))\s+"
               rf"(?=(?:the )?{every})",
               "not in ", t)
    t = re.sub(rf"(?<=y|s)\s+(?:over|ahead of|before)\s+(?={county} count)", " rather than ", t)
    t = re.sub(rf"\bex\.? (?={every})", "not in ", t)
    several = rf"{county}(?: county)?(?:{_AND}{county}\b(?: county)?)*"
    t = re.sub(r"(?<=[a-z.]) ?& ?(?=[a-z]{3})", " and ",
               re.sub(r"\band ?/ ?or\b|(?<=[a-z]{3})/(?=[a-z]{3})", " or ", t))
    t = re.sub(r"\bft\b\.? (?=worth\b)", "fort ", t)
    t = re.sub(rf"\b({every})-area\b(?: (?:suburbs?|towns?|cities|communit(?:y|ies)))?", r"\1 area", t)
    t = re.sub(rf"\b({every}) ?[/-] ?(?={every})", r"\1 or ", t)
    t = re.sub(r"(?<!\bbetween )\bdallas,? (?:(?:and|or) )?(?=fort worth\b)", "dallas-", t)
    if re.search(r"\b(?:co|cos|cnty|cty|etj|limits)\b", t):
        t = re.sub(rf"\b({county}) (?:co|cnty|cty)\b\.?", r"\1 county", t)
        t = re.sub(rf"\b({county}) cos\b\.?", r"\1 counties", t)
        t = re.sub(rf"(?<!miles of )(?<!miles from )(?<!mile of )(?<!mile from )\b(?:the |(?<!the ))({city})(?:'s)?"
                   rf" (etj|city limits)\b", r"the \2 of \1", t)
    if re.search(r"\bcount(?:y|ies)\b", t):
        # "hays comal guadalupe counties", "bell; mclennan; falls counties"
        t = re.sub(rf"\b({county}) ?[;+] ?(?={county}\b)", r"\1, ", t)
        t = re.sub(rf"\b({county}) (?={county}(?: {county})* counties\b)", r"\1, ", t)
        # "austin and surrounding counties" is the region of that name, and "bell or adjacent counties" the county
        near = rf",? (?:and|or) (?:the |its |all |other )*{_ADJ} counties\b"
        t = re.sub(rf"\b({region}){near}", r"\1 area", t)
        t = re.sub(rf"\b({county})(?: county)?(?={near})", r"\1 county", t)
        t = re.sub(r"\bcount(?:y|ies) to (?:avoid|exclude|skip)\b:?|\bexcluded counties:?", "not in counties:", t)
        t = re.sub(rf"\b(?:the )?(?:following )?count(?:y|ies)(?: of|:) (?:the )?({several})(?! count)",
                   lambda m: m[1].replace(" county", "") + " counties", t)
        t = re.sub(rf"\b(?:leave )?({several}(?: counties)?(?<=y|s)),? (?:(?:is |are )?(?:excluded|out\b(?! of\b)"
                   rf"|not (?:included"
                   r"|wanted|acceptable|allowed|an option))|off limits)\b", r"not in \1", t)
    t = re.sub(rf"\b(?:near|close to|around|outside(?: of)?),? but not (?:in|inside|within) (?=((?:{region}"
               rf"|{city})\b))",
               r"near \1, not in ", t)
    return re.sub(rf"\b((?:any|every)where in (?:the )?(?:{region}|texas|state)|all (?:of )?texas),? but (?:in )?"
                  rf"(?=(?:the )?{every})", r"\1, not in ", t)


def _town(words: str, after: str = "", then: str = _AFTER_CITY) -> tuple:
    """(the city that some words begin with, what follows it), or ("", …): "waco and" is Waco, "austin airport" is no
    city."""
    part = words.split(" ", 4)[:4]                           # (none has more than three)
    for n in range(len(part), 0, -1):
        said = " ".join(part[:n]).rstrip(" .,"); rest = words[len(said):]
        # ("within 30 miles of austin williamson county": the city, and a county of its own)
        if said in cities() and re.match(then,
                                         re.sub(rf"\s+{_names()[0]}\s+count"
                                                rf"(?:y|ies)\b.*", " ,", (rest + after)[:90])):
            state = re.match(r",?\s+(?:texas|tx)\b\.?", rest)
            return said, rest[state.end():] if state else rest
    return "", words


def _towns(words: str, after: str = "") -> tuple:
    """The same of a list: ([Waco, Temple], what follows) of "waco or temple, flat"."""
    names: list = []; name, rest = _town(words, after)
    while name:
        names.append(name); also = re.match(r"\s*(?:,\s*(?:and\s+|or\s+)?|(?:and|or|nor)\s+)(?=[a-z])", rest)
        if not also:
            break
        name, left = _town(rest[also.end():], after); rest = left if name else rest
    return names, rest


def _between(t: str) -> tuple:
    """((two cities), the sentence without them, what is not read of it) of "between San Antonio and Austin", or
    (None, the sentence, …). The second is a city whatever follows it, "county" aside: "between San Antonio and Austin
    highway frontage"."""
    m = re.search(r"between\s+(?:downtown\s+)?([a-z .'-]+?)(?:,?\s+(?:texas|tx)\b\.?)?\s+(?:and|or"
                  r"|to)\s+(?:downtown\s+)?"
                  r"([a-z][a-z.,' -]*)", t)
    one, two = (re.sub(r"^(?:dfw|dallas-fort worth)\b", "dallas", x) for x in m.group(1, 2)) if m else ("", "")
    other, rest = _town(two, t[m.end():], r"(?![\w'-])(?!\s+count(?:y|ies)\b)") if m and one in cities() else ("", "")
    if m and other:
        no = re.search(rf"(?:{_MUST}{_NO}|\boutside(?: of)?)\b(?:\s+(?!(?:{'|'.join(_KINDS.values())}"
                       rf"|{_THING}))[a-z'-]+)"
                       r"{0,6}\s+$", t[:m.start()])
        left = t[:no.start() if no else m.start()] + " , " + rest + t[m.end():]
        return (None if no else (one, other)), left, [f"{no[0].strip()} between {one} and {other}"] if no else []
    several = re.search(rf"\bbetween\s+(?:(?:{'|'.join(_names()[1:])}){_AND})+(?:{'|'.join(_names()[1:])})\b"
                        rf"(?! count)",
                        t)
    return (None, t.replace(several[0], " , "), [several[0]]) if several else (None, t, [])


_PLACES = r"(?:\s*,\s*(?:and\s+)?(?:(?:or|nor)\s+(?:in\s+)?)?|\s+and\s+|\s+(?:or|nor)\s+(?:in\s+)?)"


@functools.lru_cache(maxsize=1)
def _place() -> re.Pattern:
    """The pattern of places said with a "no": "not in Travis, Hays or Williamson County", "avoid the Permian"."""
    county, region, _ = _names()
    one = (rf"(?:(?:(?:the|greater|metro(?:politan)?)\s+)*(?:{region}\b(?! count(?:y|ies))"
           rf"(?:\s+(?:area|region|basin|metro(?:plex)?)\b)*|{county}\b(?:\s+count(?:y|ies)\b)?))")
    return re.compile(
        rf"(?P<no>(?:{_NO}|(?P<how>(?:\b(?:just|right|immediately|well|far|way|completely|anywhere|stay)\s+)*)"
        r"\boutside(?: of)?|\b(?:besides|beyond|unless|save(?: for)?|bar"
        r"|(?<!\bor )less(?= [a-z]+(?: [a-z]+)? county\b)|out of|ex(?:cl?)?\b\.?|with the exception of"
        r"|a(?:side|part) from|(?:any|every) county but|all counties but))"
        r"(?:\s+(?:want|show|me|in|inside|within|near|around|of|from|for|the|any|every|anything|land|farms?"
        r"|ranch(?:es)?|ground|tracts?|parcels?|boundaries|or|be|county|counties|but|except|matter|do|like"
        r"|(?:look|search|consider|buy)(?:ing)?|includ(?:e|ing)|more|places?|projects?|opportunit(?:y|ies)|locations?"
        r"|options?|areas?|spots?|investments?|acreage|holdings?|dirt|sites?|lots?|listings?|deals?|property"
        r"|properties|real estate|by|on|at|along|next to|adjacent to|close to|to|all|it|is|either|wanted|over|up|down"
        r"|out|even|part|side|half|[nsew]\.?"
        rf"|(?:north|south|east|west|central)(?:ern)?|just|only|{_SURE}|{_HEDGE}))*)"
        rf"(?P<odd>(?:\s+(?!{_ON}|{_THING}|(?:the|greater|metro(?:politan)?|between|{region}|{county})\b"
        rf"|(?:{'|'.join(_KINDS.values())}|{_READ}))[a-z][a-z'-]+(?<![^s']s)"
        rf"(?<!ed)){{0,2}})\s+(?P<what>{one}(?:{_PLACES}{one})*)")


# (what may be so or not of land in a place that is asked for)
_STATE = (r"(?:listed|leased|encumbered|restricted|swampy|rocky|sandy|muddy|marshy|hilly|steep|fancy|pretty|remote"
          r"|crowded|taken|occupied|fenced|under contract|on the market|for sale)")


@functools.lru_cache(maxsize=1)
def _unsure() -> re.Pattern:
    """The pattern of a "no", words that no rule knows and a place: neither asked for nor kept out of."""
    county, region, _ = _names(); one = rf"(?:(?:the |greater )*(?:{region}\b(?! count)|{county}\s+count(?:y|ies)\b))"
    at = r"(?:in|near|around|within|inside|at)"
    left = (r"(?:no longer|(?:never|not|don't|won't) again|stop(?:ped|ping)?|quit(?:ting)?"
            r"|(?:we|i|we've|i've|have|has) left|exit(?:ed|ing)"
            r"|(?:pull|mov|walk)(?:ed|ing) (?:out|away|on) (?:of|from)|(?:got|get|getting|sold) out of"
            r"|(?:bad|poor|rough|terrible) (?:experiences?|luck|time)|(?:lost|losing) (?:money|a deal|deals)"
            r"|(?:had|have|having) (?:trouble|problems|issues))")
    return re.compile(rf"{_WARY}(?:\s+(?!{_OWN_WISH})[a-z][\w'-]*){{0,6}}?\s+{one}(?:{_PLACES}{one})*"
                      rf"|{one}(?:\s+(?!{_OWN_WISH})[a-z][\w'-]*){{0,6}}?\s+{_WARY}"
                      rf"|(?:{_MUST}\b(?:not|never|nothing|nowhere|none|neither|cannot|\w+n't"
                      rf"|no (?:interest|plans?|desire"
                      r"|wish|appetite|intention|reason|use|way|point|chance|go|thanks|need|love|luck|business))\b"
                      rf"(?P<odd>(?:\s+(?!{_OWN_WISH}|(?!\w+ing\b)(?:{_READ}))[a-z][\w'-]*){{0,8}}?)"
                      # "we don't build homes in Travis County", "we no longer buy in Travis County"
                      rf"|\b(?:not|never|no longer|\w+n't)\s+(?:be\s+)?(?:build|develop|do|plan|put|pursu)"
                      rf"(?:e|ing|ning|ting)?\b(?:\s+[a-z][\w'-]*){{0,5}}?\s+{at}"
                      rf"|\b{left}\b(?:\s+(?!{_OWN_WISH})[a-z][\w'-]*){{0,4}}?"
                      # "avoid congested Austin", "exclude high-tax counties like Travis County"
                      r"|\b(?:avoid(?:ing)?|exclud(?:e|ing)|skip(?:ping)?|omit(?:ting)?|steer(?:ing)? clear of"
                      r"|away from|(?:any|every)(?:thing|where) but|except(?:ing)?|besides"
                      r"|outside(?: of\b|(?!\s+of\b)))"
                      rf"(?:\s+(?!{_OWN_WISH}|{at}\b)[a-z][\w'-]*){{1,6}}?)\s+"
                      rf"(?:{county},? (?:and|or|nor) )?{one}(?:{_PLACES}{one})*")


def _kept_out(t: str) -> tuple:
    """([(what to say, its counties)] of the places a sentence keeps out of, the sentence without them, and what it
    leaves open: "not near Houston, Austin area" may mean either of the second)."""
    out: list = []; vague: list = []; county, region, _ = _names()
    listed = (rf"(?:the |greater )*(?:{region}\b(?! count)(?: (?:area|region|basin))?"
              rf"|{county}\b(?: count(?:y|ies)\b)?)")
    whole = r"\b(?:avoid(?:ing)?|exclud(?:e|ing)|skip(?:ping)?|omit(?:ting)?|without|(?:rul|leav)(?:e|ing) out)"
    # (a "no" over a place and what is joined to it is said of each)
    t = re.sub(rf"(?P<no>{whole}|{_NO})(?P<what>(?:\s+(?:in|near|anything|any|land|tracts?|within"
               rf"|inside))*\s+{listed}(?:{_PLACES}{listed})*)(?P<join>\s*,?\s+(?:and|or|nor)\s+|\s*,\s*)(?={_ITEM})",
               lambda m: f"{m['no']}{m['what']} ; {m['no']} " if re.search(r"\b(?:or|nor)\b", m["join"]) or
               re.match(whole, m["no"]) and "and" in m["join"] else m[0], t)
    # (the counties of a region that is named: "Houston area, no Galveston")
    within = {c.lower() for k in set(re.findall(rf"\b{region}\b", t)) for c in REGIONS[k]}

    def place(m) -> str:
        if "matter" in m["no"]:                              # "in or outside Harris County"
            vague.append(" ".join(m[0].split())); return " , "
        if re.search(r"\b(?:part|side|half|[nsew]|(?:north|south|east|west|central)(?:ern)?)\b", m["no"]):
            vague.append(" ".join(m[0].split())); return " , "       # "not in northern Harris County"
        if m["odd"]:                                         # "not near downtown Austin", "avoid rural Bell County"
            if _town(m["odd"].strip())[0] or not re.search(
                    r"\b(?:in|inside|within|near|around|of|from|by|on|at|along|to|but|except|outside|avoid\w*"
                    r"|exclud\w+|skip\w*|omit\w*|besides|beyond|bar)$", m["no"]) or (
                    m["how"] is not None and re.match(rf"{_names()[2]}\b", m["what"])):
                return m[0]                                  # ("not landlocked Travis County" asks for it)
            vague.append(" ".join(m[0].split())); return " , "
        if m["how"] is None and any(re.fullmatch(rf"just|only|(?!{_SURE}$){_HEDGE}", w)
                                    for w in re.findall(r"[a-z]+", m["no"])[1:]):
            vague.append(" ".join(m[0].split())); return " , "       # "not entirely in Travis County"
        what, names = m["what"], []; joins = list(re.finditer(_PLACES, what))
        listed = re.search(r"^(?!.*county\b).*\bcounties$", what)
        if joins and not listed and not re.search(r"\b(?:and|or|nor)\b", " ".join(j[0] for j in joins)):
            first, second = what[:joins[0].start()], what[joins[0].end():]; own = second[:-7].title()
            if len(joins) == 1 and first in cities() and second.endswith(" county") and (
                    first not in REGIONS or own in REGIONS[first]):
                if first not in REGIONS:                     # "not in Tyler, Smith County": the city and its county
                    vague.append(" ".join(m[0].split())); return " , "
                what = second
            else:
                vague.append(second); what = first
        # ("the Hill Country" names no Hill County)
        plain = re.sub(rf"\b{_names()[1]}\b(?! count(?:y|ies))",
                       lambda x: x[0] if x[0].title() in county_names() else " ", what)
        bare = list(dict.fromkeys(re.findall(rf"\b{_names()[0]}\b", plain)))
        # ("DFW excluding Dallas and Tarrant": two names, and one of them no city's, are counties)
        # "DFW but never Tarrant", "Houston area, no Galveston" ("not near Comal Street", "not on the Brazos": no
        # counties)
        alone = len(bare) == 1 and not re.search(r"\bthe$", m["no"]) and (
            bare[0] in within and bare[0] not in REGIONS or re.fullmatch(_plain(), bare[0])) and not re.match(
                rf"['-]|\s+(?!{_ON}|texas\b|tx\b)[a-z]", m.string[m.end():])
        counties = bool(re.search(r"count(?:y|ies)\b", m[0]) or alone or not re.match(r"no\b", m["no"])
                        and len(bare) > 1 and any(c not in REGIONS and c not in cities() for c in bare))
        regions = [x[0] for x in re.finditer(rf"\b{_names()[1]}\b(?! count(?:y|ies))", what)
                   if not (counties and x[0].title() in county_names())]
        if regions:
            if m["how"] is not None and (
                    re.search(r"\b(?:just|right|immediately)\b", m["how"]) or not m["how"].strip()
                    and all(k in cities() for k in regions)
                    and not re.search(r"\b(?:area|region|metro\w*|greater)\b", what)):
                vague[:] = [x for x in vague if x not in m["what"]]
                return m[0]                                  # "just outside Austin", "land outside Austin": near it
            for k in regions:
                name = k.upper() if k == "dfw" else k.title()
                out.append((f"not in the {name} region ({len(REGIONS[k])} counties)", REGIONS[k]))
        if counties:
            names = [c for c in county_names() if c.lower() in bare]
        if names:
            said = " or ".join([", ".join(names[:-1]), names[-1]] if names[1:] else names)
            out.append((f"not in {said} County", names))
        return " , " if regions or names else m[0]
    left = _place().sub(place, t)

    def unsure(m) -> str:                                    # "not keen on anything in Travis County"
        if m["odd"] and re.fullmatch(rf"(?:\s+(?:{_SURE}|{_HEDGE}))*\s+{_STATE}\s+"
                        rf"(?:in|near|around|within|inside|at)", m["odd"] or ""):
            return m[0]                                      # ("not swampy in Travis County" asks for the county)
        vague.append(" ".join(m[0].split())); return " , "
    return out, _unsure().sub(unsure, left), vague


def _counties(t: str) -> tuple:
    """(the counties that a sentence asks for, in its own order; the names in their lists that are no county's; the
    sentence with a mark in their place): "in Bell, McLennan or Falls County", "Bell County or McLennan". Of "Austin,
    Travis County" the first is a city, and so is Houston in "Houston or in Bell County"."""
    known = {c.lower(): c for c in county_names()}; out: list = []; odd: list = []
    left, end, own = "", 0, r"\s*(?:in|near|within|around|preferably|ideally)\b"

    def city(name: str) -> bool:
        return name in cities() or name in REGIONS
    for m in re.finditer(r"\s+count(y|ies)\b", t):
        words = re.split(f"({_AND})", t[end:m.start()]); took: list = []; n = first = len(words) - 1; strange: list = []
        names = [(re.search(rf"(?<![\w-]){_names()[0]}$", x[-24:]) or [""])[0] for x in words]
        while n >= 0:                                        # the list from its end back
            name = names[n]
            head = words[n][:len(words[n]) - len(name)]; ahead = took and re.match(own, words[n + 2])
            if not name and took and m[1] == "ies" and len(head.split()) < 3 and not re.match(rf"{own}|\s*{_NO}", head):
                strange.insert(0, head.strip())              # "Erath, Commanche and Bell counties"
            elif not name or city(name) and (ahead or m[1] == "y" and len(took) == 1 and words[n + 1].strip() == ","
                                             and not (n and names[n - 2])):
                break
            else:
                took.insert(0, name); odd += strange; strange, first = [], n
                if len(head.split()) > 3 or head.strip() and not re.fullmatch(own, head.rstrip()) and re.search(
                        r"\b(?:in|near|within|around|of|on|at|with|no|not)\b", head):
                    break
            n -= 2
        if took:
            left += "".join(words[:first]) + words[first][:len(words[first]) - len(took[0])]
            also = re.match(rf"(?:\s+(?:and|or)\s+{_names()[0]}(?=\s*(?:$|[,;.]|{_ON})))+", t[m.end():])
            more = re.findall(rf"\b{_names()[0]}\b", also[0]) if also else []
            if any(map(city, more)):                         # "in Bell County or Austin"
                also, more = None, []
            out += took + more; end = m.end() + (also.end() if also else 0); left += "\uF8FF"
        else:
            left += t[end:m.end()]; end = m.end()
    return [known[x] for x in out], odd, left + t[end:]


def _asked(t: str, closer: tuple) -> tuple:
    """(the counties that a sentence asks for; its REGIONS; the sentence without them; the regions that stand beside a
    closer place and are not read): "in Austin or San Antonio", "in Harris County or DFW"."""
    region = _names()[1]; regions: list = []; counties, aside, t = _counties(t)
    # several places joined are read together; one that stands beside a closer place is told, unless it holds that one
    groups: list = []; end = 0
    for m in re.finditer(rf"\uF8FF|\b{region}(?![\w-])", t):
        join = re.fullmatch(r"(?:\s+(?:area|region|metro(?:plex)?|basin)\b)*"
                            r"(?:\s*(?P<and>,?\s*\b(?:and|or)\b)(?:\s+(?:in|near|around)\b)?|\s*,)"
                            r"(?:\s+(?:the|greater|downtown))*\s*", t[end:m.start()])
        if groups and join:
            groups[-1][0].append(m); groups[-1][1] |= bool(join["and"])
        else:
            groups.append([[m], False])
        end = m.end()
    for n, (places, both) in enumerate(groups):
        for m in places:
            if m[0] == "\uF8FF":
                continue
            if not closer and (both if any(x[0] == "\uF8FF" for x in places) else not n and not counties):
                regions += [m[0]] * (m[0] not in regions)
            elif m[0] not in closer and not any(c in REGIONS[m[0]] for c in counties) and all(
                    REGIONS[m[0]] != REGIONS[k] for k in regions):
                lead = re.search(rf"(?:\b(?:in|near|within|around|close to|(?:north|south)?(?:east"
                                 rf"|west)?(?<=[ht]) of)\s+"
                                 r"(?:(?:an?|the|greater|downtown)\s+)*)?$", t[:m.start()])
                aside.append((lead[0] if lead else "") + m[0])
    return counties, regions, re.sub(rf"\uF8FF|\b{region}(?![\w-])", " , ", t), aside


# -- how far --
def _figure(m) -> str:
    """The figure of a number in words: 150 of "one hundred and fifty"."""
    whole = part = 0
    for word in re.split("[- ]", m[0]):
        if word == "thousand":
            whole, part = whole + (part or 1) * 1000, 0
        else:
            part = (part or 1) * 100 if word == "hundred" else part + _COUNT.get(word, 0)
    return str(whole + part)


def _in_figures(t: str) -> str:
    """The sentence with its miles and acres in figures: "half a mile", "two and a half miles", "1 1/2 miles", "a mile",
    "two (2) miles", "three hundred acres"."""
    t = re.sub(r"(?<![\w.])\.(?=\d)", "0.", t)             # ".5 miles"
    t = re.sub(r"(?<![\w.,$])(\d{1,3}(?:\.\d+)?) ?k(?= ?\+? ?-? ?(?:acres?|ac)\b"
               r"| ?(?:-|to|and) ?\d+(?:\.\d+)? ?k ?-?(?:acres?|ac)\b)",
               lambda m: f"{float(m[1]) * 1000:g}", t)
    for sign, words in (("½", " 1/2"), ("¼", " 1/4"), ("¾", " 3/4")):
        t = t.replace(sign, words)
    t = re.sub(r"\bnot 100 ?% ?", "not all ", re.sub(rf"\b(?:{_BIG}|{_SMALL})(?= per ?cent\b)", _figure, t))
    t = re.sub(r"\b0% (?=(?:in the |of )?(?:flood|wetland))", "no ", re.sub(r"(?<=\d) ?(?:per ?cent\b|%)", "%", t))
    t = re.sub(r"\ba couple(?: of)? (?=miles\b)", "2 ",
               re.sub(r"\b(\d+|an?|one|two|three|four|five|ten) (?:full|road|driving)"
                                                             r"(?= miles?\b)", r"\1", t))
    mile, part = r"[- ](?=miles?\b|mi\b)", {"half": 0.5, "quarter": 0.25}
    t = re.sub(r"\b[a-z-]+ \((\d[\d,.]*)\)(?= (?:miles?|acres?)\b)", r"\1", t)
    t = re.sub(rf"(\b(?:held|own(?:ed|ership))\b[^,;.\d]{{0,40}}?)\b({_BIG}|{_SMALL})(?=(?: or more)? years?\b)",
               lambda m: m[1] + _figure([m[2]]), t)
    # "1 1/2 acres", "half an acre", "an acre and a half", "a couple hundred acres"
    acre = r"[- ](?=acres?\b(?!-?\s?f(?:ee|oo)?t))"
    t = re.sub(r"(?<![\w.,$/])(?:(\d+)(?:[- ]| and ))?([1-7])/([2-8])(?: of)?(?: an?)?" + acre,
               lambda m: f"{int(m[1] or 0) + int(m[2]) / int(m[3]):g} ", t)
    t = re.sub(r"\b(?:an?|one) acre and an? (half|quarter)\b", lambda m: f"{1 + part[m[1]]:g} acres", t)
    t = re.sub(r"\b(\d+) and an? (half|quarter)" + acre, lambda m: f"{int(m[1]) + part[m[2]]:g} ",
               re.sub(rf"\b{_SMALL}(?= and an? (?:half|quarter){acre})", _figure, t))
    t = re.sub(r"\bthree[- ]quarters?(?: of)?(?: an?)?" + acre, "0.75 ", t)
    t = re.sub(r"\b(?:an? |1 )?(half|quarter)(?: of)?(?: an?)?" + acre, lambda m: f"{part[m[1]]:g} ", t)
    t = re.sub(r"\ba couple(?: of)? (hundred|thousand)" + acre, lambda m: "200 " if m[1] == "hundred" else "2000 ", t)
    # "forty-ish acres", "a dozen acres", "one acre", "a ten acre piece"
    t = re.sub(rf"\b({_BIG}|{_SMALL}|\d[\d,]*k?)[- ]?ish\b", r"\1", t)
    t = re.sub(rf"\b(?:an?|({_SMALL})) dozen" + acre,
               lambda m: f"{12 * int(_figure([m[1]])) if m[1] else 12} ", re.sub(r"\bhalf a? ?dozen" + acre, "6 ", t))
    t = re.sub(r"\b(?:one|a single)" + acre + r"(?=acre\b)", "1 ", t)
    t = re.sub(rf"\b((?:{LEAST}|{MOST}|about|around)\s*) an(?= acre\b(?!-?\s?f(?:ee|oo)?t))", r"\1 1", t)
    t = re.sub(r"\ba couple(?: of)?" + acre, "2 ", t)
    # "200 acres min, 600 max", "min 200, max 600 acres"
    least, most, so = r"min(?:imum)?\b\.?", r"max(?:imum)?\b\.?", r"(?:,? (?:and |to )?| ?/ ?)"
    t = re.sub(rf"(?<![\w.,$]){NUM}(?:[ -]?acres?)? {least}{so}{NUM}(?:[ -]?acres?)? {most}(?: acres?\b)?"
               rf"(?! ?(?:\d|price|per\b))|\b{least}:? {NUM}(?: ?acres?)?{so}{most}:? {NUM}(?![\d,.]*\d)(?: ?acres?\b)?"
               r"(?! ?(?:\d|%|miles?\b|mi\b|kv\b|mw\b|k\b|m\b|mil|thousand|per\b|feet|ft\b|years?\b))",
               lambda m: (f"{m[1] or m[3]} to {m[2] or m[4]} acres" if re.search(r"\bac(?:re)?s?\b", m.string)
                          else m[0]), t)
    t = re.sub(r"\bone[- ](?=(?:half|quarter)\b)", "a ", t)
    to = r"(?:(?: to | and | or |-)"
    t = re.sub(rf"\b(?:{_BIG}|{_SMALL})(?={to}(?:{_BIG}|{_SMALL}|\d+))?(?: and an? (?:half|quarter))?[- ]miles?\b)",
               _figure, t)
    t = re.sub(rf"\b({'|'.join(_ONES[:9])}) (to|or) (?=(?:{'|'.join(_ONES[:9])}) (hundred|thousand|million)\b)",
               r"\1 \3 \2 ", t)                              # "one to three hundred acres"
    t = re.sub(rf"\b{_BIG}(?={to}(?:{_BIG}|\d[\d,]*))?(?: or more| plus)?[- ]acres?\b)", _figure, t)
    t = re.sub(rf"\b{_SMALL}(?= (?:to|or|and) (?:{_SMALL}|\d+)(?: or more| plus)?[- ]acres?\b)", _figure, t)
    t = re.sub(rf"\b{_SMALL}\b(?=(?: or more| plus)? acres\b|[- ]acre (?!-?\s?f(?:ee|oo)?t)[a-z])", _figure, t)
    # "twenty or thirty acres" is a range; "at least 200 or 300 acres" is not
    t = re.sub(rf"(?<![\w.,$])(?:(?P<than>{LEAST}|{MOST})\s*)?{NUM} or {NUM}(?=[ -]?(?:acres?|ac)\b)",
               lambda m: f"{m[2]} to {m[3]}" if not m["than"] and number(m[2]) < number(m[3]) else m[0], t)
    # "half a million", "six hundred thousand", "two and a half million dollars", "200 grand"
    t = re.sub(r"\b(million) and a half\b", r"and a half \1", t)
    t = re.sub(r"(?<!and )(?<!and a )\b(?:an? )?(half|quarter)[- ](?:of )?(?:an? )?million\b(?: dollars)?"
               r"(?! (?:people|gal|acre|sq))",
               lambda m: f"{int(part[m[1]] * 1000)} thousand dollars", t)
    t = re.sub(rf"\b(?:(?:an?|{_SMALL}) hundred(?:(?: and)? {_SMALL})?|{_SMALL}|an?)(?=(?: and a half)? (?:million"
               r"|thousand|grand)\b(?! (?:(?!an? |per )\w+ )?(?:acres?|people|residents|gal\w*|sq\w*|feet|foot|jobs"
               r"|cars)\b))",
               lambda m: "1" if m[0] in ("a", "an") else _figure(m), t)
    t = re.sub(r"\b(\d+) and a half (?=million\b)", r"\1.5 ", re.sub(r"(?<=\d) ?grand\b", " thousand dollars", t))
    t = re.sub(r"\ban? mile and an? (half|quarter)\b", lambda m: f"{1 + part[m[1]]:g} miles", t)
    t = re.sub(r"\b(\d+) and an? (half|quarter)" + mile, lambda m: f"{int(m[1]) + part[m[2]]:g} ", t)
    t = re.sub(r"\b(?:(\d+)(?:[- ]| and ))?([1-7])/([2348])(?: of)?(?: an?)?" + mile,
               lambda m: f"{int(m[1] or 0) + int(m[2]) / int(m[3]):g} ", t)
    t = re.sub(r"\bthree[- ]quarters?(?: of)?(?: an?)?" + mile, "0.75 ", t)
    t = re.sub(r"\b(?:an? |1 )?(half|quarter)(?: of)?(?: an?)?" + mile, lambda m: f"{part[m[1]]:g} ", t)
    t = re.sub(r"\ban? mile\b", "1 mile", t)
    # ("1 mile or closer"; in "a highway within 3 miles and under $5 million" the "and" begins another wish)
    ends = r"(?=\s*(?:$|[,;.)=:?!](?!\d)|(?:from|of|to|away|and|but|or|near|is|are)\b))"
    t = re.sub(rf"\b(?:within )?{NUM}\s*(?:miles?|mi)\b\.? (?:or (?:closer|nearer|less|under|fewer)"
               rf"|and (?:closer|nearer|under)){ends}", r"within \1 miles", t)
    t = re.sub(rf"\b(?:at least )?{NUM}\s*(?:miles?|mi)\b\.? (?:or|and) (?:farther|further|beyond|over){ends}",
               r"at least \1 miles", t)
    # a section of land is 640 acres: "anything smaller than a section", "half a section", "a section and a half"
    t = re.sub(rf"\b{NUM}\s*(?:miles?|mi)\b\.? (?:max(?:imum)?|tops|at (?:the )?most) (?:to|from|of|away from)\b",
               r"within \1 miles of", t)
    t = re.sub(rf"\b{_SMALL}(?= (?:and an? (?:half|quarter) )?sections?\b)", _figure, t)
    t = re.sub(r"\b(?:(\d{1,2}|an?) )?(?:and an? (half|quarter) sections?|sections? and an? (half|quarter))\b",
               lambda m: f"{int(m[1] if m[1] and m[1].isdigit() else 1) + part[m[2] or m[3]]:g} sections", t)
    t = re.sub(r"\b(?:(\d{1,2})[- ])?([1-3])/([24])(?: of an?)? sections?\b",
               lambda m: f"{int(m[1] or 0) + int(m[2]) / int(m[3]):g} sections", t)
    t = re.sub(r"\b(?:three|3)[- ]quarters?(?: of an?)? sections?\b", "0.75 sections", t)
    land = (r"(?! ?(?:\d|line|8|road|house|of (?!(?:[a-z-]+ ){0,2}(?:land|ground|pasture|dirt|acreage|property"
            r"|(?:ranch|farm|grass|timber)(?:land)?)\b)))")
    t = re.sub(rf"\b(?:an? |one |1 )?(half|quarter)[- ](?:of )?(?:an? )?sections?\b{land}(?: of (?:land|ground))?",
               lambda m: {"half": "320 acres", "quarter": "160 acres"}[m[1]], t)
    t = re.sub(rf"\b(?:an? |one |1 )(?:full |whole )?sections?\b{land}(?: of (?:land|ground))?", "640 acres", t)
    t = re.sub(rf"(?<![\w.,$])(\d{{1,2}}(?:\.\d+)?)(?:\s*(?:-|to)\s*(\d{{1,2}}(?:\.\d+)?)|(\+))? sections\b{land}"
               rf"(?: of (?:land|ground))?",
               lambda m: f"{640 * float(m[1]):g}" + (f"-{640 * float(m[2]):g}" if m[2] else m[3] or "") + " acres", t)
    # "a 5 mile radius of Waco" is within 5 miles of it; "Rail: within 2 miles", "a highway (within 2 miles)" one phrase
    t = re.sub(rf"(?:\ban? )?\b{NUM}[- ](?:miles?|mi)[- ]radius (?:of|from|around|to)\b", r"\1 miles of", t)
    return re.sub(rf"(?<=[a-z]) ?[(:] ?(?=(?:{MOST}|{LEAST}|within)\s*{NUM}[- ](?:miles?|mi)\b)", " ", t)


def _berth(no: bool, cmp: str | None, more: str | None):
    """Whether a distance is a berth (True) or a reach (False), by its words; None where they do not say."""
    if more in ("+", "plus", "or more", "or farther", "or further") or cmp and re.fullmatch(_FARTHER, cmp):
        far = True
    elif cmp or more:
        far = False
    else:
        return None
    return far != no


def reach_label(thing: str, miles: float) -> str:
    """A reach in words, with how far out its layer is searched where that is less."""
    return (f"{'freeway exit' if thing == 'exit' else thing} within {miles:g} mi" + " (the layer is searched "
            f"{THINGS[thing][2]:g} mi out: one farther off is not found)" * (miles > THINGS[thing][2]))


def berth_label(thing: str, miles: float, unit: str) -> str:
    """A berth in words. A tract with no figure passes: the pass found none within its reach, or has not run there."""
    _, _, out, name = THINGS[thing]
    return (f"at least {miles:g} {unit} from {name}, measured from the centroid ("
            + (f"the layer is searched {out:g} mi out; " if miles > out else "") + "unstamped parcels pass)")


class Distances(NamedTuple):
    """The distances of a sentence: `reach` ("within 2 miles of a highway") and `berth` ("at least 2 miles from a
    highway", "no highway within 2 miles") by thing, `near` and `away` a city's (name, miles), `aside` what a distance
    that was read says besides ("north of Austin"), `rest` the sentence without its berths and its cities', and `unread`
    the sentence without any distance that was read."""
    reach: dict
    berth: dict
    near: tuple | None
    away: list
    aside: list
    rest: str
    unread: str


def distances(t: str) -> Distances:
    """Every distance the sentence gives to a thing the index measures one to, or to a city."""
    reach: dict = {}; berth: dict = {}; near: list = []; away: list = []; aside: list = []; held: list = []

    def keep(things: list, miles: float, far: bool, said: str) -> str:
        """The distance put down; what stands in its place (a reach leaves a mark, to be set back for other rules)."""
        for thing in things:
            (berth if far else reach).setdefault(thing, miles)
        if far:
            return " , "
        held.append(said); return f" {chr(0xE000 + len(held) - 1)} "

    def denied(before: str, what: str = "a"):
        """Whether a "no" ahead of a phrase is the phrase's own: True, False, or None where that cannot be told."""
        # "avoid pipelines within 1 mile and highways within 2 miles"
        if not re.match(r"an?\b", what) and re.search(
                r"\b(?:avoid(?:s|ing)?|without|exclud(?:e|es|ing)|(?:free|clear) of)\b[^,;.]*\bwithin\s+[\d.]+\s*"
                r"(?:miles?|mi)\s*,?\s*and\s*$", before):
            return True
        # "free of wetlands, floodplain and pipelines within 1 mile"
        if not re.match(r"an?\b", what) and re.search(
                rf"\b(?:avoid(?:ing)?|without|exclud(?:e|ing)|(?:free|clear) (?:of|from))\s+{_ITEM}"
                rf"(?:\s*,\s*{_ITEM}){'*' if re.match(RID['pipelines'][0], what) else '+'}\s*,?\s+and\s+$", before):
            return True
        if re.search(r"\b(?:or|nor)\b", what) and re.search(
                rf"{_NO}\b{_LIGHT}\s+{_ITEM}(?:\s*,\s*{_ITEM})*\s*,\s*(?:(?:or|nor)\s+)?$", before):
            return True                                      # "no buildings, pipelines or rail lines within a mile"
        clause = re.split(rf"[,;.!?()|\uE000-\uEFFF]|\b(?:and|but|plus)\b|\b{_WITH}", before)[-1]
        if re.search(r"\b(?:or|nor)\s*$", clause):
            return True if re.search(rf"{_NO}\b(?!{_FILL}\s+(?:{_FARTHER})\s*\d)", clause) else None
        # ("no more than 3 miles from a substation" keeps its "no" to itself)
        no = re.search(rf"{_NO}\b(?!{_FILL}\s+(?:{_FARTHER}|{_NEARER})\s*\d)", clause)
        return False if not no or re.search(_BOUND, clause) else None

    def items(text: str) -> list:
        """The things of a list, each with what joins it to the one before, where it starts and where it ends."""
        out: list = []; end = 0
        for m in _EACH.finditer(text):
            join = text[end:m.start()]
            out.append((m.lastgroup, "no" if out and re.search(r"\b(?:no|without)\b", join) else
                        "or" if re.search(r"\b(?:or|nor)\b|/", join) else
                        "and" if re.search(r"\band\b", join) else ",", m.start(), m.end()))
            end = m.end()
        return out

    def after(m) -> str:                                     # "within 2 miles of a highway and a rail line"
        far, what = _berth(bool(m["no"]), m["cmp"], m["plus"] or m["tail"]), m["what"]
        if far is None:
            return m[0]
        if m["of"] == "of" and far and not m["no"] and not re.match("outside|beyond|farther|further", m["cmp"] or ""):
            return m[0]                                      # "at least 2 miles of highway frontage" is a length
        if not m["no"] and denied(m.string[:m.start()]) is not False:
            return m[0]
        found, last = items(what), 1
        for n, (_, join, start, end) in enumerate(found[1:], 1):
            ahead = {j for _, j, _, _ in found[n:]}
            if far and re.fullmatch(r"[\d ]*-?kv", what[start:end]):
                break                                        # "at least 2 miles from an airport, and 345 kV"
            if not (join == "and" or far and (join == "or" or join == "," and ahead & {"or", "and"}
                                              and "no" not in ahead)):
                break
            last = n + 1
        follows = m.string[m.start("what") + found[last - 1][3]:]
        if last > 1 and re.match(r"\s+(?:frontage|access|service|served|available)\b", follows):
            last -= 1                                        # "... and highway frontage" is a requirement of its own
        if _NO_AFTER.match(m.string, m.start("what") + found[last - 1][3]):
            return m[0]                                      # "within 5 miles of I-35 is not required"
        cut = found[last - 1][3]; said = m[0][:m.start("what") - m.start() + cut]
        return keep([x[0] for x in found[:last]], number(m["n"]), far, said) + what[cut:]

    def ahead(m) -> str:                                     # "no highway or rail line within 2 miles"
        far, what = _berth(bool(m["not"]), m["cmp"], m["plus"] or m["tail"]), m["what"]; found = items(what)
        if far is None or m["of"] and len(found) == 1 or _NO_AFTER.match(m.string, m.end()):
            return m[0]
        own = True if m["no"] else denied(m.string[:m.start()], what); first = len(found) - 1; no, clear = False, True
        listed = own is True or any(x[1] == "no" for x in found)     # "an airport, no highway, pipeline or rail line"
        whole = bool(re.match("without|avoid|exclud|except|free|clear", m["no"] or ""))      # its list may end in "and"
        # the list from its end back: how much of it the distance is for
        while first:
            _, join, start, end = found[first]; joins = {j for _, j, _, _ in found[first:]}
            named = "kv" in what[start:end] or re.search(r"\ban?\s+$", what[:start])         # "and a highway": its own
            if join == "no":                                 # "no pipeline and no highway within 2 miles"
                no = True; first -= own is True and what[found[first - 1][3]:start].lstrip().startswith("and")
                break
            if (join == "or" or join == "and" and (whole or not (first == 1 and own))        # "free of A and B within"
                    or join == "," and listed and ("or" in joins or whole and "and" in joins) and not named):
                first -= 1                                   # "no pipeline, highway or rail line within 2 miles"
            else:                                            # "no pipelines, highways and rail lines": which is meant?
                clear = bool(named) or join == "," and "and" not in joins or not listed
                break
        if not first and len(found) > 1 and not own and re.search(r"\b(?:on|along|fronting)\s+$", m.string[:m.start()]):
            first = 1                                        # "on a highway and a substation within 5 miles"
        no = no or first == 0 and own is True
        if m["of"] and not first:                            # the first of the list is the distance's ahead of it
            first, no = 1, found[1][1] == "no"
        if not clear or own is None and first == 0:
            return m[0]
        far = far != no
        if not far and any(j == "or" for _, j, _, _ in found[first + 1:]):
            first = len(found) - 1                           # either would do: the nearest is read, the rest is not
        # (from the list's "no" on, where it has one, so that none is left hanging)
        start = m.start("what") - m.start() + (found[first - 1][3] if first and found[first][1] == "no" else
                                               found[first][2] if first else 0)
        lead = m[0][:start] if first else ""
        return lead + keep([x[0] for x in found[first:]], number(m["n"]), far, m[0][len(lead):])

    def city(m) -> str:                                      # "within 10 miles of Waco"
        far = _berth(bool(m["no"]), m["cmp"], m["plus"] or m["tail"])
        if far is None and not m["no"]:                      # "30 miles from Austin": near it
            # ("at least 10 miles from Waco and 20 from")
            far = bool(away) and m.string[:m.start()].endswith(" and ")
        names, rest = (_towns if far else _town)(m["what"].replace("dallas-fort", "dallas or fort"), m.string[m.end():])
        if not names or far is None or near and not far or not m["no"] and denied(m.string[:m.start()]) is not False:
            return m[0]
        if _NO_AFTER.match(rest + m.string[m.end():]):       # "within 10 miles of Waco is not required"
            return m[0]
        if far:                                              # "at least 10 miles from Waco or Temple": from both
            away.extend((name, number(m["n"])) for name in names)
        else:
            near.append((names, number(m["n"])))
        if m["way"]:
            aside.append(f"{m['way']} {m['of']} {names if isinstance(names, str) else names[0]}")
        return " , " + rest

    def ring(m) -> str:                                      # "between 1 and 5 miles from an interstate"
        lo, hi = number(m["lo"]), number(m["n"]); found = items(m["what"]) if m["what"] else []
        name, rest = _town(m["place"] or "", m.string[m.end():])
        if (m["no"] or lo >= hi or denied(m.string[:m.start()]) is not False or not found and (not name or near)
                or m["to"] == "and" and m["cmp"] != "between"):      # "rail within 1 mile and 20 miles from Waco"
            return m[0]
        if not found:
            near.append((name, hi))
            if m["cmp"] != "within":
                away.append((name, lo))
            return " , " + rest
        thing, _, _, cut = found[0]
        if m["cmp"] != "within":
            berth.setdefault(thing, lo)
        return keep([thing], hi, False, m[0][:m.start("what") - m.start() + cut]) + m["what"][cut:]
    lo, n = NUM.replace("(", "(?P<lo>", 1), NUM.replace("(", "(?P<n>", 1)
    far, of, lead = _FAR.replace(NUM, n, 1), r"\s+(?P<of>of|from|to)\s+", rf"(?:(?P<no>{_NO}{_FILL})\s+)?"
    s = re.sub(rf"{lead}(?:(?P<cmp>between|within|from)\s+)?{lo}\s*(?:(?:miles?|mi)\s+)?(?P<to>and|to|-)"
               rf"\s*{n}\s*(?:miles?|mi)\b\.?(?:\s+away)?{of}"
               rf"(?:(?P<what>{_LIST})|(?:downtown\s+)?(?P<place>[a-z][a-z.' -]*))", ring, t)
    s = re.sub(r"(?P<of>(?:miles?|mi)\b\.?\s*(?:(?:or (?:more|less|farther|further|closer)|plus)\s+)?(?:away\s+)?"
               rf"(?:of|from|to)\s+)?{lead}(?P<what>{_LIST})"
               rf"(?:\s+(?:is|are|lies?|that|which|located|lying|access))*\s+(?:(?P<not>{_NO})\s+)?{far}"
               rf"(?!\s+(?:of|from)\s+(?!{_HERE})|\s+to\s+{_LIST})(?:\s+(?:of|from|to)\s+{_HERE})?", ahead, s)
    s = re.sub(rf"{lead}{far}{of}(?P<what>{_LIST})", after, s)
    way, was = r"(?:\s+(?:due\s+)?(?P<way>(?:north|south)?(?:east|west)?(?<=t|h)))?", ""
    other = rf"(?<![\w-])(?:{_NO}|{_NEARER}|{_FARTHER})\b"   # (the next phrase's own: "waco and at least 20 miles")
    while s != was:                                          # (a match takes the words up to the next figure with it)
        was = s
        s = re.sub(rf"{lead}{far}{way}{of[:-4]}|outside(?: of)?)\s+(?:downtown\s+|the city of\s+)?"
                   rf"(?P<what>[a-z](?:(?!{other})[a-z.,' -])*)", city, s)

    def back(with_reaches: bool) -> str:
        return re.sub(r"[\uE000-\uEFFF]", lambda m: held[ord(m[0]) - 0xE000] if with_reaches else " , ", s)
    return Distances(reach, berth, near[0] if near else None, away, aside, back(True), back(False))


def _left_over(unread: str) -> tuple:
    """(the distances of a sentence that nothing read, in its own words; the sentence without them; the words of those
    that keep away from a thing, as far as it goes): a distance to what the index measures none to, or one with no word
    for which way."""
    out: list = []; away: list = []; region = _names()[1]

    def phrase(m) -> str:
        # "at least 5 miles from a data center" asks for none ("at least 2 miles of highway frontage" is a length)
        if m["to"] and not re.match(_NEARER, m[0]) and (re.match(_NO, m[0]) or not re.match(r"\s+of\b", m["to"])):
            away.append(m[0][:next((x.end() for x in _ONE.finditer(m[0]) if x.start() > m.start("to") - m.start()), 0)])
        before: list = []
        if not m["to"]:                                      # "a creek within 2 miles": what it is to stands first
            before = re.split(r"[,;.:(]|\b(?:and|but|with|or|acres?|ac)\b", m.string[:m.start()])[-1].split()
            before = before[-4 if before[-4:-3] == ["no"] else -3:]
        out.append(" ".join([*before, *m[0].split()]))
        # "within 40 miles of DFW", "30 minutes from Dallas": the region is read, though the distance is not
        near = re.search(rf"\b{region}(?![\w-])(?! count)", m["to"] or "")
        far = "or more" in m[0] or not re.match(rf"{_NEARER}|{_NO}{_FILL}\s+(?:{_FARTHER})", m[0]) and re.match(
            rf"no matter|{_NO}|{_FARTHER}|(?!(?:an?|one|1|half)\b)[\w.]+[ -]?h(?:ou)?rs?\b", m[0])
        return f" , {near[0]} , " if near and not far else " , "
    way = r"(?:north|south)?(?:east|west)?(?<=[ht])"
    word = (rf"\s+(?<![a-z]{{3}}\.\s)(?!{_ON}|{_NO}\b|(?:close|next|prefer\w*|we|i(?!-)|skip|anywhere|{way} of"
            r"|[\d,]+ ?-?(?:acres?|ac|mw|kv))\b)(?:[\w'./-]|,(?=\d))+")
    # (up to a county of its own: "5 miles from i-35 bell county")
    own = (rf"(?!\s+{_names()[0]}(?:{_AND}{_names()[0]})*\s+count(?:y|ies)\b"
           r"(?!\s+(?:line|seat|court|airport|road|park|landfill)))")
    to = (rf"(?P<to>(?:(?:\s+(?:{way}|outside))?\s+(?:of|from|to|off)|\s+outside){word}(?:{own}{word}){{0,5}})")
    ahead = rf"(?:no matter\s+|{_NO}{_FILL}\s+)?(?:(?:{_NEARER}|{_FARTHER}|between)\s*)?"
    left = re.sub(rf"{ahead}(?:{NUM}\s*(?:and|to|-)\s*)?{NUM}\s*\+?\s*-?\s*(?:miles?|mi|feet|foot|ft|yards?|km"
                  rf"|kilomet(?:er|re)s?)\b\.?(?:\s+(?:or more|or less|away|radius))*{to}?", phrase, unread)
    left = re.sub(rf"{ahead}(?:an?\s+)?(?:(?:{NUM}\s*(?:or|to|-)\s*)?{NUM}|(?:a )?half(?: an?)?|an?|{_SMALL})[ -]?"
                  rf"(?:minutes?|mins?|hours?|hrs?)\b\.?"
                  rf"(?:\s+(?:or more|or less|away|drive|commute|ride))*{to}", phrase, left)
    return out, left, [x for x in away if x]


# -- a "no" --
def _denial(t: str, start: int, end: int) -> tuple:
    """(the "no" that stands over the words from start to end, with them, or ""; whether it denies them outright): "no
    rail access" and "not heavily wooded" do; "no need of sewer" and "sewer is not required" only do not ask for it."""
    ahead = t[max(0, start - 100):start]; at = start - len(ahead)
    while t[end - 1:end + 1].isalpha() and end < len(t):     # (a rule may know but the beginning of a word)
        end += 1
    if re.match(_SECOND, t[start:]):                         # "no power plants"
        ahead = re.sub(rf"{_FIRST}+$", "", ahead)
    m, behind = _NO_AHEAD.search(ahead), _NO_AFTER.match(t, end)
    if m:
        only = (re.search(r"\b(?:need|requir|care|matter|necessar)", m["light"] or "") or re.match(_NEEDED, t[end:])
                or re.search(r"\bnot (?:all|every|entirely|fully|completely|totally|wholly|mostly|exclusively|solely"
                             r"|purely|always|necessarily)\b", m[0]))
        return " ".join(t[at + m.start():end].split()), not only
    if behind:
        return " ".join(t[start:behind.end()].split()), False
    # "no feedlot or sewer", "no heavy industrial" ("no prime farmland" is none that is asked for)
    look = re.match(rf"(?!open|pasture|cropland|farmland|timber(?!ed)|woods)(?:{_KINDS['look']})", t[start:])
    m = _NO_LIST.search(ahead) or _NO_FAR.search(ahead + "\uE000")
    if m and look and not _NO_LIST.search(ahead) and not re.search(r"\b(?:not|never|nothing|nowhere|\w+n't)\b", m[0]):
        m = None                                             # ("no trailers flat land" asks for flat land)
    if m and any(w in cities() or w.title() in county_names() for w in m[0].split()):
        # ("not near Waco in an opportunity zone" asks for the zone)
        return "", False
    return (" ".join(t[at + m.start():end].split()), False) if m else ("", False)


def _wary(t: str, start: int, end: int) -> str:
    """The clause that the words from start to end stand in, where it speaks against something in words that no rule
    follows ("wooded tracts are a nightmare to clear"), or ""."""
    part = r"[,;?!]|\.(?!\d)|\b(?:and|but|plus|though|while|because|so)\b"
    a = max((m.end() for m in re.finditer(part, t[:start])), default=0)
    b = re.search(part, t[end:]); clause = t[a:end + b.start() if b else len(t)]
    return " ".join(clause.split()) if re.search(_WARY, clause) else ""


# a line may be broken within a phrase: "within 5 miles / of I-35, no / floodplain"
_OPEN_END = (r"\b(?:no|not|of|from|to|within|in|near|with|without|the|an?|and|or|nor|at|least|most|than|under|over"
             r"|for|on)\s*$")
_GOES_ON = r"(?:of|from|to|and|or|nor|miles?|mi|acres?|ac|county|counties|lines?|access|area)\b"


def _parted(text: str) -> str:
    """The text on one line, its lines, bullets and dashes parted: a pasted list says one requirement to a line."""
    text = re.sub(r"\b(?:deal[ -]?(?:breaker|killer)s?|no[ -]?go(?:'?e?s)?|hard no(?:'?e?s)?|dislikes?|red flags?"
                  r"|disqualifiers?|(?:things|places|stuff) to avoid|not (?:acceptable|ok(?:ay)?|permitted|wanted)"
                  r"|unacceptable|exclusions?|excluded)(?=[ \t]*:)", "avoid", text, flags=re.I)
    # "must not have:" over a list of its own is one line
    text = re.sub(rf"({_NO}[^\n:]*:)[ \t]*\n((?:[ \t]*[-*•·][^\n]+(?:\n|$))+)",
                  lambda m: m[1] + re.sub(r"\s*\n\s*[-*•·]\s*", ", ", m[2].strip(" \t\n-*•·")) + " ; ", text)
    t = re.sub(r"\s*\n\s*(?:[-*•·]+|\d{1,2}[.)])\s+|\s+[•·|]\s+"
               r"|(?<!\bnon)(?<!dallas)\s+-+\s+(?![\d$]|(?:kv|miles?|acres?|year|not?|optional)\b)", " ; ",
               text.strip())
    return re.sub(r"\s*\n\s*", lambda m: " " if re.search(_OPEN_END, t[max(0, m.start() - 9):m.start()])
                  or re.match(_GOES_ON, t[m.end():]) else " ; ", t)


# ways of refusing that every rule reads as "avoid", ahead of the thing: "we've ruled out sewer", "hide homes", "the
# last thing we need is a floodplain"; at the head of a clause alone where the word has other uses
_HEAD = r"(?:(?<=[,;.:!?] )|(?<=please )|(?<=\bjust )|(?<=\balso )|(?<=^ )|(?<=^))"
_WE = r"(?:(?:we|i|they)(?:'ve|'re|'m| have| had| are| am)? (?:already |just |all |now )*)"
_AVOIDS = re.compile(
    rf"(?:{_WE}|{_HEAD})(?:(?:ruled|crossed|counted|tossed|thrown|threw|struck|left|weeded|filtered|screened|cut"
    rf"|written"
    r"|wrote|taken|took) (?:out|off)|(?:excluded|eliminated|dropped|removed|skipped|rejected|avoided|vetoed|nixed"
    r"|scratched|banned|passed (?:on|over)|given up on|gave up on|mov(?:ed|ing) on from|walked away from))(?= [a-z])"
    r"(?! (?:to|at|by|in|on|for|from|and|or|with)\b)(?: of)?"
    r"|\b(?:hard pass on|(?:big|hard|firm|definite|strong|solid|absolute) no (?:on|to|for)"
    r"|(?:the )?(?:very )?last thing (?:we|i|they)(?:'re)? (?:want|need|are looking for|looking for) is"
    r"|last on (?:our|my|the) list(?: is)?|allergic to|refus(?:e|es|ing) to "
    r"(?:consider|buy|look at|touch|accept|take|do|have|own)|refus(?:e|es|ing)(?! to\b)"
    r"|(?:can't|cannot|can not) stand|not (?:loving|feeling|wild about|sold on|a fan of|fans of|fond of|big on)"
    r"|no fans? of|devoid of|void of|steer(?:ing)? clear of|(?:keep|stay)(?:ing)? clear of|hid(?:e|ing)"
    r"|disregard(?:ing)?|delet(?:e|ing)|discard(?:ing)?|bann?(?:ing)?|veto(?:ing)?|nix(?:ing)?|nil"
    r"|(?:skip(?:ping)?|pass(?:ing)?) over|(?:leav(?:e|ing)|tak(?:e|ing)|cross(?:ing)?|strik(?:e|ing)) off"
    r"|(?:count|cross|cut|toss|throw)(?:t?ing)? out|quit (?:sending|showing|giving)(?: me| us)?"
    r"|(?:block|discount|dump|toss|kill|filter|screen)(?:ing)? (?=(?:any|every|all)(?:thing)?\b(?! (?:of|the) )))\b"
    rf"|{_HEAD}(?:strike|striking|cut|lose|losing|kill|toss|ditch|axe)\b"
    rf"(?! (?:to|at|by|in|on|for|from|and|or|with)\b)")
# and with the thing between its words: "take Austin off the list", "keep the floodplain out"
_APART = re.compile(
    r"\b(?:keep|leav|count|filter|screen|weed|toss|throw|cut|rul|tak|cross|strik|scratch|kick)(?:e|t?ing|ed)?"
    r" (?P<x>(?!(?:me|us|it|them|out|off|care|note|on|in|over|advantage)\b)[a-z][\w'-]*(?: [\w'%$.-]+(?<![.])){0,8}?)"
    r" (?:out(?: of (?:it|this|that|the (?:list|search|results|mix|running)))?|off(?: (?:of )?(?:the|my|our)"
    r" (?:list|table|search|map|books|radar))?)(?=\s*(?:$|[,;.!]|(?:and|but|please|because|since|as)\b))")
_IT_HAS = (r"(?:(?:it|there|they|that|the (?:land|tract|property|site|place|parcel))"
           r"(?:'s| is| are| has| have| had|'s got| comes with| sits (?:in|on)| lies (?:in|on)| includes| contains)"
           r"(?: got)?(?: an?| any| even an?)?)")
_NO_DEAL = (r"(?:forget (?:it|about it)|(?:we |i |we'll |i'll |then |just )*pass"
            r"|(?:we|i)(?:'re|'m| are| am) (?:out|gone|not interested)|no(?: thanks?| deal| thank you)?|skip(?: it)?"
            r"|don't (?:bother|send it|show it|want it)|(?:the )?deal(?:'s| is) off"
            r"|it(?:'s| is) (?:out|a no|off|a no go)|(?:we|i|we'll|i'll) walk(?: away)?|not interested)")
_WHERE_IF = re.compile(rf"\bif {_IT_HAS} (?P<x>[a-z][\w' -]*?),? (?:then )?{_NO_DEAL}(?=\s*(?:$|[,;.!]))")
_IF_WHERE = re.compile(rf"\b{_NO_DEAL},? if {_IT_HAS} (?=[a-z])")


def _avoided(t: str) -> str:
    """The sentence with its many ways of refusing a thing said in one: "avoid"."""
    def denied(m) -> bool:                                   # (who says "don't lose the ag exemption" has it)
        return bool(re.search(rf"{_NO}\b(?: \w+)?\s*$", m.string[:m.start()]))
    t = _AVOIDS.sub(lambda m: m[0] if denied(m) else " avoid ", t)
    t = _APART.sub(lambda m: m[0] if denied(m) else f"avoid {m['x']}", t)
    t = _IF_WHERE.sub("avoid ", _WHERE_IF.sub(r"avoid \g<x> ;", t))
    # "no longer want", "no use for"; "unless it has a floodplain" ("not interested unless it has sewer" asks for it)
    t = re.sub(r"\bno (?:longer|use for|way)\b(?! (?:to|around|out|of|than)\b)", "not", t)
    t = re.sub(rf"\bunless {_IT_HAS} ", lambda m: m[0] if re.search(rf"{_NO}\b[^,;.]*,?\s*$", m.string[:m.start()])
               else "avoid ", t)
    t = re.sub(r"\brefus(?:e|es|ing) to (?=(?:be|live|build|go|move|stay|settle|locate|sit|end up)\b)", "won't ", t)
    # "nothing that isn't in Bell County", "no land that does not have sewer", "don't want anything that isn't flat"
    t = re.sub(r"\b(?:that|which) (?:does not|doesn't|do not|don't) (?:have|include|offer|come with)\b", "without", t)
    t = re.sub(r"(?: (?:that|which))?(?: is not| isn't| are not| aren't|'s not) (?:in|inside|within)\b(?! \d)",
               lambda m: " outside" if re.search(rf"{_NO}{_SAID}$", m.string[:m.start()]) else m[0], t)
    t = re.sub(rf"\b{_NO}{_SAID} (?:that|which)(?: is not| isn't| are not| aren't|'s not) (?=[a-z])", " ", t)
    # "land that floods", "that goes under water when it rains"
    t = re.sub(r"\bthat (?:ever |often |sometimes )?(?:floods?|(?:goes|gets|is) under ?water)\b(?: when it rains)?",
               "in the floodplain", t)
    t = re.sub(rf"(?<!not )(?<!nothing )(?<!never )(?<!n't )(?<!n't be )(?<!not be )\btoo "
               rf"(?:close to|near(?: to)?)\b",
               "not near", t)
    t = re.sub(r"\b(?:(?:do not|don't|never|not|no need to|no point in|please don't) "
               r"(?:bother(?:ing)?|waste|wasting|fool(?:ing)?|mess(?:ing)?)"
               r"(?: (?:me|us|my|our|your|any|the|time|energy|gas|sending|showing|giving|bringing|calling|emailing"
               r"|looking|with|on|about|at|around))*)\b(?= [a-z])", "avoid", t)
    # "outside Bell County" and "under 20 acres" that are refused are asked for
    verbs = (r"avoid(?:ing)?|exclud(?:e|ing)|skip(?:ping)?|omit(?:ting)?|remov(?:e|ing)|eliminat(?:e|ing)"
             r"|reject(?:ing)?")
    t = re.sub(rf"\b({verbs}|drop(?:ping)?|ignor(?:e|ing)|(?:rul|leav|weed|filter|screen)(?:e|ing)? out) "
               rf"(?:all|every|each)"
               r"(?: of)?(?: the)? (?=[a-z])", r"\1 ", t)
    return re.sub(r"  +", " ", t)


_ANY = (r"(?:(?:anything|anywhere|any(?: other)? (?:tracts?|parcels?|sites?|land|property|properties|lots?|places?"
        r"|acreage|listings?|locations?|areas?|deals?))|an? (?:tract|parcel|site|property|place|location|listing))")
_WHOLE = re.compile(
    r"\b(?:avoid(?:ing)?|exclud(?:e|ing)|skip(?:ping)?|omit(?:ting)?|reject(?:ing)?|remov(?:e|ing)|eliminat(?:e|ing)"
    r"|drop(?:ping)?|(?:leav|rul|filter|screen|weed|keep)(?:e|ing)? out)\b(?P<of>(?:[^.;:]|\.(?=\d))*?)"
    rf"(?:\s*,\s*(?:(?:and|or|nor)\s+)?|\s+(?:and|or|nor)\s+)(?={_ANY}\s+(?!(?:like|else|similar)\b)[a-z\d<>$]"
    r"(?![^,;.]*\b(?:(?:is|are|'s|would be) (?:fine|ok|okay|good|great|welcome|acceptable|preferred|perfect|ideal"
    r"|a plus|best)|works?|will do|suits?)\b))")
_NOR_ANY = re.compile(
    rf"(?P<no>{_NO}\b(?!\s+(?:mind|care|need|matter|required|(?:have|need) to|exclude|avoid|skip|rule|omit)\b))"
    rf"(?P<of>[^.;:,]*?)\s+(?:or|nor)\s+(?={_ANY}\s+(?!(?:like|else|similar|of that|close to that)\b)[a-z\d<>$])")


def _of_each(t: str) -> str:
    """The sentence with a "no" said of each "anything" behind it: "reject tracts with wetlands, anything in Bell County
    and any site within a mile of a rail line"."""
    for pattern in (_WHOLE, _NOR_ANY):
        at = 0
        while m := pattern.search(t, at):
            if re.search(rf"{_NO}\b(?: \w+)?\s*$", t[:m.start()]) and pattern is _WHOLE:
                at = m.end(); continue                       # ("don't exclude homes or anything near a highway")
            said = (m["no"] if pattern is _NOR_ANY else "avoid") + re.sub(r"\s*,\s*(?=[^,]*$)", " or ", m["of"])
            t = f"{t[:m.start()]}{said} ; avoid {t[m.end():]}"; at = m.start() + len(said) + 3
    return t


def _listed(t: str) -> str:
    """The sentence with a "no" that has a colon said of its whole list: "avoid: floodplain, wetlands, homes"."""
    t = re.sub(r"\bexcluded(?=\s*:)", "avoid", t)
    # "utilities like water service or fiber"
    t = re.sub(r"\b(?:utilities|services|amenities|things|features|infrastructure|hazards|constraints|encumbrances"
               rf"|issues|stuff|items),? (?:like|such as|including) (?=(?:the |an? )?{_ITEM})", "", t)
    plot = r"(?:other )?(?:tracts?|parcels?|sites?|land|property|properties|lots?|places?|acreage|listings?)"
    t = re.sub(rf"(\b(?:and|or|nor)\s+)(?:anything|anywhere|any(?: {plot}))(?:\s+(?:that|which|is|are|has|have|having"
               r"|already|currently|with|carrying|containing|holding|under|crossed by|subject to"
               r"|covered (?:in|by|with)"
               rf"|full of))*\s+(?:an?\s+)?(?={_ITEM})", r"\1", t)
    t = re.sub(rf"({_ITEMS})\s*:\s*(?:none|no)(?=\s*(?:$|[,;.]))", r"no \1", t)      # "floodplain: none"
    return re.sub(rf"((?:{_NO}{_SAID}(?:\s+(?:need|require|use|like|care (?:about|for)))?|\bno need for"
                  r"|\bnot (?:required|needed|wanted|necessary|allowed)))\s*:\s*"
                  rf"((?:[^.;:]|\.\d|;(?=\s*(?:and |or )?(?:{_ANY}\b|{_ITEM})))+)", lambda m: m[1] + " "
                  + re.sub(r"\s*[,;]\s*(?:(?:and|or)\s+)?|\s+and\s+", " or ", m[2]), t)


@functools.lru_cache(maxsize=1)
def _phrases() -> tuple:
    """The patterns of _shared(): a "no" with what it is said of, each kind of phrase that may follow it, and what joins
    two of them."""
    county, region, city = _names()
    place = rf"(?:(?:the |greater )*{region}\b(?! count)(?: (?:area|region|basin))?|{county} count(?:y|ies)\b)"
    kinds = {
        "far": rf"(?:{_NEARER}|{_FARTHER})\s*{NUM}\s*(?:miles?|mi)\b\.?(?: away)? (?:of|from|to) "
               rf"(?:(?:the|an?|any) )*(?:{_LIST}|{city}\b(?! count))",
        "much": rf"(?:(?:slopes?|grades?|prices?|priced|listed) )?(?:{MOST}|{LEAST})\s*(?:\$\s*{NUM}\s*"
                rf"(?:million|thousand|mil|mm?|k)?|{NUM}\s*(?:-?\s*acres?|-?\s*ac|%|million|thousand|mil|k)(?![\w-])"
                rf"|{NUM}(?=\s*(?:$|[,;.)])))"
                r"(?:\s*(?:an|per|/) ?(?:acre|ac)\b)?(?:\s+(?:slopes?|grades?|in size)\b)?",
        "where": rf"(?:(?:in|inside|within|outside(?: of)?|near|around|out of) (?:the )?)?"
                 rf"(?:{county}{_PLACES})*{place}(?:{_PLACES}(?:{place}|{county}\b(?! count)))*",
        "by": rf"(?:near|close to|next to|along|beside|by|on) (?:(?:the|an?|any) )*{_THING}",
        "what": rf"(?:(?:with|having|has|have|that has|that have|touching|crossed by|outside(?: of)?"
                rf"|over)\s+)?{_ITEM}"}
    noun = (r"(?:(?:anything|any(?: (?:land|tracts?|sites?|parcels?|place))?|anywhere|something|land|tracts?|sites?"
            r"|parcels?|places?|stuff|one|ones)\s+(?:(?:that|which)(?: is| are)?\s+)?(?:located |listed |priced )?)")
    return (re.compile(rf"(?:{_MUST}{_NO}(?!\s+(?:only|just|more|less|fewer|later|longer)\b)|\bhate\b)\b"
                       r"(?:\s+(?!(?:in|with|on|at|of|for)\b(?! (?:any|land|tracts?|sites?|parcels?|something"
                       r"|places?)))"
                       rf"(?:{_SAYS}))*\s+(?=[a-z$\d<])"),
            [(k, re.compile(v)) for k, v in kinds.items()],
            re.compile(rf"(?P<or>\s*,?\s+(?:or|nor)\s+{noun}?)|(?P<and>\s*,?\s+and\s+{noun})"
                       rf"|(?P<comma>\s*,\s*{noun}?)"))


def _shared(t: str) -> str:
    """The sentence with a "no" that is said of a list of unlike things said of each: "nothing outside Bell County or
    under 20 acres" is nothing outside it and nothing under 20 acres. (A list of like ones is read as it stands, and
    behind "no homes, in Bell County or in Falls County" the "or" joins two wishes.)"""
    lead, kinds, joined = _phrases(); at = 0

    def phrase(at: int) -> tuple:
        return next(((k, m.end()) for k, p in kinds if (m := p.match(t, at))), ("", at))
    while m := lead.search(t, at):
        kind, end = phrase(m.end()); found = [(kind, m.end(), end)]; joins: list = []
        whole = re.match(r"\s*(?:avoid|exclud|skip|omit|hate)", m[0])
        while found[-1][0] and (j := joined.match(t, found[-1][2])):
            kind, end = phrase(j.end())
            if not kind or j["and"] and not whole:
                break
            joins.append(j.lastgroup); found.append((kind, j.end(), end))
        while joins and joins[-1] == "comma":
            joins.pop(); found.pop()
        at = m.end()
        said = [k for k, _, _ in found]
        if not joins or set(said) == {"what"}:
            continue
        if "comma" in joins:                                 # "no homes, on a highway or on sewer": two wishes
            of = [{k} | set(re.findall(rf"^(?:{_WHERE}|with|around|by|along|out of"
                                       rf"|close to)\b", t[a:b])) for k, a, b in found]
            of[-1] |= {"by", "far"} if of[-1] == {"what"} else set()
            if of[-1] & of[-2] and not of[0] & of[-2] and not _NOBODY.search(t, found[-2][1], found[-1][2]):
                continue
        def said_as(kind: str, words: str) -> str:           # (its counties by "or", which a comma would leave open)
            return re.sub(r"\s*,\s*(?:(?:and|or|nor)\s+)?|\s+and\s+", " or ", words) if kind == "where" else words
        out = t[m.start():m.end()] + said_as(said[0], t[m.end():found[0][2]])
        for (_, a, b), (kind, c, d) in zip(found, found[1:]):
            said_of = "nothing" if kind != "what" or re.match(rf"(?:with|ha[sv]\w*|that|touching|crossed|outside|over"
                                                              rf"|{_WHERE})\b",
                                                              t[c:d]) else "no"
            if kind == "where" and not re.match(r"(?:in|inside|within|outside|near|around|out)\b", t[c:d]):
                said_of = "not in"
            unit = (re.search(r"\s*(?:-?acres?|ac|%)$", t[a:b])
                    if re.search(r"\d$", t[c:d]) and "$" not in t[c:d] else None)
            # ("not under 100 acres or over 500")
            out += f" ; {said_of} {said_as(kind, t[c:d])}{unit[0] if unit else ''}"
        end = found[-1][2]; t = t[:m.start()] + out + " ;" * bool(t[end:].strip()) + t[end:]; at = m.start() + len(out)
    return t


def _dollars(t: str) -> str:
    """The sentence with a price that lacks its sign said with one: "under 500k", "can't pay more than 400,000"."""
    said = r"\b(?:spend(?:ing)?|pay(?:ing)?|budget|price[ds]?|costs?|offer(?:ing)?|asking|cap)\b"
    cue = rf"(?:{MOST}|{LEAST}|{said}(?:\s+(?:is|are|of|at|for|max))*:?)\s*"
    unit = (r"(?!\s*-?\s*(?:k|mm?|v|w|%|acres?|ac|sf|sq\w*|square|feet|foot|ft|people|residents|gal\w*|afy?|mw|kw|kv"
            r"|volts?|cars|vehicles|vpd|aadt|miles?|mi|lots?|homes|units|jobs|years?|of|from|away|radius)\b)")

    def money(m) -> str:
        around = m.string[max(0, m.start() - 30):m.end() + 25]
        return m[0] if re.search(r"population|people|residents|traffic|vehicles|\bcount\b|capacity|jobs|gallons"
                                 r"|\bsf\b",
                                 around) else m[0] + "$"
    # "600k max", "6k/ac", "1.2m budget", "for 400k", "40 acres, 400k"
    k = r"(?<![\w.,$/-])(\d{1,4}(?:\.\d+)? ?k|\d{1,2}(?:\.\d+)? ?mm?)"
    of = r"(?:max(?:imum)?|or (?:less|under|below)|tops|budget|ceiling|limit|cap|total|all in|cash|asking)\b"
    t = re.sub(rf"{k}(?= ?(?:/ ?|per |an )(?:ac|acre)\b|\s+{of}(?! rate))", r"$\1", t)
    t = re.sub(r"(?:(?<=[,;] )|(?<=\bfor )|(?<=\bacres )|(?<=\bac )|(?<=would )|(?<=does ))(\d{2,3}k)"
               r"(?=\s*(?:$|[,;.]|buy\b|get\b))", r"$\1", t)
    t = re.sub(rf"(\$\s?{NUM}\s*(?:k|mm?|mil(?:lion)?|thousand)?(?:\s*(?:/ ?|per |an )(?:acre|ac)\b)?)"
               r" (?:ceiling|cap|limit)\b(?! rate)", r"at most \1", t)
    t = re.sub(r"\b(?:tops?|max(?:es)?|caps?) out at\b|\bcapped at\b", "at most", t)
    t = re.sub(rf"\b(?:price|cost)s? (?:per|an) acre:? (?:is |of )?({MOST}) ?\$?({NUM} ?k?)\b", r"\1 $\2 per acre", t)
    t = re.sub(rf"\b(?:about |around |roughly )?\$?({NUM}\s*(?:k|mm?|mil(?:lion)?|thousand)?(?: dollars)?) "
               r"(?:saved(?: up)?|to spend|to work with|in cash|in hand|set aside)\b", r"at most \1 ,", t)
    t = re.sub(rf"\b(?:can|could|will|would|to) (?:only )?(?:spend|pay|afford|go)(?: up)?(?: to)?(?: about| around)? "
               rf"(?=\$?{NUM}\s*(?:k|mm?|mil(?:lion)?|thousand)\b)", " at most ", t)
    # "5k dollars an acre", "750 thousand bucks"
    t = re.sub(r"\$?\s?(?<![\d,.])(\d[\d,.]*\s*(?:(?:k|mm?|mil(?:lion)?|thousand)\b)?)\s*(?:dollars?|bucks|usd)\b",
               r" $\1", t)
    t = re.sub(r"\$?\s?(?<![\d,.])(\d+(?:\.\d+)?)\s*thousand(?=\s*(?:/|per|an)\s*(?:acre|ac)\b)",
               lambda m: f" ${float(m[1]) * 1000:.0f}", t)
    t = re.sub(rf"{cue}(?=\d[\d,.]*\s*(?:k|mm?|thousand)\b{unit})", money, t)
    return re.sub(rf"{cue}(?=(?:\d{{3}},?\d{{3}}|\d{{1,3}}(?:,?\d{{3}}){{2,3}})(?![\d,.]*\d){unit})", money, t)


def _plainly(t: str) -> str:
    """The sentence with its amounts said plainly: "no less than 300 acres" is at least 300, "not over $5 million" at
    most five, "no slope over 5%" a slope of at most 5%, "about 300" is 300; and a comparison goes ahead of its number:
    "20% or less tree cover", "max slope 5%", "10 miles from Waco or more"."""
    t = re.sub(r"(?:\b(?:about|around|approximately|approx\.?|roughly|nearly|some|say|another|a good)\b,?\s*|~\s*)"
               r"(?=\$?\d)", "", re.sub(r",? \(say\)|, say,(?= \d)", "", t))
    size = (rf"(?<!than )(?<!over )(?<!under )(?<!least )(?<!most )"
            rf"(\$?{NUM}\s*(?:-?(?:acres?|ac)|k|mm?|mil(?:lion)?)\b)")
    be = (r"\s*(?:,|is|are|being|would be|=|as)\s+(?:(?:about|really|probably)\s+)?(?:(?:the|our|my|an?)\s+)?"
          r"(?:(?:absolute|very|hard) )?")
    t = re.sub(rf"{size}{be}(?:ceiling|cap|upper (?:limit|end)|limit|most|biggest|largest|top end|top)\b"
               r"(?: (?:we|i) (?:can|could|would|want to|will)(?: (?:do|go|handle|take|pay|spend|manage|afford))?)?",
               r"at most \1 ", t)
    t = re.sub(rf"{size}{be}(?:floor|least|smallest|bottom end|bottom)\b"
               r"(?: (?:we|i) (?:can|could|would|want to|will)(?: (?:do|go|handle|take|use))?)?", r"at least \1 ", t)
    t = re.sub(r"\b(?:the |our |my )?(ceiling|cap|top end|floor|bottom end)(?:'s| is| of| at|:)+ (?=\$?\d)",
               lambda m: "at least " if m[1] in ("floor", "bottom end") else "at most ", t)
    t = re.sub(r"\b(?:no|without|avoid) (?:(?:any|much|heavy|dense|thick) )?(?:trees?|tree cover|canopy|woods)"
               rf"(?: cover)? (?:{LEAST})\s*{NUM}\s*%", r"at most \1% tree cover", t)
    t = _dollars(t); mi = r"\s*(?:miles?|mi)\b\.?"
    t = re.sub(rf"\b((?:{_NEARER}|{_FARTHER})\s*{NUM}{mi}) (?={_names()[2]}\b(?! count))", r"\1 of ", t)
    t = re.sub(rf"({mi}) (?:out of|outside(?: of)?) (?={_names()[2]}\b)", r"\1 from ", t)

    def own(m) -> str:                                       # "within 30 miles of Lubbock but not within 5"
        return m[0] if number(m["m"]) >= number(m["n"]) else f"{m['a']} , at least {m['m']} miles from {m['city']}"
    t = re.sub(rf"(?P<a>\b(?:within|inside(?: of)?|{MOST})\s*(?P<n>\d+(?:\.\d+)?){mi}(?: away)?\s+(?:of|from)\s+"
               rf"(?:downtown\s+)?(?P<city>{_names()[2]})\b(?:,? (?:texas|tx)\b\.?)?),?\s+"
               rf"(?:(?:but|and|yet|though|just)"
               r"\s+)+(?:be\s+)?(?:(?:not|no|never)\s+(?:be\s+)?"
               r"(?:within|inside(?: of)?|(?:closer|nearer|less)(?: in)? than|under)|at least|outside(?: of)?|beyond"
               r"|(?:more|farther|further)(?: out)? than)\s+"
               rf"(?P<m>\d+(?:\.\d+)?)(?:{mi})?(?:\s+(?:away|out))?"
               r"(?:\s+(?:from|of|to)\s+(?:it|there|that|town|the city|downtown))?"
               r"(?=\s*(?:$|[,;.)](?!\d)|(?:and|but|with|or|in)\b))", own, t)
    # "300 +/- acres", "300ish acres", "300 wooded acres"; "5 million dollars", "under 5 million"
    t = re.sub(r"(?<=\d)\s*(?:\+ ?/ ?-|±|-?ish\b|plus or minus\b)(?=\s*-?\s*ac)|(?:\+ ?/ ?-|±)\s*(?=\d)", "", t)
    t = re.sub(rf"\b{NUM}((?:\s+(?:{_GROUND})){{1,3}})\s+(acres?)\b", r"\1 \3\2", t)
    t = re.sub(rf"(?<![$\d.,]){NUM}\s*(million|mil|thousand|k)?\s+dollars?\b|(?<![$\d.,]){NUM}\s*(million|mil)\b"
               r"(?!\s*(?:gal|acre|sq|cubic|people|residents|\$))",
               lambda m: m[0] if re.search(r"\$[\d.,]+\s*(?:-|to|and|or)\s*$", m.string[:m.start()]) else
               f"${m[1] or m[3]} {m[2] or m[4] or ''}", t)
    # at least that: "stay 30 miles away from Austin", "a buffer of 2 miles from a highway", "a 2 mile buffer from it"
    t = re.sub(r"\b(?:(?:stay|keep|remain)(?: it| us| me)?|(?:an? )?(?:buffer|setback) of)(?: at least)? "
               rf"(?={NUM}\s*(?:miles?|mi|feet|foot|ft)\b)", "at least ", t)
    t = re.sub(rf"\b(?:an? )?{NUM}[- ](miles?|mi|feet|foot|ft)[- ](?:buffer|setback) "
               rf"(?=from\b)", r"at least \1 \2 ", t)
    no = rf"(?<!\bor ){_MUST}{_NO}\b{_SAID_OF}\s+"
    either = rf"(?:{MOST}|{LEAST})\s*"
    # (a distance keeps its "no": it is read, or told, as it stands)
    figure = rf"\s*(?=\$?\d)(?!\d-d-|{NUM}\s*-?\s*(?:miles?|mi|feet|foot|ft|hours?|minutes?|mins?|year)\b)"
    of = (r"(?:(?P<of>(?:slopes?|grades?|flood(?:[ -]?(?:plains?|zones?))?|tree cover|canopy)\s+)"
          r"(?=[^\d$]+[\d.]+\s*%))?")
    # (the "no" is for both)
    t = re.sub(rf"({no}{either}{NUM}(?:\s*acres?)?),?\s+or\s+(?={either}\$?\d)", r"\1 nor ", t)
    t = re.sub(rf"{no}steeper than (?:an? )?(?={NUM}\s*%)", "slope at most ", t)
    for less, more in ((rf"{MOST}|(?:less|fewer|smaller|lower)", "least"),
                       (rf"{LEAST}|(?:more|larger|bigger|greater|higher|steeper)(?: than)?|(?:to )?exceed", "most")):
        t = re.sub(rf"{no}{of}(?:{less}){figure}", rf"\g<of>at {more} ", t)
    # "at least 300 acres but no more than 600", "at least 5 but no more than 30 miles from Austin"
    t = re.sub(rf"({NUM}\s*-?acres?,? (?:and|but) {either}{NUM})(?=\s*(?:$|[,;.](?!\d)))", r"\1 acres", t)
    t = re.sub(rf"(?:{LEAST}|(?:farther|further) than|no[tr]? (?:closer|nearer|less)"
               rf" than)\s*{NUM}(?:\s*(?:miles?|mi))?,? "
               rf"(?:and|but|nor) (?:{MOST}|within|(?:closer|nearer) than|(?:no[tr]? )?(?:more|farther"
               rf"|further) than)\s*"
               rf"{NUM}(?=\s*(?:miles?|mi)\b)", r"between \1 and \2", t)
    t = re.sub(rf"\b(?:within )?({NUM}\s*(?:miles?|mi)\b\.?(?: away)?) (?:from|of) ([a-z.'-]+(?: [a-z.'-]+){{0,2}}?)"
               r" (?:is|are|would be) too (?:close|near)\b", r"at least \1 from \3", t)
    share, tree = rf"{NUM}\s*%(?:\s+(?:tree cover|canopy|trees|wooded|slope|grade))?", r"tree cover|canopy|wooded"
    t = re.sub(rf"({MOST}\s*{NUM})(?:\s*acres?)?,? (?:(?:and|but) )?({LEAST}\s*{NUM})(?=\s*-?acres?\b)", r"\3 and \1",
               t)
    t = re.sub(rf"({share}|{NUM}(?= or (?:less|fewer) acres)|{NUM} years){OR_LESS}", r"at most \1", t)
    t = re.sub(rf"({share}|{NUM}(?=(?: or more| plus) acres))\s*(?:\+|(?:or (?:more|greater|better|higher)"
               rf"|and up(?! to)"
               r"|plus|min(?:imum)?)\b)(?!\s*\$?\d)", r"at least \1", t)
    t = re.sub(r"\b(max|min)(?:imum)?\.? (?:(?:tract|lot|parcel|land|purchase|asking|assessed|total) )?"
               r"(?:size|acreage"
               rf"|price|budget|value|(slopes?|grades?|flood(?:plain| zone)?|{tree}))(?: of| is|:)? "
               r"(?=\$\d|[\d,.]+\s*(?:%|-?ac))", lambda m: f"{m[2] or ''} at {'most' if m[1] == 'max' else 'least'} ",
               t)
    t = re.sub(rf"\b({NUM}\s*(?:miles?|mi)\b\.?(?: away)? from [a-z.'-]+(?: [a-z.'-]+){{0,2}}?)\s*,?\s*\(?"
               rf"(?:or (?:more"
               r"|farther|further|greater|over|beyond|better)(?: out| away)?|at (?:an? |the )?(?:least|min(?:imum)?)"
               r"|min(?:imum)?|and (?:up|over|beyond|farther|further|no closer)|no closer|\+|plus)\)?"
               r"(?=\s*(?:$|[,;.]|and\b|but\b))",
               r"at least \1", t)
    t = re.sub(rf"\b(?:acreage|(?:tract |lot |parcel )?size)(?: (?:of|is|:))? ((?:{MOST}|{LEAST})\s*{NUM})"
               rf"(?=\s*(?:$|[,;.](?!\d)|(?:and|but|in|near|with|within|outside|on)\b))", r"\1 acres", t)
    # a slope's figure is closed, so that "slope under 5% outside the floodplain" is no share of the floodplain
    return re.sub(rf"((?:slopes?|grades?|scor(?:es?|ed|ing)|rated) (?:of |is )?{either}{NUM}\s*%?)(?!\d|\s*-?acres?\b"
                  rf"|\s*{_ITS})", r"\1 ;", t)


# -- a refusal behind its thing --
_BE = (r"(?:(?:is|are|was|were|(?:would|will|should|must|can|could|may|has to|have to|needs? to|ought to)"
       r"(?: also)? be|to be|(?:has|have) (?:been|become|gotten|got|grown)|gets?|got|becomes?|became)\s+)")
_STOPS = r"(?=\s*(?:$|[,;.:!?)]|\b(?:and|but|or|so|because|since|as|with|plus|unless|where|while)\b))"
_FOR_US = (r"(?:\s+(?:(?:for|to|with) (?:us|me|this(?: \w+)?|our \w+)|by (?:us|me|(?:our|my) \w+|the (?:bank|lender"
           r"|client|buyer|board|committee|underwriters?|investors?|partners?))))?")
# outright, which is said as well with a "no" ahead: "floodplain is a deal breaker", "Travis County won't work"
_OUTRIGHT = (r"(?:\s*[,:;?!.-]\s*(?:no(?!\. ?\d)(?: thanks?(?: you)?| way|[- ]go| interest| sir| ma'am)?|nope|nah"
             r"|pass|none|forget it|not interested|(?:skip|drop|remove|exclude|delete|avoid|nix|scratch) "
             r"(?:it|that|them|those)|(?:it|that|this|they|those|these)(?:'s| is| are| would be| will be) (?:an? )?"
             r"(?:hard |big |flat |total )?(?:no(?:[- ]?go)?|pass|out|too [a-z]+|deal[ -]?breakers?|problem"
             r"|not (?:happening|for (?:us|me)|going to work|an option|ideal|acceptable|what (?:we|i) want))"
             r"|not (?:for (?:us|me)|happening|going to work|an option|a chance|(?:my|our) thing|ideal|acceptable)"
             r"|never again|hard pass|no go|too (?:expensive|far|crowded|pricey|busy|wet|steep|rocky|risky|noisy"
             r"|loud)|(?:we |i )?(?:can't|cannot|won't|will not) (?:have|do|use|live with|deal with|work with|stand) "
             r"(?:it|that|them|those|any)|(?:take|leave|cross|strike|rule|cut|keep|count) (?:it|that|them|those) "
             r"(?:off|out)(?: of it| the list)?|(?:(?:we|i) )?(?:don't|do not|won't|never) "
             r"(?:want|like|take|touch|buy)(?: (?:it|that|one|any|them|those|there))?)(?=\s*(?:$|[,;.!]))"
             rf"|(?:\s+(?:{_SURE}|nearby|next door|close by|around(?: it)?|in the area|on[- ]?site"
             r"|on (?:the (?:property|land|tract|site|parcel)|it|them)|next to it|for us|just))*"
             rf"\s+(?:{_BE}(?:(?:{_SURE}|just|way|far|much|always|a (?:bit"
             r"|little))\s+)*(?:out(?: of (?:the question|(?:our |my |the )?(?:range|reach|budget|area)))?"
             r"|off (?:the (?:table|list)|limits)|(?:an? )?(?:absolute |hard |definite |firm |flat |total |big )?"
             r"(?:no(?:[- ]?go)?|pass|deal[ -]?(?:breaker|killer)s?|non-?starters?)|no good|unacceptable|unworkable"
             r"|avoided|excluded|skipped|left out|ruled out|prohibited|disqualif(?:ied|ying)|rejected|refused"
             r"|declined|denied|turned down|thrown out|tossed(?: out)?|nixed|vetoed|crossed off|scratched"
             r"|not (?:an option|acceptable|allowed|ok(?:ay)?|good enough|workable)|too [a-z]+"
             r"|(?:more|less|bigger|larger|smaller|farther|further|closer|higher|steeper) than (?:we|i)"
             r"(?:'d| would)? (?:can|could|want|need|care|like|do)"
             r"(?: (?:to|for|use|handle|afford|do|take|manage|pay|spend|go|be|buy))*)"
             r"|(?:won't|will not|wouldn't|would not|doesn't|does not|don't|do not|can't|cannot"
             r"|(?:isn't|aren't|is not|are not) going to) (?:work|do|fly|fit|cut it)"
             r"|(?:kills?|ruins?|breaks?) (?:the|a|any|our|it)\b(?: deals?)?|rules? (?:it|them|a (?:site|tract)) out"
             rf"|disqualif(?:y|ies) (?:it|them|a (?:site|tract))|(?:(?:is|are) )?not welcome|need(?:n't| not) apply"
             r"|(?:= ?)(?:an? )?(?:instant |hard |big |absolute |automatic )?"
             r"(?:no(?:[- ]?go)?|pass|out|bad|nope|skip|reject\w*|(?:deal[ -]?|deal)(?:breaker|killer)s?"
             r"|non-?starters?|disqualif\w+|x)|and (?:we|i)(?:'re|'m|'ll| are| am)? "
             r"(?:walk(?: away)?|out|gone|pass|done)"
             rf"){_FOR_US}{_STOPS})")
# or so that it is only not asked for: "rail access is not something we need", "sewer we can live without"
_VERB = (r"(?:not(?=(?:\s+[a-z'-]+){0,3}\s+(?:needed|required|necessary|wanted|important|essential|critical|relevant"
         r"|mandatory|for us|of interest|a must|an option)\b)|unnecessary|unneeded|unimportant|irrelevant|optional"
         r"|is|are|was|were|would|will|may|might|can|could|should|must|does|do|did|has|have|had|cannot|\w+n't|hardly"
         r"|barely|scarcely|never|we|i|they|us|you|nobody|no one|adds?|brings?|gives?|means?|makes?|offers?)")
_AGAINST = re.compile(
    r"\b(?:not|never|no|none|nothing|nobody|nowhere|without|hardly|barely|scarcely|rarely|seldom|\w+n't|cannot"
    r"|out(?=\s*(?:$|of\b))|off|too(?= [a-z])|avoid\w*|exclud\w*|skip\w*"
    r"|un(?:acceptable|necessary|needed|important|desirable|wanted|workable)|irrelevant|worthless|useless|pointless"
    r"|optional|wait|problems?|trouble|kills?|ruins?|hate|dislike|less|wasted?|secondary|last)\b")
_FOR_IT = re.compile(r"\b(?:great|good|best|better|ideal|perfect|prefer\w*|target\w*|focus|first|top|want\w*|lov\w+"
                     r"|lik\w+|fine|ok(?:ay)?|nice|interest\w*|key|must|main|primary|home|where|priority|choice"
                     r"|favou?rite|area|market|open|fair|welcome|includ\w+|needed|required|worth|acceptable)\b")
# words that speak against something, whatever the rest of the clause says
_WARY = (r"\b(?:refus(?:e|es|ed|ing)|reject(?:s|ed|ing)?|despis\w+|detest\w*|loath\w*|terrible|awful|horrible"
         r"|nightmares?|headaches?|worst|wary|leery|scared|afraid|(?:tired|sick) of|fed up|enough of|bann?(?:ed|ing|s)?"
         r"|forbid\w*|forbidden|unwanted|unwelcome|undesirable|unsuitable|useless|pointless|worthless|overrated"
         r"|overpriced|overkill|ruin(?:s|ed)?|spoils?|deal[ -]?(?:breaker|killer)s?|non-?starters?|no-?go(?:es|s)?"
         r"|regret(?:s|ted)?|mistake|lost interest|opposed|unacceptable|unworkable|unbearable|disqualif(?:y|ies|ied)"
         r"|dread(?:s|ed)?|burden|eyesores?|dealbreakers?|(?:turn|put)(?:s|ed|ting)? (?:us |me |people )?off|scares?"
         r"|worr(?:y|ies|ied|ying)|concern(?:s|ed|ing)? (?:me|us)|bothers? (?:me|us)|annoy\w*|stink\w*|sucks?|gross"
         r"|hassles?|wast(?:e|es|ed|ing) (?:of|our|my|time|money)|boring|dull|saturated|played out)\b")
_AFTER_ALL = re.compile(r"\b(?:not|never|\w+n't)\s+(?:\w+\s+){0,3}(?:optional|negotiable|debatable|up for|enough"
                        r"|have to|need to|missed|skipped|forgotten|overlooked|compromise)\b")
# (what a list of words behind a "no", or ahead of one, may not hold: a wish of its own, or a thing that a rule knows)
_KNOWN = rf"(?:{_THING}|(?:{'|'.join(_KINDS.values())}))"
_OWN_WISH = (rf"(?:(?:and|but|or|nor|without|plus|unless|because|since|so|while|between)\b|{_WITH}|{_NO}\b"
             rf"|(?!building (?:in|near|at|around|on|anything|here|there)\b){_KNOWN})")


@functools.lru_cache(maxsize=1)
def _behind() -> tuple:
    """The patterns of _against(): the subjects of an outright refusal, each with what it is said as; and those of the
    others."""
    county, region, city = _names()
    one = (rf"(?:(?:the |greater )*{region}\b(?! count)(?: (?:area|region|basin|metro(?:plex)?)\b)*"
           rf"|{county} count(?:y|ies)\b|{_plain()}(?= (?:is|are|isn't|aren't|was|has|won't|doesn't|can't)\b))")
    places = rf"(?:{county}(?:,\s*{county})*,? (?:and|or) )?{one}(?:(?:,\s*{one})*,? (?:and|or) {one})?"
    lead = (r"(?:(?:anything|something|everything|land|tracts?|sites?|parcels?|property|properties|deals?|acreage"
            r"|prices?|living|being|to be)\s+)*")
    amount = (rf"(?:(?:slopes?|grades?|floodplain)\s+)?(?:{MOST}|{LEAST})\s*\$?{NUM}\s*(?:%|-?\s*acres?\b|-?\s*ac\b"
              r"|(?:million|thousand|mil|m|k)\b)?(?:\s+(?:(?:in )?(?:the )?flood\w*|slopes?|grades?|tree cover))?")
    far = rf"(?:{_NEARER}|{_FARTHER})\s*{NUM}\s*(?:miles?|mi)\b\.?(?: away)?"
    said = [(rf"\b{lead}(?P<x>{far} (?:of|from|to) (?:(?:the|an?|any) )*(?:{_LIST}|{city}\b(?: county)?"
             r"|[a-z][a-z'-]*(?: [a-z'-]+){0,2}?))", "not"),
            (rf"(?P<x>{_LIST}(?: (?:is|are|lies?|that))* {far})", "no"), (rf"\b{lead}(?P<x>{amount})", "nothing"),
            (rf"\b{lead}(?:(?:in|near|around|inside|within) )?(?P<x>{places})", "not in")]
    word = rf"(?:\s+(?!{_OWN_WISH})[a-z][\w'-]*)"
    rest = (rf"(?:\s+(?!(?:and|but|or|nor|with|plus|unless|because|since|so|while)\b|without\b(?!\s*(?:$|[,;.]))"
            rf"|{_KNOWN}|{county}(?:{_AND}{county})* count(?:y|ies)\b)"
            r"[a-z][\w'-]*)")
    known = rf"(?:{_ITEM}|{_THING}|{places}|{city}\b|{NUM}\s*(?:%|-?\s*acres?\b|(?:miles?|mi)\b))"
    return ([(re.compile(rf"{x}{_OUTRIGHT}"), no) for x, no in said],
            re.compile(rf"(?P<x>{_ITEMS})(?P<out>(?: (?:land|ground|tracts?|sites?|parcels?|property))?{_OUTRIGHT})"),
            re.compile(rf"(?<![\w-])(?P<x>{known})(?P<says>(?:(?!\s+"
                       rf"(?:that|which|who|where|when|if)\b){word}){{0,4}}?\s+"
                       rf"(?P<verb>{_VERB})\b{rest}{{0,9}}){_STOPS}"),
            re.compile(rf"(?:(?:an?|the|any|all|in|on|near|of|from|within|inside|at|to|land|tracts?|sites?|anything"
                       rf"|something|property|{_ADJ}|{MOST}|{LEAST}|{NUM}\s*(?:%|-?\s*acres?|miles?|mi))\s+)*$"),
            re.compile(rf"(?<![\w-])(?:{known})\s*(?P<join>,?\s*(?:and|or|nor)\b|/|,)\s*$"),
            re.compile(rf"\b{places}\s+(?:is|are|looks?|seems?|feels?|has (?:become|gotten))\b"
                       rf"(?P<says>{word}{{1,6}}){_STOPS}"),
            re.compile(rf"\b{places}(?!\s+(?:is|are)\s+(?:fine|ok|okay|acceptable|allowed|welcome)\b)"
                       rf"(?=\s*(?:[,(:?-]|not\b|optional|irrelevant|unnecessary|unneeded|or not\b"
                       rf"|(?:is|are|would be) )){_UNASKED}"),
            re.compile(rf"(?:(?<=[,;.:!?] )|(?<=\band )|(?<=\bbut )|(?<=^ )|^)"
                       rf"(?P<x>(?!(?:it|that|this|they|those|these|we|i|you|he|she|there|which|what|who|so|then|if"
                       rf"|no|not|and|but|or|yes|with|because|since)\b)[a-z][a-z'/-]*"
                       rf"(?: [a-z][a-z'/-]*){{0,6}}?){_OUTRIGHT}"))


def _against(t: str) -> tuple:
    """(the sentence with an outright refusal behind its thing said ahead of it: "floodplain is a deal breaker" is no
    floodplain, "anything under 300 acres is too small" nothing under 300 acres; the others in their own words, and out
    of the sentence: "rail access is not something we need")."""
    told: list = []; outright, things, weak, lead, listed, doubt, unasked, whole = _behind()
    much, less = r"(?:big|large|much|many|high|steep|expensive|pricey|rich|far)", r"(?:small|little|few|low|tight)"
    figure = rf"(\$?{NUM}\s*(?:%(?:\s*(?:slope|grade)\b)?|-?\s*acres?\b|(?:million|thousand|mil|m|k)\b)?)"
    be = rf"(?<!\d)\s+{_BE}(?:(?:{_SURE}|just|way|far|much|a (?:bit|little))\s+)*"
    off = (rf"\b{NUM}\s*(miles?|mi)\b\.?(?: away)? (?:from|of|to) "
           rf"((?:(?:the|an?) )?[a-z.'-]+(?: [a-z.'-]+){{0,2}}?){be}too")
    t = re.sub(rf"(?<!than )(?<!over )(?<!within ){off} far\b", r"within \1 miles of \3 ;", t)
    t = re.sub(rf"(?<!than )(?<!over )(?<!within ){off} (?:close|near)\b", r"at least \1 miles from \3 ;", t)
    ahead = rf"(?<![\w$.,])(?<!than )(?<!over )(?<!under )(?<!above )(?<!below )(?<!least )(?<!most )(?<!to ){figure}"
    than = (r"than (?:we|i)(?:'d| would)? (?:can|could|want|need|care|like|do)"
            r"(?: (?:to|for|use|handle|afford|do|take|manage|pay|spend|go|be|buy))*")
    t = re.sub(rf"{ahead}{be}(?:too {much}|(?:more|bigger|larger|higher|steeper)"
               rf" {than})\b{_FOR_US}", r"at most \1 ;", t)
    t = re.sub(rf"{ahead}{be}(?:too {less}|not (?:big |large )?enough|(?:less|smaller) {than})\b{_FOR_US}",
               r"at least \1 ;", t)
    for pattern, no in outright:
        t = pattern.sub(lambda m, no=no: f" ; {no} {m['x']} ; ", t)

    def none(m) -> str:                                      # "wetlands and homes are out", "homes, floodplain is out"
        found = list(_ONE.finditer(m["x"])); n = len(found) - 1
        one = re.search(r"\b(?:is|was|does|doesn't|isn't|has|needs|kills|ruins|breaks|rules"
                        r"|disqualifies)\b", m["out"])
        either = r"\b(?:or|nor)\b" if one else r"\b(?:and|or|nor)\b"
        while n and re.search(either, m["x"][found[n - 1].end():]) and (
                found[n].lastgroup == found[n - 1].lastgroup
                or re.search(r"\b(?:or|nor)\b", m["x"][found[n - 1].end():found[n].start()])):
            n -= 1
        before = m["x"][:found[n - 1].end()] if n else ""
        if all(x.lastgroup in ("use", "service") for x in found[n:]):    # (which no layer answers)
            told.append(" ".join((m["x"][found[n].start():] + m["out"]).split())); return before + " , "
        return before + " ; no " + " or ".join(x[0] for x in found[n:]) + " ; "

    def other(m) -> str:                                     # "cemeteries: no", "oil pads are a no go"
        if (re.search(rf"{_NO}\b|\d", m["x"]) or lead.fullmatch(m["x"] + " ") or _ONE.search(m["x"])
                or _EACH.search(m["x"])):
            return m[0]
        told.append(" ".join(m[0].split())); return " , "
    t = whole.sub(other, things.sub(none, t)); left, end = "", 0
    for m in weak.finditer(t):
        thing = _ONE.search(m["x"]) or _EACH.search(m["x"]) or re.search(r"\d\s*mi", m["x"])
        if (not _AGAINST.search(m["says"]) or _AFTER_ALL.search(m["says"]) or thing and _NO_AFTER.match(t, m.end("x"))
                or re.search(rf"(?:{_NO}|no matter)\b(?:\s+[a-z'-]+){{0,3}}\s*$", t[:m.start()])):
            continue
        start, joins = m.start() - len((lead.search(t[:m.start()]) or [""])[0]), ""
        one = re.fullmatch("is|was|isn't|wasn't|does|doesn't|has|hasn't", m["verb"])
        while (more := listed.search(t[:start])):            # "rail access, sewer and water are not things we need"
            joins += more["join"]
            if not re.search("or" if one else "and|or|/", joins):    # "highway access is a must and sewer is not"
                break
            start = more.start() - len((lead.search(t[:more.start()]) or [""])[0])
        start = max(end, start)
        told.append(" ".join(t[start:m.end()].split())); left += t[end:start] + " , "; end = m.end()
    t = left + t[end:]
    for m in reversed(list(unasked.finditer(t))):
        told.append(" ".join(m[0].split())); t = t[:m.start()] + " , " + t[m.end():]
    return t, told + [" ".join(m[0].split()) for m in doubt.finditer(t) if not _FOR_IT.search(m["says"])]


def _spread(t: str) -> tuple:
    """(the sentence with a "no" over a list said of each: "no floodplain, wetlands or pipelines" is three; what it
    leaves open, in its own words: "no floodplain and pipelines" may ask for the second or not)."""
    vague: list = []

    def items(words: str) -> list:
        """[(kind, its words, what joins it to the one before, where it ends, whether it is said as its own, whether
        it has a word for where, that word or an adjective ahead of it)] of a list."""
        out, end = [], 0
        for m in _ONE.finditer(words):
            join = words[end:m.start()]; end = m.end()
            own = (re.search(r"\b(an?|existing)\s+$", join) or ("", ""))[1] or m[0].endswith("available")
            where = re.search(rf"\b{_WHERE}\s.*$", join)
            out.append((m.lastgroup, m[0], "or" if re.search(r"\b(?:or|nor)\b|/", join) else
                        "and" if re.search(r"\band\b", join) else ",", end, own, bool(where),
                        (where or re.search(rf"(?:{_ADJ}\s+)*$", join) or [""])[0]))
        return out

    def each(m) -> str:
        if re.match(_NEEDED, m.string[m.end():]):
            return m[0]                                      # "no ag exemption needed" refuses none
        found, lead, on = items(m["list"]), m["lead"], m["on"] or ""; n, open_ = 1, 0
        whole = not re.match(r"(?:\w+ )?(?:no|zero|not|never|nor|neither|nothing|none|cannot|\w+n't)\b", lead)
        near = (re.search(rf"(?:\s(?:existing|{_ADJ}))*\s+$", lead) or [""])[0]              # (its own)
        lead = lead[:len(lead) - len(near)] + " "
        bare = re.sub(rf"(?:\s+{_WHERE})?(?:\s+(?:an?|the|any))?\s+$", " ", lead)
        # (behind an "and" a comma stands where a thing with its distance was read and cut out)
        joins = [x[2] for x in found] + ["or"] * bool(re.search(r"\b(?:or|nor)\b", on)) + [
            "and"] * bool(re.search(r"\band\b", on) and re.match(r"\s*,", m.string[m.end():]))
        while n < len(found):
            kind, words, join, _, own, where, _ = found[n]
            # "free of wetlands and existing homes", "without buildings, a homestead or sewer"
            own = "" if whole and (own == "existing" and join == "and" or "or" in joins[n:]) else own
            if where and join != "or":                       # "not in the floodplain, near homes or in the city limits"
                if any(x[2] == "or" and x[5] for x in found[n + 1:]) or re.search(r"\bn?or\b", on) and re.match(
                        rf"(?:{_WHERE}|with)\b", m.string[m.end():]):
                    n += 1; continue
                break                                        # "not in the floodplain, in the city limits or an ETJ"
            run = next((k for k in range(n, len(found)) if found[k][0] != found[n - 1][0]), len(found))
            # over an "or" a "no" always goes on, and up to a thing that nobody would ask for: "no homes, rail or
            # floodplain" is without all three
            if join != "or" and not ("or" in joins[n:] and any(_NOBODY.fullmatch(x[1]) for x in found[n:])):
                if (re.match(RID["ag"][0], words) and not found[n - 1][1].startswith("homestead")
                        or re.match("outside|beyond|out of", lead) and not _AROUND.match(words)):
                    break                                    # "outside city limits, ag exempt": people ask for that one
                # ("exclude floodplain and improved tracts": the second is a kind of tract, and refused too)
                tracts = re.match(r"\s+(?:tracts?|land|parcels?|property|properties|sites?|lots?)\b",
                                  (m["list"] + on + m.string[m.end():])[found[n][3]:])
                if run == n and join == "and" and whole and (kind != "look" or tracts) and not own:
                    if re.match("avoid|exclud|skip|omit", lead):
                        n += 1; continue                     # "avoid floodplain and homes" is both
                    open_ = n + 1; break                     # "free of floodplain and sewer" may ask for the second
                if run == n or kind == "look" or own:
                    break                                    # another kind of thing, or one of its own, is asked for
                nobody = kind == "rid" and any(_NOBODY.fullmatch(x[1]) for x in found[n:run])
                if not ("or" in joins[n:] or whole and "and" in joins[n:] or nobody):
                    if "and" in joins[n:run] or re.search(r"need|requir", lead):
                        open_ = run                          # "no buildings, homestead and ETJ" may mean either
                    break
            n += 1
        end = found[(open_ or n) - 1][3]
        if open_:
            vague.append(" ".join((lead + near + m["list"][:end]).split()))
        stop = " ; " if n < len(found) or not re.search(r"\b(?:or|nor)\b", on) else ""
        if n == len(found) and found[-1][0] == "look" and re.match(r"\s\w", m.string[m.end():]):
            stop = ""                                        # ("no unimproved roads" is said of the roads)
        said = [lead.rstrip() + near + found[0][1], *((bare if x[5] else lead) + x[6] + x[1] for x in found[1:n])]
        return " ; " + " ; ".join(said) + stop + m["list"][end:] + on

    def unneeded(m) -> str:                                  # "rail access and sewer are not needed"
        found = items(m["list"]); n = len(found) - 1
        while (n and (found[n][0] == found[n - 1][0] or found[n][2] == "or") and any(x[2] != "," for x in found[n:])
               and not found[n - 1][1].endswith("available")):
            n -= 1
        start, tail = found[n - 1][3] if n else 0, re.sub(r"\b(?:is|are)\s+", "", m["tail"])
        if len(found) == 1:
            return m["list"] + tail + " ; "
        return m["list"][:start] + " ; " * bool(n) + " ; ".join(x[1] + tail for x in found[n:]) + " ; "
    t = _NOS.sub(each, _UNNEEDED.sub(unneeded, t))
    return re.sub(r"\b(?:avoid(?:ing)?|exclud(?:e|ing)|skip|omit|without) (?:being )?(?:in|inside|within) "
                  r"(?=(?:an?|the) )",
                  "not in ", t), vague


# (words that the rules of criteria.parse() look for on their own account)
_READ = (r"flood|slope|grade|steep|tree|wood|timber|forest|clear|canopy|years?\b|held\b|owned|recent|sales?\b|sold"
         r"|buyers?|purchases?|acres?|miles?|kv\b|mw\b|mgd\b|percent|score|rated|count(?:y|ies)\b|texas|attainment"
         r"|incorporated|develop|vacant|improve|built")

# (and what stands beside a "no" and refuses nothing: "sewer is not optional", "no rush")
_TALK = (r"matter|necessary|wanted|important|required|essential|critical|mandatory|relevant|present|allowed|preferred"
         r"|acceptable|issue|concern|problem|priority|must|deal|breaker|dealbreaker|factor|optional|negotiable"
         r"|exceptions?|compromises?|rush|hurry|preferences?|particular|order|sure|limited|limit|fancy|special|crazy"
         r"|perfect|bother|live|missing|please|expensive|minimum|maximum|bound|upper|lower|size")


# (words of three letters that say nothing of their own)
_SMALL_TALK = (r"and|but|for|its|nor|has|had|was|can|may|out|off|own|one|two|get|got|you|who|why|how|way|lot|yet|now"
               r"|old|big|far|per|etc|use|buy|sit|put|set|let|say|bit|due|ago|day|top|end|bad|ten|six|his|her|did|run"
               r"|ask|pay|try|go|i'm|i'd|he|she|him|mr|ms|than|also|even|ever|else|each|such|this|these|those|them"
               r"|then|when|what|here|just|only|like|some|more|less|much|many|most|over|into|onto|upon|will|would"
               r"|been|were|your")
# "nothing worth having under 300 acres", "no pasture less than 300 acres"
_UNSURE_OF = re.compile(
    rf"(?:{_MUST}\b(?:not|never|nothing|nowhere|none|cannot|\w+n't)\b"
    rf"(?:\s+(?!{_OWN_WISH}|(?:{_READ}))[a-z][\w'-]*){{1,7}}?|\bno(?:\s+(?!{_OWN_WISH})[a-z][\w'-]*"
    r"|\s+(?:pasture(?:land)?|cropland|farmland|timber(?:land)?|woods|open land)){1,3}?)\s+"
    rf"(?:{MOST}|{LEAST})\s*\$?{NUM}\s*(?:-?\s*acres?\b|-?ac\b"
    r"|(?:million|thousand|mil|m|k)\b|%(?:\s*(?:slopes?|grades?)\b)?)")
_NO_MATTER = re.compile(
    rf"no matter\b(?:\s+(?!{_OWN_WISH})[a-z][\w'-]*){{0,4}}?\s+(?:{MOST}|{LEAST})\s*\$?{NUM}\s*"
    rf"(?:-?\s*acres?\b|-?ac\b"
    r"|(?:million|thousand|mil|m|k)\b|%)?"
    rf"|(?:{MOST}|{LEAST})\s*\$?{NUM}\s*(?:-?\s*acres?\b|-?ac\b|(?:million|thousand|mil|m|k)\b|%)?"
    r"(?:\s+or not\b(?! \w)|\s*[,(:?-]\s*(?:not (?:needed|required|necessary|important|critical)|who cares|whatever"
    r"|(?:doesn't|does not) matter|(?:(?:we|i) )?(?:don't|do not) (?:need|care)(?: it| that| about it)?)"
    r"(?=\s*(?:$|[,;.)])))")


# -- the sentence --
# "in Ozona", "40 minutes from Marfa": a name by its capitals, behind a word of place
_BY_CAPITALS = re.compile(
    r"\b(?:in|at|around|near|by|of|on|to|outside|through|along"
    r"|(?:(?<=miles )|(?<=mi )|(?<=utes )|(?<=min )|(?<=hour )|(?<=hours )|(?<=away )|(?<=far ))from) (?:the )?"
    r"(?!(?:I|IH|US|SH|FM|RM|Hwy|Highway|Interstate|Loop|Texas|TX|FEMA|SFHA|ETJ|CCN|January|February|March|April|May"
    r"|June|July|August|September|October|November|December)\b)([A-Z][\w'’&-]+(?: [A-Z][\w'’&-]+){0,3})")


# "40 acres near a data center", "close to the Tesla plant": what stands beside the land is not what it is for
_BESIDE = re.compile(r"\b(?:near|close to|next (?:door )?to|adjacent to|beside|by|bordering|around)\s+"
                     r"(?:(?:(?:an?|the|our|my|some|any|other|existing|new|planned|future|big|large|major|where)"
                     r"\s+){1,3}(?:[a-z'-]+\s+)?)?$")


class Sentence:
    """A search sentence made ready for the rules of criteria.parse(). `far` holds its distances (Distances), `kept_out`
    the places it keeps out of, `between` two cities it lies between, `t` the words that a rule reads, `left` the same
    with no distance in them, and `where` those that may name a place."""

    def __init__(self, text: str):
        self._said = text; t = re.sub("[‘’ʼ´`]", "'", text.lower())   # (phones and Word type a curly one)
        t = " " + re.sub(r"[\s\uE000-\uF8FF]+", " ", _parted(re.sub("[–—]", "-", t))) + " "
        t = re.sub(r"\b(do|does|did|is|are|was|ca|wo|would|could|should|must|has|have|need)nt\b", r"\1n't", t)
        t = re.sub(r"\bi(m|ve)\b", r"i'\1", re.sub(r"\b(there|that|what)s\b", r"\1's", t))
        # shorthand: "nr Seguin", "xcl: homes", "sub <2mi", "100a+", "btwn"
        t = re.sub(r"\bnr\.?(?= [a-z\d])", "near", re.sub(r"\b(?:xcl|excl?)\b\.?(?= ?[:a-z])", "exclude", t))
        t = re.sub(r"\boutta\b", "out of", re.sub(r"(?<= )-(?=city\b(?! limits))", "-in ", t))
        # "an hour out of Austin", "just beyond Waco"
        t = re.sub(rf"\b(hours?|hrs?|minutes?|mins?|miles?|mi|drive|ways|bit|little|just|right) (?:out of|beyond)"
                   rf"(?= (?:{_names()[1]}|{_names()[2]})\b)", r"\1 outside of", t)
        t = re.sub(r"(?<= )-((?:in city|city limits|flood\w*|etjs?|hoas?|homes?|houses?|pipelines?|wetlands?|sewer"
                   r"|rail|trees?|bldgs?|buildings?|easements?)\b)", r", no \1 ,", t)
        # "exclude, without exception, any property in Bell County"
        t = re.sub(rf"({_NO}|\bno),? {_ASIDE},?(?= [a-z])", r"\1", t); t = re.sub(rf",? {_ASIDE}\b", " , ", t)
        t = re.sub(r"\bsubs?(?=\s*(?:<|(?:within|under|less than|in|nearby|close)\b|\d))", "substation",
                   re.sub(r"\bbtwn\b|\bb/w\b", "between", t))
        road = "".join(rf"(?<!\b{x} )" for x in "us hwy highway sh fm route loop district lot block unit section"
                                                " phase and".split())
        t = re.sub(rf"(?<![\w.,$/-]){road}(?!90a|183a)(\d{{2}}[\d,]*(?:\.\d+)?)a"
                   rf"(?=\s*(?:$|[+,;.)]|(?:near|in|of|or|and|with|tract"
                   r"|min|max)\b))", r"\1 acres", t)
        t = re.sub(r"\b(?:texas|tx)(?:'s)? (?=(?:panhandle|hill country|gulf coast|permian)\b)", "", t)
        t = re.sub(r"\b((?:north|south)?(?:east|west)|north|south|central) tx\b", r"\1 texas", t)
        t = re.sub(r"\bextra-? ?territorial jurisdictions?\b(?: \(etjs?\))?", "etj", t)
        # FEMA's own names for a floodplain, and for what lies out of it
        t = re.sub(r"\b(?:(?:fema|flood) )*zones? (?:a(?:e|o|h|99)?|ve?)\b(?:(?:,| or| and|/)+ ?(?:a[eoh]?|ve?)\b)*"
                   r"(?! ?district)|\bfema (?:flood )?zones?\b(?! ?[a-z]\b)"
                   r"|\b(?:sfhas?|special flood hazard areas?)\b(?: \(sfhas?\))?"
                   r"|\b100-? ?ye?a?r\b(?= *(?:$|[,;.]|(?:and|or|flood\w*|event|zone)\b))"
                   r"(?: (?:flood\w*|event|zone)s?)*",
                   "floodplain", t)
        t = re.sub(rf"(?<!not )(?<!no )(?:\b(?:in|only|all|entirely|within) )*\b(?:(?:fema|flood) )?zone x\b"
                   rf"(?: only)?",
                   " no floodplain ", t)
        t = re.sub(r"\b(it|there|that)'s\b", r"\1 is", re.sub(r"\b(they|there|we)'re\b", r"\1 are", t))
        t = re.sub(r"\bw/ ?in\b|\bwith in\b(?=\s+(?:\d|half\b|an? (?:half|quarter|mile)\b))", "within", t)
        t = re.sub(r"\bw/ ?", "with ", re.sub(r"\bw(?:/o(?:ut)?\b|\.o\b\.?|o\b|ith out\b)", "without", t))
        t = re.sub(r"\b(more|less|greater|larger|bigger|smaller|farther|further|closer) then (?=\$?\d|an? )",
                   r"\1 than ", t)
        t = _LOATH.sub("near", t); far: list = []           # "without being too far from Austin"

        def far_is(m) -> str:
            if re.search(rf"{_NO}{_SAID}\s+$", m.string[:m.start()] + " "):
                return m[0]                                  # ("not too far from Austin is fine")
            far.extend([m[0]] if m["fine"] else [])
            return " , " if m["fine"] else f"near {m['x']}"
        t = _of_each(_listed(_of_each(_avoided(_FAR_IS.sub(far_is, t)))))
        t, against = _against(_shared(_one_way(_in_figures(t)))); t = _one_way(_plainly(t))
        parts = [m[0] for m in _PART.finditer(t)]; t = _PART.sub(" , ", t)
        if _LOTS.search(t) and re.search(rf"{NUM}\+? ?-?acres?\b", _LOTS.sub(" , ", t)):
            parts += [m[0] for m in _LOTS.finditer(t)]; t = _LOTS.sub(" , ", t)
        odd = [" ".join(m[0].split()) for m in _NOT_SO_MANY.finditer(t)]; t = _NOT_SO_MANY.sub(" , ", t)
        odd += [" ".join(m[0].split()) for m in _UNSURE_OF.finditer(t)]; t = _UNSURE_OF.sub(" , ", t)
        odd += [m[0] for m in _BOTH.finditer(t)]; t = _BOTH.sub(" , ", t)
        # what may be so or not is a "no matter": neither asked for nor denied, and told in its own words
        self._text, self._ways = t, [m[0] for m in _EITHER.finditer(t)]; t = _EITHER.sub("no matter", t)
        odd += [" ".join(m[0].split()) for m in _NO_MATTER.finditer(t)]; t = _NO_MATTER.sub(" , ", t)
        for refused, said in _REFUSED:
            t = refused.sub(said, t)
        self.far = distances(t); (lost, left, away), rest = _left_over(self.far.unread), self.far.rest
        for x in away:
            rest = rest.replace(x, " , ")
        if self.far.near:                                    # "within 30 miles of Austin, not in Austin": the city
            for m in re.finditer(rf"\bnot in ({_names()[2]})\b(?!\s+(?:area|region|metro|count))", left):
                if m[1] == self.far.near[0]:
                    lost.append(m[0]); left = left.replace(m[0], " , ", 1)
        self.kept_out, self.left, open_ = _kept_out(left)
        self.t, vague = _spread(_kept_out(rest)[1])
        self.between, where, not_there = _between(self.left)
        self.counties, self.regions, self.where, beside = _asked(
            where, (self.between or ()) + ((self.far.near[0],) if self.far.near else ()))
        # what may mean either of two
        self.vague = against + parts + far + odd + vague + open_ + self.far.aside + not_there + beside
        self._lost = lost                                    # the distances that nothing read
        self._no: list = []                                  # what is said with a "no" and not asked for
        self._gone: list = []                                # what of it rid() read
        self._met: list = []                                 # where a rule's words stand in it
        self._wished: set = set()                            # where it wants what the index can only refuse

    def asks(self, pattern: str):
        """Where the sentence asks for this. What it says with a "no" is not asked for, and goes down as not read."""
        first = None
        for m in re.finditer(pattern, self.t):
            self._met.append(m.span())
            said = _denial(self.t, m.start(), m.end())[0] or _wary(self.t, m.start(), m.end())
            if said:
                self._no.append((said, m[0]))
            elif first is None:
                first = m
        return first

    def beside(self, m) -> bool:
        """Whether it only wants to be near what m matched; then that goes down as not read."""
        near = _BESIDE.search(self.t[:m.start()])
        if near:
            more = re.match(rf"(?:\s+(?!{_ON}|(?:{_TALK})\b)[a-z'-]+)?", self.t[m.end():])
            self.vague.append(" ".join((self.t[near.start():m.end()] + (more[0] if more else "")).split()))
        return bool(near)

    def denies(self, pattern: str) -> bool:
        """Whether it says outright that it does not want this, where that has a meaning the index can answer."""
        for m in re.finditer(pattern, self.t):
            said, flat = _denial(self.t, m.start(), m.end())
            if flat:
                self._no = [x for x in self._no if x[0] != said]; return True
        return False

    def rid(self, what: str) -> bool:
        """Whether it asks to be rid of this (RID)."""
        thing = RID[what][0]; self._met += [m.span() for m in re.finditer(rf"\b(?:{thing})", self.t)]
        if re.search(_FREE + rf"\b(?:{thing})(?!s?{_NEEDED})", self.t) or re.search(rf"\b(?:{thing})[- ]free\b",
                                                                                    self.t):
            self._gone.append(thing); return True
        m = self.asks(rf"\b(?:{thing})")                     # ("not adjacent to a park": told as not read)
        self._wished |= {m.span()} if m else set()
        return False

    def unread(self) -> list:
        """What it says with a "no" that no rule read, what may mean either of two things, and the distances that
        nothing read, each in its own words."""
        no = [x for x, thing in self._no if not any(re.search(rf"\b(?:{w})", thing) for w in self._gone)]
        out = list(dict.fromkeys(self._own(x) for x in self.vague + no + self._lost))
        return [x for x in out if not any(x in y and x != y for y in out)]

    def unknown(self, told: list) -> list:
        """What it refuses in words that no rule knows, and that is not among what is told already: "no trailer parks
        nearby", "not on a busy road", "no later than June"."""
        out: list = []; told = [x.lower() for x in told]; county, region, _ = _names()
        # ("no trailer parks in Bell County": the county is read, and its name among the words told)
        t = re.sub(rf"\b(?:{region}|{county}\s+count(?:y|ies))\b", lambda m: ",".ljust(len(m[0])), self.t)
        for m in re.finditer(rf"{_NO}\b(?:\s+(?!(?:and|but|or|nor|with|plus)\b"
                             rf"|(?:{_WHERE}|around|at|of|for)\s*(?:,|{county}\b))"
                             r"[\w'/-]+){1,6}", t):
            words = [w for w in re.findall(r"\b(?:(?!(?:a[mnst]|b[ey]|co|d[eo]|e[ghr]|go|h[aeio]|i[efnst]|la|m[aeiry]"
                                           r"|n[oy]|o[fhknr]|p[lm]|re|s[eot]|t[oxy]|u[hmpr]|vs|we|ya|ye|yo|mw|kv|ft"
                                           r"|sq|ac)\b)[a-z]{2}\b|[a-z'-]{3,})", m[0])
                     if not re.fullmatch(rf"{_NO}|{_LIGHTS}|{_TALK}|{_SMALL_TALK}", w)]
            met = any(a < m.end() and b > m.start() for a, b in self._met)
            if words and not met and not re.search(rf"\d|\b(?:{_READ})", m[0]) and not any(
                    w in x for w in words for x in told):
                # ("no water wells" was parted behind its "water")
                at = self._text.find(m[0]) + len(m[0])
                more = (re.compile(rf"(?:\s+(?!{_ON})[a-z'-]+){{1,3}}").match(self._text, at)
                        if at >= len(m[0]) else None)
                out.append(m[0] + more[0] if more else self._own(m[0]))
        return out

    def figures(self, p: dict) -> list:
        """The figures that nothing read, each with the words it stands among: "nothing over 15"."""
        told = " ".join(p["ignored"] + p["understood"]).lower(); kept: list = []
        held = {number(x) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", told)} | {
            abs(x) for v in p.values() for x in (v if isinstance(v, list) else [v]) if isinstance(x, (int, float))}
        held |= {100 - x for x in [p["flood_max_pct"]] if x}     # ("95% out of the floodplain")
        for m in re.finditer(rf"(?<![\w.,$/-]){NUM}(?![\d,.]*\d|[\w/]|-(?:\d|year|phase|d-))", self._text):
            clause = re.split(r"[;,()]|\.\s", self._text[:m.start()])[-1]
            road = re.search(r"(?:\b(?:highway|hwy|interstate|route|road|loop|spur|beltway|state|us|u\.s\.|sh|fm|rm|ih"
                             r"|i|tx|farm to market|section|block|lot|unit|phase|abstract|zone|district|precinct"
                             r"|no\.?)|#)\s*$", clause)
            after = self._text[m.end():]
            if number(m[1]) in held or road or re.match(r"\s*(?:-?\s*(?:year|phase|day|hour)|st|nd|rd|th|am"
                                                        r"|pm)\b", after):
                continue
            ahead = clause.split()[-3:]; more = re.match(r"%?(?:\s+(?!(?:and|or|but|with|in"
                                                         r"|near)\b)[a-z'-]+){0,2}", after)
            kept.append(" ".join([*ahead, m[1] + (more[0] if more else "")]))
        return kept + [m[0] for m in re.finditer(
            rf"\b(?:{_BIG}|{_SMALL})[- ](?:acres?|million|thousand)\b(?!-)"
            r"|\b(?:an? few|several|a dozen|(?:hundred|thousand)s of)(?: (?:hundred|thousand|dozen))? acres\b",
            self._text)]

    def nowhere(self, p: dict) -> list:
        """The places that no list holds: what it wants to be near ("near Salado", "close to the coast"), and a town of
        under 5,000 where nothing else can be meant ("in Marfa", "Happy, 100 acres")."""
        county, region, city = _names(); small, plain = _small_towns()
        out: list = []; told = [x.lower() for x in p["ignored"] + p["understood"] + p["counties"] + p["not_counties"]]
        t = re.sub(rf"\b(?:{region}|{city}|{county}(?:\s+count(?:y|ies))?)\b", lambda m: "\0".ljust(len(m[0])), self.t)
        met = [x for x in self._met if x not in self._wished]
        end = rf"(?=(?:(?:,|(?<!west)) (?:texas|tx)\b\.?| area\b)?\s*(?:$|[,;.\0]|{_ON}))"
        stop = (rf"(?:{_ON}|(?:if|please|would|only|so|because|has|have|while|term|future|ideally|prefer\w*|it|one|them"
                r"|there|here|me|us(?! \d)|you|each other|\w+'(?:d|ll|m|re|ve)|(?:the|this|our|my) (?:parcel|tract"
                rf"|property|land|site|place))\b|{_TALK})")
        for m in re.finditer(
                r"\b(?:near|around|close to|next (?:door )?to|adjacent to|beside|bordering|back(?:s|ing) up to"
                r"|outside(?: of)?|(?:(?:north|south)?(?:east|west)|north|south) of|frontage (?:on|along)"
                r"|(?:within |walking )(?:distance|reach) (?:of|from|to))"
                rf"(?:\s+(?!{stop}|(?:an?|the)\s+\d)[a-z][\w'&-]*){{1,5}}"
                r"(?:(?:(?<=\b[a-z]{2})|(?<=\b(?:loop|spur|road))|(?<=\bhwy)) \d+[a-z]?\b)?"
                rf"|\b(?:in|at)\s+{small}{end}"
                r"|(?:^ ?|(?<=[,;.] ))(?!(?:an?|any|this|that|the|rural|quiet|nice|good|safe|growing)\b)"
                r"[a-z][\w'&-]*(?: [a-z][\w'&-]*)? area(?=\s*(?:$|[,;.]))"
                rf"|(?:^ ?|(?<=[,;.] )){plain}(?:{end}|(?=\s+[\d,.]+\+?\s*-?ac))|(?<=acres ){plain}{end}", t):
            said = " ".join(m[0].split())
            words = [w for w in re.findall(r"[a-z][\w'-]{2,}", said) if not re.fullmatch(
                r"near|around|close|next|door|adjacent|beside|bordering|back\w*|outside|within|walking|distance|reach"
                rf"|frontage|area|the|any|\w*(?:th|st)|{_SMALL_TALK}", w)] or [said]
            if t[m.end():].lstrip()[:1] != "\0" and not any(a < m.end() and b > m.start() for a, b in met) and not any(
                    w in x or len(x) > 3 and x in w for w in words for x in told + out):
                out.append(said)
        # a name by its capitals, where the sentence has small letters too: "in Ozona", "the Davis Mountains"
        held = [x.span() for x in re.finditer(rf"\b(?:{region}|{city}|ft\.? worth)\b", self._said.lower())]
        for m in _BY_CAPITALS.finditer(self._said if re.search(r"[a-z]{3}", self._said) else ""):
            name = m[1].lower().replace("’", "'")
            if not (any(a < m.end() and b > m.start() for a, b in held)
                    or re.search(r"\b(?:i am|i['’]m|we are|we['’]re|based|liv(?:e|es|ing)|located)\s*$",
                                 self._said[:m.start()].lower())
                    or any(w in x for w in re.findall(r"[a-z][\w'&-]+", name) for x in told + out)):
                out.append(" ".join(m[0].lower().split()))
        return out

    def _own(self, said: str) -> str:
        """The sentence's own words for a "no matter" that stands for them."""
        ways = [said.replace("no matter", way) for way in self._ways if "no matter" in said]
        return next((x for x in ways if x in self._text), ways[0] if ways else said)

    def named(self, p: dict) -> list:
        """What it names and nothing read, but for what the profile names already: a thing the index measures a distance
        to, with none that was read; a city; and a part of the State that is none of REGIONS."""
        out: list = []; left = self.where
        for m in _EACH.finditer(left):
            thing = str(m.lastgroup)
            read = (p.get(f"{thing}_max_mi"), p.get(f"{thing}_min_mi"), thing == "pipeline" and p["exclude_pipelines"],
                    thing == "transmission" and (p["exclude_line"] or p["transmission_min_kv"]))
            if not any(read) and not any(m[0] in said for said in p["ignored"] + out):
                out.append(self._own(_denial(left, m.start(), m.end())[0] or m[0]))
        # a city with no distance that was read: "near Waco", and the second of "within 5 miles of Temple or Belton"
        listed = (r"|(?<=,)\s*(?:(?:or|and)\s+)?" if p["circle"] or p["away_from"] else
                  r"|(?<=,)\s*(?:or|and)\s+" if p["counties"] else "")
        by = (r"(?:in|inside|within|near|around|outside(?: of)?|by|at|(?:close|next) to|(?:limits|etj|outskirts|edge"
              r"|vicinity|side) of|(?:drive|commute|ride) (?:of|from|to)|(?:north|south)?(?:east|west)?(?<=t|h) of)")
        for m in re.finditer(rf"(?:(?:(?:\bjust|{_NO})\s+)?(?:\b{by}\s+(?:or\s+)?)+|{_NO}\s+{listed}"
                             rf"|\b(?={_names()[2]}(?:{_AND}[a-z]+){{0,3}}(?:\s+(?:area|metro)\b|,? (?:texas|tx)\b))"
                             r"|\bgreater\s+)"
                             r"(?:(?:the city of|the|downtown|greater)\s+)*(?=([a-z][a-z.,' -]*))", left):
            names, rest = _towns(m[1]); area = re.match(r"\s+(?:area|metro)\b", rest)
            if names:
                said = m[0] + m[1][:len(m[1]) - len(rest)] + (area[0] if area else "")
                out += [" ".join(said.split())] * (not any(" ".join(said.split()) in x for x in out))
        out += [m[1] for m in re.finditer(rf"(?:^ ?|(?<=[,;.] ))({_names()[2]}(?:{_AND}{_names()[2]})*)"
                                          r"(?:,? (?:texas|tx)\b\.?)?"
                                          rf"(?=\s*(?:$|[,;.]))",
                                          left) if not any(m[1] in x for x in out) and m[1] not in REGIONS]
        # a county's name alone may be a town's: "in Mason", "hays, comal, guadalupe"
        county = _names()[0]
        out += [_denial(left, m.start(), m.end())[0] or " ".join(m[0].strip(" ,;").split()) for m in re.finditer(
            rf"\b(?:in|near|around|outside)\s+{county}\b(?!['-]|\s+(?!{_ON}|texas\b|tx\b)[a-z])"
            rf"|\b(?:out of|from|is|are|like|love|want|prefer|hate|refuse|consider|but|only|maybe)\s+{_plain()}\b"
            rf"(?!['-]|\s+(?!{_ON}|texas\b|tx\b)[a-z])"
            rf"|\b{county}(?:{_AND}{county}\b)+(?!['-]|\s+(?!{_ON})[a-z])"
            # "travis 100 acres", "300 acres bell", "hays, 300 acres"
            rf"|(?:(?<=[,;/] )|(?<=[,;/])|^ ?){county}(?=\s*(?:$|[,;/]))|\b{county}\s+(?=[\d,.]+\s*-?ac)"
            rf"|(?:(?<=acres\s)|(?<=\bac\s)|(?<=\dac\s)|(?<=(?:s|c)\+\s)){county}(?=\s*(?:$|[,;]))", left)
            if not any(" ".join(m[0].strip(" ,;").split()) in x for x in out)]
        town = r"(?:in|inside|within|near|close to)\s+(?:(?:the|an?|any)\s+)?(?:city|town)"
        out += [m[0] for m in re.finditer(rf"\b{town}\b(?!\s+(?:limits|water|sewer|util\w+|of)\b)", left)
                if not re.search(rf"{_NO}\b[\w ]*$", left[max(0, m.start() - 30):m.start()])]
        # a part of the State that is none of REGIONS
        side = r"(?:deep|far|north|south|west|east|central|upper|lower|(?:north|south)\s?(?:east|west))"
        part = (r"(?:big bend|coastal bend|golden triangle|south plains|big country|trans-pecos|piney woods"
                r"|eagle ford|(?:delaware|midland) basin|cross timbers|(?:brazos|concho) valley"
                r"|post oak belt" rf"|{_ADJ} counties)")
        return out + [m[0] for m in re.finditer(rf"\b(?:{side}\s+)+texas\b|\b{part}\b", left)
                      if not re.search(rf"\b{_names()[1]}\b", m[0])]
