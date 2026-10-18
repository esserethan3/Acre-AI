"""What the voice reads for a caption: numbers in words, road names and agency abbreviations spelled out, so the
synthesized narration says what the caption shows. speak(cap) is the default for every narration line."""
import re
from num2words import num2words

ROADS = [(r"\bFM (\d+)", "Farm to Market Road {}"), (r"\bRM (\d+)", "Ranch to Market Road {}"), (r"\bIH (\d+)", "Interstate {}"),
         (r"\bUS (\d+)", "U.S. {}"), (r"\bSH (\d+)", "State Highway {}"), (r"\bCounty Road (\d+)", "County Road {}")]
WORDS = [("CCN", "C C N"), ("ETJ", "E T J"), ("GCD", "groundwater conservation district"), ("UWCD", "underground water conservation district"),
         ("WSC", "water supply corporation"), ("SUD", "special utility district"), ("NAIP", "N A I P"), ("USGS", "U S G S"), ("3DEP", "three dep"),
         ("SSURGO", "the soil survey"), ("TWDB", "the Texas Water Development Board"), ("PUC", "the Public Utility Commission"), ("HIFLD", "H I F L D"),
         ("TxDOT", "Tex dot"), ("TxGIO", "Tex G I O"), ("StratMap", "Strat Map"), ("FEMA", "FEMA"), ("NRI", "National Risk Index"), ("ACS", "A C S"),
         ("FHFA", "F H F A"), ("USDA", "U S D A"), ("EMS", "E M S"), ("GeoJSON", "geo jason"), ("KML", "K M L"), ("CSV", "C S V"), ("NWI", "N W I"),
         ("ISD", "I S D"), ("TCEQ", "T C E Q"), ("NOAA", "NOAA"), ("EPA", "E P A"), ("OSSF", "O S S F"), ("Acre AI", "Acre A I"), ("ROW", "right of way"),
         ("NFHL", "flood hazard layer"), ("Rd", "Road"), ("Ln", "Lane"), ("Dr", "Drive"), ("UWCD", "underground water conservation district"), ("PGMA", "priority groundwater management area"), ("AF/yr", "acre feet a year"), ("ac", "acres")]


def _road(m, fmt):
    n = int(m.group(1))
    spoken = num2words(n) if n < 100 or n % 100 == 0 else (f"{num2words(n // 100)} {num2words(n % 100)}" if n % 100 >= 10 else f"{num2words(n // 100)} oh {num2words(n % 100)}")
    return fmt.format(spoken)


def _num(m):
    s = m.group(0)
    money = s.startswith("$")
    s = s.lstrip("$")
    pct = s.endswith("%")
    s = s.rstrip("%")
    v = float(s.replace(",", ""))
    if re.fullmatch(r"(18|19|20)\d\d", s) and not money and not pct:      # a year
        return num2words(int(v), to="year")
    w = num2words(int(v)) if v == int(v) and "." not in s else num2words(v)
    w = w.replace(" and ", " ").replace(",", "")
    return w + (" percent" if pct else "") + (" dollars" if money else "")


def speak(cap: str) -> str:
    s = cap.replace("—", ", ").replace("–", " to ").replace("·", ",").replace(" / ", " or ")
    for rx, fmt in ROADS:
        s = re.sub(rx, lambda m, f=fmt: _road(m, f), s)
    for a, b in WORDS:
        s = re.sub(rf"(?<![\w-]){re.escape(a)}(?![\w-])", b, s)
    s = re.sub(r"(\d)-(\d)", r"\1 to \2", s) if not re.search(r"\d-\d{3,}-", s) else s
    s = re.sub(r"\$?\d[\d,]*(?:\.\d+)?%?", _num, s)
    return re.sub(r"\s+", " ", s).strip()


def spell_id(apn: str) -> str:
    """An appraisal account read out: digits one by one, groups apart."""
    names = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five", "6": "six", "7": "seven", "8": "eight", "9": "nine"}
    groups = re.split(r"[-.]", apn)
    return ", ".join(" ".join(names.get(ch, ch) for ch in g) for g in groups if g)


if __name__ == "__main__":
    for t in ("2,309 tracts meet that ask.", "981.7 acres, 84% net; FM 580 and IH 10 and US 281 and County Road 429.",
              "Cow Creek GCD; Kempner WSC; $230,000–$425,000.", "1996–2025"):
        print(speak(t))
    print(spell_id("1-0166-0174-0133"), "|", spell_id("R.0192.00010.00.0"))
