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
_OUTRIGHT, _UNASKED), the things (THINGS, RID, USES, _KINDS) and the places (REGIONS, the counties, and the 1,227 cities
and towns of cities.geojson). A new way of refusing may still be read as asked for: of 200 sentences that an AI agent
wrote without sight of the rules, 13 were read as their opposite in some part (59 before this module) and 33 lost some
part without a word (110). Those causes were mended afterwards; the next writer will find others. A wish of which no
list knows a word is named by leftover.py.

A place is read as it is commonly said. Without a distance ("near Marfa", "300 acres Waco", "30 minutes from Temple") it
is NEAR_MI miles about the middle of the town, and the chip says that no distance was named; "west of Fort Worth" is
that side of it; two places are either of them, or the band between them; "in Parker or Wise" is two counties without
the word. A name that is a word of the language as well ("Happy", "West") wants its capital letter, one that is first a
county's ("Rusk") the company of a town near it, and where the one who asks lives, works or was is not where the land is
to be ("I grew up in Pampa, find me something near Canadian"). What stays open is named as not read, not guessed: "north
of Travis County", "near Cameron" (a county and a town far apart), "nothing toward Kyle".

    s = Sentence("300 acres, no rail line within 2 miles, not in Travis County, no sewer needed")
    s.far.berth          {"rail": 2.0}
    s.kept_out           [("not in Travis County", ["Travis"])]
    s.asks(r"sewer")     None: it is not asked for, and is named as not read
"""
from __future__ import annotations
import functools, json, math, os, types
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
_SHORT_DRIVE = (r"\b(?:(?:an?|within an?|just an?) )?(?:(?:short|quick|easy|reasonable) "
                r"(?:drive|commute|hop|ride|trip) (?:from|to|of|into|away from|out of)"
                r"|(?:within (?:just )?an? few (?:short )?(?:miles?|minutes?|mins?) of"
                r"|few (?:short )?(?:miles?|minutes?|mins?) (?:from|away from|off|past"
                r"|(?:outside(?: of)?|out of)(?! (?:town|(?:the )?city)\b))))\b")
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
def land_middle(shape: dict) -> tuple[float, float]:
    """The middle of an area's land as (lon, lat), of a GeoJSON Polygon or MultiPolygon: each piece counts by its size,
    and a hole is none of it. The mean of the corners, which stood in for it, lies where the line winds most: 7.8 miles
    off for Dallas, 12.5 for Corpus Christi (2026-12-30)."""
    size = east = north = 0.0
    for poly in [shape["coordinates"]] if shape["type"] == "Polygon" else shape["coordinates"]:
        for k, ring in enumerate(poly):
            (x0, y0), twice, x, y = ring[0][:2], 0.0, 0.0, 0.0
            for a, b in zip(ring, ring[1:] + ring[:1]):
                ax, ay, bx, by = a[0] - x0, a[1] - y0, b[0] - x0, b[1] - y0
                turn = ax * by - bx * ay
                twice += turn; x += (ax + bx) * turn; y += (ay + by) * turn
            if twice:
                part = -abs(twice) if k else abs(twice)
                size += part; east += part * (x0 + x / (3 * twice)); north += part * (y0 + y / (3 * twice))
    if size > 0:
        return round(east / size, 5), round(north / size, 5)
    x0, y0 = (shape["coordinates"][0] if shape["type"] == "Polygon" else shape["coordinates"][0][0])[0][:2]
    return x0, y0


@functools.lru_cache(maxsize=1)
def places() -> types.MappingProxyType:
    """{name: (lon, lat, population, the name as it is spelled)} of every city and town, the point being the middle of
    its land, read once a process (the file is 16 MB), and read-only, since every caller shares it."""
    out = {}
    try:
        with open(CITIES, encoding="utf-8") as fh:
            for f in json.load(fh)["features"]:
                p = f.get("properties") or {}
                try:
                    pop = float(p.get("POP2022") or p.get("POP2020") or 0)
                except (TypeError, ValueError):
                    pop = 0
                said = str(p.get("NAME") or "").strip(); name = said.lower()
                if name and (name not in out or pop > out[name][2]):
                    out[name] = (*land_middle(f["geometry"]), pop, said)
    except OSError:
        pass
    return types.MappingProxyType(out)


@functools.lru_cache(maxsize=1)
def cities() -> types.MappingProxyType:
    """The places of 5,000 or more, read-only as well."""
    return types.MappingProxyType({name: at for name, at in places().items() if at[2] >= 5000})


# places whose name is a word as well: they want their capital letter ("near Happy"), or the State's name behind them
_A_WORD = set("bells blanket blossom buffalo cactus carbon china combine cool cottonwood cove domino early earth"
              " easton fairfield frost happy hart hooks impact industry jolly junction lawn meadow midway miles"
              " mustang novice onalaska orchard panhandle paradise plains poetry point ranger retreat rice rule"
              " sanctuary spur staples sundown tool trinity turkey uncertain van wells west wink winters"
              " canyon center commerce converse fate groves humble mission post prosper".split())
# and those that a creek, a wood or a street is more often called: they want the State's name
_A_CREEK = {"bear creek", "jones creek", "oyster creek", "indian lake", "pine forest", "pine island", "oak valley",
            "pleasant valley", "sandy point", "south mountain", "east mountain", "riverside", "lakeside city",
            "oak grove", "pecan hill", "spring valley", "shady shores", "union valley", "plains"}


@functools.lru_cache(maxsize=1)
def _small_towns() -> tuple:
    """The smaller places' names, as a pattern, and the same without those that are words ("Happy", "Early")."""
    names = [x for x in places() if x not in cities() and x not in REGIONS] or ["\0"]
    return tuple("(?:" + "|".join(re.escape(x) for x in sorted(some, key=len, reverse=True)) + ")"
                 for some in (names, [x for x in names if x not in _A_WORD] or ["\0"]))


@functools.lru_cache(maxsize=1)
def _short_names() -> tuple:
    """The places whose name begins with a word that is written short, {("ft", "stockton"): "fort stockton"}, and the
    pattern of what follows it."""
    names = {(short, x[len(whole) + 1:]): x for short, whole in (("ft", "fort"), ("mt", "mount"), ("st", "saint"))
             for x in places() if x.startswith(whole + " ")}
    return names, "|".join(sorted({re.escape(x) for _, x in names}, key=len, reverse=True)) or "\0"


@functools.lru_cache(maxsize=1)
def _in_two_words() -> tuple:
    """The names that are written in one word or in two, as {how else: the name as it is spelled}, and their pattern:
    "De Kalb" for DeKalb, "LaGrange" for La Grange."""
    small = "de|la|le|el|mc|van|del"; names: dict = {}
    for name, at in places().items():
        if m := re.match(rf"({small})( ?)(?=[a-z]{{3}})", name):
            if m[2] or at[3][m.end():m.end() + 1].isupper():
                names[m[1] + ("" if m[2] else " ") + name[m.end():]] = at[3]
    names = {k: v for k, v in names.items() if k not in places()}
    return names, "|".join(sorted(map(re.escape, names), key=len, reverse=True)) or "\0"


def _full_names(said: str) -> str:
    """A text with the names of places as the list has them, its capital letters kept: "Ft. Stockton", "Mt Pleasant",
    "San Antone", "the RGV", "De Kalb"."""
    two, either = _in_two_words()
    said = re.sub(rf"(?<![\w'-])(?:{either})(?![\w'-])", lambda m: two[m[0].lower()] if m[0][0].isupper()
                  else two[m[0].lower()].lower(), said, flags=re.I)
    names, rest = _short_names()

    def whole(m) -> str:
        name = names.get((m[1].lower(), m[2].lower()))
        return (name[:-len(m[2])].title() if m[1][0].isupper() else name[:-len(m[2])]) if name else m[0]
    said = re.sub(rf"(?<![\w$-])(?<!\d )(ft|mt|st)\b\.? ?(?=({rest})(?![\w'-]))", whole, said, flags=re.I)
    for short, name in (("san antone", "San Antonio"), ("rgv", "Rio Grande Valley"),
                        ("south padre(?! island)", "South Padre Island")):
        said = re.sub(rf"\b{short}\b", lambda m, name=name: name if m[0][0].isupper() else name.lower(), said,
                      flags=re.I)
    return said


@functools.lru_cache(maxsize=1)
def _every_place() -> str:
    """The pattern of every city's and town's name, the longest first, but for the REGIONS'."""
    return "(?:" + "|".join(re.escape(x) for x in sorted((x for x in places() if x not in REGIONS), key=len,
                                                         reverse=True) or ["\0"]) + ")"


def _towns_in(said: str) -> frozenset:
    """The places that a sentence may name and that only its own spelling can tell from other words, by the sentence as
    it was typed: the smaller towns, and those that are words with their capital letter or the State's name behind them
    ("near West, TX")."""
    said = _full_names(said); low = "".join(c.lower() if len(c.lower()) == 1 else c for c in said); out: set = set()
    shown = re.search(r"[a-z]{3}", said) is not None         # (a sentence all in capitals tells nothing by them)
    for m in re.finditer(rf"(?<![\w-]){_every_place()}(?!\w|-(?!(?:ish|area|based)\b))", low):
        name = m[0]; state = re.match(r",\s*(?:texas|tx)\b" if name == "west" else r",?\s+(?:texas|tx)\b",
                                      low[m.end():m.end() + 9])
        if name == "west" and re.match(r"\s+(?:texas|tx)\b", low[m.end():m.end() + 9]):
            continue                                         # "near West Texas"
        if state or name not in _A_CREEK and (name not in _A_WORD or shown and said[m.start()].isupper()):
            out |= {name} if name in _A_WORD or name not in cities() else set()
    for m in re.finditer(rf"(?<![\w'./&-])([nsew])\.? ({_windy()[1]})(?![\w'-])", low):   # "W. Columbia"
        name = _windy()[0].get(m.group(1, 2))
        if name and name not in cities():
            out.add(name)
    return frozenset(out)


@functools.lru_cache(maxsize=1)
def _county_lines() -> tuple:
    """((name, its box, its outer rings) of every county), read once a process."""
    out = []
    try:
        with open(COUNTIES, encoding="utf-8") as fh:
            for f in json.load(fh)["features"]:
                g = f["geometry"]; polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
                rings = [poly[0] for poly in polys]; xs, ys = zip(*(q[:2] for r in rings for q in r))
                out.append((f["properties"]["name"], (min(xs), min(ys), max(xs), max(ys)), rings))
    except OSError:
        pass
    return tuple(out)


@functools.lru_cache(maxsize=2_048)
def county_of(town: str) -> str:
    """The county that the middle of a city or town lies in, or ""."""
    if town not in places():
        return ""
    x, y = places()[town][:2]
    for name, (x0, y0, x1, y1), rings in _county_lines():
        if x0 <= x <= x1 and y0 <= y <= y1:
            inside = False
            for ring in rings:
                for (ax, ay, *_), (bx, by, *_) in zip(ring, ring[1:] + ring[:1]):
                    if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
                        inside = not inside
            if inside:
                return name
    return ""


@functools.lru_cache(maxsize=512)
def middle_of(county: str) -> tuple:
    """The middle of a county's box, as (lon, lat)."""
    return next(((x0 + x1) / 2, (y0 + y1) / 2) for name, (x0, y0, x1, y1), _ in _county_lines() if name == county)


def place_at(x: float, y: float) -> str:
    """The city or town whose middle lies at a point, as called() names it, or "the point on the map"."""
    return next((called([name]) for name, at in places().items() if at[0] == x and at[1] == y), "the point on the map")


def side_label(dx: float, dy: float, x: float, y: float) -> str:
    """The side of a place in words: "north of Waco", "the northern half of Bell County"."""
    way = {1: "north", -1: "south"}.get(int(dy), "") + {1: "east", -1: "west"}.get(int(dx), "")
    county = next((name for name in county_names() if middle_of(name) == (x, y)), "")
    if county:
        return f"the {way}ern {'quarter' if dx and dy else 'half'} of {county} County"
    return f"{way} of {place_at(x, y)}"


def called(towns) -> str:
    """The names of some cities and towns as they are spelled, joined by "or"; a smaller one, and one that has a
    county's name but stands in another, with its county: "Salado (Bell County)"."""
    out = []
    for town in towns:
        name, own = places()[town][3], county_of(town)
        also = name.title() in county_names() and own != name.title() and places()[town][2] < 100_000
        out.append(f"{name} ({own} County)" if own and (town not in cities() or also) else name)
    return " or ".join([", ".join(out[:-1]), out[-1]] if out[1:] else out)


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


@functools.lru_cache(maxsize=1)
def _lone_counties() -> tuple:
    """The counties whose name no town and no region bears, and those of them that are no other word."""
    lone = frozenset(c.lower() for c in county_names()) - places().keys() - REGIONS.keys() - _ELSEWHERE
    return lone, lone - _WORDS


# the names of counties that places without a city government bear in other ones: Hunt in Kerr County, Stonewall in
# Gillespie, Medina in Bandera, Crosby and Hockley in Harris
_ELSEWHERE = {"crosby", "fannin", "hockley", "hunt", "lamar", "medina", "milam", "moore", "stonewall"}


def _names_typed(said: str) -> frozenset:
    """The counties of _WORDS that a sentence, as it was typed, writes as names: "in Bell"; "a bell" is none."""
    if not re.search(r"[a-z]{3}", said):
        return frozenset()                                   # (all in capitals, or without letters)
    return frozenset(m[0].lower() for m in re.finditer(rf"\b(?:{'|'.join(sorted(_WORDS))})\b", said, re.I)
                     if m[0][0].isupper()) & _lone_counties()[0]


def _counties_alone(t: str, typed: frozenset) -> str:
    """The sentence with the word that a county, or a list of them, goes without where no town can be meant: "in
    Gillespie", "in Parker or Wise", "Mason, Kimble or Menard, 300 acres", and "in Bell" where `typed` holds it."""
    county = _names()[0]; lone, plain = _lone_counties()

    runs: list = []; out, end = "", 0
    for m in re.finditer(rf"\b{county}\b", t):
        if runs and re.fullmatch(_AND, t[runs[-1][-1].end():m.start()]):
            runs[-1].append(m)
        else:
            runs.append([m])
    for run in runs:
        while run and not (lead := re.search(
                r"\b(?:in|inside|across|throughout|still|either)\s+$|^ $|[,;.:] $|\bacres $",
                (" " * (run[0].start() < 14) + "x" * (run[0].start() >= 14)
                 + t[max(1, run[0].start() - 14):run[0].start()]))):
            run.pop(0)
        if not run or not re.match(rf"\s*(?:$|[,;.()?!]|\d|{_ON})", t[run[-1].end():]):
            continue
        names = {m[0] for m in run}
        if (lone if run[1:] else plain | typed if lead[0].startswith("in") else plain) & names:
            out += t[end:run[-1].end()] + (" counties" if run[1:] else " county"); end = run[-1].end()
    return out + t[end:]


def _one_way(t: str, typed: frozenset = frozenset()) -> str:
    """The sentence with its places said one way: "Ft. Worth", "Dallas/Fort Worth", "Bell & McLennan Cos.",
    "counties: Bell, Falls", "Harris County is out", "the Austin ETJ", "near but not in Austin", "in Gillespie"."""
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
    t = re.sub(r"\bcorpus\b(?! christi)", "corpus christi", re.sub(r"\bft\b\.? (?=worth\b)", "fort ", t))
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
    return _counties_alone(re.sub(rf"\b((?:any|every)where in (?:the )?(?:{region}|texas|state)|all (?:of )?texas),?"
                                  rf" but (?:in )?(?=(?:the )?{every})", r"\1, not in ", t), typed)


# (what may follow the name of a smaller town, which is more easily another thing's)
_AFTER_TOWN = (r"(?![\w'-])(?=(?:,?\s+(?:texas|tx)\b\.?)?(?:\s+(?:area|region|vicinity)\b)?"
               rf"\s*(?:$|[,;.()?!]|{_ON}|\d|(?:would|could|might|will|still|has|have|was|since|because|as|while|though"
               r"|although|unless|until|due|if|so|when|works?|corridor|maybe|perhaps"
               r"|preferably|ideally|especially|please|pls|thanks|also|too|instead)\b))")


def _town(words: str, after: str = "", then: str = _AFTER_CITY, towns: frozenset = frozenset()) -> tuple:
    """(the city, or the one of these towns, that some words begin with, what follows it), or ("", …): "waco and" is
    Waco, "austin airport" is no city."""
    part = words.split(" ", 4)[:4]                           # (none has more than four)
    for n in range(len(part), 0, -1):
        said = " ".join(part[:n]).rstrip(" .,"); rest = words[len(said):]
        # ("within 30 miles of austin williamson county": the city, and a county of its own)
        if said in cities() and re.match(then,
                                         re.sub(rf"\s+{_names()[0]}\s+count"
                                                rf"(?:y|ies)\b.*", " ,", (rest + after)[:90])) or (
                said in towns and re.match(_AFTER_TOWN, (rest + after)[:90])):
            state = re.match(r",?\s+(?:texas|tx)\b\.?", rest)
            return said, rest[state.end():] if state else rest
    return "", words


def _towns(words: str, after: str = "", towns: frozenset = frozenset(), either: bool = False) -> tuple:
    """The same of a list: ([Waco, Temple], what follows) of "waco or temple, flat"; of one where any will do no
    further than an "and"."""
    names: list = []; name, rest = _town(words, after, towns=towns)
    also = (r"\s*(?:,\s*(?:or\s+)?|or\s+)(?=[a-z])" if either else
            r"\s*(?:,\s*(?:and\s+|or\s+)?|(?:and|or|nor)\s+)(?=[a-z])")
    while name:
        names.append(name); more = re.match(also, rest)
        if not more:
            break
        name, left = _town(rest[more.end():], after, towns=towns); rest = left if name else rest
    return names, rest


# How far out from its middle a place is read that is named without a distance ("near Waco"), as "between Waco and
# Temple" is read with 25 miles on every side. The chip says so.
NEAR_MI = 25.0
_MARK = "qzplace"
_WHEREABOUTS = (r"\b(?:in|inside|within|near|nearby|around|outside(?: of)?|(?:close|next) to"
                r"|(?:out|up|down|over|right) by|towards?"
                r"|(?:acres?|ac|land|acreage|tracts?|parcels?|property|ranch|farm|lots?|place|something|somewhere) by"
                r"|(?:easy |good )?reach of|(?:driving|striking|commuting) distance (?:of|from|to)"
                r"|(?:outskirts|edge|vicinity|suburbs|side|part|half|end|limits|etj) of"
                r"|(?:north|south|(?:north|south)?(?:east|west)) of)\s+(?:(?:or|and)\s+)?")


@functools.lru_cache(maxsize=1)
def _regions() -> str:
    """The pattern of the REGIONS' names and of the marks that _spots() sets."""
    return rf"(?:{_names()[1]}|{_MARK}[a-z])"


def _county_first(name: str) -> bool:
    """Whether a name is more easily a county's than a town's: no town bears it, or a small one in another county."""
    return name.title() in county_names() and (name not in places() or county_of(name) != name.title()
                                               and places()[name][2] < 10_000)


@functools.lru_cache(maxsize=1)
def _no_town() -> str:
    """The pattern of those names: in "hays, comal, guadalupe" Hays is a county, for no town is called Comal."""
    return "(?:" + "|".join(sorted((c.lower() for c in county_names() if _county_first(c.lower())), key=len,
                                   reverse=True) or ["\0"]) + ")"


# the words behind which a bare name is the place asked for: "land Waco", "300 acres Waco", "looking for Waco"
_LAND_OR_WISH = (r"acres?|ac|land|acreage|tracts?|parcels?|propert(?:y|ies)|sites?|ranch(?:es)?|farms?|lots?|homesites?"
                 r"|something|anything|somewhere|anywhere|place|for sale|want|need|prefer|like|love|buy|show me|find"
                 r"|give me|(?:what|how) about|take|try|consider(?:ing)?|eyeing|(?:could|can|might|may)(?: also"
                 r"| even)? be"
                 r"|(?:looking|look|searching|search|hunting|shopping|hoping|asking|market) (?:for|in|at)")
_ONLY = (r"only|just|maybe|perhaps|possibly|mostly|mainly|preferably|ideally|strictly|really|say|like|definitely"
         r"|absolutely"
         r"|especially|specifically")


# "Waco land", "Katy homesites", "Laredo warehouse site"; and the towns whose name tells of the land itself
_ITS_LAND = (r"\s+(?:(?:industrial|commercial|residential|retail|rural|raw|vacant|undeveloped|warehouse|data ?center"
             r"|hunting|recreational|development|farm|ranch|building|investment|lakefront|waterfront|open)\s+){0,2}"
             r"(?:land|acreage|homesites?|ranchettes?|ranchland|farmland|pasture|dirt|real estate|sites?|lots?"
             r"|listings?|industrial|commercial|residential|warehouse|retail)\b"
             r"(?!\s+(?:trust|company|co|office|park|district))")
_A_SCENE = {"big lake", "big sandy", "big spring", "big wells", "blooming grove", "blue mound", "blue ridge",
            "cedar hill", "cedar park", "cross timber", "deer park", "eagle lake", "forest hill", "grand prairie",
            "highland park", "highland village", "lake city", "live oak", "log cabin", "new home", "new hope",
            "oak leaf", "oak point", "oak ridge", "orange", "orange grove", "pecan gap", "prairie view", "red oak",
            "river oaks", "rocky mound", "sandy oaks", "sun valley", "sunset valley", "three rivers", "valley view",
            "white deer", "white oak"}


def _nearest(at: tuple, among: list) -> float:
    """How far a place lies from the nearest of some others, in miles."""
    east = 69.17 * math.cos(math.radians(at[1]))
    return min(math.hypot((at[0] - x[0]) * east, (at[1] - x[1]) * 69.05) for x in among)


def _spots(t: str, towns: frozenset, whole: str) -> tuple:
    """(the sentence with a mark in place of each city or town that it names without a distance; {mark: the name}):
    "near Waco", "in Marfa or Alpine", "the Waco area", "300 acres, Temple, TX". The rules for the REGIONS then read
    the marks as names of their own, so that "not in Waco" and "just outside Waco" are told apart as they are for
    Austin. (`whole` is the sentence with what it refuses.)"""
    region, county = _names()[1], _names()[0]; runs: list = []; spots: dict = {}; back = _BACK_THERE.search(t)
    unsure: set = set()                                      # ("in Parker" may be a town, or the county)
    the = (r"(?:(?:the|greater|downtown|(?:city|town) of|(?:north|south)?[ -]?(?:east|west)(?:ern)?"
           r"|(?:nor|sou)th(?:ern)?)"
           r"\s+)*"); also = r"(?:(?:in|near|around|close to)\s+)?"
    for m in re.finditer(rf"(?<![\w'-])(?P<name>{_every_place()})(?![\w'-])(?P<state>,\s*(?:texas|tx)\b\.?"
                         r"|(?<!\bwest)\s+(?:texas|tx)\b\.?)?", t):
        name = m["name"]
        if name not in towns and (name not in cities() or name in _A_WORD or name in _A_CREEK):
            continue
        no = r"\b(?:but|not|no|never|except|avoid\w*|excluding)\s+"
        if name.title() in county_names() and t[:m.start()].endswith(" in ") and not re.search(
                rf"{no}in $", t[:m.start()]) and re.search(rf"{no}(?:in\s+)?{re.escape(name)}\b(?!\s+count)", whole):
            continue                                         # ("owns in Hays, so show me anything but Hays")
        if _county_first(name) and not m["state"] and not re.match(
                rf",\s*{(county_of(name) or chr(0)).lower()}\s+county\b", t[m.end():]):
            unsure.add(m)
        if runs and re.fullmatch(rf"{_AND}{the}", t[runs[-1][-1].end():m.start()]):
            runs[-1].append(m)
        else:
            runs.append([m])
    # (in "Cameron or Rockdale" both are towns: Rockdale is one, and the town of Cameron nearer to it than the county)
    for run in [run for run in runs if unsure & {*run}]:
        sure = [places()[m["name"]] for m in run if m["name"].title() not in county_names()]; parts: list = [[]]
        for m in run:
            if m not in unsure or sure and _nearest(places()[m["name"]], sure) < _nearest(
                    middle_of(m["name"].title()), sure):
                parts[-1].append(m)
            else:
                parts.append([])
        runs[runs.index(run):runs.index(run) + 1] = [x for x in parts if x]
    # "we saw Marfa, and want land there"
    only = back and not back["far"] and len(runs) == 1 and len(runs[0]) == 1 and not (
        re.search(rf"\b{region}\b", t) or re.match(r"\s+count(?:y|ies)\b", t[runs[0][0].end():])
        or re.search(rf"{_NO}[^,;.]*$", t[:runs[0][0].start()]))
    for run in runs:
        while run and not only and not (run[-1]["state"] or re.match(
                _AFTER_TOWN if run[-1]["name"] in towns else _AFTER_CITY, t[run[-1].end():])
                or run[-1]["name"] not in _A_WORD | _A_SCENE and re.match(_ITS_LAND, t[run[-1].end():])):
            run.pop()                                        # "near Waco, Temple University"
        listed = run and re.match(rf"(?P<join>{_AND})(?P<first>{county})(?:{_AND}{county})*\s+count(?:y|ies)\b",
                                  t[run[-1].end():])
        # ("in Burnet and Llano counties" names counties; "Taylor, Williamson County" a town and where it lies)
        while listed and run and run[-1]["name"].title() in county_names() and not (
                listed["join"].strip() == "," and county_of(run[-1]["name"]).lower() == listed["first"]):
            run.pop()
        start = run[0].start() if run else 0; pair = t.rfind(" between ", 0, start) + 8
        if not run or pair > 7 and re.fullmatch(r"\s+|[a-z .,'-]*(?:,|\s(?:and|or|to)\s)\s*", t[pair:start]):
            continue                                         # ("between Dallas, Fort Worth and Denton" is not read)
        before = "x" * (start > 160) + t[max(0, start - 160):start]; after = t[run[-1].end():]
        area = run[-1]["state"] or re.match(r"\s+(?:area|region|metro(?:plex)?|vicinity)\b", after)
        lead = re.search(rf"{_WHEREABOUTS}{the}$", before)
        if lead and re.search(r"\bthe\s+$", lead[0]) and not area:
            continue                                         # "in the meadow"
        if lead and lead[0].startswith("toward") and re.search(
                rf"\b(?:from|of|outside)\s+(?:(?:the|downtown)\s+)*(?:{region}|{_every_place()})\b[^,;.]*$",
                before[:lead.start()]):
            continue                                         # "an hour from Waco toward Hillsboro": a direction
        # (in "Kyle, can you find us", "Kyle and I want" and "Taylor is looking" a town is not what is named)
        alone = re.search(rf"(?:^|[,;.(:?!](?:\s*or\b)?|\b(?:{_LAND_OR_WISH}))\s*(?:(?:{_ONLY})\s+)*{the}$",
                          before) and re.match(
            rf"(?:\s+(?:{_ONLY}|please|pls|thanks|again|for now|if possible|too|also|as well|instead"
            r"|(?:would be|is|are)(?: (?:all|our|my|the|an?|about|just|really|pretty))* (?:best|ideal|fine"
            r"|great|good|perfect"
            r"|ok|okay|nice|wonderful|excellent|enough|preferred|preferable|(?:first|second|third|next|top|other)"
            r"(?: (?:choice|pick|option))?|choice|pick|option|favorite)"
            r"|would (?:work|do|suit|help|fit)(?: (?:us|me))?|works?|because [^,;.!?]*)\b)*"
            r"\s*(?:(?:,\s*(?:please|pls|thanks|thank you)\s*)?"
            r"(?:$|[;.)!?])|[\d,.]+\+?\s*-?ac"
            r"|(?!(?:is|are|to|by|from|that|which|and\s+(?:i|we|me|my"
            r"|he|she|they|his|her|our)|,\s*(?:can|could|would|will|please|find|show|give|get|let|help|look|i|i'm|we|do"
            rf"|what|which|how|is|are|my|his|her))\b)(?:,|{_ON}))", after)
        beside = re.search(rf"(?:\b{region}|\bcount(?:y|ies))(?:\s+(?:area|region|metro\w*))?{_AND}{also}{the}$",
                           before)
        # ("in Bastrop, wait, not Bastrop" refuses it as well; "never Brazoria" is a county's, and read as one)
        beside = beside or re.search(rf"(?:{_NO})\s+{the}$", before) and any(
            m["name"] == x["name"] for x in run for other in runs if other is not run for m in other)
        if re.search(rf"\b{_no_town()}{_AND}$", before) or re.match(rf"{_AND}{_no_town()}\b(?!\s+count)", after):
            continue                                         # (a list of counties)
        # "Waco land", "300 acres Katy homesites", "Laredo warehouse site" ("the Allen land" is a family's)
        alone = alone or run[-1]["name"] not in _A_WORD | _A_SCENE and re.match(_ITS_LAND, after) and re.search(
            rf"(?:^|[,;.(:?!]|\b(?:{_LAND_OR_WISH}|of|for|some|any|cheap|an?))\s*(?:(?:{_ONLY})\s+)*$", before)
        # "near Altair or Eagle Lake", "close to the state park or Smithville": the first is no place of the list
        other = re.search(rf"{_WHEREABOUTS}(?:[\w'.-]+,?\s+){{1,5}}?(?:or|and)\s+{the}$", before) and not re.match(
            r"\s+(?:is|are|was|has|have|wants?|needs?|and (?:i|we|me|my))\b", after)
        if only or lead or area or alone or beside or other:
            for m in run:
                spots[f"{_MARK}{chr(97 + len(spots) % 26)}"] = m
    out, end = "", 0
    for mark, m in spots.items():
        out += t[end:m.start()] + mark; end = m.end()
    return out + t[end:], {mark: m["name"] for mark, m in spots.items()}


def _out_from(t: str, towns: frozenset) -> str:
    """The sentence with a distance that is said after its place put before: "within 10 miles of georgetown" for "near
    Georgetown within 10 miles", "Georgetown area, 10 miles tops" and "near Georgetown, sewer, within 10 miles of
    town"."""
    if not re.search(r"\d\s*-?\s*mi(?:les?)?\b", t):
        return t
    place = rf"(?:{_every_place()}|{_names()[2]})(?![\w'-])(?:,?\s+(?:texas|tx)\b\.?)?"; found = 0
    town = (r"\s+(?:of|from|out of)\s+(?:(?:town|there|it|(?:the|that) (?:city|town)|city center)\b"
            r"|downtown\b(?!\s+[a-z]))")
    number_ = NUM.replace("(", "(?P<n>", 1)
    near = (rf"(?P<cmp>\b(?:no|not|any)\s+(?:(?:more|farther|further|greater)\s+(?:(?:away|out)\s+)?than|over|beyond)"
            rf"|{_NEARER}|\b(?:like|say|about|around|approx(?:\.|imately)?|maybe|roughly))")
    far = (rf"\s*(?:about\s+)?{number_}\s*-?\s*(?:miles?|mi)\b\.?"
           r"(?P<end>(?:\s+(?:or less|or closer|or so|max(?:imum)?|tops|at (?:the )?most|out|away|radius))*)"
           r"(?:\s+(?:to the\s+)?(?P<way>(?:north|south)?(?:east|west)?(?<=[ht])))?")

    # "with a highway within 2 miles of it", "rail within a mile of town": what stands right before the distance has it
    its_own = re.compile(rf"(?<![\w-]){_THING}\s*$")
    of_it = re.compile(r"(?:^|\s)(?:with|w/|and|has|having|no|an?|the|some|any)(?:\s+[\w'/-]+){1,3}\s*$")

    def moved(m) -> str:
        nonlocal found
        mid = m.groupdict().get("mid") or ""
        if its_own.search(mid) or m[0].rstrip(" )").endswith(" it") and of_it.search(mid):
            return m[0]
        first = str((re.match(place, m["which"]) or m)[0]); name = re.sub(r",?\s+(?:texas|tx)\b\.?$", "", first)
        if name not in cities() and name not in towns or name in _A_WORD and name not in towns or re.search(
                rf"(?:{_NO})(?:{_FILL})?\s*$", m.string[:m.start()]):
            return m[0]
        found += 1; way = m["side"] or m["way"] or ""
        return f" within {m['n']} miles {way} of {m['which']} {mid.strip()} , "
    which = (r"(?:\b(?:in|near|around|outside(?: of)?|close to|next to|by"
             r"|(?P<side>(?:north|south)?(?:east|west)?(?<=[ht]))(?:\s+side)?\s+of)\s+)?"
             r"(?:(?:the|greater|downtown|city of)\s+){0,3}"
             rf"(?<![\w'-])(?P<which>{place}(?:{_AND}{place}){{0,7}})(?:\s+(?:area|region|city|metro)\b)?")
    out = re.sub(rf"{which}\s*(?:[,(:]\s*)?(?:(?:but|and|ok|okay|preferably|ideally|is fine)\s+)*"
                 rf"{near}?{far}(?:{town})?\s*\)?"
                 rf"(?!\s*(?:of|from|to|off)\b)(?=\s*(?:$|[,;.)!?]|{_ON}))", moved, t)
    if not found:                                            # "near Tyler for a new sanctuary, within 8 miles of town"
        out = re.sub(rf"{which}(?P<mid>(?:(?!\b(?:near|in)\s+{place})[^.;])*?)[,(]?\s*{near}{far}{town}\)?", moved, t)
    return re.sub(rf"\b{number_}\s*-?\s*(?:miles?|mi)\s+radius\s+(?:(?:of|from|around)\s+)?(?={place})",
                  lambda m: f"within {m['n']} miles of ", out)


@functools.lru_cache(maxsize=1)
def _windy() -> tuple:
    """The towns whose own name begins with a direction, {("n", "richland hills"): "north richland hills"}, and the
    pattern of what follows it."""
    names = {(name[0], name.split(" ", 1)[1]): name for name in places()
             if re.match(r"(?:north|south|east|west) ", name) and name.split(" ", 1)[1] not in REGIONS}
    return names, "|".join(sorted({re.escape(x) for _, x in names}, key=len, reverse=True)) or "\0"


@functools.lru_cache(maxsize=1)
def _background() -> tuple:
    """The patterns of where the one who asks lives, works, was or had a place, which is not where the land is to be ("I
    live in Austin and want land near Marfa", "we sold our place near Decatur"), and of a move ("from Dallas to")."""
    place = (rf"(?:{_names()[1]}|{_every_place()}|{_names()[0]}\s+(?:county|co\b\.?))(?![\w'-])"
             r"(?:,?\s+(?:texas|tx)\b\.?)?(?:\s+area\b)?")
    firm = r"(?:compan(?:y|ies)|firm|offices?|hq|headquarters|clients?|buyers?|builders?|developers?|investors?|couple"
    own = (rf"{firm}|parents|folks|family|kids?|sons?|daughters?|sisters?|brothers?|mom|mother|dad|father|wife|husband"
           r"|partner|boss|friends?|in-laws|grand(?:parents|kids)|jobs?|church|plant|shop|reunion|lake house|house"
           r"|home)")
    so = r"(?:currently|now|already|all|both|still|always|usually|just|recently|only|mostly|also|once|first)"
    lives = (r"(?:live[sd]?|living|resid(?:e[sd]?|ing)|work(?:s|ed|ing)?|teach(?:es|ing)?|taught|stud(?:y|ies|ied|ying)"
             r"|based|located|headquartered|stationed|retired|moved|relocat(?:ed|ing)|came|come|coming|grew up"
             r"|born(?: and raised)?|raised|hail|honeymooned|vacation(?:ed)?|used to \w+|office"
             r"|(?:goes|go|went) to (?:school|work|church|college)|(?:goes|go|went|commutes?|drives?|drove|fl(?:y|ies)"
             r"|travels?)(?=\s+(?:to|from)\b))")
    had = (r"(?:had|owned|sold|lost|rented|leased|farmed|ranched)\s+"
           r"(?:(?!(?:and|but|or|so|for|that|which|who|in|near|on|around)\b)[\w'-]+\s+){0,4}?"
           r"(?:places?|ranch|farm|house|home|land|property|lot|cabin|acreage|acres|shop|business)")
    spent = r"spent\s+(?:(?!look|search|hunt|try|land|acres?|in\b)[\w'-]+\s+){0,3}[\w'-]+"
    at = r"(?:in|near|around|outside(?: of)?|from|by|at|to|out of)\s+(?:the\s+)?"
    clauses = "|".join((
        rf"(?:i|we|he|she|they|who|{own})\s+(?:(?:am|are|is|was|were|have|has|had|{so})\s+)*"
        rf"(?:{lives}|{had}|{spent})\s+(?:(?:here|over|down|up|out|back)\s+)?{at}",
        rf"(?:i am|i['’]?m|we are|we['’]re|(?:i|we) w(?:as|ere)|(?:{own})\s+(?:is|are))\s+(?:{so}\s+)*(?!to\b){at}",
        r"(?:hotel|motel|apartment|staying|vacationing)\s+(?:in|at|near)\s+",
        rf"sold (?:my|our)\s+(?:[\w'-]+\s+){{1,3}}?{at}", r"(?:leaving|fleeing|escaping)\s+",
        r"(?:mov(?:e|ed|ing)|relocat(?:e|ed|ing))\s+(?:(?:here|down|up|over)\s+)*from\s+",
        r"(?:mov(?:e|ing)|relocat(?:e|ing))\s+(?:(?:my|our|his|her|the)\s+[\w'-]+\s+)?(?:from|out of|away from)\s+",
        rf"(?:{firm}|outfit|group|business|contractor|operator|crew|church|broker|agent|guy))\s+out of\s+",
        r"(?:commut\w+|driv\w+|drove|travel\w*|fly(?:ing)?|trips?)\s+(?:(?!from\b)[\w'-]+\s+){0,4}?from\s+"
        rf"{place}\s+to\s+",
        # ("based in Dallas, looking near Tyler"; "located in Waco" is the land)
        rf"(?:(?<=[.;!?,:(] )|^\s*)(?:(?:{so}|originally)\s+)*(?:born(?: and raised)?|raised|grew up|living"
        rf"|based|working"
        rf"|employed|stationed|headquartered)\s+{at}"))
    also = (rf"(?:,?\s+(?:and|but|then)\s+(?:(?:am|are|is|was|were|have|has|had|{so})\s+)*"
            rf"(?:{lives}|{had}|{had.replace('(?:had|', '(?:have|own|', 1)}|{spent})\s+{at}{place})*")
    return re.compile(
        rf"(?:\b|(?=\s))(?:{clauses}){place}(?!\s+to\b)(?:\s+(?:right now|now|already|daily|weekly"
        rf"|every (?:day|week|month)|(?:\w+ )?days a week|for years|last \w+)\b)?{also}"
        rf"|\b(?:mov(?:e|es|ed|ing)|relocat\w+)\s+(?:(?!to\b)[\w'-]+\s+){{0,3}}?(?:from|out of|away from)\s+{place}"
        rf"(?=\s+to\b)|\b(?:an?|our|my|the|for|some)\s+{place}(?:[- ]based)?\s+{firm})\b"
        rf"|\b{firm})\s+(?:in|from|near|outside)\s+{place}(?=,?\s+(?:who|that|wants?|needs?|seek\w*|looking|is|are"
        r"|has|have)\b)"), re.compile(
        rf"\b(?:mov(?:e|es|ed|ing)|relocat\w+|transfer\w*|expand\w*)\s+(?:(?!from\b)[\w'-]+\s+){{0,4}}?"
        rf"(?:(?:from|out of)\s+{place}\s+to\s+|(?:(?:back|down|up|over|out)\s+)?to\s+)(?:the\s+)?(?={place})")


@functools.lru_cache(maxsize=1)
def _spoken_of() -> tuple:
    """The patterns of a place that a sentence only speaks of, in a clause of the one who asks that wishes for nothing
    ("I farm around Sunray", "we lost our lease near Junction", "our church in Pflugerville is hoping to find"), and of
    the places that it may ask for. What stands in such a clause is not read where another place is asked for."""
    county, region, city = _names()
    place = (rf"(?:{county}\s+(?:county|co\b\.?)|{region}|{city}|{_every_place()})(?![\w'-])"
             r"(?:,?\s+(?:texas|tx)\b\.?)?(?:\s+area\b)?")
    # the words of a wish, of what may be and of a refusal: with one of them the clause is no statement
    wish = (r"(?:want|need|look(?:s|ing)?\b|search|seek|find|buy|purchas|get\b|getting|like|love|hop(?:e|ing)|wish|plan"
            r"|interest|prefer|consider|show|acquir|think|settl|expand|invest|try|aim|intend|open\b|after\b"
            r"|mov(?:e|ing)"
            r"|relocat|would|could|can\b|can't|cannot|will\b|won't|may\b|might|should|must|shall|be\b|not\b|no\b"
            r"|never|nothing|tired|sick|hate|avoid|leav|away|but\b|so\b|if\b|or\b|somewhere|anywhere|something"
            r"|anything|preferabl|ideal|only\b|maybe|perhaps|please|asking|budget|target|criteria|first choice"
            r"|for\b(?!\s+[\w-]+(?:\s+[\w-]+)?\s+(?:years?|months?|weeks?|decades?)\b)"
            r"|to\b(?!\s+(?:work|school|church|college|town)\b))|\w+(?:'d|'ll|n't)\b")
    ours = (r"(?:my|our)\s+(?!(?:[\w'-]+\s+){0,3}?(?:new|next|future|second|other|ideal|dream|search|preference"
            r"|goal|focus"
            r"|choice|pick|project|sites?|tracts?|land|lots?|plans?|hopes?)\b)")
    role = (r"(?:broker|agent|realtor|builder|developer|investor|rancher|farmer|grower|teacher|nurse|couple|family"
            r"|contractor|veteran|retiree|widow|engineer|trucker|welder|doctor|attorney|lawyer|businessman"
            r"|hunter|pastor"
            r"|student|native|buyer|guy)")
    near = r"(?:in|near|around|outside(?: of)?|from|by|at|out of|on)\s+(?:the\s+)?"
    says = "|".join((
        r"(?:i|we|he|she|they|my wife and i|my husband and i)(?:'(?:m|ve|re|s))?\s+"
        rf"(?:(?!{wish})[\w'-]+\s+){{1,9}}?(?:{near}{place}(?!\s+to\b)|outside(?: of)?\s+{county}(?![\w'-]))",
        rf"{ours}(?:(?!{wish})[\w'-]+\s+){{1,4}}?{near}{place}(?=,?\s+(?:is|are|was|were|has|have|had|wants?|needs?"
        r"|would|will|just|who|that)\b)",
        rf"(?:(?<=[.;!?,:(] )|^\s*)(?:(?!{wish})[\w'-]+\s+){{0,3}}?{role}\s+{near}{place}(?=\s+(?:here|looking"
        rf"|searching"
        r"|seeking|hoping|trying|wants?|needs?|who|that|with|and|is|are|has|have)\b|\s*[,.;:!?])",
        # ("Lost our lease near Junction, now want Hutto", "Looked at Burnet County, now want Lampasas")
        rf"(?:(?<=[.;!?,:(] )|^\s*)(?:(?:already|just|recently|also|once|have|had)\s+)*"
        rf"(?:(?:lost|sold|left|had|rented|leased|farmed|ranched|owned|closed)\s+(?:my|our|an?|the|his|her|their)\s+"
        rf"(?:(?!{wish})[\w'-]+\s+){{1,5}}?{near}|(?:left|visited|toured|saw|tried|checked out|drove through"
        rf"|(?:looked|searched|hunt(?:ed)?|lived?|work(?:ed)?|farmed|ranched)\s+(?:at|in|near|around|by"
        rf"|outside(?: of)?))\s+"
        rf"(?:(?:the|downtown)\s+)?){place}(?!\s+to\b)(?:\s+(?:and|or)\s+{place}(?!\s+to\b))?",
        rf"retir(?:ing|ed|es?)\s+(?:(?!to\b)[\w'-]+\s+){{0,6}}?from\s+(?:(?!to\b)[\w'-]+\s+){{1,4}}?"
        rf"(?:in|at|near)\s+{place}",
        rf"(?:(?:have|has)\s+)?(?:been\s+)?(?:looked|looking|searching|hunting|shopping)\s+(?:at|in|around|near)\s+"
        rf"{place}\s+for\s+(?:(?:(?:over|about|almost|nearly|more than|well over)\s+)?[\w-]+\s+(?:years?|months?"
        r"|weeks?)|a (?:long )?while|years|months|weeks)\b",
        rf"(?:(?:being|getting)\s+)?(?:in|near|around|by|close(?:r)? to)\s+{place}\s+(?:is|would be|might be)\s+an?\s+"
        r"(?:(?:big|huge|definite|real|nice)\s+)?(?:plus|bonus|nice[- ]to[- ]have)\b"))
    return re.compile(rf"(?<![\w'-])(?:{says})"), re.compile(
        rf"(?<![\w'-])(?:(?P<town>{city}|{_every_place()})|{region}|{county}\s+(?:count(?:y|ies)|co)"
        rf"|(?<= in ){county}(?=\s*(?:$|[,;.]|(?:or|and)\b)))(?![\w'-])")


def _set_aside(t: str, towns: frozenset) -> tuple:
    """(the sentence without the clauses that only speak of a place, where it asks for another; those clauses): "I farm
    around Sunray and need a half section in Moore County". Where it names no other, that place is the best guess there
    is, and is read; but "we run a camp outside Medina" asks for nothing outside Medina."""
    says, names = _spoken_of(); told: list = []; bare = says.sub(" , ", t)
    if bare == t:
        return t, told
    asked = not _BACK_THERE.search(bare) and any(
        not m["town"] or m["town"] in towns or m["town"] in cities() and m["town"] not in _A_WORD
        for m in names.finditer(bare))

    def aside(m) -> str:
        if not asked and not re.search(r"\boutside(?: of)?\s+(?:the\s+)?[\w' -]+$", m[0]):
            return m[0]
        told.append(re.sub(r"^(?:my wife and i|my husband and i|i|we|he|she|they)(?:'\w+)?\s+", "",
                           " ".join(m[0].split())))
        return " , "
    return says.sub(aside, t), told


# where somebody works is no use of the land: "I work at the plant in Bay City"
_AT_WORK = re.compile(
    r"\b(?P<work>work(?:s|ed|ing)?|jobs?|employed|shifts?|career)\s+(?:at|for|with)\s+(?:(?:the|an?|our|my|his"
    r"|her)\s+)?"
    r"(?:(?!(?:in|near|at|and|or|to|on)\b)[\w'&-]+\s+){0,3}?(?:plant|factory|refinery|mill|warehouse|mine|data center"
    r"|distribution center|port|airport|prison|base|yard)\b")


# (what it says of that place all the same: "close to work", "within an hour of them", "land there")
_BACK_THERE = re.compile(
    r"\b(?:(?:near|close(?:r|st)? to|by|around|of|next to|(?<!work )(?<!works )(?<!working )from)\s+"
    r"(?:there|them|her|him|here|work|home|family|school|church"
    r"|(?:my|our|the|his|her|their)\s+(?:work|jobs?|office|parents|folks|family|kids"
    r"|sons?|daughters?|sisters?|brothers?|mom|dad|school|plant|shop)|downtown(?!\s+[a-z])"
    r"|(?:the )?city center(?!\s+of\b))\b"
    r"|(?:land|acres|acreage|something|anything|more|places?|property|tracts?|back|out|over|up|down)\s+(?:there|here"
    r"|nearby|close by)\b|(?:near|close to|next to|adjacent to|beside|by|around) it\b|(?:in|around) (?:that"
    r"|the same|this) (?:area|town|county)"
    r"|(?P<far>(?:\w+\s+)?(?:hours?|minutes?|mins?|miles?)\s+away|(?:short|long|quick|easy)\s+commute"
    r"|within\s+(?:(?:about|an?|one|two|three|half|\d+)\s+)+(?:hours?|hrs?|minutes?|mins?|miles?)\b"
    r"(?!\s+(?:of|from|to|drive (?:of|from|to))\b))|commut\w+)")


def _at_home(t: str, towns: frozenset) -> tuple:
    """(the sentence without the places where the one who asks lives, works or was, unless it wants to be near them;
    what it said of them; how far from them, where nothing else tells it): "I grew up in Pampa, but want land near
    Marfa"."""
    lives, moves = _background(); names = rf"(?<![\w'-])(?:{_names()[1]}|{_every_place()})(?![\w'-])"
    t = moves.sub(" , near ", t)                             # (not "we are near", which is where they are)
    two = [m[0] for m in re.finditer(names, t) if m[0] in towns or m[0] in cities() and m[0] not in _A_WORD]
    middle = re.compile(
        r"\b(?:(?:in[- ])?between(?: (?:the two|them|those|these|both)(?: (?:two|places|towns|cities))?)?"
        r"|in the middle(?: of (?:the two|them|both))?)(?=\s*(?:$|[,;.!?)]))"); said: list = []
    if len(two := list(dict.fromkeys(two))) == 2:            # "in Midland, and my job in Big Spring: between the two"
        t = middle.sub(f"between {two[0]} and {two[1]}", t)
    else:
        said = [m[0] for m in middle.finditer(t)]
    left = lives.sub(" , ", t)
    if left == t:
        return t, [], said
    if back := _BACK_THERE.search(left):
        return t, [], said + ([back["far"]] if back["far"] else [])
    return left, [re.sub(r"^(?:i|we|he|she|they|who)\s+", "", " ".join(m[0].split())) for m in lives.finditer(t)], said


def _in_full(t: str) -> str:
    """The sentence with a direction that is written short before a place in full: "NW of Fort Worth", "S. Waco",
    "southside Waco"; and "just south of Waco" for "not far south of Waco"."""
    place = (rf"(?:(?:the|downtown)\s+)?(?:{_names()[1]}|{_every_place()}|{_names()[0]}\s+count(?:y|ies)"
             r"|(?:central\s+)?(?:texas|tx))(?![\w'-])")
    winds = {"n": "north", "s": "south", "e": "east", "w": "west"}; names, own = _windy()
    every = rf"(?<![\w'-])(?P<x>{_names()[1]}|{_every_place()})"
    t = re.sub(rf"{every} 'n'? (?={every[11:].replace('?P<x>', '?:')}\b)", r"\g<x> and ", t.replace(" n ", " 'n "))
    t = re.sub(rf"{every}[- ]?ish\b", r" near \g<x> ", t)
    t = re.sub(rf"\b(out|over|up|down|anything|something|somewhere|land|acres|ac) {every} way\b", r"\1 near \g<x>", t)
    t = re.sub(rf"{every} (outskirts|suburbs)\b", r"\2 of \g<x>", t.replace(" 'n ", " n "))
    t = re.sub(rf"{every}(?:'s)? (north|south|east|west)(?:ern)? side\b", r"the \2 side of \g<x>", t)
    t = re.sub(rf"(?<![\w'./&-])([nsew])\.? ({own})(?![\w'-])", lambda m: names.get(m.group(1, 2), m[0]), t)
    t = re.sub(rf"\bwithin {NUM.replace('(', '(?:', 1)}\s*(?:to|-|or)\s*(?=\d[\d.]*\s*(?:mi\b|miles?\b))", "within ", t)
    t = re.sub(r"(?<![\w'./&-])(?:(?P<a>[ns])\.?[ -]?(?P<b>[ew])\b\.?|(?P<c>[nsew])\b\.?)"
               rf"(?=\s+(?:side\s+)?of\s+[a-z\d]|\s+{place})",
               lambda m: winds.get(m["a"], "") + winds.get(m["b"] or m["c"], ""), t)
    t = re.sub(rf"\b(north|south|east|west)side(?=\s+(?:of\s+)?{place})(?:\s+of\b)?", r"\1 side of", t)
    return re.sub(r"\bnot (?:(?:too|very|so|that|all that|really|overly) )?far "
                  r"(?=(?:to the )?(?:north|south)?(?:east|west)?(?<=[ht]) of\b)", "just ", t)


_WAY = (r"(?:(?:just|due|right|immediately|directly)\s+)?\b(?P<way>north[ -]?east|north[ -]?west|south[ -]?east"
        r"|south[ -]?west|north|south|east|west)")


def _way(said: str) -> tuple:
    """A direction as (how far east, how far north): "northwest" is (-1, 1)."""
    return ("east" in said) - ("west" in said), said.startswith("north") - said.startswith("south")


def _sides(t: str, spots: dict) -> tuple:
    """([(east, north, lon, lat)] of the sides of places that a sentence asks for, the sentence with the places alone,
    what is not read of it): "west of Fort Worth" is near it, and on that side of its middle; "northern Bell County" the
    northern half of its box. What lies north of a county is not in it, and is left open."""
    out: list = []; told: list = []; county, region = _names()[0], _regions()
    the = r"(?:(?:the|greater|downtown|city of)\s+)*"

    def side(m) -> str:
        place = m["place"]; at = places().get(spots.get(place, place))
        if m["off"] and m["of"] and not m["part"]:           # "far south of Waco": how far is not said
            told.append(" ".join(m[0].split())); return " , "
        if m["both"]:                                        # "north and west of Austin": two sides
            told.append(" ".join(m[0].split())); return f" near {place} " if at else " , "
        if m["several"]:                                     # "northern Bell and McLennan counties"
            told.append(" ".join(m[0].split())); return " , " if m["of"] and not m["part"] else f" in {place} "
        if m["county"]:
            if m["of"] and not m["part"]:                    # "north of Travis County"
                told.append(" ".join(m[0].split())); return " , "
            name = next(c for c in county_names() if c.lower() == m["county"])
            out.append((*_way(m["way"]), *middle_of(name))); return f" in {m['county']} county"
        if not at:                                           # "west of the Hill Country", "north central Texas"
            told.append(" ".join(m[0].split()))
            return " , " if m["of"] and not m["part"] or place.endswith("texas") else f" in {place} "
        out.append((*_way(m["way"]), *at[:2])); return f" near {place} "
    off = (r"(?P<off>\b(?:far|way|deep|(?<!\ba )(?<!the )(?<!gas )(?<!oil )(?<!water )(?<!with )(?<!and )well)\s+"
           r"(?:to\s+the\s+)?)?")
    left = re.sub(rf"{off}{_WAY}(?P<both>(?:\s+(?:and|or)\s+(?:north|south|east|west)[a-z]*)*)"
                  rf"(?:(?:ern)?(?P<part>\s+(?:side|part|half|end|edge|portion|section|quarter))?(?P<of>\s+of)"
                  rf"|(?:ern)?)\s+{the}(?P<place>{region}\b(?!\s+count)|(?P<county>{county})\s+county\b"
                  rf"|(?P<several>{county}(?:{_AND}{county})+\s+count(?:y|ies)\b))", side, t)
    return out, left, told


def _between(t: str, towns: frozenset = frozenset()) -> tuple:
    """((two cities), the sentence without them, what is not read of it) of "between San Antonio and Austin", or
    (None, the sentence, …). The second is a city whatever follows it, "county" aside: "between San Antonio and Austin
    highway frontage"."""
    m = re.search(r"between\s+(?:downtown\s+)?([a-z .'-]+?)(?:,?\s+(?:texas|tx)\b\.?)?\s+(?:and|or"
                  r"|to)\s+(?:downtown\s+)?"
                  r"([a-z][a-z.,' -]*)", t) or re.search(     # "from Waco to Temple", "the Waco to Temple corridor"
        r"\bfrom\s+([a-z .'-]+?)(?:,?\s+(?:texas|tx)\b\.?)?\s+to\s+([a-z][a-z.,' -]*)", t) or re.search(
        rf"\b({_every_place()}|{_names()[1]})\s+to\s+((?:{_every_place()}|{_names()[1]})\s+corridor\b)", t)
    one, two = (re.sub(r"^(?:dfw|dallas-fort worth)\b", "dallas", x) for x in m.group(1, 2)) if m else ("", "")
    other, rest = _town(two, t[m.end():], r"(?![\w'-])(?!\s+count(?:y|ies)\b)", towns) if m and (
        one in cities() or one in towns) else ("", "")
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
    county, region = _names()[0], _regions()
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
    county, region = _names()[0], _regions()
    one = rf"(?:(?:the |greater )*(?:{region}\b(?! count)|{county}\s+count(?:y|ies)\b))"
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


def _kept_out(t: str, spots: dict | None = None) -> tuple:
    """([(what to say, its counties)] of the places a sentence keeps out of, the sentence without them, and what it
    leaves open: "not near Houston, Austin area" may mean either of the second). Of the cities and towns that `spots`
    holds (_spots) all is left open: how far is not near one is not said."""
    out: list = []; vague: list = []; county, region = _names()[0], _regions(); spots = spots or {}
    listed = (rf"(?:the |greater )*(?:{region}\b(?! count)(?: (?:area|region|basin))?"
              rf"|{county}\b(?: count(?:y|ies)\b)?)")
    whole = r"\b(?:avoid(?:ing)?|exclud(?:e|ing)|skip(?:ping)?|omit(?:ting)?|without|(?:rul|leav)(?:e|ing) out)"
    # (a "no" over a place and what is joined to it is said of each)
    t = re.sub(rf"(?P<no>{whole}|{_NO})(?P<what>(?:\s+(?:in|near|anything|any|land|tracts?|within"
               rf"|inside))*\s+{listed}(?:{_PLACES}{listed})*)(?P<join>\s*,?\s+(?:and|or|nor)\s+|\s*,\s*)(?={_ITEM})",
               lambda m: f"{m['no']}{m['what']} ; {m['no']} " if re.search(r"\b(?:or|nor)\b", m["join"]) or
               re.match(whole, m["no"]) and "and" in m["join"] else m[0], t)
    # (the counties of a region that is named: "Houston area, no Galveston")
    within = {c.lower() for k in set(re.findall(rf"\b{region}\b", t)) for c in REGIONS.get(k, ())}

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
        plain = re.sub(rf"\b{region}\b(?! count(?:y|ies))",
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
        regions = [x[0] for x in re.finditer(rf"\b{region}\b(?! count(?:y|ies))", what)
                   if not (counties and x[0].title() in county_names())]
        if regions:
            if m["how"] is not None and (
                    re.search(r"\b(?:just|right|immediately)\b", m["how"]) or not m["how"].strip()
                    and all(k in cities() or k in spots for k in regions)
                    and not re.search(r"\b(?:area|region|metro\w*|greater)\b", what)):
                vague[:] = [x for x in vague if x not in m["what"]]
                return m[0]                                  # "just outside Austin", "land outside Austin": near it
            if towns := [k for k in regions if k in spots]:  # "not near Waco", "anywhere outside Waco or Temple"
                own = re.search(rf"{towns[-1]}, ({_names()[0]}) county$", m[0])
                if own and county_of(spots[towns[-1]]).lower() == own[1]:
                    vague.append(" ".join(m[0].split())); return " , "         # "not in Tyler, Smith County"
                only = len(towns) == len(regions) and not counties
                vague.append(" ".join((m[0] if only else f"{m['no']} {' or '.join(towns)}").split()))
            for k in [k for k in regions if k not in spots]:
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


class Places(NamedTuple):
    """The places that a sentence asks for: its `counties` and its `regions` (of REGIONS), either of which will do; its
    cities and towns without a distance (`near`), any of which will do, and whether one of the counties would do as well
    (`either`: "Waco or Bell County") or a tract is wanted in both ("Salado, Bell County"); the sentence without all
    these (`rest`); and what stands beside a closer place, and is not read (`aside`)."""
    counties: list
    regions: list
    near: list
    either: bool
    rest: str
    aside: list


def _reaches(town: str, county: str, miles: float = NEAR_MI) -> bool:
    """Whether a circle of these miles round the middle of a town reaches into a county."""
    x, y = places()[town][:2]; east = 69.17 * math.cos(math.radians(y))
    for name, _, rings in _county_lines():
        for ring in rings if name == county else ():
            at = [((q[0] - x) * east, (q[1] - y) * 69.05) for q in ring]
            for (ax, ay), (bx, by) in zip(at, at[1:] + at[:1]):
                dx, dy = bx - ax, by - ay; k = -(ax * dx + ay * dy) / ((dx * dx + dy * dy) or 1)
                k = min(1.0, max(0.0, k))
                if math.hypot(ax + k * dx, ay + k * dy) <= miles:
                    return True
    return county_of(town) == county


def _asked(t: str, closer: tuple, spots: dict, refused: set, sided: set) -> Places:
    """The places asked for: "in Austin or San Antonio", "in Harris County or DFW", "near Salado in Bell County". Those
    that are `refused` as well are told and not read; of those `sided` the side is, and they are not told."""
    region = _regions(); regions: list = []; counties, aside, t = _counties(t)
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

    def tell(m) -> None:
        """What stands beside a closer place goes down as not read, with its word of place."""
        lead = re.search(rf"(?:\b(?:in|near|within|around|close to|(?:north|south)?(?:east"
                         rf"|west)?(?<=[ht]) of)\s+"
                         r"(?:(?:an?|the|greater|downtown)\s+)*)?$", t[:m.start()])
        if spots.get(m[0], m[0]) not in sided:
            aside.append((lead[0] if lead else "") + m[0])
    n = 0
    for places, both in groups:
        listed = [m for m in places if m[0] not in spots]
        for m in listed:
            if m[0] == "\uF8FF":
                continue
            if not closer and (both if any(x[0] == "\uF8FF" for x in places) else not n and not counties):
                regions += [m[0]] * (m[0] not in regions)
            elif any(county_of(x) in REGIONS[m[0]] for x in closer) and not re.search(
                    r"\bor\s+(?:(?:in|near|around|the)\s+)*$", t[:m.start()]):
                regions += [m[0]] * (m[0] not in regions)    # "within 10 miles of Fredericksburg in the Hill Country"
            elif m[0] not in closer and not any(c in REGIONS[m[0]] for c in counties) and all(
                    REGIONS[m[0]] != REGIONS[k] for k in regions):
                tell(m)
        n += bool(listed)
    near: list = []; either = False
    also = r"(?:\s+(?:area|region))?\s+(?:too|also|as well|would (?:also )?(?:work|do))\b"
    for listed, both in groups:
        marks = [m for m in listed if m[0] in spots]; names = [spots[m[0]] for m in marks]
        read = [m for m in listed if m[0] == "\uF8FF" or m[0] in regions]
        if marks and near and not closer and not either and not read and not refused & {*names} and all(
                not counties or any(_reaches(x, c) for c in counties) for x in names):
            near += [x for x in names if x not in near]; continue    # "in Argyle, flat, close to Denton": near either
        if marks and not near and not closer and not refused & {*names}:
            # "Waco or Bell County", "Dallas, Waco": either will do; "Hill Country, Fredericksburg area": both
            if read and (both or any(m[0] in cities() and not re.match(r"\s+(?:area|region|metro)", t[m.end():])
                                     for m in read)):
                near, either = names, True
            elif counties and not {county_of(x) for x in names} & {*counties} and (
                    re.match(also, t[marks[-1].end():]) or re.search(
                        r"\b(?:also|would|could|might) (?:look at|consider|take|try|do)\s+(?:(?:near|around|in)\s+)?$",
                        t[:marks[0].start()])):
                near, either = names, True
            elif not counties and not all(county_of(x) in REGIONS[k] for x in names for k in regions):
                near = names                                 # "East Texas, around Jasper": the town says it closer
                for m in [m for among, _ in groups for m in among if m[0] in regions]:
                    tell(m)
                regions.clear()
            elif not counties or any(_reaches(x, c) for x in names for c in counties):
                near = names                                 # "near Temple in McLennan County": what is both
        if near is not names:
            for m in marks:
                tell(m)
    return Places(counties, regions, near, either, re.sub(rf"\uF8FF|\b{region}(?![\w-])", " , ", t), aside)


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
    t = re.sub(rf"(?<=\d) (?:more|additional|extra) (?=acres\b)", " ", t)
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
    t = re.sub(rf"\b(?:an|one|1) acre (?:or|to) ({_SMALL})\b(?! (?:acres?|miles?|hundred|thousand|million)\b)",
               lambda m: f"1 to {_figure([m[1]])} acres", t)
    land = (r"(?:wooded|open|cleared|flat|level|good|nice|usable|raw|unrestricted|contiguous|rural|quiet|pretty|private"
            r"|fenced|sandy|secluded|high|dry|irrigated|buildable|undeveloped|mostly|heavily|partially|of)")
    t = re.sub(rf"(?<![\w.,$]){NUM} (or|to) {NUM} ((?:{land} ){{1,3}})(?=acres?\b)", r"\1 \2 \3 acres \4", t)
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
    # "nothing within 10 miles of anywhere near Waco": the distance is to Waco
    t = re.sub(r"\b(miles? (?:of|from)) (?:any(?:where|place| ?where|thing| place| part) )?"
               r"(?:near|close to|around|inside|outside|in|of)(?: of)? (?=[a-z])", r"\1 ", t)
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


def reach_label(thing: str, miles: float, t: str = "") -> str:
    """A reach in words, with how far out its layer is searched where that is less."""
    road = any_road(thing, t)
    return (f"{'freeway exit' if thing == 'exit' else thing} within {miles:g} mi" + f" ({road})" * bool(road)
            + f" (the layer is searched {THINGS[thing][2]:g} mi out: one farther off is not found)"
            * (miles > THINGS[thing][2]))


def any_road(thing: str, t: str) -> str:
    """What is said where a sentence names its road by a number: "within 5 miles of I-35"."""
    road = {"interstate": r"\b(?:i|ih|interstate)[ -]?\d{1,3}[cew]?\b",
            "highway": r"\b(?:highway|hwy)[ -]?\d"}.get(thing)
    return f"the index measures the nearest {thing}, not which one" if road and re.search(road, t) else ""


def in_miles(miles: float) -> str:
    """"1 mile", "2.5 miles"."""
    return f"{miles:g} mile" + "s" * (miles != 1)


def berth_label(thing: str, miles: float, unit: str) -> str:
    """A berth in words. A tract with no figure passes: the pass found none within its reach, or has not run there."""
    _, _, out, name = THINGS[thing]
    return (f"at least {miles:g} {unit} from {name}, measured from the centroid ("
            + (f"the layer is searched {out:g} mi out; " if miles > out else "") + "unstamped parcels pass)")


class Distances(NamedTuple):
    """The distances of a sentence: `reach` ("within 2 miles of a highway") and `berth` ("at least 2 miles from a
    highway", "no highway within 2 miles") by thing, `near` and `away` the (name, miles) of cities and towns (near any
    of the first, and away from all of the second), `sides` the side of one ("20 miles north of Austin"; _sides()),
    `aside` what a distance that was read says besides, `rest` the sentence without its berths and its cities', and
    `unread` the sentence without any distance that was read."""
    reach: dict
    berth: dict
    near: list
    away: list
    sides: list
    aside: list
    rest: str
    unread: str


def distances(t: str, towns: frozenset = frozenset()) -> Distances:
    """Every distance the sentence gives to a thing the index measures one to, or to a city or one of these towns."""
    reach: dict = {}; berth: dict = {}; near: list = []; away: list = []; aside: list = []; held: list = []
    sides: list = []; wards: list = []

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
        names, rest = _towns(m["what"].replace("dallas-fort", "dallas or fort"), m.string[m.end():], towns, not far)
        # "within 10 miles of Waco or within 5 of Temple": either will do
        also = bool(near and names) and far is False and bool(re.search(r",\s*or\s+$", m.string[:m.start()]))
        if not names or far is None or near and not far and not also or not m["no"] and not also and denied(
                m.string[:m.start()]) is not False:
            return m[0]
        if _NO_AFTER.match(rest + m.string[m.end():]):       # "within 10 miles of Waco is not required"
            return m[0]
        if far:                                              # "at least 10 miles from Waco or Temple": from both
            away.extend((name, number(m["n"])) for name in names)
        else:                                                # "within 10 miles of Waco or Temple": of either
            near.extend((name, number(m["n"])) for name in names)
        if m["way"]:                                         # "20 miles north of Austin"
            sides.append((*_way(m["way"]), *places()[names[0]][:2])); wards.append(f"{m['way']} {m['of']} {names[0]}")
        if sides and not far and near[1:]:                   # (a side is one place's, and narrows it alone)
            aside.extend(wards); wards.clear(); sides.clear()
        return " , " + rest

    def ring(m) -> str:                                      # "between 1 and 5 miles from an interstate"
        lo, hi = number(m["lo"]), number(m["n"]); found = items(m["what"]) if m["what"] else []
        name, rest = _town(m["place"] or "", m.string[m.end():], towns=towns)
        if (m["no"] or lo >= hi or denied(m.string[:m.start()]) is not False or not found and (not name or near)
                or found and m["way"]
                or m["to"] == "and" and m["cmp"] != "between"):      # "rail within 1 mile and 20 miles from Waco"
            return m[0]
        if not found:
            near.append((name, hi))
            if m["cmp"] != "within":
                away.append((name, lo))
            if m["way"]:                                     # "5 to 10 miles south of Waco"
                sides.append((*_way(m["way"]), *places()[name][:2])); wards.append(f"{m['way']} of {name}")
            return " , " + rest
        thing, _, _, cut = found[0]
        if m["cmp"] != "within":
            berth.setdefault(thing, lo)
        return keep([thing], hi, False, m[0][:m.start("what") - m.start() + cut]) + m["what"][cut:]
    lo, n = NUM.replace("(", "(?P<lo>", 1), NUM.replace("(", "(?P<n>", 1)
    far, of, lead = _FAR.replace(NUM, n, 1), r"\s+(?P<of>of|from|to)\s+", rf"(?:(?P<no>{_NO}{_FILL})\s+)?"
    way = r"(?:\s+(?:due\s+)?(?P<way>(?:north|south)?(?:east|west)?(?<=t|h)))?"
    s = re.sub(rf"{lead}(?:(?P<cmp>between|within|from)\s+)?{lo}\s*(?:(?:miles?|mi)\s+)?(?P<to>and|to|-)"
               rf"\s*{n}\s*(?:miles?|mi)\b\.?(?:\s+away)?{way}{of}"
               rf"(?:(?P<what>{_LIST})|(?:downtown\s+)?(?P<place>[a-z][a-z.' -]*))", ring, t)
    s = re.sub(r"(?P<of>(?:miles?|mi)\b\.?\s*(?:(?:or (?:more|less|farther|further|closer)|plus)\s+)?(?:away\s+)?"
               rf"(?:of|from|to)\s+)?{lead}(?P<what>{_LIST})"
               rf"(?:\s+(?:is|are|lies?|that|which|located|lying|access))*\s+(?:(?P<not>{_NO})\s+)?{far}"
               rf"(?!\s+(?:of|from)\s+(?!{_HERE})|\s+to\s+{_LIST})(?:\s+(?:of|from|to)\s+{_HERE})?", ahead, s)
    s = re.sub(rf"{lead}{far}{of}(?P<what>{_LIST})", after, s)
    was = ""
    other = rf"(?<![\w-])(?:{_NO}|{_NEARER}|{_FARTHER})\b"   # (the next phrase's own: "waco and at least 20 miles")
    while s != was:                                          # (a match takes the words up to the next figure with it)
        was = s
        s = re.sub(rf"{lead}{far}{way}{of[:-4]}|outside(?: of)?)\s+(?:downtown\s+|the city of\s+)?"
                   rf"(?P<what>[a-z](?:(?!{other})[a-z.,' -])*)", city, s)

    def back(with_reaches: bool) -> str:
        return re.sub(r"[\uE000-\uEFFF]", lambda m: held[ord(m[0]) - 0xE000] if with_reaches else " , ", s)
    return Distances(reach, berth, near, away, sides, aside, back(True), back(False))


def _left_over(unread: str, towns: frozenset | None = None) -> tuple:
    """(the distances of a sentence that nothing read, in its own words; the sentence without them; the words of those
    that keep away from a thing, as far as it goes): a distance to what the index measures none to, or one with no word
    for which way. Without `towns` no town is read by the drive to it, since a closer place is asked for."""
    out: list = []; away: list = []; region = _names()[1]
    by = (rf"\s+(?:(?P<side>(?:north|south)?(?:east|west)?(?<=[ht]))\s+|outside\s+)?(?:of|from|to|off|outside)\s+"
          rf"(?:(?:the|downtown|greater|city of)\s+)*(?P<town>{_every_place()})(?![\w'-])")

    def phrase(m) -> str:
        # "at least 5 miles from a data center" asks for none ("at least 2 miles of highway frontage" is a length)
        if m["to"] and not re.match(_NEARER, m[0]) and (re.match(_NO, m[0]) or not re.match(r"\s+of\b", m["to"])):
            away.append(m[0][:next((x.end() for x in _ONE.finditer(m[0]) if x.start() > m.start("to") - m.start()), 0)])
        before: list = []
        if not m["to"]:                                      # "a creek within 2 miles": what it is to stands first
            before = re.split(r"[,;.:(]|\b(?:and|but|with|or|acres?|ac)\b", m.string[:m.start()])[-1].split()
            before = before[-4 if before[-4:-3] == ["no"] else -3:]
        out.append(" ".join([*before, *m[0].split()]).rstrip(" .,"))
        # "within 40 miles of DFW", "30 minutes from Dallas": the region is read, though the distance is not
        near = re.search(rf"\b{region}(?![\w-])(?! count)", m["to"] or "")
        far = "or more" in m[0] or not re.match(rf"{_NEARER}|{_NO}{_FILL}\s+(?:{_FARTHER})", m[0]) and re.match(
            rf"no matter|{_NO}|{_FARTHER}|(?!(?:an?|one|1|half)\b)[\w.]+[ -]?h(?:ou)?rs?\b", m[0])
        # "30 minutes from Waco" is near it, by the clock (an hour goes further than _spots reads a town)
        at = re.match(by, m["to"] or ""); time = re.search(rf"(?:{NUM}|({_SMALL}))[ -]?min|half[ -](?:an[ -])?h", m[0])
        if towns is not None and at and time and not near and not far and number(
                time[1] or time[2] and _figure([time[2]]) or "30") <= 45 and not re.search(
                r"(?<!half )(?<!half an )\bh(?:ou)?rs?\b", m[0]):
            name, _ = _town(m["to"][at.start("town"):], m.string[m.end():], towns=towns)
            if name and not (name in _A_WORD | _A_CREEK and name not in towns):
                return f" , {at['side'] + ' of' if at['side'] else 'near'} {name} , "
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
    left = re.sub(rf"{ahead}(?:(?:an?|\d+|{_SMALL})[ -]?(?:hours?|hrs?)\s+(?:and\s+)?(?=\d|{_SMALL}))?"
                  rf"(?:an?\s+)?(?:(?:{NUM}\s*(?:or|to|-)\s*)?{NUM}|(?:a )?half(?: an?)?|an?|{_SMALL})[ -]?"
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
                     r"(?:(?:(?:an?|the|our|my|some|any|other|existing|new|planned|future|big|large|major|where|all"
                     r"|these|those|this|that|several|many)\s+){1,3}(?:[a-z'-]+\s+)?)?$")


# behind a name: "a Waco company", "for a Dallas-based buyer", "Kyle and I", "Taylor is looking"
_WHO = (r"(?:[- ]based)?(?:\s+(?:and (?:i|me)|is|wants?|needs?|has|here|compan(?:y|ies)|developers?|buyers?|investors?"
        r"|clients?|groups?|firms?|(?:home)?builders?|brokers?|offices?|residents?|famil(?:y|ies)|couple)\b)")


class Sentence:
    """A search sentence made ready for the rules of criteria.parse(). `far` holds its distances (Distances), `kept_out`
    the places it keeps out of, `between` two cities it lies between, `counties`, `regions` and `near` the places it
    asks for (Places), `sides` on which side of a place (_sides), `t` the words that a rule reads, `left` the same with
    no distance in them, and `where` those that may name a place."""

    def __init__(self, text: str):
        self._said = text; t = re.sub("[‘’ʼ´`]", "'", text.lower())   # (phones and Word type a curly one)
        t = " " + re.sub(r"[\s\uE000-\uF8FF]+", " ", _parted(re.sub("[–—]", "-", t))) + " "
        t = re.sub(r"\d[\d,.]{23,}", " ", t)                 # (a string of digits is no figure)
        t = re.sub(r"\b(do|does|did|is|are|was|ca|wo|would|could|should|must|has|have|need)nt\b", r"\1n't", t)
        t = re.sub(r"\bi(m|ve)\b", r"i'\1", re.sub(r"\b(there|that|what)s\b", r"\1's", t))
        # shorthand: "nr Seguin", "xcl: homes", "sub <2mi", "100a+", "btwn"
        t = re.sub(r"\bnr\.?(?= [a-z\d])", "near", re.sub(r"\b(?:xcl|excl?)\b\.?(?= ?[:a-z])", "exclude", t))
        t = re.sub(r"\boutta\b", "out of", re.sub(r"(?<= )-(?=city\b(?! limits))", "-in ", t))
        t = re.sub(r"\bacs\b", "acres", _full_names(t))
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
        self._short = [" ".join(m[0].split()) for m in re.finditer(_SHORT_DRIVE, t)]
        t = re.sub(_SHORT_DRIVE, "near", _LOATH.sub("near", t))      # ("without being too far")
        towns = _towns_in(text); work = [m[0] for m in _AT_WORK.finditer(t)]
        t, self._home, far = _at_home(_AT_WORK.sub(lambda m: m["work"], t), towns); self._work = work
        t, aside = _set_aside(t, towns); far += aside; t = _in_full(t)

        def far_is(m) -> str:
            if re.search(rf"{_NO}{_SAID}\s+$", m.string[:m.start()] + " "):
                return m[0]                                  # ("not too far from Austin is fine")
            far.extend([m[0]] if m["fine"] else [])
            return " , " if m["fine"] else f"near {m['x']}"
        t = _of_each(_listed(_of_each(_avoided(_FAR_IS.sub(far_is, t)))))
        typed = _names_typed(text)
        t, against = _against(_shared(_one_way(_in_figures(t), typed))); t = _one_way(_plainly(t), typed)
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
        t = _out_from(t, towns)
        self.far = distances(t, towns); rest = self.far.rest
        lost, left, away = _left_over(self.far.unread, None if self.far.near else towns)
        for x in away:
            rest = rest.replace(x, " , ")
        if self.far.near:                                    # "within 30 miles of Austin, not in Austin": the city
            for m in re.finditer(rf"\bnot in ({_names()[2]})\b(?!\s+(?:area|region|metro|count))", left):
                if any(m[1] == name for name, _ in self.far.near):
                    lost.append(m[0]); left = left.replace(m[0], " , ", 1)
        # (a place without a distance is read where no closer one is asked for)
        closer = self.far.near or _between(left, towns)[0]; spots: dict = {}
        if not closer:
            left, spots = _spots(left, towns, self._said.lower())
        self.kept_out, self.left, open_ = _kept_out(left, spots)
        self.t, vague = _spread(_kept_out(rest)[1])
        self.sides, where, ways = _sides(self.left, spots); self.sides += self.far.sides
        self.between, where, not_there = _between(where, towns)
        not_there += [m[0] for x in self.between or ()
                      for m in re.finditer(rf"\b(?:closer|nearer) to {re.escape(x)}\b", t)]
        self.counties, self.regions, self.near, self.either, self.where, beside = _asked(
            where, (self.between or ()) + tuple(name for name, _ in self.far.near), spots,
            {name for mark, name in spots.items() if mark not in self.left
             or re.search(rf"\bnot {name}\b(?! count)", self.left)},
            {name for name, at in places().items() if any(x[2:] == at[:2] for x in self.sides)}
            if self.sides else set())
        if self.either or len(self.near) > 1 or self.between:    # (a side is one place's, and narrows it alone)
            ways += [side_label(*x).lower() for x in self.sides]; self.sides = []
        # what may mean either of two
        self.vague = [re.sub(rf"{_MARK}[a-z]", lambda m: spots.get(m[0], m[0]), x) for x in
                      against + parts + far + odd + vague + open_ + self.far.aside + ways + not_there + beside]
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

    def met(self, into: list) -> str:
        """The words that the rules met, with the names of places that ask for nothing more: a region round the counties
        read ("Hays County, near Austin"), and the one that says who asks ("for a Dallas developer")."""
        _, region, city = _names(); said = self._text + " | " + self._said.lower()
        out = [self.t[a:b] for a, b in self._met] + self._home + self._work + re.findall(
            r"\b(?:of|from|to) (?:the )?(downtown|center|middle)\b", said)
        out += re.findall(rf"(?<![\w'-])(?:{_in_two_words()[1]})(?![\w'-])", self._said.lower())
        for m in re.finditer(rf"\b(?:(?P<region>{region})|{city})\b(?:[ -]area\b)?"
                             r"(?: (?:suburbs?|towns?|cities|communit(?:y|ies))\b)?", said):
            if into and m["region"] and set(into) <= set(REGIONS[m["region"]]) or re.match(_WHO, said[m.end():]):
                out.append(m[0])
        return " ".join(out)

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
            ahead = clause.split()[-3:]; more = re.match(r"[%+]?(?:\s+(?!(?:and|or|but|with|in|near)\b)[a-z'-]+){0,2}"
                                                         r"(?:(?:(?<= of)|(?<= per)|(?<= an?)|(?<= the))\s+[a-z'-]+)?"
                                                         .replace("(?<= an?)", "(?<= an)|(?<= a)"), after)
            kept.append(" ".join([*ahead, m[1].rstrip(",") + (more[0] if more and m[1][-1] != "," else "")]))
        return kept + [m[0] for m in re.finditer(
            rf"\b(?:{_BIG}|{_SMALL})[- ](?:acres?|million|thousand)\b(?!-)"
            r"|\b(?:an? few|several|a dozen|(?:hundred|thousand)s of)(?: (?:hundred|thousand|dozen))? acres\b",
            self._text)]

    def nowhere(self, p: dict) -> list:
        """The places that no list holds: what it wants to be near ("near Salado", "close to the coast"), and a town of
        under 5,000 where nothing else can be meant ("in Marfa", "Happy, 100 acres")."""
        county, region, city = _names(); small, plain = _small_towns()
        out: list = []; told = [x.lower() for x in p["ignored"] + p["understood"] + p["counties"] + p["not_counties"]
                                + self._home]
        read = "|".join(re.escape(x) for x in [*self.near, *(x for x, _ in self.far.near + self.far.away),
                                               *(self.between or ())]) or "\0"
        t = re.sub(rf"\b(?:{read}|{region}|{city}|{county}(?:\s+count(?:y|ies))?)\b",
                   lambda m: "\0".ljust(len(m[0])), self.t)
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
                rf"|\b(?:in|at)\s+{small}(?:{_AND}(?:{small}|{county}\b))*{end}"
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
        held = [x.span() for x in re.finditer(rf"\b(?:{read}|{region}|{city}|{_in_two_words()[1]}|ft\.? worth)\b",
                                              self._said.lower())]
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

    def as_typed(self, told: list) -> list:
        """What is told, without the word that _counties_alone() has put behind a county's name, and with "a few miles
        from" in the place of the "near" that was read for it."""
        said = " ".join(self._said.lower().split()); out = []
        for x in told:
            x = re.sub(rf"\b({_names()[0]}) count(?:y|ies)\b", lambda m: m[0] if m[0] in said else m[1], x)
            out.append(next((way + x[4:] for way in self._short if x.startswith("near ") and way + x[4:] in said), x))
        return out

    def named(self, p: dict) -> list:
        """What it names and nothing read, but for what the profile names already: a thing the index measures a distance
        to, with none that was read; a city; and a part of the State that is none of REGIONS."""
        # (where the one who asks lives, where nothing says that the land is to be elsewhere)
        out: list = [] if p["counties"] or p["circle"] or p["bbox"] or p["near_any"] else list(self._home)
        left = self.where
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
        for x in self.between or ():                         # ("Boerne, Bandera or anywhere between them")
            left = re.sub(rf"\b{re.escape(x)}\b", " ", left)
        out += [m[1] for m in re.finditer(rf"(?:^ ?|(?<=[,;.] ))({_names()[2]}(?:{_AND}{_names()[2]})*)"
                                          r"(?:,? (?:texas|tx)\b\.?)?"
                                          rf"(?=\s*(?:$|[,;.]))",
                                          left) if not any(m[1] in x for x in out) and m[1] not in REGIONS]
        # a county's name alone may be a town's: "in Mason", "hays, comal, guadalupe"
        county = _names()[0]
        out += [_denial(left, m.start(), m.end())[0] or " ".join(m[0].strip(" ,;").split()) for m in re.finditer(
            rf"\b(?:in|near|around|outside)\s+{county}\b(?:{_AND}{county}\b)*(?!['-]|\s+(?!{_ON}|texas\b|tx\b)[a-z])"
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
