import re
from typing import Literal

TicketCategory = Literal[
    "Uncategorized", "HVAC", "Electrical", "Plumbing", "Facilities", "Hardware", "Software", "Network"
]

SMALL_NUMBERS = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
NUMBER_VALUES = {name: value for value, name in enumerate(SMALL_NUMBERS)}
NUMBER_VALUES.update({name: value * 10 for value, name in enumerate(TENS, start=2)})
DIGIT_WORD = "(?:" + "|".join(SMALL_NUMBERS[:10]) + ")"
UNDER_HUNDRED = "(?:(?:" + "|".join(TENS) + rf")(?:[- ]{DIGIT_WORD})?|" + "|".join(SMALL_NUMBERS) + ")"
SPOKEN_NUMBER = (
    rf"(?:{DIGIT_WORD}\s+hundred(?:\s+(?:and\s+)?{UNDER_HUNDRED})?"
    rf"|{DIGIT_WORD}(?:\s+{DIGIT_WORD}){{1,2}}|{UNDER_HUNDRED})"
)
IDENTIFIER = rf"(?:[0-9]{{1,4}}[a-z]?|{SPOKEN_NUMBER})"

PHONETIC_ALPHABET = (
    "alfa bravo charlie delta echo foxtrot golf hotel india juliett kilo lima mike november "
    "oscar papa quebec romeo sierra tango uniform victor whiskey xray yankee zulu"
).split()
PHONETIC_CODES = PHONETIC_ALPHABET + ["alpha", "juliet", "whisky", "fox trot", "fox-trot", "x ray", "x-ray"]
PHONETIC_PATTERN = "|".join(re.escape(code) for code in PHONETIC_CODES)
SITE = re.compile(
    rf"\b(block|building|wing)[\s,:]+(?:number\s+)?({PHONETIC_PATTERN}|[a-z]|[0-9]{{1,4}}[a-z]?)\b",
    re.I,
)
ROOM_DIGITS = r"(?:[0-9](?:\s*,\s*[0-9]){2}|[0-9](?:[ -]+[0-9]){1,2})(?![a-z0-9])"
ROOM = re.compile(
    rf"\b(classroom|laboratory|office|room|lab)\s+(?:number\s+)?({ROOM_DIGITS}|{IDENTIFIER})\b",
    re.I,
)
FLOOR = re.compile(r"\b(ground|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|\d{1,2}(?:st|nd|rd|th))\s+floor\b", re.I)
AREA = re.compile(
    r"\b(library|canteen|cafeteria|auditorium|hostel|dormitory|washroom|restroom|bathroom|"
    r"corridor|hallway|stairwell|reception|parking lot|sports hall|meeting room|server room|"
    r"playground|classroom|laboratory|office|lab)\b",
    re.I,
)

# Display names, optional trade, and the common ways a speaker refers to each asset.
ASSETS = (
    ("AC unit", "AC units", "HVAC", r"air[- ]condition(?:ers?|ing)(?:\s+units?)?|a[./-]?c(?:['’]?s)?(?:\s+units?)?|hvac(?:\s+units?)?"),
    ("Heater", "Heaters", "HVAC", r"heaters?|radiators?"),
    ("Vent", "Vents", "HVAC", r"ventilation|(?:air\s+)?vents?"),
    ("Light", "Lights", "Electrical", r"(?:tube|ceiling|hallway|wall)\s+lights?|light\s+bulbs?|(?:light\s+)?bulbs?|lights?"),
    ("Outlet", "Outlets", "Electrical", r"(?:power|wall|electrical)\s+(?:outlets?|sockets?)|sockets?|outlets?"),
    ("Ceiling fan", "Ceiling fans", "Electrical", r"ceiling\s+fans?"),
    ("Exhaust fan", "Exhaust fans", "Electrical", r"exhaust\s+fans?"),
    ("Light switch", "Light switches", "Electrical", r"light\s+switch(?:es)?"),
    ("Circuit breaker", "Circuit breakers", "Electrical", r"(?:circuit\s+)?breakers?"),
    ("Tap", "Taps", "Plumbing", r"taps?|faucets?"),
    ("Sink", "Sinks", "Plumbing", r"sinks?|(?:wash\s*)?basins?"),
    ("Toilet", "Toilets", "Plumbing", r"toilets?|(?:toilet\s+)?flush(?:es)?"),
    ("Pipe", "Pipes", "Plumbing", r"(?:water\s+)?pipes?"),
    ("Drain", "Drains", "Plumbing", r"drains?"),
    ("Water dispenser", "Water dispensers", "Plumbing", r"water\s+(?:dispensers?|coolers?)"),
    ("Door lock", "Door locks", "Facilities", r"(?:door\s+)?locks?"),
    ("Door", "Doors", "Facilities", r"doors?"),
    ("Window", "Windows", "Facilities", r"windows?(?!\s+(?:update|install\w*|license|10\b|11\b))"),
    ("Elevator", "Elevators", "Facilities", r"elevators?|lifts?"),
    ("Chair", "Chairs", "Facilities", r"chairs?|seats?"),
    ("Desk", "Desks", "Facilities", r"desks?|tables?"),
    ("Ceiling tile", "Ceiling tiles", "Facilities", r"ceiling\s+tiles?"),
    ("Network switch", "Network switches", "Network", r"network\s+switch(?:es)?"),
    ("Router", "Routers", "Network", r"routers?"),
    ("Access point", "Access points", "Network", r"(?:wireless\s+)?access\s+points?"),
    ("Computer", "Computers", "Hardware", r"computers?"),
    ("PC", "PCs", "Hardware", r"pcs?"),
    ("Workstation", "Workstations", "Hardware", r"workstations?"),
    ("Printer", "Printers", "Hardware", r"printers?"),
    ("Projector", "Projectors", "Hardware", r"projectors?"),
    ("Monitor", "Monitors", "Hardware", r"monitors?"),
    ("Scanner", "Scanners", "Hardware", r"scanners?"),
    ("Switch", "Switches", None, r"switch(?:es)?"),
)
ASSET_PATTERN = re.compile(
    r"\b(?:" + "|".join(rf"(?P<asset{i}>{item[3]})" for i, item in enumerate(ASSETS)) + r")\b",
    re.I,
)
ASSET_ID = re.compile(rf"\s+(?:number\s+)?({IDENTIFIER})\b(?!\s+(?:days?|weeks?|months?|years?|hours?)\b)", re.I)
QUANTITY = re.compile(
    rf"\b(both|[0-9]{{1,2}}|{UNDER_HUNDRED})\s+(?:(?:of\s+)?the\s+)?$",
    re.I,
)
LEADING_CONTEXT = re.compile(r"[\s,]*(?:(?:in|at|on|near|by|the|a|an|of)\b[\s,]*)*", re.I)
FAULT = re.compile(
    LEADING_CONTEXT.pattern +
    r"(?:(?:is|are|was|were)[\s,]+)?"
    r"(?P<body>not\s+\w+|does(?:n['’]t|\s+not)\s+\w+|"
    r"(?:cannot|can['’]t|won['’]t|will\s+not)\s+\w+|keeps?\s+\w+|"
    r"broken|leak(?:s|ing)?|drip(?:s|ping)?|clogged|blocked|"
    r"flicker(?:s|ing)?|tripp(?:ed|ing)|stuck|loose|damaged|missing|has|have)\b",
    re.I,
)

TRADE_HINTS = {
    "Plumbing": r"\b(plumbing|water\s+(?:is\s+)?leak\w*|no\s+running\s+water|flood\w*)\b",
    "Electrical": r"\b(electrical|exposed\s+wires?|power\s+(?:cut|outage)|sparking|wiring)\b",
    "Facilities": r"\b(cleaning|spill\w*|dirty|garbage|rubbish|broken\s+glass|damaged\s+wall)\b",
}
IT_HINTS = {
    "Network": r"\b(wi[- ]?fi|network|internet|ethernet|offline|connection|router|packet loss)\b",
    "Software": r"\b(app|application|software|update|install\w*|license|log[ -]?in|sign[ -]?in|driver|crash\w*)\b",
    "Hardware": r"\b(power|battery|fan|screen|keyboard|mouse|restart\w*|overheat\w*|paper jam|flicker\w*)\b",
}


def format_number(value: str):
    value = value.lower()
    if value[0].isdigit():
        return re.sub(r"[\s,-]", "", value).upper()
    words = value.replace("-", " ").split()
    if "hundred" in words:
        return str(100 * NUMBER_VALUES[words[0]] + sum(NUMBER_VALUES[word] for word in words[2:] if word != "and"))
    if len(words) > 1 and all(NUMBER_VALUES[word] < 10 for word in words):
        return "".join(str(NUMBER_VALUES[word]) for word in words)
    return str(sum(NUMBER_VALUES[word] for word in words))


def identify_location(transcript: str):
    site = SITE.search(transcript)
    floor = FLOOR.search(transcript)
    room = ROOM.search(transcript)
    areas = list(dict.fromkeys(match[0].title() for match in AREA.finditer(ROOM.sub(" ", transcript))))
    parts = []
    if site:
        code = site[2].lower()
        parts.append(f"{site[1].title()} {(code[0] if code in PHONETIC_CODES else code).upper()}")
    if floor:
        parts.append(f"{floor[1].capitalize()} floor")
    parts.extend(areas)
    if room:
        kind = "Lab" if room[1].lower() == "laboratory" else room[1].title()
        parts.append(f"{kind} {format_number(room[2])}")

    # Keep character offsets aligned so issue text can be copied from the transcript.
    surroundings = transcript
    for pattern in (SITE, ROOM, FLOOR, AREA):
        surroundings = pattern.sub(lambda match: " " * len(match[0]), surroundings)
    return ", ".join(parts), surroundings


def identify_asset(text: str):
    asset = ASSET_PATTERN.search(text)
    if not asset:
        return "", None, None, None

    name, plural, category, _ = ASSETS[int(asset.lastgroup.removeprefix("asset"))]
    asset_id = ASSET_ID.match(text, asset.end())
    count = QUANTITY.search(text[:asset.start()])
    start = count.start() if count else asset.start()
    if asset_id:
        return f"{name} {format_number(asset_id[1])}", category, start, asset_id.end()
    if count:
        amount = "2" if count[1].lower() == "both" else format_number(count[1])
        label = name if amount == "1" else plural
        if name not in {"AC unit", "PC"}:
            label = label.lower()
        return f"{amount} {label}", category, start, asset.end()
    return name, category, start, asset.end()


def classify(transcript: str, asset_category: str | None):
    if asset_category in ("HVAC", "Electrical", "Plumbing", "Facilities"):
        return asset_category
    for hints in (TRADE_HINTS, IT_HINTS):
        categories = [name for name, pattern in hints.items() if re.search(pattern, transcript, re.I)]
        if len(categories) == 1:
            return categories[0]
        if len(categories) > 1:
            if "Network" in categories and asset_category == "Network" and "Software" not in categories:
                return "Network"
            return "Uncategorized"
    return asset_category or "Uncategorized"


def draft(transcript: str):
    location, text = identify_location(transcript)
    equipment, asset_category, asset_start, asset_end = identify_asset(text)
    issue = transcript.strip()
    if asset_end is not None and LEADING_CONTEXT.fullmatch(text[:asset_start]):
        fault = FAULT.match(text[asset_end:])
        if fault:
            detail = transcript[asset_end + fault.start("body"):].strip()
            issue = detail[0].upper() + detail[1:]
    return {
        "location": location,
        "equipment": equipment,
        "issue": issue[:1000],
        "category": classify(transcript, asset_category),
        "status": "Open",
    }
