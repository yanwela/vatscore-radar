"""Airlines by ICAO code: the name people use and the colour they are known by (the main colour of the brand, close rather
than exact; empty where we are not sure)."""
import re
import zlib

AIRLINES = {
    # Turkey and neighbours
    "THY": ("Turkish Airlines", "c8102e"), "TKJ": ("AJet", "0a4da2"), "PGT": ("Pegasus", "ffc20e"), "SXS": ("SunExpress", "f7941d"), "FHY": ("Freebird", "00a0df"),
    "CAI": ("Corendon", "e4002b"), "OHY": ("Onur Air", "e30613"), "TWI": ("Tailwind", "f58220"), "MNB": ("MNG Airlines", "0055a5"), "KKK": ("AtlasGlobal", "00a7b5"),
    "AHY": ("Azerbaijan Airlines", "00a3e0"), "AZQ": ("Silk Way West", "00529b"), "TGZ": ("Georgian Airways", "c8102e"), "AUL": ("Smartavia", "78be20"),
    # Germany, Austria, Switzerland
    "DLH": ("Lufthansa", "0b2d8f"), "CLH": ("Lufthansa CityLine", "0b2d8f"), "LHX": ("Lufthansa City", "0b2d8f"), "GEC": ("Lufthansa Cargo", "0b2d8f"), "EWG": ("Eurowings", "9b1b5a"),
    "GWI": ("Germanwings", "a3195b"), "CFG": ("Condor", "ffb400"), "OCN": ("Discover Airlines", "1e3a9f"), "BER": ("Air Berlin", "d50032"), "TUI": ("TUI fly", "70cbf4"),
    "BOX": ("AeroLogic", "ffcc00"), "BCS": ("DHL", "ffcc00"), "GAF": ("German Air Force", "6a7f8f"), "AUA": ("Austrian", "d8102f"), "SWR": ("Swiss", "e2001a"),
    "EDW": ("Edelweiss", "e2001a"), "OAW": ("Helvetic", "e30613"), "EJU": ("easyJet Europe", "ff6600"), "EZS": ("easyJet Switzerland", "ff6600"), "TCX": ("Thomas Cook", "ffb81c"),
    "HLX": ("Hapag Lloyd Express", "ffd400"), "AXE": ("Air Explore", "0067b1"), "PGA": ("Portugalia", "00995d"), "SWU": ("SkyAlps", ""), "CRX": ("Crossair", "003da5"),
    # UK and Ireland
    "BAW": ("British Airways", "1b3f94"), "SHT": ("British Airways", "1b3f94"), "CFE": ("BA CityFlyer", "1b3f94"), "EFW": ("BA Euroflyer", "1b3f94"), "EZY": ("easyJet", "ff6600"),
    "VIR": ("Virgin Atlantic", "da0530"), "EXS": ("Jet2", "e4002b"), "TOM": ("TUI Airways", "70cbf4"), "RYR": ("Ryanair", "1547b8"), "RUK": ("Ryanair UK", "1547b8"),
    "WUK": ("Wizz Air UK", "c6007e"), "LOG": ("Loganair", "8a3a9c"), "EIN": ("Aer Lingus", "00a383"), "STK": ("Stobart Air", "00a383"), "EAI": ("Emerald Airlines", "00a383"),
    "BEE": ("Flybe", "6f2da8"), "UKA": ("Air UK", "0a5eb0"), "BRT": ("British Regional", "1b3f94"), "MON": ("Monarch", "f9a01b"), "AWC": ("Titan Airways", "1d5fae"),
    "EZE": ("Eastern Airways", "004b98"), "LNX": ("London Executive", "5b7fa6"), "DHK": ("DHL Air UK", "ffcc00"), "BCY": ("CityJet", "0072bc"), "GMA": ("Gama Aviation", ""),
    "AUR": ("Aurigny", "ffd100"), "NPT": ("West Atlantic", "005aa9"), "RRR": ("Royal Air Force", "5b7fa6"), "EAG": ("Emerald Airlines", "00a383"), "MTL": ("RAF-Avia", "2b60a8"),
    "BRU": ("Belavia", "1a4f9d"), "GTI": ("Atlas Air", "1c4e9d"),
    # France and the Low Countries
    "AFR": ("Air France", "1f3c9c"), "HOP": ("Air France Hop", "1f3c9c"), "TVF": ("Transavia France", "00c462"), "CCM": ("Air Corsica", "0077c0"), "CRL": ("Corsair", "00a0c6"),
    "FWI": ("Air Caraibes", "00a3ad"), "FBU": ("French Bee", "00a9e0"), "AIB": ("Airbus", "1a5fb4"), "KLM": ("KLM", "00a1de"), "KLC": ("KLM Cityhopper", "00a1de"),
    "TRA": ("Transavia", "00c462"), "MPH": ("Martinair", "d7182a"), "BEL": ("Brussels Airlines", "1f3f95"), "JAF": ("TUI fly Belgium", "70cbf4"), "SAB": ("Sabena", "0a62b3"),
    "LGL": ("Luxair", "0099d8"), "CLX": ("Cargolux", "d81e2c"), "TAY": ("ASL Belgium", "f58220"), "FPO": ("ASL France", "f58220"), "ASL": ("Air Serbia", "c6203e"),
    "JAT": ("JetSmart", "d8283a"), "CND": ("Corendon Dutch", "e4002b"),
    # Spain, Portugal, Italy, Greece
    "IBE": ("Iberia", "d7192d"), "IBS": ("Iberia Express", "d7192d"), "ANE": ("Air Nostrum", "d7192d"), "VLG": ("Vueling", "ffcc00"), "AEA": ("Air Europa", "0a5eb8"),
    "VOE": ("Volotea", "e5006a"), "IBB": ("Binter", "00a650"), "SWT": ("Swiftair", "0068b5"), "TAP": ("TAP Portugal", "00a94f"), "SZS": ("SAS Connect", "1c3faa"), "SAT": ("SATA", "0072ce"),
    "TCV": ("Cabo Verde Airlines", ""), "PUE": ("Plus Ultra", "d8283a"), "RZO": ("Azores Airlines", "0072ce"), "ITY": ("ITA Airways", "1561c9"), "AZA": ("Alitalia", "00915a"),
    "NOS": ("Neos", "0a77bd"), "ISS": ("Air Italy", ""), "DLA": ("Air Dolomiti", "1cadc4"), "AEE": ("Aegean", "1a4fa0"), "OAL": ("Olympic", "1c65b8"), "SEH": ("Sky Express", "0a8fd6"),
    "CYP": ("Cyprus Airways", "7aa23a"), "AMC": ("Air Malta", "d81f30"), "KMM": ("KM Malta", "d81f30"), "GSW": ("Chair", ""),
    # Nordics and Baltics
    "SAS": ("Scandinavian", "1c3faa"), "FIN": ("Finnair", "1a3c9e"), "NOZ": ("Norwegian", "d81939"), "NSZ": ("Norwegian", "d81939"), "NAX": ("Norwegian", "d81939"),
    "IBK": ("Norwegian", "d81939"), "NSW": ("Norwegian", "d81939"), "WIF": ("Wideroe", "00a05a"), "ICE": ("Icelandair", "1a4a9c"), "FXI": ("Icelandair", "1a4a9c"),
    "WOW": ("WOW air", "a6228e"), "FPY": ("Play", "e4002b"), "BTI": ("airBaltic", "b5d916"), "ELL": ("Estonian Air", "1b62b5"), "DTR": ("Danish Air Transport", "1b4fa3"),
    "SCW": ("Malmo Aviation", "d81e34"), "BRX": ("Braathens", "d81e34"), "GRL": ("Air Greenland", "e4002b"), "FLI": ("Atlantic Airways", "0a66b0"), "NVR": ("Novair", "0090d4"),
    "LBT": ("Nouvelair", "d7182a"),
    # Central and eastern Europe
    "LOT": ("LOT Polish", "1a4494"), "WZZ": ("Wizz Air", "c6007e"), "WMT": ("Wizz Air Malta", "c6007e"), "WAZ": ("Wizz Abu Dhabi", "c6007e"), "TVS": ("Smartwings", "f36f21"),
    "TVP": ("Smartwings", "f36f21"), "CSA": ("Czech Airlines", "d71a2b"), "MAH": ("Malev", "0a4f9e"), "ROT": ("TAROM", "1c4f9c"), "RFF": ("Romanian Air Force", "5b7fa6"),
    "BMS": ("Blue Air", "0072ce"), "LZB": ("Bulgaria Air", "d62a2f"), "CTN": ("Croatia Airlines", "1b4b9b"), "ADR": ("Adria Airways", "0a5ea8"), "MGX": ("Montenegro", "d0202e"),
    "MNE": ("Air Montenegro", "d0202e"), "ENT": ("Enter Air", "d71f30"), "RYS": ("Buzz", "ffd200"), "LLP": ("Small Planet", "e4572e"), "SRN": ("SprintAir", "e2231a"),
    "AUI": ("Ukraine Intl", "0a5eb8"), "SQP": ("SkyUp", "ffb400"), "ADB": ("Antonov", "1f62b4"), "WRC": ("Wind Rose", "1f62b4"), "MLD": ("Air Moldova", "0a4ea2"),
    "TVL": ("Travel Service", "f36f21"), "HUN": ("Hungarian Air Force", "6a8f5a"),
    # Russia and central Asia
    "AFL": ("Aeroflot", "0f4fb0"), "SDM": ("Rossiya", "e2352b"), "SBI": ("S7 Airlines", "8cc63f"), "PBD": ("Pobeda", "0a9be0"), "UTA": ("UTair", "0a56a8"),
    "SVR": ("Ural Airlines", "d81f2e"), "NWS": ("Nordwind", "d8202e"), "KAR": ("Ikar", ""), "AZO": ("Azimut", ""), "GLP": ("Globus", "8cc63f"), "VDA": ("Volga-Dnepr", "0f55a4"),
    "ABW": ("AirBridgeCargo", "0f55a4"), "IAE": ("IrAero", ""), "SYL": ("Yakutia", ""), "TYA": ("NordStar", ""), "KZR": ("Air Astana", "b4975a"), "AYN": ("FlyArystan", "e4002b"),
    "UZB": ("Uzbekistan", "0a9fd0"), "TJK": ("Tajik Air", ""), "TUA": ("Turkmenistan", "0a8f4a"),
    # Middle East
    "UAE": ("Emirates", "d71921"), "ETD": ("Etihad", "bd8b13"), "QTR": ("Qatar Airways", "8a1a4a"), "QQE": ("Qatar Executive", "8a1a4a"), "FDB": ("flydubai", "f58220"),
    "ABY": ("Air Arabia", "d8202e"), "GFA": ("Gulf Air", "b5904a"), "OMA": ("Oman Air", "0a8fa8"), "OMS": ("SalamAir", "8cc63f"), "KAC": ("Kuwait Airways", "0a5eb0"),
    "JZR": ("Jazeera", "0a8fd6"), "SVA": ("Saudia", "0a6a48"), "KNE": ("flynas", "0aa89a"), "FAD": ("flyadeal", "7a3a9a"), "RJA": ("Royal Jordanian", "a8203a"),
    "MEA": ("Middle East", "d0202e"), "ELY": ("El Al", "1a5fc4"), "ISR": ("Israir", "1a6fc4"), "AIZ": ("Arkia", "0a8fc0"), "SYR": ("Syrian Air", ""), "IAW": ("Iraqi Airways", "0a8a4a"),
    "IRA": ("Iran Air", "1a4fa8"), "IRB": ("Iran Air Tours", ""), "IRM": ("Mahan Air", "0a8a4a"), "IRC": ("Iran Aseman", ""), "CPN": ("Caspian", ""), "QSM": ("Qeshm Air", ""),
    "KIS": ("Kish Air", ""), "IZG": ("Zagros", ""), "TBZ": ("ATA Airlines", ""), "MRJ": ("Meraj", ""), "VRH": ("Varesh", ""), "SHI": ("Sepehran", ""), "PYA": ("Pouya Air", "5b7fa6"),
    "AXV": ("Ava Airlines", ""), "FPI": ("Fly Persia", ""), "KRU": ("Karun", ""), "TBN": ("Taban", ""),
    # Africa
    "MSR": ("EgyptAir", "12408f"), "RAM": ("Royal Air Maroc", "c8102e"), "DAH": ("Air Algerie", "d8202e"), "TAR": ("Tunisair", "d7182a"), "ETH": ("Ethiopian", "0a8f48"),
    "KQA": ("Kenya Airways", "d0202e"), "SAA": ("South African", "e2352b"), "SFR": ("FlySafair", "1f5fd0"), "CAW": ("Comair", "1b3f94"), "LNK": ("Airlink", "0a7fb8"),
    "GBB": ("Lift", "ff5a5f"), "RWD": ("RwandAir", ""), "APK": ("Air Peace", "1a4fa0"), "VKG": ("Sunclass", "ffb81c"), "ASC": ("Air Sinai", "12408f"), "ATC": ("Air Tanzania", "1a8fd0"),
    "MAU": ("Air Mauritius", "d8202e"), "MDG": ("Air Madagascar", "0a9a5a"), "SEY": ("Air Seychelles", ""), "DTA": ("TAAG Angola", "e0452a"), "AMU": ("Air Macau", ""),
    "ARA": ("Arik Air", "1a4fa0"), "NIG": ("Aero Contractors", ""), "UGD": ("Uganda Airlines", "e0b020"), "LAM": ("LAM Mozambique", "e0352b"),
    # North America
    "AAL": ("American", "1a6fc4"), "DAL": ("Delta", "c8102e"), "UAL": ("United", "1547b8"), "SWA": ("Southwest", "2b4fd0"), "JBU": ("JetBlue", "1a50d8"), "ASA": ("Alaska", "0a5f8f"),
    "NKS": ("Spirit", "ffe000"), "FFT": ("Frontier", "0a8a4a"), "AAY": ("Allegiant", "f5a623"), "SCX": ("Sun Country", "f58220"), "HAL": ("Hawaiian", "6a3fa0"), "VXP": ("Avelo", "7a3fa8"),
    "MXY": ("Breeze", "1a5fd0"), "VRD": ("Virgin America", "e2102e"), "AWE": ("US Airways", "1a4f98"), "USA": ("US Airways", "1a4f98"), "AWI": ("Air Wisconsin", ""),
    "COA": ("Continental", "1a4fa0"), "NWA": ("Northwest", "d7182a"), "TWA": ("TWA", "d0122b"), "PAA": ("Pan Am", "1a7fd0"), "PDT": ("Piedmont", "1a6fc4"), "EAL": ("Eastern", "1a6fc0"),
    "TRS": ("AirTran", "1a9a9a"), "AMX": ("Aeromexico", "1a4fa8"), "SKW": ("SkyWest", "1a5fb8"), "RPA": ("Republic", "1a4fb0"), "EDV": ("Endeavor", "c8102e"), "ENY": ("Envoy", "1a6fc4"),
    "JIA": ("PSA", "1a6fc4"), "QXE": ("Horizon", "0a5f8f"), "ASH": ("Mesa", ""), "GJS": ("GoJet", "1547b8"), "EJA": ("NetJets", "3a5f8f"), "NJE": ("NetJets Europe", "3a5f8f"),
    "LXJ": ("Flexjet", "a8243a"), "VJT": ("VistaJet", "d8202e"), "JRE": ("flyExclusive", ""), "TWY": ("Solairus", ""), "FDX": ("FedEx", "5a2d9a"), "UPS": ("UPS", "ffb500"),
    "CKS": ("Kalitta Air", "d8202e"), "ABX": ("ABX Air", ""), "ATN": ("Air Transport", ""), "PAC": ("Polar Air Cargo", "1a4f9d"), "NCR": ("National Airlines", ""),
    "WGN": ("Western Global", ""), "AJT": ("Amerijet", "d8202e"), "RCH": ("US Air Force", "5b7fa6"), "CNV": ("US Navy", "1a4f8f"), "ACA": ("Air Canada", "e2202c"),
    "ROU": ("Air Canada Rouge", "b0202c"), "JZA": ("Jazz", "e2202c"), "WJA": ("WestJet", "0aa5a8"), "WEN": ("WestJet Encore", "0aa5a8"), "POE": ("Porter", "1a4f8f"),
    "TSC": ("Air Transat", "1a9fe0"), "FLE": ("Flair", "78be20"), "CJT": ("Cargojet", ""), "CMA": ("CMA CGM", "1a3f8f"), "SWG": ("Sunwing", "f58220"), "CFC": ("Canadian Forces", "5b7fa6"),
    "MPE": ("Canadian North", "d8202e"), "AIP": ("Alpine Air", ""),
    # Latin America and the Caribbean
    "TAM": ("LATAM Brasil", "d8125a"), "LAN": ("LATAM", "d8125a"), "LPE": ("LATAM Peru", "d8125a"), "ARE": ("LATAM Colombia", "d8125a"), "GLO": ("Gol", "ff6a00"), "AZU": ("Azul", "1a5fd0"),
    "VRG": ("Varig", ""), "VSP": ("VASP", "1a6fc0"), "ONE": ("Avianca Brasil", "d8202e"), "PTB": ("Voepass", "f5a623"), "PAM": ("MAP", ""), "ARG": ("Aerolineas Argentinas", "0aa0d8"),
    "FBZ": ("Flybondi", "ffd400"), "JES": ("JetSmart Argentina", "d8283a"), "SKU": ("Sky Airline", "8a2d9a"), "AVA": ("Avianca", "e2102e"), "TAI": ("Avianca El Salvador", "e2102e"),
    "CMP": ("Copa", "1a4fb0"), "RPB": ("Wingo", "7a3fc0"), "VVC": ("Viva Air", "ffd400"), "VIV": ("Viva", "f0b000"), "VOI": ("Volaris", "a02890"), "AIJ": ("Interjet", "d8202e"),
    "SLI": ("Aeromexico Connect", "1a4fa8"), "MXA": ("Mexicana", "0a6a58"), "BOV": ("Boliviana", ""), "CUB": ("Cubana", "d8202e"), "BWA": ("Caribbean", "5a2d8a"),
    "CAY": ("Cayman Airways", "1a8f9a"), "BHS": ("Bahamasair", "0a9fc0"), "DWI": ("Arajet", "7a2fa8"),
    # Asia
    "CPA": ("Cathay Pacific", "0a6a64"), "HDA": ("Cathay Dragon", "c8202e"), "CRK": ("Hong Kong Airlines", "d8202e"), "HKE": ("HK Express", "7a2d8a"), "CCA": ("Air China", "d8202e"),
    "CES": ("China Eastern", "1a4fb0"), "CSN": ("China Southern", "0a8fd0"), "CHH": ("Hainan", "d8202e"), "CSZ": ("Shenzhen Airlines", "d8202e"), "CXA": ("Xiamen Airlines", "1a6fc0"),
    "CSC": ("Sichuan Airlines", "d8283a"), "CDG": ("Shandong Airlines", "1a6fb0"), "CQH": ("Spring Airlines", "5ab030"), "DKH": ("Juneyao", "a01a3a"), "CBJ": ("Capital Airlines", "d8202e"),
    "GCR": ("Tianjin Airlines", "d8202e"), "LKE": ("Lucky Air", "e02a2a"), "CSS": ("SF Airlines", "d8202e"), "CKK": ("China Cargo", "1a4fb0"), "CAO": ("Air China Cargo", "d8202e"),
    "CAL": ("China Airlines", "b86aa0"), "EVA": ("EVA Air", "0a7a4a"), "SJX": ("Starlux", "b08d57"), "TTW": ("Tigerair Taiwan", "f58220"), "MDA": ("Mandarin", ""),
    "JAL": ("Japan Airlines", "d8102e"), "ANA": ("ANA", "1a4fb8"), "JJP": ("Jetstar Japan", "ff5a00"), "APJ": ("Peach", "c83a9a"), "SKY": ("Skymark", "ffd000"),
    "SFJ": ("StarFlyer", "7a7f88"), "ADO": ("Air Do", "0a9fd0"), "SNJ": ("Solaseed", "8ac43a"), "NCA": ("Nippon Cargo", "1a4f9d"), "JTA": ("Japan Transocean", "d8102e"),
    "KAL": ("Korean Air", "2a9fd8"), "AAR": ("Asiana", "d8a030"), "JJA": ("Jeju Air", "ff5a00"), "JNA": ("Jin Air", "8a2d8a"), "TWB": ("T'way Air", "d8202e"), "ABL": ("Air Busan", "1a7fc8"),
    "ESR": ("Eastar Jet", "d8202e"), "APZ": ("Air Premia", "1a5f9a"), "SIA": ("Singapore", "d8a030"), "SQC": ("Singapore Cargo", "d8a030"), "TGW": ("Scoot", "ffd900"),
    "JSA": ("Jetstar Asia", "ff5a00"), "MAS": ("Malaysia Airlines", "1a4fa8"), "AXM": ("AirAsia", "e2102e"), "XAX": ("AirAsia X", "e2102e"), "MXD": ("Batik Air Malaysia", "a02030"),
    "FFM": ("Firefly", "f58220"), "THA": ("Thai Airways", "7a2d9a"), "BKP": ("Bangkok Airways", "1a8fc8"), "AIQ": ("Thai AirAsia", "e2102e"), "NOK": ("Nok Air", "ffd000"),
    "TLM": ("Thai Lion", "d8202e"), "TVJ": ("Thai Vietjet", "e2202c"), "HVN": ("Vietnam Airlines", "0a6a88"), "VJC": ("Vietjet", "e2202c"), "BAV": ("Bamboo Airways", "3a9a4a"),
    "PIC": ("Pacific Airlines", "1a8fc8"), "GIA": ("Garuda Indonesia", "0a8f98"), "LNI": ("Lion Air", "d8202e"), "BTK": ("Batik Air", "a02030"), "CTV": ("Citilink", "5ab030"),
    "AWQ": ("Indonesia AirAsia", "e2102e"), "SJY": ("Sriwijaya", ""), "PAL": ("Philippine Airlines", "1a4fa8"), "CEB": ("Cebu Pacific", "ffc800"), "APG": ("AirAsia Philippines", "e2102e"),
    "RBA": ("Royal Brunei", "e0b020"), "KHV": ("Cambodia", ""), "LAO": ("Lao Airlines", ""), "MMA": ("Myanmar", ""), "AIC": ("Air India", "d8202e"), "IGO": ("IndiGo", "1f2fa8"),
    "AXB": ("Air India Express", "f0602a"), "VTI": ("Vistara", "6a2d6a"), "SEJ": ("SpiceJet", "e2202c"), "AKJ": ("Akasa Air", "ff6a1a"), "JAI": ("Jet Airways", "1a3f8f"),
    "GOW": ("Go First", ""), "KFR": ("Kingfisher", "d8102e"), "PIA": ("Pakistan Intl", "0a6a3a"), "ABQ": ("Airblue", ""), "SIF": ("AirSial", "0a8f5a"), "ALK": ("SriLankan", "1a4f9a"),
    "BBC": ("Biman Bangladesh", "0a8a4a"), "UBG": ("US-Bangla", ""), "RNA": ("Nepal Airlines", "d8283a"), "BHA": ("Buddha Air", ""), "DRK": ("Drukair", "e0a020"), "DQA": ("Maldivian", ""),
    "MGL": ("MIAT Mongolian", ""), "KOR": ("Air Koryo", "d8202e"),
    # Oceania
    "QFA": ("Qantas", "e2102e"), "QLK": ("QantasLink", "e2102e"), "QJE": ("QantasLink", "e2102e"), "JST": ("Jetstar", "ff5a00"), "VOZ": ("Virgin Australia", "d8102e"),
    "ANZ": ("Air New Zealand", "3a4f5f"), "NZM": ("Mount Cook", ""), "RXA": ("Rex", ""), "AAA": ("Ansett", "1a4fa8"), "FJI": ("Fiji Airways", "7a4a2a"), "ANG": ("Air Niugini", "d8202e"),
    "THT": ("Air Tahiti Nui", "1a9fc8"), "ACI": ("Aircalin", "1a7fc8"), "SOL": ("Solomon", ""), "AVN": ("Air Vanuatu", "1a8f5a"), "BNZ": ("Bonza", "7a2d8a"),
}
# an airline without a colour here gets one of three tones of the page's own red
TONES = ([.95, .10, .14], [.86, .07, .36], [.95, .27, .06])
_LEGAL = re.compile(r"\b(LTD|LIMITED|INC|LLC|LLP|CO|CORP|CORPORATION|COMPANY|PLC|GMBH|AG|AS|A/S|SA|S\.A\.?|SPA|S\.P\.A\.?|BV|B\.V\.?|OY|AB|PTY|PVT|JSC|SRL|SARL|SAS|S\.?R\.?O|S\.L|SP\. Z\.?O\.?O|TRANSPORTES AEREOS)(?=\W|$)\.?", re.I)


def name(code, listed=None):
    """`listed`: the entry of the public airline list. Its names are often a virtual airline or a long legal title; then the radio callsign says it better."""
    if code in AIRLINES:
        return AIRLINES[code][0]
    listed = listed or {}
    legal, spoken = (" ".join(_LEGAL.sub(" ", str(listed.get(k) or "")).replace(",", " ").split()).strip(" .-&") for k in ("name", "callsign"))
    tidy = lambda t: t.title() if t.isupper() and len(t) > 3 else t
    real = legal and not listed.get("virtual") and "virtual" not in legal.lower() and len(legal) <= 24 and max(map(len, legal.split())) <= 13
    return (tidy(legal) if real else tidy(spoken)) or tidy(legal) or code


def light(code, cid):
    """The light behind the airline page, as linear RGB. Every airline ends up about equally bright, so the white words stay readable."""
    if not AIRLINES.get(code, ("", ""))[1]:
        return TONES[zlib.crc32(f"{cid}-{code}".encode()) % len(TONES)]
    c = [(int(AIRLINES[code][1][k:k + 2], 16) / 255) ** 2.2 for k in (0, 2, 4)]
    top, bright = max(c), .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    k = min(1.4 / top, .62 / bright)
    return [round(v * k, 3) for v in c]
