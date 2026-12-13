"""Names the way people say them. The ICAO type list often carries a military or business version first (a 757 is a "C-32" there), and several
airports of one city would otherwise all be called by the name of the city."""
import re
from collections import Counter

AIRCRAFT = {
    "A19N": "Airbus A319neo", "A20N": "Airbus A320neo", "A21N": "Airbus A321neo", "A318": "Airbus A318", "A319": "Airbus A319", "A320": "Airbus A320", "A321": "Airbus A321", "A306": "Airbus A300-600", "A30B": "Airbus A300",
    "A310": "Airbus A310", "A332": "Airbus A330-200", "A333": "Airbus A330-300", "A338": "Airbus A330-800neo", "A339": "Airbus A330-900neo", "A342": "Airbus A340-200", "A343": "Airbus A340-300", "A345": "Airbus A340-500",
    "A346": "Airbus A340-600", "A359": "Airbus A350-900", "A35K": "Airbus A350-1000", "A388": "Airbus A380", "A3ST": "Airbus Beluga", "BCS1": "Airbus A220-100", "BCS3": "Airbus A220-300", "A400": "Airbus A400M",
    "B703": "Boeing 707", "B712": "Boeing 717", "B721": "Boeing 727-100", "B722": "Boeing 727-200", "B732": "Boeing 737-200", "B733": "Boeing 737-300", "B734": "Boeing 737-400", "B735": "Boeing 737-500", "B736": "Boeing 737-600",
    "B737": "Boeing 737-700", "B738": "Boeing 737-800", "B739": "Boeing 737-900", "B37M": "Boeing 737 MAX 7", "B38M": "Boeing 737 MAX 8", "B39M": "Boeing 737 MAX 9", "B3XM": "Boeing 737 MAX 10", "B741": "Boeing 747-100",
    "B742": "Boeing 747-200", "B743": "Boeing 747-300", "B744": "Boeing 747-400", "B748": "Boeing 747-8", "B752": "Boeing 757-200", "B753": "Boeing 757-300", "B762": "Boeing 767-200", "B763": "Boeing 767-300", "B764": "Boeing 767-400",
    "B772": "Boeing 777-200", "B77L": "Boeing 777-200LR/F", "B773": "Boeing 777-300", "B77W": "Boeing 777-300ER", "B778": "Boeing 777-8", "B779": "Boeing 777-9", "B788": "Boeing 787-8", "B789": "Boeing 787-9", "B78X": "Boeing 787-10",
    "MD11": "McDonnell Douglas MD-11", "MD81": "MD-81", "MD82": "MD-82", "MD83": "MD-83", "MD87": "MD-87", "MD88": "MD-88", "MD90": "MD-90", "DC10": "McDonnell Douglas DC-10", "DC3": "Douglas DC-3", "DC6": "Douglas DC-6", "DC86": "Douglas DC-8",
    "DC93": "Douglas DC-9", "CONC": "Concorde", "L101": "Lockheed TriStar", "B461": "BAe 146-100", "B462": "BAe 146-200", "B463": "BAe 146-300", "RJ70": "Avro RJ70", "RJ85": "Avro RJ85", "RJ1H": "Avro RJ100",
    "AT43": "ATR 42-300", "AT45": "ATR 42-500", "AT46": "ATR 42-600", "AT72": "ATR 72-200", "AT73": "ATR 72-210", "AT75": "ATR 72-500", "AT76": "ATR 72-600", "DH8A": "Dash 8-100", "DH8B": "Dash 8-200", "DH8C": "Dash 8-300", "DH8D": "Dash 8 Q400",
    "E135": "Embraer 135", "E145": "Embraer 145", "E170": "Embraer 170", "E75S": "Embraer 175", "E75L": "Embraer 175", "E190": "Embraer 190", "E195": "Embraer 195", "E290": "Embraer 190-E2", "E295": "Embraer 195-E2", "E120": "Embraer Brasilia",
    "CRJ1": "CRJ100", "CRJ2": "CRJ200", "CRJ7": "CRJ700", "CRJ9": "CRJ900", "CRJX": "CRJ1000", "SF34": "Saab 340", "SB20": "Saab 2000", "F50": "Fokker 50", "F70": "Fokker 70", "F100": "Fokker 100", "JS41": "Jetstream 41", "D328": "Dornier 328",
    "C25A": "Citation CJ2", "C25B": "Citation CJ3", "C25C": "Citation CJ4", "C510": "Citation Mustang", "C560": "Citation V", "C56X": "Citation Excel", "C680": "Citation Sovereign", "C68A": "Citation Latitude", "C700": "Citation Longitude",
    "C750": "Citation X", "GLF4": "Gulfstream IV", "GLF5": "Gulfstream V", "GLF6": "Gulfstream G650", "GLEX": "Global Express", "GL5T": "Global 5000", "GL7T": "Global 7500", "CL30": "Challenger 300", "CL35": "Challenger 350", "CL60": "Challenger 600",
    "LJ35": "Learjet 35", "LJ45": "Learjet 45", "F2TH": "Falcon 2000", "FA7X": "Falcon 7X", "FA8X": "Falcon 8X", "E50P": "Phenom 100", "E55P": "Phenom 300", "HDJT": "HondaJet", "SF50": "Cirrus Vision Jet", "PC24": "Pilatus PC-24",
    "PC12": "Pilatus PC-12", "TBM8": "TBM 850", "TBM9": "TBM 930", "BE20": "King Air 200", "B350": "King Air 350", "BE9L": "King Air C90", "BE36": "Beech Bonanza", "BE58": "Beech Baron", "B190": "Beech 1900", "C208": "Cessna Caravan",
    "C150": "Cessna 150", "C152": "Cessna 152", "C162": "Cessna 162", "C172": "Cessna 172", "C182": "Cessna 182", "C206": "Cessna 206", "C310": "Cessna 310", "C414": "Cessna 414", "P28A": "Piper Cherokee", "P28R": "Piper Arrow", "PA34": "Piper Seneca",
    "PA44": "Piper Seminole", "PA24": "Piper Comanche", "DA20": "Diamond DA20", "DV20": "Diamond DA20", "DA40": "Diamond DA40", "DA42": "Diamond DA42", "DA62": "Diamond DA62", "SR20": "Cirrus SR20", "SR22": "Cirrus SR22", "S22T": "Cirrus SR22T",
    "DHC6": "Twin Otter", "DHC2": "DHC-2 Beaver", "BN2P": "BN-2 Islander", "L410": "Let L-410", "AN2": "Antonov An-2", "AN24": "Antonov An-24", "AN26": "Antonov An-26", "A124": "Antonov An-124", "A225": "Antonov An-225", "T134": "Tupolev Tu-134",
    "T154": "Tupolev Tu-154", "T204": "Tupolev Tu-204", "IL62": "Ilyushin Il-62", "IL76": "Ilyushin Il-76", "IL86": "Ilyushin Il-86", "IL96": "Ilyushin Il-96", "SU95": "Sukhoi Superjet", "C17": "C-17 Globemaster", "C130": "C-130 Hercules",
    "C30J": "C-130J Hercules", "C5M": "C-5 Galaxy", "K35R": "KC-135", "F16": "F-16", "F18S": "F/A-18E Super Hornet", "F18H": "F/A-18 Hornet", "F35": "F-35", "F22": "F-22", "F15": "F-15", "EUFI": "Eurofighter", "HAWK": "Hawk", "H125": "Airbus H125",
    "H135": "Airbus H135", "EC35": "Airbus H135", "H145": "Airbus H145", "EC45": "Airbus H145", "R22": "Robinson R22", "R44": "Robinson R44", "R66": "Robinson R66", "B06": "Bell 206", "B407": "Bell 407", "A109": "AW109", "A139": "AW139", "S76": "Sikorsky S-76",
}
# the city people say, where the list has a suburb, an island or two towns
CITIES = {
    "EDDF": "Frankfurt", "BKPR": "Pristina", "CYYZ": "Toronto", "CYTZ": "Toronto", "CYVR": "Vancouver", "CYUL": "Montreal", "CYMX": "Montreal", "CYYT": "St. John's", "CYQB": "Quebec",
    "SAEZ": "Buenos Aires", "SABE": "Buenos Aires", "EGNX": "East Midlands", "EGJJ": "Jersey", "EGJB": "Guernsey", "EGNS": "Isle of Man", "HTZA": "Zanzibar",
    "VMMC": "Macau", "OBBI": "Bahrain", "LFSB": "Basel", "LFBO": "Toulouse", "LFBD": "Bordeaux", "LPMA": "Madeira", "GCTS": "Tenerife", "GCXO": "Tenerife",
    "LGKR": "Corfu", "LGRP": "Rhodes", "LCLK": "Larnaca", "TNCM": "St. Maarten", "FMEE": "Reunion", "FIMP": "Mauritius", "FSIA": "Seychelles", "FACT": "Cape Town",
    "VVTS": "Ho Chi Minh City", "WADD": "Bali", "WAAA": "Makassar", "WALL": "Balikpapan", "RJCC": "Sapporo", "RJCJ": "Sapporo", "RJCO": "Sapporo", "RPVM": "Cebu",
    "RKPC": "Jeju", "RKNY": "Yangyang", "KRDU": "Raleigh-Durham", "KSNA": "Orange County", "KDFW": "Dallas", "KPIE": "St. Petersburg", "KAVP": "Scranton",
    "KGYY": "Gary", "KRFD": "Rockford", "KSRQ": "Sarasota", "SBSG": "Natal", "SLLP": "La Paz", "SLAL": "Sucre", "SVPR": "Ciudad Guayana", "HECP": "Cairo",
    "LFMA": "Aix en Provence", "EGPB": "Sumburgh", "EBCI": "Charleroi", "KLRF": "Little Rock", "KCXO": "Conroe", "KTRM": "Thermal", "LTFE": "Bodrum", "LTBV": "Bodrum",
    "KSWF": "Newburgh", "KISP": "Long Island", "MMMX": "Mexico City",
    "LIRA": "Rome", "OMDW": "Dubai", "EIKN": "Knock", "KXNA": "Northwest Arkansas", "KECP": "Panama City Beach", "KVBG": "Vandenberg",
}
# the airport people say, for members who used more than one airport of a city
AIRPORTS = {
    "OMAA": "Abu Dhabi Zayed", "OMAD": "Abu Dhabi Al Bateen", "OMDM": "Al Minhad Air Base", "OMDW": "Dubai Al Maktoum", "FNBJ": "Luanda Agostinho Neto",
    "YMML": "Melbourne Tullamarine", "YPPH": "Perth International", "EBBR": "Brussels Zaventem", "SBBH": "Belo Horizonte Pampulha", "SBCF": "Belo Horizonte Confins",
    "SBPA": "Porto Alegre", "SBGR": "Sao Paulo Guarulhos", "SBSP": "Sao Paulo Congonhas", "SBRJ": "Rio Santos Dumont", "SBGL": "Rio Galeao", "SBSC": "Rio Santa Cruz",
    "SAEZ": "Buenos Aires Ezeiza", "SABE": "Aeroparque Newbery", "CYOW": "Ottawa International", "CYYZ": "Toronto Pearson", "CYTZ": "Toronto City",
    "CYUL": "Montreal Trudeau", "CYMX": "Montreal Mirabel", "CYVR": "Vancouver", "MROC": "San Jose Santamaria", "MRPV": "San Jose Pavas", "EDDB": "Berlin Brandenburg",
    "EDDT": "Berlin Tegel", "EDDH": "Hamburg Airport", "LEMD": "Madrid Barajas", "LETO": "Madrid Torrejon", "GCTS": "Tenerife South", "GCXO": "Tenerife North",
    "LFPG": "Paris CDG", "LFPO": "Paris Orly", "LFPB": "Paris Le Bourget", "EGAA": "Belfast International", "EGAC": "Belfast City", "EGWU": "RAF Northolt",
    "EGPF": "Glasgow International", "EGPK": "Glasgow Prestwick", "LGAV": "Athens Venizelos", "LGAT": "Athens Hellenikon", "WIII": "Jakarta Soekarno Hatta",
    "WIHH": "Jakarta Halim", "WIHP": "Jakarta Pondok Cabe", "WIMM": "Medan Polonia", "WIMK": "Medan Soewondo", "WAHI": "Yogyakarta Intl",
    "WARJ": "Yogyakarta Adisutjipto", "VOHS": "Hyderabad Shamshabad", "VOHY": "Hyderabad Begumpet", "OIIE": "Tehran Khomeini", "BIKF": "Reykjavik Keflavik",
    "BIRK": "Reykjavik City", "LIMC": "Milan Malpensa", "LIML": "Milan Linate", "LIRF": "Rome Fiumicino", "LIRA": "Rome Ciampino", "RJAA": "Tokyo Narita",
    "RJTT": "Tokyo Haneda", "RJBB": "Osaka Kansai", "RJOO": "Osaka Itami", "RJCC": "Sapporo New Chitose", "RJCJ": "Chitose Air Base", "RJCO": "Sapporo Okadama",
    "VCBI": "Colombo Bandaranaike", "VCCC": "Colombo Ratmalana", "HLLT": "Tripoli International", "OTHH": "Doha Hamad", "OTBD": "Doha Old Airport",
    "LROP": "Bucharest Otopeni", "URRP": "Rostov Platov", "URRR": "Rostov on Don", "ESGP": "Gothenburg Save", "FDSK": "King Mswati III", "LTFM": "Istanbul Airport",
    "LTFJ": "Istanbul Sabiha Gokcen", "LTBA": "Istanbul Ataturk", "LTAD": "Ankara Etimesgut", "LTAC": "Ankara Esenboga", "LTFE": "Milas-Bodrum",
    "LTBI": "Eskisehir Air Base", "LTBY": "Eskisehir Anadolu", "LTAG": "Incirlik Air Base", "RCLG": "Taichung", "RCMQ": "Taichung Ching Chuang", "OEJN": "Jeddah",
    "OERK": "Riyadh King Khalid", "FAOR": "Johannesburg Tambo", "FAWK": "Pretoria Waterkloof", "PANC": "Anchorage Stevens", "PAED": "Elmendorf AFB",
    "PAEI": "Eielson AFB", "KATL": "Atlanta Hartsfield", "KFTY": "Atlanta Fulton", "KPDK": "Atlanta Peachtree", "KAUS": "Austin Bergstrom",
    "KBWI": "Baltimore Washington", "KBUF": "Buffalo Niagara", "KORD": "Chicago O'Hare", "KMDW": "Chicago Midway", "KCLE": "Cleveland Hopkins",
    "KBKL": "Cleveland Burke", "KCGF": "Cleveland Cuyahoga", "KCOS": "Colorado Springs", "KAFF": "USAF Academy", "KCMH": "Columbus Glenn",
    "KLCK": "Columbus Rickenbacker", "KOSU": "Ohio State University", "KDFW": "Dallas Fort Worth", "KDAL": "Dallas Love Field", "KDAY": "Dayton International",
    "KFFO": "Wright-Patterson AFB", "KDTW": "Detroit Metro", "KDET": "Detroit City", "KBJC": "Denver Rocky Mountain", "KFLL": "Fort Lauderdale",
    "KAFW": "Fort Worth Alliance", "KNFW": "Fort Worth NAS", "KFAT": "Fresno Yosemite", "KIAH": "Houston Intercontinental", "KHOU": "Houston Hobby",
    "KDWH": "Houston Hooks", "KSGR": "Houston Sugar Land", "KIWS": "Houston West", "KCRG": "Jacksonville Craig", "KNIP": "Jacksonville NAS",
    "KVQQ": "Jacksonville Cecil", "KMKC": "Kansas City Downtown", "KLAS": "Las Vegas Reid", "KVGT": "North Las Vegas", "KHND": "Las Vegas Henderson",
    "KLSV": "Nellis AFB", "KSDF": "Louisville Ali", "KTNT": "Dade-Collier", "KOPF": "Miami Opa Locka", "KMKE": "Milwaukee Mitchell", "KMWC": "Milwaukee Timmerman",
    "KMSP": "Minneapolis St Paul", "KMSY": "New Orleans Armstrong", "KNBG": "New Orleans NAS", "KJFK": "New York JFK", "KLGA": "New York LaGuardia",
    "KOKC": "Oklahoma City Rogers", "KPWA": "Oklahoma City Post", "KTIK": "Tinker AFB", "KOFF": "Offutt AFB", "KISM": "Orlando Kissimmee",
    "KPNE": "Philadelphia Northeast", "KPHX": "Phoenix Sky Harbor", "KIWA": "Phoenix Mesa", "KAGC": "Pittsburgh Allegheny", "KPDX": "Portland International",
    "KSKF": "Kelly Field", "KSSF": "San Antonio Stinson", "KMYF": "San Diego Montgomery", "KNKX": "Miramar MCAS", "KNZY": "North Island NAS", "KSDM": "San Diego Brown",
    "KSJC": "San Jose Mineta", "KRHV": "San Jose Reid", "TJSJ": "San Juan Marin", "TJIG": "San Juan Isla Grande", "KBFI": "Seattle Boeing Field",
    "KSEA": "Seattle Tacoma", "KSKA": "Fairchild AFB", "KSTL": "St. Louis Lambert", "KSUS": "Spirit of St. Louis", "KMCF": "MacDill AFB",
    "KTPF": "Tampa Peter O. Knight", "KDMA": "Davis-Monthan AFB", "KIAD": "Washington Dulles", "KDCA": "Washington National", "KHEF": "Washington Manassas",
    "KPBI": "Palm Beach", "KLNA": "Palm Beach Lantana", "KICT": "Wichita Eisenhower", "KIAB": "McConnell AFB", "KBEC": "Wichita Beech", "KCEA": "Wichita Cessna",
    "KSAV": "Savannah Hilton Head", "KSVN": "Hunter Army Airfield", "KTCM": "McChord Field", "KRSW": "Southwest Florida", "KFMY": "Fort Myers Page Field",
    "KGSO": "Greensboro", "KCHS": "Charleston", "ZUUU": "Chengdu Shuangliu", "ZUTF": "Chengdu Tianfu", "RCTP": "Taipei Taoyuan", "RCSS": "Taipei Songshan",
    "VTBS": "Bangkok Suvarnabhumi", "MMSM": "Mexico City Felipe Angeles", "MMMX": "Mexico City Juarez", "WMKK": "Kuala Lumpur Intl", "WMSA": "Kuala Lumpur Subang",
    "WSSS": "Singapore Changi", "WSSL": "Singapore Seletar", "HECA": "Cairo International", "HECP": "Cairo Capital", "DNMM": "Lagos",
    "KLIT": "Little Rock Clinton", "KTOL": "Toledo Express", "KVBG": "Vandenberg SFB", "KGRK": "Fort Hood Gray", "KPOB": "Pope Army Airfield", "KFAY": "Fayetteville Regional", "KNUW": "Whidbey Island NAS", "SMEG": "Paramaribo Pengel", "SBUL": "Uberlandia", "KCRP": "Corpus Christi Intl", "KSPS": "Sheppard AFB", "KTOP": "Topeka Billard", "KAGS": "Augusta Regional",
}
# only for cities of one name in two countries
COUNTRIES = {"AR": "Argentina", "AU": "Australia", "BM": "Bermuda", "BO": "Bolivia", "BR": "Brazil", "BS": "Bahamas", "BY": "Belarus", "CL": "Chile", "CM": "Cameroon", "CO": "Colombia",
    "CR": "Costa Rica", "CU": "Cuba", "DO": "Dominican Republic", "DZ": "Algeria", "EC": "Ecuador", "ES": "Spain", "FR": "France", "GB": "UK", "GY": "Guyana", "HN": "Honduras",
    "ID": "Indonesia", "KY": "Cayman Islands", "MX": "Mexico", "NZ": "New Zealand", "PA": "Panama", "PE": "Peru", "PY": "Paraguay", "SV": "El Salvador", "TR": "Turkey", "VE": "Venezuela", "ZA": "South Africa"}


def aircraft(code, listed=""):
    """`listed`: the name from the ICAO list, used for types that are not in the table above."""
    return AIRCRAFT.get(code) or ("" if "(" in listed.split(" ")[0] else listed) or code


def city(icao, place):
    """The city on its own: "Frankfurt", "Medan", "Bali"."""
    if icao in CITIES:
        return CITIES[icao]
    listed = str(place.get("city") or "").strip()
    short = re.sub(r" Island$", "", re.split(r",| \(|/", listed)[0].strip())
    return short or str(place.get("name") or "").strip() or icao


def airport(icao, place):
    """City and airport: "London Heathrow", "Istanbul Sabiha Gokcen"."""
    if icao in AIRPORTS:
        return AIRPORTS[icao]
    town, name = city(icao, place), re.sub(r"\(.*?\)", " ", str(place.get("name") or ""))
    name = " ".join(re.sub(r"\bAfb\b", "AFB", name).split())
    own = " ".join(re.sub(r"\b(International|Intercontinental|Intl|Airport|Airfield|Aerodrome)\b|/", " ", name).replace("-", " ").split())
    if not name or not own:
        return name or town
    if own.lower() == town.lower():
        return name.replace("International Airport", "International")
    return own if town.lower() in own.lower() else f"{town} {own}"


def airports(codes, places):
    """{code: name} for airports shown together: the city alone where that is clear, the state where two cities share a name, the airport
    where two airports share a city."""
    place = {c: places.get(c) or {} for c in codes}
    town = {c: city(c, place[c]) for c in codes}
    land = {c: (place[c].get("country"), place[c].get("subd") if place[c].get("country") in ("US", "CA") else "") for c in codes}

    def called(c):
        rivals = [o for o in codes if o != c and town[o].lower() == town[c].lower()]
        if not rivals:
            return town[c]
        if any(land[o] == land[c] for o in rivals) or (c in AIRPORTS and any(land[o][0] == land[c][0] for o in rivals)):
            return airport(c, place[c])
        return f"{town[c]}, {land[c][1]}" if land[c][1] else town[c]

    names = {c: called(c) for c in codes}
    often = Counter(names.values())
    return {c: f"{n}, {COUNTRIES[land[c][0]]}" if often[n] > 1 and land[c][0] in COUNTRIES else n for c, n in names.items()}
