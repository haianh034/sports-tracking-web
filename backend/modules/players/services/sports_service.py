import urllib.request
import urllib.parse
import json
import re
import datetime
from backend.config import LEAGUE_SLUG_MAP

TEAM_LEAGUE_CACHE = {}

def resolve_team_league(team_name: str, sport_name: str = "", gender: str = "Men") -> str:
    clean = (team_name or "").strip()
    if not clean or clean.lower() in ["tự do", "unknown", ""]:
        return ""
    
    t_low = clean.lower()
    s_low = (sport_name or "").lower()
    is_women = (gender or "").lower() == "women" or any(w in t_low for w in ["(nữ)", "(women)", "(w)", "women", "frauen", "ladies", "femme", "femeni", "femenil", "we league", "wsl", "nwsl", "wnba"])
    
    key = (clean.lower(), (sport_name or "").strip().lower(), "women" if is_women else "men")
    if key in TEAM_LEAGUE_CACHE:
        return TEAM_LEAGUE_CACHE[key]

    # 0. Nếu là Thể thao Nữ (Women's Sports)
    if is_women:
        if "chuyền" in s_low or "volleyball" in s_low:
            if any(c in t_low for c in ["nec", "red rockets", "jt marvelous", "marvelous", "hisamitsu", "springs", "toray", "queenseis", "denso", "airybees", "victorina", "himeji", "kurobe", "aqua fairies", "bluecats", "aranmare", "gunma"]):
                TEAM_LEAGUE_CACHE[key] = "SV.League (Nữ)"
                return "SV.League (Nữ)"
            if any(c in t_low for c in ["pink spiders", "heungkuk", "hillstate", "hyundai e&c", "red sparks", "jungkwanjang", "gs caltex", "ibk altos", "altos", "hi-pass", "peppers"]):
                TEAM_LEAGUE_CACHE[key] = "V-League Nữ (Hàn Quốc)"
                return "V-League Nữ (Hàn Quốc)"
            if any(c in t_low for c in ["vakifbank", "eczacibasi", "fenerbahce", "galatasaray", "thy"]):
                TEAM_LEAGUE_CACHE[key] = "Sultanlar Ligi"
                return "Sultanlar Ligi"
            if any(c in t_low for c in ["conegliano", "vero volley", "milano", "scandicci", "novara", "chieri"]):
                TEAM_LEAGUE_CACHE[key] = "Serie A1 (Nữ Ý)"
                return "Serie A1 (Nữ Ý)"

        if "rổ" in s_low or "basketball" in s_low:
            if "wnba" in t_low or any(c in t_low for c in ["aces", "liberty", "fever", "sparks", "storm", "mercury", "lynx", "sky", "mystics", "sun", "wings", "dream"]):
                TEAM_LEAGUE_CACHE[key] = "WNBA"
                return "WNBA"
            if any(c in t_low for c in ["sunflowers", "antelopes", "iris", "red wave", "v-magic", "wings", "koalas", "rabbits"]):
                TEAM_LEAGUE_CACHE[key] = "W League (Nhật Bản)"
                return "W League (Nhật Bản)"
            if any(c in t_low for c in ["woori bank", "kb stars", "samsung life", "shinhan bank", "hana 1q", "bnk sum"]):
                TEAM_LEAGUE_CACHE[key] = "WKBL"
                return "WKBL"

        if s_low in ["bóng đá", "soccer", "football", ""]:
            # Frauen-Bundesliga (Đức)
            if any(c in t_low for c in ["bayern", "wolfsburg", "frankfurt", "leverkusen", "freiburg", "essen", "hoffenheim", "potsdam", "leipzig", "koln", "cologne", "jena", "werder bremen"]):
                TEAM_LEAGUE_CACHE[key] = "Frauen-Bundesliga"
                return "Frauen-Bundesliga"
            # Barclays WSL (Anh)
            if any(c in t_low for c in ["chelsea", "arsenal", "manchester city", "man city", "manchester united", "man united", "liverpool", "tottenham", "spurs", "brighton", "west ham", "aston villa", "leicester", "everton", "crystal palace"]):
                TEAM_LEAGUE_CACHE[key] = "Women's Super League"
                return "Women's Super League"
            # Liga F (Tây Ban Nha)
            if any(c in t_low for c in ["barcelona", "real madrid", "atletico", "levante", "athletic club", "sevilla", "valencia", "sociedad", "madrid cff", "costa adeje"]):
                TEAM_LEAGUE_CACHE[key] = "Liga F"
                return "Liga F"
            # Première Ligue (Pháp)
            if any(c in t_low for c in ["lyon", "olympique lyonnais", "psg", "paris saint-germain", "paris fc", "montpellier", "bordeaux", "fleury"]):
                TEAM_LEAGUE_CACHE[key] = "Première Ligue (Nữ)"
                return "Première Ligue (Nữ)"
            # WE League (Nhật Bản)
            if any(c in t_low for c in ["inac", "kobe", "urawa", "reds ladies", "beleza", "verdy", "regina", "sanfrecce", "omiya", "ardija", "chiba", "ladies", "albirex", "niigata", "chifure", "elfen", "nojima", "stella", "parceiro"]):
                TEAM_LEAGUE_CACHE[key] = "WE League"
                return "WE League"
            # NWSL (Mỹ)
            if any(c in t_low for c in ["angel city", "gotham", "thorns", "spirit", "reign", "courage", "wave", "bay fc", "royals", "racing louisville", "pride", "current", "red stars"]):
                TEAM_LEAGUE_CACHE[key] = "NWSL"
                return "NWSL"

    # 1. Tra cứu giải đấu nổi tiếng theo môn (đặc biệt các môn ngoài bóng đá)
    # Asian & Global Baseball:
    if "chày" in s_low or "baseball" in s_low:
        kbo_clubs = ["kia tigers", "kia", "lg twins", "twins", "nc dinos", "dinos", "ssg landers", "landers", "samsung lions", "kt wiz", "doosan bears", "lotte giants", "hanwha eagles", "kiwoom heroes"]
        npb_clubs = [
            "hanshin", "yomiuri", "orix", "hiroshima carp", "carp", "chunichi dragons", "dragons", 
            "yakult swallows", "swallows", "baystars", "softbank hawks", "hawks", "seibu lions", 
            "chiba lotte", "marines", "nippon-ham", "fighters", "rakuten", "golden eagles", "buffaloes"
        ]
        if any(c in t_low for c in kbo_clubs):
            TEAM_LEAGUE_CACHE[key] = "KBO"
            return "KBO"
        if any(c in t_low for c in npb_clubs):
            TEAM_LEAGUE_CACHE[key] = "NPB"
            return "NPB"

    # Basketball:
    if "rổ" in s_low or "basketball" in s_low:
        euro_clubs = [
            "panathinaikos", "olympiacos", "fenerbahce", "fenerbahçe", "anadolu efes", 
            "maccabi", "partizan", "crvena zvezda", "virtus", "olimpia milano", 
            "baskonia", "zalgiris", "žalgiris", "asvel", "alba berlin", "monaco"
        ]
        bleague_clubs = ["chiba jets", "brex", "golden kings", "alvark", "brave thunders", "b-corsairs", "sun rockers", "diamond dolphins"]
        if any(c in t_low for c in euro_clubs):
            TEAM_LEAGUE_CACHE[key] = "EuroLeague"
            return "EuroLeague"
        if any(c in t_low for c in bleague_clubs):
            TEAM_LEAGUE_CACHE[key] = "B.League"
            return "B.League"

    # Volleyball:
    if "chuyền" in s_low or "volleyball" in s_low:
        if "ziraat" in t_low or "halkbank" in t_low or "arkas" in t_low:
            TEAM_LEAGUE_CACHE[key] = "Efeler Ligi"
            return "Efeler Ligi"
        if any(c in t_low for c in ["perugia", "milano", "trentino", "civitanova", "lube", "modena", "piacenza", "monza", "verona"]):
            TEAM_LEAGUE_CACHE[key] = "SuperLega"
            return "SuperLega"
        if any(c in t_low for c in ["suntory", "sunbirds", "bluteon", "panasonic", "jtekt", "wolfdogs", "toray", "thunders", "blazers", "great bears"]):
            TEAM_LEAGUE_CACHE[key] = "SV.League"
            return "SV.League"
        if any(c in t_low for c in ["hyundai capital", "korean air", "woori card", "vixtorm", "bluefangs", "kb insurance", "ok financial"]):
            TEAM_LEAGUE_CACHE[key] = "V-League (Hàn Quốc)"
            return "V-League (Hàn Quốc)"

    # 2. Truy vấn trực tiếp ESPN
    try:
        from backend.modules.players.services.espn_service import get_espn_team_info
        info = get_espn_team_info(clean, sport_name, gender="Women" if is_women else "Men")
        if info and info.get("league"):
            slug = info["league"].lower()
            if slug in LEAGUE_SLUG_MAP:
                res_tag = LEAGUE_SLUG_MAP[slug]
                TEAM_LEAGUE_CACHE[key] = res_tag
                return res_tag
            if "sco." in slug:
                TEAM_LEAGUE_CACHE[key] = "Scottish Premiership"
                return "Scottish Premiership"
            if "bel." in slug:
                TEAM_LEAGUE_CACHE[key] = "Belgian Pro League"
                return "Belgian Pro League"
            if "sau." in slug:
                TEAM_LEAGUE_CACHE[key] = "Saudi Pro League"
                return "Saudi Pro League"
    except Exception:
        pass
    
    TEAM_LEAGUE_CACHE[key] = ""
    return ""

def get_tournament_tag(team_name: str, sport_name: str, match_name: str = "", competition_name: str = "") -> str:
    raw_c = (competition_name or "").strip()
    # Filter out numeric season years like '2026', '2027', '2024-25', '2026/27'
    if raw_c.isdigit() or (len(raw_c) <= 9 and raw_c.replace("-", "").replace("/", "").isdigit()):
        competition_name = ""
    
    c_lower = (competition_name or "").lower()
    m_lower = (match_name or "").lower()
    t_lower = (team_name or "").lower()
    s_lower = (sport_name or "").lower()

    if "•" in raw_c and any(k in raw_c.lower() for k in ["đtqg", "tuyển trẻ", "u23", "u20", "u19", "u18", "u17"]):
        return raw_c

    if any(k in c_lower or k in m_lower for k in ["friendly", "giao hữu", "club friendly", "international friendly", "exhibition"]):
        return "Giao hữu"
    
    # Helper for Continental context detection
    asian_club_indicators = [
        "machida", "zelvia", "vissel", "kobe", "kawasaki", "frontale", "urawa", "marinos", 
        "sanfrecce", "hiroshima", "gamba", "cerezo", "osaka", "kashima", "antlers", "nagoya", 
        "grampus", "fukuoka", "shimizu", "s-pulse", "tokyo", "albirex", "niigata", "kyoto sanga",
        "shanghai", "shenhua", "shandong", "taishan", "beijing", "guoan", "guangzhou", "zhejiang",
        "ulsan", "jeonbuk", "pohang", "steelers", "gwangju", "seoul", "incheon", "daegu", "suwon",
        "al hilal", "al-hilal", "al nassr", "al-nassr", "al ahli", "al-ahli", "al ittihad", "al-ittihad", 
        "al ain", "al sadd", "al duhail", "buriram", "bangkok", "johor", "central coast", "melbourne", "sydney fc"
    ]
    is_asian_context = any(k in t_lower or k in m_lower for k in asian_club_indicators)

    concacaf_indicators = [
        "galaxy", "lafc", "whitecaps", "sounders", "inter miami", "timbers", "cruz azul", 
        "america", "monterrey", "tigres", "pachuca", "columbus", "sporting kansas", "san miguelito", "cartaginés", "cartagines"
    ]
    is_concacaf_context = any(k in t_lower or k in m_lower for k in concacaf_indicators)

    # 1. Continental Cups (AFC, CONCACAF, CONMEBOL, CAF) - Check BEFORE UEFA/generic cups
    # AFC Champions League Elite (ACL Elite)
    if any(k in c_lower for k in ["afc champions league elite", "afc champions league 1", "afc cl elite", "afc.champions", "afc champions elite"]):
        return "AFC Champions League Elite"
    # AFC Champions League Two (ACL Two / former AFC Cup)
    if any(k in c_lower for k in ["afc champions league two", "afc champions league 2", "afc cl two", "afc.cup", "afc champions two"]):
        return "AFC Champions League Two"
    # AFC Challenge League
    if any(k in c_lower for k in ["afc challenge", "afc.challenge"]):
        return "AFC Challenge League"
    # AFC Asian Cup (National teams)
    if any(k in c_lower for k in ["afc asian cup", "asian cup", "afc.asian.cup"]):
        return "AFC Asian Cup"
    # Generic AFC Champions League / AFC Cup
    if any(k in c_lower for k in ["afc champions", "afc cl", "cúp c1 châu á"]):
        return "AFC Champions League"
    if "afc cup" in c_lower:
        return "AFC Cup"

    # CONCACAF / CONMEBOL / CAF
    if any(k in c_lower for k in ["concacaf champions", "concacaf.champions"]):
        return "Concacaf Champions Cup"
    if any(k in c_lower for k in ["copa libertadores", "libertadores", "conmebol.libertadores"]):
        return "Copa Libertadores"
    if any(k in c_lower for k in ["copa sudamericana", "sudamericana", "conmebol.sudamericana"]):
        return "Copa Sudamericana"
    if any(k in c_lower for k in ["caf champions", "caf.champions"]):
        return "CAF Champions League"

    # UEFA Continental Cups
    is_women_ctx = any(w in (team_name or "").lower() for w in ["(nữ)", "(women)", "(w)", "women", "frauen"]) or "women" in c_lower or "wchampions" in c_lower
    if any(k in c_lower for k in ["uefa women's champions", "uefa champions league women", "uefa.wchampions", "uwcl"]) or (is_women_ctx and any(k in c_lower for k in ["uefa champions league", "uefa.champions", "uefa cl"])):
        return "UEFA Women's Champions League"
    if any(k in c_lower for k in ["uefa champions league", "uefa.champions", "uefa cl"]):
        return "UEFA Champions League"
    if any(k in c_lower for k in ["uefa europa league", "uefa.europa", "uefa el"]):
        return "UEFA Europa League"
    if any(k in c_lower for k in ["uefa conference league", "uefa.conference", "uefa ecl"]):
        return "UEFA Conference League"

    # Context-aware generic "Champions League" / "UCL" / "C1"
    if any(k in c_lower for k in ["champions league", "ucl", "cúp c1", "c1"]):
        if is_asian_context:
            if "two" in c_lower or "2" in c_lower or "two" in m_lower or "2" in m_lower:
                return "AFC Champions League Two"
            elif "elite" in c_lower or "1" in c_lower or "elite" in m_lower:
                return "AFC Champions League Elite"
            return "AFC Champions League"
        if is_concacaf_context:
            return "Concacaf Champions Cup"
        return "UEFA Champions League"

    if any(k in c_lower for k in ["europa league", "uel", "cúp c2", "c2"]):
        return "UEFA Europa League"
    if any(k in c_lower for k in ["conference league", "uecl", "cúp c3", "c3"]):
        return "UEFA Conference League"
    
    # Domestic Cups
    if "fa cup" in c_lower: return "FA Cup"
    if "carabao" in c_lower or "efl cup" in c_lower: return "Carabao Cup"
    if "copa del rey" in c_lower: return "Copa del Rey"
    if "dfb-pokal" in c_lower or "german cup" in c_lower: return "DFB-Pokal"
    if "coppa italia" in c_lower: return "Coppa Italia"
    if "coupe de france" in c_lower: return "Coupe de France"

    # Germany: Check Bundesliga 2 BEFORE Bundesliga
    if any(k in c_lower for k in ["2. bundesliga", "2.bundesliga", "bundesliga 2", "zweite bundesliga", "german 2. bundesliga", "german bundesliga 2", "ger.2"]):
        return "Bundesliga 2"
    if "bundesliga" in c_lower or "german bundesliga" in c_lower or "ger.1" in c_lower:
        return "Bundesliga"

    # Spain: Check La Liga 2 BEFORE La Liga
    if any(k in c_lower for k in ["la liga 2", "laliga 2", "segunda division", "segunda división", "hypermotion", "esp.2"]):
        return "La Liga 2"
    if "la liga" in c_lower or "laliga" in c_lower or "esp.1" in c_lower:
        return "La Liga"

    # Italy: Check Serie B BEFORE Serie A
    if any(k in c_lower for k in ["serie b", "italian serie b", "ita.2"]):
        return "Serie B"
    if "serie a" in c_lower or "italian serie a" in c_lower or "ita.1" in c_lower:
        return "Serie A"

    # France: Check Ligue 2 BEFORE Ligue 1
    if any(k in c_lower for k in ["ligue 2", "french ligue 2", "fra.2"]):
        return "Ligue 2"
    if "ligue 1" in c_lower or "french ligue 1" in c_lower or "fra.1" in c_lower:
        return "Ligue 1"

    # England: Check Championship & Premier League
    if any(k in c_lower for k in ["championship", "efl championship", "eng.2"]):
        return "Championship"
    if "premier league" in c_lower or "epl" in c_lower or "english premier league" in c_lower or "eng.1" in c_lower:
        return "Premier League"

    # Other Domestic Leagues (Football)
    if "super lig" in c_lower or "süper lig" in c_lower or "superlig" in c_lower or "tur.1" in c_lower: return "Süper Lig"
    if "primeira liga" in c_lower or "portuguese primeira liga" in c_lower or "por.1" in c_lower: return "Primeira Liga"
    if "eredivisie" in c_lower or "ned.1" in c_lower: return "Eredivisie"
    if "scottish premiership" in c_lower or "premiership" in c_lower or "sco.1" in c_lower: return "Scottish Premiership"
    if "saudi pro league" in c_lower or "sau.1" in c_lower or "spl" in c_lower: return "Saudi Pro League"
    if "belgian pro league" in c_lower or "jupiler" in c_lower or "bel.1" in c_lower or ("pro league" in c_lower and "saudi" not in c_lower): return "Belgian Pro League"
    if "j1 league" in c_lower or "jpn.1" in c_lower: return "J1 League"
    if "k league" in c_lower or "kor.1" in c_lower: return "K League 1"
    if "mls" in c_lower or "major league soccer" in c_lower or "usa.1" in c_lower: return "MLS"

    # Multi-sport Tournament Resolution
    # 1. Baseball (Bóng chày)
    if any(k in c_lower for k in ["npb", "nippon professional baseball", "japan baseball"]): return "NPB"
    if "kbo" in c_lower: return "KBO"
    if "cpbl" in c_lower: return "CPBL"
    if "wbc" in c_lower or "world baseball classic" in c_lower: return "WBC"
    if "triple-a" in c_lower or "milb" in c_lower: return "MiLB (Triple-A)"
    if "mlb" in c_lower or "major league baseball" in c_lower: return "MLB"

    # 2. Basketball (Bóng rổ)
    if "euroleague" in c_lower or "euro league" in c_lower: return "EuroLeague"
    if "wnba" in c_lower: return "WNBA"
    if any(k in c_lower for k in ["b.league", "bleague", "b1 league"]): return "B.League"
    if "cba" in c_lower or "chinese basketball" in c_lower: return "CBA"
    if "kbl" in c_lower or "korean basketball" in c_lower: return "KBL"
    if "ncaa" in c_lower or "college basketball" in c_lower: return "NCAA"
    if "liga acb" in c_lower or "liga endesa" in c_lower: return "Liga ACB"
    if "nba" in c_lower: return "NBA"

    # 3. Tennis (Quần vợt)
    if "wimbledon" in c_lower: return "Wimbledon"
    if "us open" in c_lower or "u.s. open" in c_lower: return "US Open"
    if "roland garros" in c_lower or "french open" in c_lower: return "Roland Garros"
    if "australian open" in c_lower: return "Australian Open"
    if "atp masters" in c_lower or "masters 1000" in c_lower: return "ATP Masters 1000"
    if "wta 1000" in c_lower: return "WTA 1000"
    if "atp finals" in c_lower: return "ATP Finals"
    if "wta finals" in c_lower: return "WTA Finals"
    if "atp 500" in c_lower: return "ATP 500"
    if "wta 500" in c_lower: return "WTA 500"
    if "atp" in c_lower: return "ATP Tour"
    if "wta" in c_lower: return "WTA Tour"
    if "davis cup" in c_lower: return "Davis Cup"

    # 4. Volleyball (Bóng chuyền)
    if "superlega" in c_lower or "super lega" in c_lower or "italian superlega" in c_lower: return "SuperLega"
    if "efeler" in c_lower: return "Efeler Ligi"
    if "sultanlar" in c_lower: return "Sultanlar Ligi"
    if any(k in c_lower for k in ["sv.league", "sv league", "sv-league", "v.league japan"]): return "SV.League"
    if "cev" in c_lower or "volleyball champions" in c_lower: return "CEV Champions League"
    if "vnl" in c_lower or "nations league" in c_lower: return "Volleyball Nations League"
    if "v-league" in c_lower and ("korea" in c_lower or "hàn" in c_lower): return "V-League (Hàn Quốc)"

    # 5. Badminton (Cầu lông)
    if "all england" in c_lower: return "All England Open"
    if "world championships" in c_lower or "bwf world championships" in c_lower: return "BWF World Championships"
    if "super 1000" in c_lower: return "BWF Super 1000"
    if "super 750" in c_lower: return "BWF Super 750"
    if "super 500" in c_lower: return "BWF Super 500"
    if "super 300" in c_lower: return "BWF Super 300"
    if "bwf" in c_lower or "world tour" in c_lower: return "BWF World Tour"

    # 6. Table Tennis (Bóng bàn)
    if "grand smash" in c_lower: return "WTT Grand Smash"
    if "wtt champions" in c_lower: return "WTT Champions"
    if "star contender" in c_lower: return "WTT Star Contender"
    if "wtt finals" in c_lower: return "WTT Finals"
    if "wtt" in c_lower: return "WTT Series"
    if "ittf" in c_lower: return "ITTF World Tour"
    
    # If a specific, meaningful competition name is given, return it formatted
    if competition_name and len(competition_name.strip()) >= 3 and not competition_name.strip().lower() in ["giải đấu", "unknown", "thể thao"]:
        clean_ret = competition_name.strip()
        # Clean numeric year prefixes or suffixes like '2026/27 '
        clean_ret = re.sub(r'^(20\d\d[-/]\d\d|20\d\d)\s+', '', clean_ret)
        if clean_ret:
            return clean_ret

    m_lower = (match_name or "").lower()
    t_lower = (team_name or "").lower()
    s_lower = (sport_name or "").lower()

    if any(k in m_lower for k in ["afc champions league elite", "afc champions league 1", "afc cl elite"]):
        return "AFC Champions League Elite"
    if any(k in m_lower for k in ["afc champions league two", "afc champions league 2", "afc cl two"]):
        return "AFC Champions League Two"
    if any(k in m_lower for k in ["afc champions", "afc cl", "cúp c1 châu á"]):
        return "AFC Champions League"
    if "concacaf champions" in m_lower:
        return "Concacaf Champions Cup"

    if "champions league" in m_lower or "cúp c1" in m_lower or "ucl" in m_lower:
        if is_asian_context:
            return "AFC Champions League"
        if is_concacaf_context:
            return "Concacaf Champions Cup"
        return "UEFA Champions League"
    if "europa league" in m_lower or "uel" in m_lower or "c2" in m_lower:
        return "UEFA Europa League"
    if "conference league" in m_lower or "uecl" in m_lower:
        return "UEFA Conference League"

    # Cross-league European clashes (teams from different domestic leagues)
    eng_clubs = ["arsenal", "liverpool", "manchester", "chelsea", "aston villa", "tottenham", "brighton", "crystal palace", "newcastle", "west ham"]
    esp_clubs = ["real madrid", "barcelona", "atlético", "atletico", "sociedad", "villarreal", "girona", "sevilla", "mallorca", "athletic club", "bilbao", "betis"]
    ger_clubs = ["bayern", "dortmund", "leverkusen", "leipzig", "stuttgart", "frankfurt", "freiburg", "mainz", "wolfsburg", "heidenheim", "hoffenheim"]
    fra_clubs = ["psg", "paris", "paris saint-germain", "monaco", "marseille", "lille", "lyon", "brest", "nice", "lens"]
    ita_clubs = ["inter", "milan", "juventus", "atalanta", "roma", "lazio", "napoli", "bologna", "fiorentina"]
    por_clubs = ["benfica", "sporting", "porto", "braga", "guimaraes"]
    ned_clubs = ["ajax", "feyenoord", "psv", "alkmaar", "twente"]
    sco_clubs = ["celtic", "rangers"]
    bel_clubs = ["club brugge", "anderlecht", "union sg", "gent", "genk"]
    tur_clubs = ["galatasaray", "fenerbahce", "besiktas", "trabzonspor"]
    other_eu_clubs = ["shakhtar", "salzburg", "sturm graz", "sparta prague", "slavia prague", "viktoria plzen", "dinamo", "crvena zvezda", "young boys", "olympiacos", "paok", "bodø", "bodo", "malmo", "viking", "jablonec", "lillestrom"]

    all_names = f"{m_lower} {t_lower}"
    nations_matched = 0
    groups = [eng_clubs, esp_clubs, ger_clubs, fra_clubs, ita_clubs, por_clubs, ned_clubs, sco_clubs, bel_clubs, tur_clubs, other_eu_clubs]
    for grp in groups:
        if any(c in all_names for c in grp):
            nations_matched += 1

    # Only treat as European Champions League if both teams are established top-5 or top-tier European clubs
    if nations_matched >= 2:
        return "UEFA Champions League"

    # Dynamic resolution via Team / ESPN Catalog for any club worldwide
    dyn_tag = resolve_team_league(team_name, sport_name)
    if dyn_tag:
        return dyn_tag

    return ""

def extract_round_stage_tag(raw_stage: str = "", competition: str = "", match_name: str = "", date_vn_str: str = "") -> str:
    """Chuẩn hóa thông tin vòng đấu thực tế từ API (Vòng 1, Vòng 2..., Tứ kết, Bán kết, Chung kết)."""
    text = f"{raw_stage or ''} {competition or ''} {match_name or ''}".strip()
    if not text:
        return ""
    tl = text.lower()

    if any(k in tl for k in ["chung kết", "grand final", "championship game"]) or (
        re.search(r'\bfinal\b', tl) and not any(x in tl for x in ["semi", "quarter", "1/8", "1/16", "1/32", "eighth", "sixteenth"])
    ):
        return "Chung kết"
    if any(k in tl for k in ["bán kết", "semifinal", "semi-final", "semi final"]):
        return "Bán kết"
    if any(k in tl for k in ["tứ kết", "quarterfinal", "quarter-final", "quarter final"]):
        return "Tứ kết"
    if any(k in tl for k in ["vòng 1/8", "round of 16", "last 16", "1/8-finals", "1/8 final", "r16"]):
        return "Vòng 1/8"
    if any(k in tl for k in ["vòng 1/16", "round of 32", "last 32", "1/16-finals", "1/16 final", "r32"]):
        return "Vòng 1/16"
    if any(k in tl for k in ["vòng 1/32", "round of 64", "last 64", "1/32-finals", "1/32 final", "r64"]):
        return "Vòng 1/32"
    if any(k in tl for k in ["tranh hạng 3", "3rd place", "third place", "bronze"]):
        return "Tranh hạng 3"
    if any(k in tl for k in ["playoff", "play-off", "play-in", "wild card", "wildcard"]):
        return "Play-off"
    if any(k in tl for k in ["vòng bảng", "group stage", "league phase"]) or re.search(r'\bgroup\s+[a-h]\b', tl):
        return "Vòng bảng"
    if any(k in tl for k in ["vòng loại", "qualifying", "qualification", "preliminary"]):
        return "Vòng loại"

    # Numeric rounds: "Week 18", "Matchweek 11", "Round 3", "First Round", "3", "Vòng 5"
    word_ordinals = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8}
    for w, num in word_ordinals.items():
        if re.search(rf'\b{w}\s+(?:round|stage)\b', tl):
            return f"Vòng {num}"

    m_num = re.search(r'\b(?:vòng|round|matchday|matchweek|gameweek|week|gw|stage)\s*#?\s*(\d{1,2})\b', tl)
    if m_num:
        return f"Vòng {int(m_num.group(1))}"

    raw_s = (raw_stage or "").strip()
    if raw_s.isdigit() and 1 <= int(raw_s) <= 60:
        return f"Vòng {int(raw_s)}"

    # Suy luận vòng đấu theo lịch trình tiêu chuẩn của các giải đấu loại trực tiếp (BWF World Tour, Masters, Open, Grand Slam, WTT)
    if any(k in tl for k in ["masters", "open", "bwf", "wtt", "grand slam", "championship", "cup", "cúp"]) and date_vn_str:
        try:
            d_parts = str(date_vn_str)[:10].split("-")
            if len(d_parts) == 3:
                dt_obj = datetime.date(int(d_parts[0]), int(d_parts[1]), int(d_parts[2]))
                wd = dt_obj.weekday()  # 0=Mon, 1=Tue, 2=Wed, 3=Thu, 4=Fri, 5=Sat, 6=Sun
                if wd in (1, 2):  # Thứ Ba, Thứ Tư
                    return "Vòng 1/16"
                elif wd == 3:     # Thứ Năm
                    return "Vòng 1/8"
                elif wd == 4:     # Thứ Sáu
                    return "Tứ kết"
                elif wd == 5:     # Thứ Bảy
                    return "Bán kết"
                elif wd == 6:     # Chủ Nhật
                    return "Chung kết"
        except Exception:
            pass

    return ""


_COUNTRY_NAME_ALIASES = {
    "nhật bản": ["japan", "japanese", "jpn"],
    "nhật": ["japan", "japanese", "jpn"],
    "hàn quốc": ["korea", "south korea", "korean", "kor"],
    "hàn": ["korea", "south korea", "korean", "kor"],
    "việt nam": ["vietnam", "vietnamese", "vie"],
    "trung quốc": ["china", "chinese", "chn"],
    "đài loan": ["taiwan", "chinese taipei", "tpe"],
    "thái lan": ["thailand", "thai", "tha"],
    "indonesia": ["indonesia", "ina", "idn"],
    "malaysia": ["malaysia", "mas", "mys"],
    "philippines": ["philippines", "phi"],
    "úc": ["australia", "australian", "aus"],
    "mỹ": ["usa", "united states", "america", "american"],
    "hoa kỳ": ["usa", "united states", "america", "american"],
    "pháp": ["france", "french", "fra"],
    "đức": ["germany", "german", "ger"],
    "anh": ["england", "great britain", "gbr"],
    "tây ban nha": ["spain", "spanish", "esp"],
    "ý": ["italy", "italian", "ita"],
    "brazil": ["brazil", "brazilian", "bra"],
    "argentina": ["argentina", "argentine", "arg"],
    "mexico": ["mexico", "mexican", "mex"],
    "paraguay": ["paraguay", "paraguayan", "par"],
    "puerto rico": ["puerto rico", "pur"],
}


def extract_match_outcome_tag(match_result: str, team_name: str = "", match_name: str = "", sport_name: str = "", player_name: str = "") -> str:
    """Trả về 'Thắng', 'Thua' hoặc 'Hòa' dựa trên tỉ số thực tế của trận đã kết thúc."""
    res = (match_result or "").strip()
    if not res:
        return ""
    res_low = res.lower()
    if any(k in res_low for k in ["chưa", "hủy", "hoãn", "postponed", "cancelled", "walkover", "wo)"]):
        return ""

    # Tách phần tỉ số chính (bỏ phần ghi chú trong ngoặc và set phụ sau dấu •)
    main_part = res.split("•")[0].strip()
    main_part = re.sub(r'\([^)]*\)', '', main_part).strip()

    m_pair = re.search(r'^(.*?)\s+(\d+)\s*[-–:]\s*(\d+)\s+(.*?)$', main_part)
    if m_pair:
        left_name = m_pair.group(1).strip()
        left_sc = int(m_pair.group(2))
        right_sc = int(m_pair.group(3))
        right_name = m_pair.group(4).strip()

        stop = {
            'fc', 'cf', 'sc', 'afc', 'ac', 'city', 'united', 'club', 'team', 'women', 'men', 'the',
            'u15', 'u16', 'u17', 'u18', 'u19', 'u20', 'u21', 'u22', 'u23', 'u24',
            'u-15', 'u-16', 'u-17', 'u-18', 'u-19', 'u-20', 'u-21', 'u-22', 'u-23', 'u-24',
            'youth', 'nam', 'nu', 'nữ', 'national', 'đội', 'tuyển'
        }

        def _same_side(a: str, b: str) -> bool:
            al = re.sub(r'[^a-z0-9\s]', ' ', (a or '').lower()).split()
            bl = re.sub(r'[^a-z0-9\s]', ' ', (b or '').lower()).split()
            at = [t for t in al if len(t) >= 3 and t not in stop]
            bt = [t for t in bl if len(t) >= 3 and t not in stop]
            return bool(at and bt and (set(at) & set(bt)))

        is_left_ours = None
        t_clean = re.sub(r'\s*\((?:nữ|women|w)\)', '', (team_name or ''), flags=re.I).strip().lower()
        if t_clean and t_clean not in ("tự do", "chưa rõ", "chưa rõ clb", "unknown", "atp", "wta", "pga", "golf"):
            l_low = left_name.lower()
            r_low = right_name.lower()
            t_candidates = [t_clean] + _COUNTRY_NAME_ALIASES.get(t_clean, [])
            for cand in t_candidates:
                if cand in l_low or l_low in cand or _same_side(cand, left_name):
                    is_left_ours = True
                    break
                elif cand in r_low or r_low in cand or _same_side(cand, right_name):
                    is_left_ours = False
                    break

        if is_left_ours is None and player_name:
            p_toks = [tok.lower() for tok in re.split(r'\s+', player_name.strip()) if len(tok) >= 3 and tok.lower() not in stop]
            for c_vi, c_ens in _COUNTRY_NAME_ALIASES.items():
                if c_vi in player_name.lower():
                    p_toks.extend(c_ens)
            if p_toks:
                l_low = left_name.lower()
                r_low = right_name.lower()
                l_hit = sum(1 for tok in p_toks if tok in l_low)
                r_hit = sum(1 for tok in p_toks if tok in r_low)
                if l_hit > r_hit:
                    is_left_ours = True
                elif r_hit > l_hit:
                    is_left_ours = False

        if is_left_ours is None and match_name:
            mn = match_name.strip()
            opp_clean = re.sub(r'^(@|vs\.?)\s+', '', mn, flags=re.I).strip().lower()
            if opp_clean:
                l_low = left_name.lower()
                r_low = right_name.lower()
                l_match = opp_clean in l_low or l_low in opp_clean
                r_match = opp_clean in r_low or r_low in opp_clean
                if l_match and not r_match:
                    is_left_ours = False
                elif r_match and not l_match:
                    is_left_ours = True
                elif _same_side(opp_clean, left_name) and not _same_side(opp_clean, right_name):
                    is_left_ours = False
                elif _same_side(opp_clean, right_name) and not _same_side(opp_clean, left_name):
                    is_left_ours = True

            if is_left_ours is None:
                if mn.lower().startswith("vs "):
                    is_left_ours = True
                elif mn.lower().startswith("@ "):
                    is_left_ours = False

        if is_left_ours is not None:
            our_s, opp_s = (left_sc, right_sc) if is_left_ours else (right_sc, left_sc)
            if our_s > opp_s:
                return "Thắng"
            if opp_s > our_s:
                return "Thua"
            return "Hòa"

    return ""


def format_player_stats_and_tags(player_name: str, sport_name: str, team_name: str, match_name: str, match_state: str, existing_stats: str = None, existing_tags: list = None, competition_name: str = "", news_titles: list = None, is_no_match: bool = False) -> tuple:
    tourn_tag = get_tournament_tag(team_name, sport_name, match_name, competition_name)

    final_tags = []
    if tourn_tag and not is_no_match:
        final_tags.append(tourn_tag)

    ALL_TOURNAMENT_TAGS = {
        # Friendly
        "Giao hữu",
        # Football - European & Continental Cups
        "UEFA Champions League", "Champions League", 
        "UEFA Europa League", "Europa League", 
        "UEFA Conference League", "Conference League", 
        "AFC Champions League Elite", "AFC Champions League Two", "AFC Champions League",
        "AFC Challenge League", "AFC Cup", "AFC Asian Cup",
        "Concacaf Champions Cup", "Copa Libertadores", "Copa Sudamericana", "CAF Champions League", 
        # Football - Domestic Leagues
        "Premier League", "Championship", 
        "Bundesliga", "Bundesliga 2", 
        "La Liga", "La Liga 2", 
        "Serie A", "Serie B", 
        "Ligue 1", "Ligue 2", 
        "MLS", "Süper Lig", "Eredivisie", "Primeira Liga", 
        "Scottish Premiership", "Belgian Pro League", "Saudi Pro League",
        "J1 League", "K League 1", "Argentine Primera División", "Brasileirão",
        # Football - Cups
        "FA Cup", "Carabao Cup", "Copa del Rey", "DFB-Pokal", "Coppa Italia", "Coupe de France",
        # Baseball
        "MLB", "NPB", "KBO", "CPBL", "WBC", "MiLB (Triple-A)",
        # Basketball
        "NBA", "EuroLeague", "WNBA", "B.League", "CBA", "KBL", "NCAA", "Liga ACB",
        # Tennis
        "Wimbledon", "US Open", "Roland Garros", "Australian Open", 
        "ATP Masters 1000", "WTA 1000", "ATP Finals", "WTA Finals", "ATP 500", "WTA 500", "ATP Tour", "WTA Tour", "Davis Cup",
        # Volleyball
        "SuperLega", "Efeler Ligi", "Sultanlar Ligi", "SV.League", "CEV Champions League", "Volleyball Nations League", "V-League (Hàn Quốc)", "Bóng chuyền",
        # Badminton
        "All England Open", "BWF World Championships", "BWF Super 1000", "BWF Super 750", "BWF Super 500", "BWF Super 300", "BWF World Tour",
        # Table Tennis
        "WTT Grand Smash", "WTT Champions", "WTT Star Contender", "WTT Finals", "WTT Series", "ITTF World Tour"
    }
    clean_existing_tags = [t for t in (existing_tags or []) if t not in ALL_TOURNAMENT_TAGS]

    def matches_injury_kw(kw: str, text: str) -> bool:
        if not kw or not text: return False
        if re.match(r'^[a-zA-Z0-9\s\-]+$', kw):
            return bool(re.search(r'\b' + re.escape(kw) + r'\b', text, re.IGNORECASE))
        return kw in text

    # Check for injury keywords in news ONLY for finished non-ESPN-feed matches when already absent
    # Never infer pre-match injury purely from unverified news headlines (MLB/NBA/NHL/NFL use official ESPN injury feed).
    has_injury_in_news = False
    s_low_tag = (sport_name or "").lower()
    has_official_inj_feed = any(k in s_low_tag for k in ["bóng chày", "baseball", "bóng rổ", "basketball", "khúc côn cầu", "hockey", "bầu dục mỹ", "nfl"])
    if news_titles and not is_no_match and match_state == "post" and not has_official_inj_feed:
        INJURY_KWS = ["chấn thương", "nghỉ thi đấu", "vắng mặt", "phẫu thuật", "rách cơ", "đau cơ", "quá tải", "dây chằng", "đầu gối", "injury", "injured", "out with", "surgery", "sprain", "torn", "acl", "hamstring", "concussion", "fracture", "부상", "결장", "수술", "십자인대", "근육 과부하", "怪我", "負傷", "離脱", "欠場", "手術", "ベンチ外"]
        FALSE_INJURY_PHRASES = [
            "not surgery", "no surgery", "offseason rest", "off-season rest", "avoids injury", 
            "avoid injury", "past injury", "healed", "cleared", "injury scare cleared", 
            "không phải phẫu thuật", "tránh chấn thương", "nghỉ ngơi sau mùa", "hết mùa giải"
        ]
        for nt in news_titles:
            nt_low = nt.lower()
            if any(fp in nt_low for fp in FALSE_INJURY_PHRASES):
                continue
            if any(matches_injury_kw(kw, nt_low) for kw in INJURY_KWS):
                has_injury_in_news = True
                break

    if is_no_match:
        # Offseason / No Match: No injury tag or sideline tag
        pass
    elif match_state == "in":
        if clean_existing_tags:
            for t in clean_existing_tags:
                if t and t not in final_tags:
                    final_tags.append(t)
        else:
            final_tags.append("Đang diễn ra")
    elif match_state == "post":
        if clean_existing_tags:
            for t in clean_existing_tags:
                if t == "Không thi đấu" and has_injury_in_news:
                    final_tags.append("Không đăng ký (Chấn thương)")
                elif t and t not in final_tags:
                    final_tags.append(t)
    else:
        # Pre-match or upcoming
        if clean_existing_tags:
            for t in clean_existing_tags:
                if t and t not in final_tags:
                    final_tags.append(t)

    cleaned_tags = []
    seen = set()
    for t in final_tags:
        if not t: continue
        t = t.strip()
        t_low = t.lower()
        if t_low in ["thủ môn", "hậu vệ"]: continue
        if "vào sân từ ghế dự bị" in t_low: t = "Vào sân"
        if t_low == "bàn quyết định": t = "Bàn mở tỉ số"
        if "scored an own goal" in t_low or t_low == "own goal": t = "Phản lưới"
        if "red card" in t_low or "thẻ đỏ" in t_low or "bị thẻ đỏ" in t_low: t = "Thẻ đỏ"
        if "yellow card" in t_low or "thẻ vàng" in t_low: t = "Thẻ vàng"
        # Chuẩn hóa gọn gàng các tag cứu thua của thủ môn: ví dụ "5 pha cứu thua xuất sắc" -> "5 cứu thua"
        m_save = re.match(r'^(\d+)\s+pha\s+cứu\s+thua(\s+xuất\s+sắc)?$', t_low)
        if m_save:
            t = f"{m_save.group(1)} cứu thua"
        if t_low in ["chưa thi đấu", "sắp thi đấu", "chờ lịch/hết mùa", "chờ lịch", "hết mùa", "đã thi đấu"]: continue
        if "tin tức" in t_low: continue
        if len(t) > 40: t = t[:40].strip()
        if t and t not in seen:
            seen.add(t)
            cleaned_tags.append(t)

    # ƯU TIÊN THỨ TỰ HIỂN THỊ TAGS:
    # 0. Giải đấu (Tournament)
    # 1. Bàn thắng / Kiến tạo / Cứu thua / Phản lưới / Thẻ đỏ / Thẻ vàng (Sự kiện chính luôn ở trước)
    # 2. Đá chính / Xuất phát / Vào sân / Số phút thi đấu
    # 3. MVP, Cầu thủ xuất sắc nhất, Kỷ lục
    # 4. Các điểm nhấn khác (Tạo cơ hội, rê bóng...)
    def _tag_priority_score(tag: str) -> tuple:
        tl = tag.lower()
        # Nhóm 0: Giải đấu
        if tag in ALL_TOURNAMENT_TAGS:
            return (0, 0)
        # Nhóm 1: Bàn thắng, Hattrick, Cú đúp, Bàn mở tỉ số, Bàn ấn định, Kiến tạo, Cứu thua, Phản lưới, Thẻ đỏ, Thẻ vàng
        if any(w in tl for w in ["bàn", "hattrick", "cú đúp", "kiến tạo", "cứu thua", "save", "phản lưới", "own goal", "goal", "assist", "thẻ đỏ", "red card", "thẻ vàng", "yellow card"]):
            return (1, 0)
        # Nhóm 2: Vai trò xuất phát & số phút
        if any(w in tl for w in ["đá chính", "xuất phát", "vào sân", "phút", "starting", "lineup"]):
            return (2, 0)
        # Nhóm 3: MVP, Cầu thủ xuất sắc nhất
        if "mvp" in tl or "xuất sắc nhất" in tl or "kỷ lục" in tl or "game winner" in tl:
            return (3, 0)
        # Nhóm 4: Các thông số khác (tạo cơ hội, rê bóng...)
        return (4, 0)

    cleaned_tags.sort(key=_tag_priority_score)

    return "", cleaned_tags

