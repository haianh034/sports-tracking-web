"""
Official API-Football (v3.football.api-sports.io) Service.
- Requires free API key in environment variable: API_FOOTBALL_KEY
  (Free tier: 100 requests/day at https://dashboard.api-football.com/)
- Ultra quota-efficient design:
  * 1 request to `/fixtures?date=YYYY-MM-DD` caches ALL matches on that day.
  * 1 request to `/fixtures/players?fixture={id}` caches ALL 22+ players in that match.
  * Results are cached on disk (`api_football_cache.json`) and locked into PostgreSQL.
  * Hard daily safety cap (92 req/day) prevents exceeding free quota.
"""

import datetime
import json
import os
import re
import threading
import unicodedata
import httpx

API_FOOTBALL_BASE = "https://v3.football.api-sports.io"
_DIR = os.path.dirname(__file__)
API_FOOTBALL_CACHE_FILE = os.path.join(_DIR, "api_football_cache.json")

_LOCK = threading.Lock()
_CACHE = {
    "daily_count": {},     # "YYYY-MM-DD" -> int
    "fixtures_by_date": {},# "YYYY-MM-DD" -> list[dict]
    "players_by_fixture": {}, # str(fixture_id) -> list[dict]
}
_DAILY_QUOTA_CAP = 92

_HTTP_CLIENT = httpx.Client(timeout=10.0, follow_redirects=True)

_LATIN_TRANSLIT = str.maketrans({
    'ø': 'o', 'Ø': 'o', 'æ': 'ae', 'Æ': 'ae', 'œ': 'oe', 'Œ': 'oe',
    'ß': 'ss', 'ł': 'l', 'Ł': 'l', 'đ': 'd', 'Đ': 'd', 'ð': 'd', 'Ð': 'd',
})


def _get_api_key() -> str:
    key = os.environ.get("API_FOOTBALL_KEY", "").strip()
    if key:
        return key
    # Fallback: read from project root .env if not exported to os.environ yet
    env_path = os.path.abspath(os.path.join(_DIR, "..", "..", "..", ".env"))
    if os.path.exists(env_path):
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    s = line.strip()
                    if s and not s.startswith("#") and s.startswith("API_FOOTBALL_KEY="):
                        val = s.split("=", 1)[1].strip().strip('"').strip("'")
                        if val:
                            os.environ["API_FOOTBALL_KEY"] = val
                            return val
        except Exception:
            pass
    return ""


def _load_cache():
    if _CACHE["fixtures_by_date"] or _CACHE["players_by_fixture"]:
        return
    try:
        if os.path.exists(API_FOOTBALL_CACHE_FILE):
            with open(API_FOOTBALL_CACHE_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                if isinstance(d, dict):
                    _CACHE["daily_count"] = d.get("daily_count") or {}
                    _CACHE["fixtures_by_date"] = d.get("fixtures_by_date") or {}
                    _CACHE["players_by_fixture"] = d.get("players_by_fixture") or {}
    except Exception:
        pass


def _save_cache():
    try:
        # Keep only last 7 days of fixture lists to keep cache file compact
        today_s = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
        cutoff = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10)).strftime("%Y-%m-%d")
        _CACHE["fixtures_by_date"] = {k: v for k, v in _CACHE["fixtures_by_date"].items() if k >= cutoff}
        _CACHE["daily_count"] = {k: v for k, v in _CACHE["daily_count"].items() if k >= today_s}
        with open(API_FOOTBALL_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(_CACHE, f, ensure_ascii=False)
    except Exception:
        pass


def _norm_text(s: str) -> str:
    if not s:
        return ""
    s = str(s).translate(_LATIN_TRANSLIT)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("utf-8").lower()
    s = re.sub(r'^(@ |vs |vs\. )', '', s).strip()
    s = re.sub(r'\b(muenchen|munchen)\b', 'munich', s)
    s = re.sub(r'\b(koeln|koln)\b', 'cologne', s)
    s = re.sub(r'\b(fc|sc|cf|afc|ac|as|vfl|vfb|tsv|fsv|sv|1\.|spvgg|borussia)\b', ' ', s)
    s = re.sub(r'[^a-z0-9\s]', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


_GENERIC_CLUB_TOKENS = {
    "city", "town", "united", "real", "club", "sport", "sporting", "athletic",
    "atletico", "albion", "rovers", "wanderers", "county", "olympic", "olympique",
    "inter", "nacional", "union", "racing", "dynamo", "sparta", "rapid", "stade",
}

def _team_matches(expected: str, candidate: str) -> bool:
    e = _norm_text(expected)
    c = _norm_text(candidate)
    if not e or not c:
        return False
    # Never match U21/U19/U18 youth teams when searching senior club
    if not re.search(r'\b(u17|u18|u19|u20|u21|u23|ii)\b', e) and re.search(r'\b(u17|u18|u19|u20|u21|u23|ii)\b', c):
        return False
    if e == c or e in c or c in e:
        return True
    e_toks = [t for t in e.split() if len(t) >= 4 and t not in _GENERIC_CLUB_TOKENS]
    c_toks = set(c.split())
    return bool(e_toks and any(t in c_toks for t in e_toks))


def _player_name_matches(expected: str, candidate: str) -> bool:
    e = _norm_text(expected)
    c = _norm_text(candidate)
    if not e or not c:
        return False
    if e == c:
        return True
    e_parts = e.split()
    c_parts = c.split()
    if len(e_parts) >= 2 and sorted(e_parts) == sorted(c_parts):
        return True
    # Match "K. Itakura" vs "Ko Itakura" or "Son Heung-Min" vs "H. Son"
    e_last = e_parts[-1]
    e_first = e_parts[0]
    c_set = set(c_parts)
    if len(e_last) >= 3 and e_last in c_set:
        if len(e_parts) == 1:
            return True
        if any(p == e_first or p.startswith(e_first[0]) for p in c_parts if p != e_last):
            return True
    if len(e_first) >= 3 and e_first in c_set:
        if any(p == e_last or p.startswith(e_last[0]) for p in c_parts if p != e_first):
            return True
    return False


def _api_get(endpoint: str, params: dict) -> list | None:
    key = _get_api_key()
    if not key:
        return None
    _load_cache()
    today_s = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    with _LOCK:
        used = int(_CACHE["daily_count"].get(today_s, 0))
        if used >= _DAILY_QUOTA_CAP:
            return None
        _CACHE["daily_count"][today_s] = used + 1

    try:
        resp = _HTTP_CLIENT.get(
            f"{API_FOOTBALL_BASE}{endpoint}",
            params=params,
            headers={"x-apisports-key": key},
        )
        if resp.status_code != 200:
            return None
        payload = resp.json()
        if payload.get("errors"):
            return None
        return payload.get("response") or []
    except Exception:
        return None


def _get_fixtures_for_date(date_ymd: str) -> list:
    _load_cache()
    with _LOCK:
        if date_ymd in _CACHE["fixtures_by_date"]:
            return _CACHE["fixtures_by_date"][date_ymd]

    raw = _api_get("/fixtures", {"date": date_ymd})
    if raw is None:
        return []

    compact = []
    for f in raw:
        fx = f.get("fixture") or {}
        teams = f.get("teams") or {}
        st = (fx.get("status") or {}).get("short") or ""
        # Store compact representation to keep disk cache lightweight
        compact.append({
            "id": fx.get("id"),
            "date": fx.get("date"),
            "status": st,
            "home": (teams.get("home") or {}).get("name") or "",
            "away": (teams.get("away") or {}).get("name") or "",
            "league": (f.get("league") or {}).get("name") or "",
            "round": (f.get("league") or {}).get("round") or "",
        })
    with _LOCK:
        _CACHE["fixtures_by_date"][date_ymd] = compact
        _save_cache()
    return compact


def _get_fixture_players(fixture_id: int) -> list:
    _load_cache()
    fid_s = str(fixture_id)
    with _LOCK:
        if fid_s in _CACHE["players_by_fixture"]:
            return _CACHE["players_by_fixture"][fid_s]

    raw = _api_get("/fixtures/players", {"fixture": fixture_id})
    if raw is None:
        return []

    with _LOCK:
        if raw:
            _CACHE["players_by_fixture"][fid_s] = raw
            _save_cache()
    return raw


def fetch_api_football_detailed_stats(
    player_name: str,
    team_name: str = "",
    opponent_name: str = "",
    event_date_utc: str = "",
) -> dict | None:
    """
    Fetch official player match rating & detailed statistics from API-Football v3.
    Returns the same dict structure as FotMob so the dashboard & UI render seamlessly.
    """
    if not _get_api_key() or not player_name or not event_date_utc:
        return None

    date_ymd = str(event_date_utc)[:10]
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', date_ymd):
        return None

    # Search UTC date (and previous day if match kicked off near midnight UTC)
    candidate_dates = [date_ymd]
    try:
        dt_d = datetime.datetime.strptime(date_ymd, "%Y-%m-%d")
        candidate_dates.append((dt_d - datetime.timedelta(days=1)).strftime("%Y-%m-%d"))
    except Exception:
        pass

    target_fixture = None
    for d_str in candidate_dates:
        fixtures = _get_fixtures_for_date(d_str)
        for fx in fixtures:
            h_name = fx.get("home") or ""
            a_name = fx.get("away") or ""
            t_hit = _team_matches(team_name, h_name) or _team_matches(team_name, a_name) if team_name else False
            o_hit = _team_matches(opponent_name, h_name) or _team_matches(opponent_name, a_name) if opponent_name else False
            if t_hit and (o_hit or not opponent_name):
                target_fixture = fx
                break
            if o_hit and not team_name:
                target_fixture = fx
                break
        if target_fixture:
            break

    if not target_fixture or not target_fixture.get("id"):
        return None

    # Only fetch player ratings for finished matches
    if target_fixture.get("status") not in ("FT", "AET", "PEN"):
        return None

    teams_players = _get_fixture_players(target_fixture["id"])
    if not teams_players:
        return None

    matched_stat = None
    best_rating_in_match = 0.0
    player_rating_val = None

    for t_blk in teams_players:
        for p_entry in t_blk.get("players") or []:
            p_obj = p_entry.get("player") or {}
            st_list = p_entry.get("statistics") or []
            if not st_list:
                continue
            st0 = st_list[0]
            r_raw = (st0.get("games") or {}).get("rating")
            r_num = None
            if r_raw not in (None, "", "–", "-"):
                try:
                    r_num = float(r_raw)
                    if r_num > best_rating_in_match:
                        best_rating_in_match = r_num
                except Exception:
                    r_num = None
            if _player_name_matches(player_name, p_obj.get("name") or ""):
                matched_stat = st0
                player_rating_val = r_num

    if not matched_stat or player_rating_val is None:
        return None

    games = matched_stat.get("games") or {}
    goals_obj = matched_stat.get("goals") or {}
    shots_obj = matched_stat.get("shots") or {}
    passes_obj = matched_stat.get("passes") or {}
    dribbles_obj = matched_stat.get("dribbles") or {}
    duels_obj = matched_stat.get("duels") or {}
    tackles_obj = matched_stat.get("tackles") or {}

    rating = round(player_rating_val, 1)
    minutes_played = int(games.get("minutes") or 0)
    goals = int(goals_obj.get("total") or 0)
    assists = int(goals_obj.get("assists") or 0)
    saves = int(goals_obj.get("saves") or 0)
    shots_total = int(shots_obj.get("total") or 0)
    shots_on = int(shots_obj.get("on") or 0)
    key_passes = int(passes_obj.get("key") or 0)
    passes_total = int(passes_obj.get("total") or 0)
    passes_acc = passes_obj.get("accuracy")
    drib_att = int(dribbles_obj.get("attempts") or 0)
    drib_suc = int(dribbles_obj.get("success") or 0)
    duels_tot = int(duels_obj.get("total") or 0)
    duels_won = int(duels_obj.get("won") or 0)
    tackles_tot = int(tackles_obj.get("total") or 0)
    interceptions = int(tackles_obj.get("interceptions") or 0)

    metrics = []
    if key_passes > 0:
        metrics.append({"label": "Tạo cơ hội (Key Passes)", "value": f"{key_passes} lần", "highlight": key_passes >= 3})
    if shots_total > 0:
        sh_txt = f"{shots_total} cú sút" + (f" ({shots_on} trúng đích)" if shots_on > 0 else "")
        metrics.append({"label": "Số cú sút", "value": sh_txt, "highlight": shots_total >= 4 or shots_on >= 2})
    if passes_total > 0 and passes_acc:
        acc_str = str(passes_acc).rstrip("%")
        metrics.append({"label": "Tỷ lệ chuyền bóng chính xác", "value": f"{acc_str}% ({passes_total} đường chuyền)", "highlight": acc_str.isdigit() and int(acc_str) >= 90})
    if drib_att > 0:
        d_pct = round((drib_suc / drib_att) * 100)
        metrics.append({"label": "Rê bóng thành công", "value": f"{d_pct}% ({drib_suc}/{drib_att})", "highlight": drib_suc >= 3})
    if duels_tot > 0:
        du_pct = round((duels_won / duels_tot) * 100)
        metrics.append({"label": "Tranh chấp thắng", "value": f"{du_pct}% ({duels_won}/{duels_tot})", "highlight": duels_won >= 6})
    if tackles_tot > 0 or interceptions > 0:
        metrics.append({"label": "Tắc bóng / Cắt bóng", "value": f"{tackles_tot} tắc bóng, {interceptions} cắt bóng", "highlight": (tackles_tot + interceptions) >= 5})
    if saves > 0:
        metrics.append({"label": "Cứu thua", "value": f"{saves} lần", "highlight": saves >= 4})
    if minutes_played > 0:
        metrics.append({"label": "Thời gian thi đấu", "value": f"{minutes_played} phút", "highlight": False})

    sum_parts = []
    if goals > 0:
        sum_parts.append(f"{goals} bàn")
    if assists > 0:
        sum_parts.append(f"{assists} kiến tạo")
    if key_passes > 0:
        sum_parts.append(f"{key_passes} tạo cơ hội")
    if shots_total > 0:
        sum_parts.append(f"{shots_total} sút")
    if passes_total > 0 and passes_acc:
        sum_parts.append(f"{str(passes_acc).rstrip('%')}% chuyền")
    summary_str = ", ".join(sum_parts)

    is_potm = bool(player_rating_val >= 7.5 and best_rating_in_match > 0 and abs(player_rating_val - best_rating_in_match) < 0.01)

    return {
        "source": "API-Football",
        "rating": rating,
        "is_player_of_the_match": is_potm,
        "summary": summary_str,
        "metrics": metrics,
        "fun_facts": [],
        "match_id": target_fixture["id"],
        "opponent": opponent_name or target_fixture.get("away") or "",
        "minutes_played": minutes_played,
        "goals": goals,
        "assists": assists,
        "round_raw": target_fixture.get("round") or "",
    }
