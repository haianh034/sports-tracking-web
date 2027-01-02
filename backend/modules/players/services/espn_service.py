import os
import urllib.request
import urllib.parse
import json
import datetime
import re
import hashlib
from backend.core.config import SPORT_TO_ESPN, ESPN_INDIVIDUAL_SPORT_LEAGUES, resolve_espn_sport_code, normalize_player_name
from backend.core.services.wiki_service import get_team_aliases_from_wiki
from backend.modules.players.services.sports_service import get_tournament_tag, extract_round_stage_tag, extract_match_outcome_tag

import threading

ESPN_TEAM_INFO_CACHE = {}
ESPN_TEAM_CACHE_FILE = os.path.join(os.path.dirname(__file__), "espn_team_info_cache.json")
_ESPN_INFO_LOCK = threading.Lock()

if os.path.exists(ESPN_TEAM_CACHE_FILE):
    try:
        with open(ESPN_TEAM_CACHE_FILE, "r", encoding="utf-8") as f:
            _raw_info = json.load(f)
            _now_init = datetime.datetime.now().timestamp()
            for k, val in _raw_info.items():
                parts = k.split("||")
                if len(parts) == 3:
                    ts_val = val.get("ts", 0)
                    info_val = val.get("info")
                    # Keep valid info for 7 days, None misses for 1 hour
                    if (info_val is not None and _now_init - ts_val < 604800) or (info_val is None and _now_init - ts_val < 3600):
                        ESPN_TEAM_INFO_CACHE[(parts[0], parts[1], parts[2])] = info_val
    except Exception:
        pass

def _save_espn_team_info_cache():
    if not _ESPN_INFO_LOCK.acquire(blocking=False):
        return
    try:
        serializable = {}
        now_t = datetime.datetime.now().timestamp()
        for k, v in list(ESPN_TEAM_INFO_CACHE.items()):
            key_str = f"{k[0]}||{k[1]}||{k[2]}"
            serializable[key_str] = {"ts": now_t, "info": v}
        with open(ESPN_TEAM_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(serializable, f, ensure_ascii=False)
    except Exception:
        pass
    finally:
        _ESPN_INFO_LOCK.release()

SCHEDULE_CACHE = {}
TEAM_SCHED_CACHE_FILE = os.path.join(os.path.dirname(__file__), "team_schedules_cache.json")
SCHEDULE_30D_CACHE = {}
_DEEP_NON_ESPN_FETCHED = set()

if os.path.exists(TEAM_SCHED_CACHE_FILE):
    try:
        with open(TEAM_SCHED_CACHE_FILE, "r", encoding="utf-8") as f:
            _raw_disk = json.load(f)
            for k, val in _raw_disk.items():
                parts = k.split("||")
                if len(parts) == 3:
                    SCHEDULE_30D_CACHE[(parts[0], parts[1], parts[2])] = (val["ts"], val["matches"])
    except Exception:
        pass

def _extract_score_str(competitor):
    if not competitor:
        return ""
    sc = competitor.get("score")
    if isinstance(sc, dict):
        val = sc.get("displayValue")
        if val is None:
            v = sc.get("value")
            val = str(int(v)) if v is not None else ""
        return str(val) if val is not None else ""
    if isinstance(sc, (int, float)):
        return str(int(sc))
    if isinstance(sc, str):
        return sc.strip()
    return ""

import threading

_TEAM_CACHE_LOCK = threading.Lock()

def _save_team_sched_cache():
    if not _TEAM_CACHE_LOCK.acquire(blocking=False):
        return
    try:
        serializable = {}
        for k, v in SCHEDULE_30D_CACHE.items():
            key_str = f"{k[0]}||{k[1]}||{k[2]}"
            serializable[key_str] = {"ts": v[0], "matches": v[1]}
        with open(TEAM_SCHED_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(serializable, f, ensure_ascii=False)
    except Exception:
        pass
    finally:
        _TEAM_CACHE_LOCK.release()

def get_espn_team_info(team_name: str, sport_name: str = None, api_team_id: str = None, gender: str = "Men") -> dict:
    if not team_name or team_name in ["Tự do", "Chưa rõ Đội", "Unknown"]:
        return None
    cache_key = (team_name.strip().lower(), (sport_name or "").strip().lower(), (gender or "Men").lower())
    if cache_key in ESPN_TEAM_INFO_CACHE:
        return ESPN_TEAM_INFO_CACHE[cache_key]

    if api_team_id and str(api_team_id).strip().isdigit():
        tid = str(api_team_id).strip()
        target_sport = resolve_espn_sport_code(sport_name) or "soccer"
        cand = {
            "id": tid,
            "uid": f"s:600~t:{tid}",
            "name": team_name,
            "sport": target_sport,
            "league": "all"
        }
        ESPN_TEAM_INFO_CACHE[cache_key] = cand
        return cand

    target_espn_sport = resolve_espn_sport_code(sport_name)
    if target_espn_sport in ESPN_INDIVIDUAL_SPORT_LEAGUES or target_espn_sport == "boxing":
        return None
    if sport_name and not target_espn_sport:
        return None

    is_women = (gender or "").lower() == "women" or any(w in team_name.lower() for w in ["(nữ)", "(women)", "(w)", "women", "ladies", "frauen", "femme", "femeni", "we league", "wsl", "nwsl", "wnba"])
    if is_women:
        gender = "Women"

    core_team_name = re.sub(r'\s*\((?:nữ|women|w)\)', '', team_name, flags=re.I).strip()
    search_queries = get_team_aliases_from_wiki(core_team_name)
    if is_women:
        search_queries = [f"{q} Women" for q in search_queries] + [f"{q} Ladies" for q in search_queries] + search_queries
    best_candidate = None
    best_score = -999999

    for query in search_queries:
        safe_query = urllib.parse.quote(query)
        search_url = f"https://site.web.api.espn.com/apis/search/v2?query={safe_query}&limit=15"
        req = urllib.request.Request(search_url, headers={'User-Agent': 'Mozilla/5.0'})
        try:
            with urllib.request.urlopen(req, timeout=5) as response:
                search_data = json.loads(response.read().decode())
            for res in search_data.get('results', []):
                for content in res.get('contents', []):
                    if content.get('type') == 'team':
                        sport = content.get('sport')
                        if target_espn_sport and sport != target_espn_sport:
                            continue
                        
                        link = content.get('link', {}).get('web', '')
                        league = None
                        if link:
                            parts = link.split('/')
                            try:
                                sport_idx = parts.index(sport)
                                league = parts[sport_idx + 1]
                            except Exception:
                                pass
                        
                        slug = content.get('defaultLeagueSlug', '')
                        if not league and slug:
                            league = slug

                        raw_id = content.get('id')
                        uid = content.get('uid', '')
                        num_id = raw_id
                        m = re.search(r'~t:(\d+)', str(uid)) or re.search(r'/id/(\d+)', str(link))
                        if m:
                            num_id = m.group(1)

                        display_name = content.get('displayName', '')
                        subtitle = content.get('subtitle', '')

                        # Score candidate to prioritize senior men's clubs over women's/youth squads
                        score = 0
                        d_lower = display_name.lower().strip()
                        q_lower = query.lower().strip()
                        t_lower = team_name.lower().strip()
                        sub_lower = (subtitle or '').lower()
                        l_lower = (league or '').lower()

                        def _clean_team_str(s: str) -> str:
                            import unicodedata
                            s = unicodedata.normalize('NFKD', s).encode('ASCII', 'ignore').decode('utf-8').lower()
                            s = re.sub(r'\b(muenchen|munchen)\b', 'munich', s)
                            s = re.sub(r'\b(koeln|koln)\b', 'cologne', s)
                            s = re.sub(r'\b(milano)\b', 'milan', s)
                            s = re.sub(r'\b(sevilla)\b', 'seville', s)
                            s = re.sub(r'\b(fc|sc|tsv|vfl|vfb|1\.\s*fc|1\.\s*fsv|cf|afc)\b', '', s).strip()
                            return re.sub(r'\s+', ' ', s).strip()

                        d_norm = _clean_team_str(display_name)
                        t_norm = _clean_team_str(core_team_name)
                        q_norm = _clean_team_str(query)

                        # ESPN link web slug (e.g. /bayern-munich, /borussia-monchengladbach)
                        t_slug = re.sub(r'[^a-z0-9]+', '-', t_norm)
                        link_low = (link or '').lower()

                        if d_lower == t_lower or d_lower == q_lower or (d_norm and d_norm == t_norm):
                            score += 200
                        elif t_slug and f"/{t_slug}" in link_low:
                            score += 180
                        elif t_lower in d_lower or q_lower in d_lower or (t_norm and t_norm in d_norm):
                            score += 90
                        else:
                            score += 20

                        # Differentiate key tokens: if requested team has distinct tokens, candidate MUST contain them
                        t_tokens = [tok for tok in t_norm.split() if len(tok) >= 3 and tok not in ["fc", "sc", "club"]]
                        if t_tokens:
                            matched_tokens = sum(1 for tok in t_tokens if tok in d_norm or tok in link_low)
                            if matched_tokens == 0:
                                score -= 400
                            elif matched_tokens == len(t_tokens):
                                score += 50

                        # Heavy penalty for women's teams when looking for men's teams, and vice versa
                        is_women_cand = (
                            '.w.' in l_lower or 
                            'wchampions' in l_lower or
                            'nwsl' in l_lower or
                            'wnba' in l_lower or
                            'wfc' in d_lower or 
                            'women' in d_lower or 
                            'women' in sub_lower or 
                            'women' in link.lower() or 
                            'frauen' in d_lower or
                            'ladies' in d_lower or
                            'fem' in l_lower
                        )
                        if (gender or "Men").lower() == "women":
                            if is_women_cand:
                                score += 300  # Boost women's teams when searching for women's player
                            else:
                                score -= 600  # Strictly reject men's teams when searching for women's player
                        else:
                            if is_women_cand:
                                score -= 500  # Penalize women's teams when searching for men's player

                        # Penalty for youth / reserve squads
                        is_youth = any(yk in d_lower or yk in sub_lower for yk in ['u23', 'u21', 'u19', 'u-23', 'u-21', 'u-19', 'reserves', ' b team', ' ii'])
                        if is_youth:
                            score -= 300

                        # Preference for top tier leagues
                        if l_lower.endswith('.1'):
                            score += 50
                        elif l_lower.endswith('.2'):
                            score += 25
                        elif league:
                            score += 10

                        if score > best_score:
                            best_score = score
                            best_candidate = {
                                "id": str(num_id),
                                "uid": uid,
                                "name": display_name,
                                "sport": sport,
                                "league": league
                            }
        except Exception:
            continue

    if best_candidate and best_score > 0:
        ESPN_TEAM_INFO_CACHE[cache_key] = best_candidate
        _save_espn_team_info_cache()
        return best_candidate

    ESPN_TEAM_INFO_CACHE[cache_key] = None
    _save_espn_team_info_cache()
    return None

_INDIV_SCOREBOARD_CACHE = {}  # {(sport_code, league_slug, d1, d2): (ts, data)}

def _fetch_espn_scoreboard_cached(sport_code: str, league_slug: str, d1: str, d2: str) -> dict:
    key = (sport_code, league_slug, d1, d2)
    now_ts = datetime.datetime.now().timestamp()
    cached = _INDIV_SCOREBOARD_CACHE.get(key)
    if cached and now_ts - cached[0] < 300:
        return cached[1]
    url = f"https://site.api.espn.com/apis/site/v2/sports/{sport_code}/{league_slug}/scoreboard?dates={d1}-{d2}"
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode())
        _INDIV_SCOREBOARD_CACHE[key] = (now_ts, data)
        return data
    except Exception:
        return {}

def fetch_espn_individual_upcoming_30d(player_name: str, sport_name: str = None, espn_sport: str = None, days_back: int = 14, days_fwd: int = 30) -> list:
    if not player_name:
        return []
    espn_code = espn_sport or resolve_espn_sport_code(sport_name)
    leagues = ESPN_INDIVIDUAL_SPORT_LEAGUES.get(espn_code, [])
    if not leagues:
        return []

    now_utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    d1 = (now_utc - datetime.timedelta(days=days_back)).strftime("%Y%m%d")
    d2 = (now_utc + datetime.timedelta(days=days_fwd)).strftime("%Y%m%d")

    norm_target = normalize_player_name(player_name)
    target_tokens = [t for t in norm_target.split() if len(t) >= 2]
    matches = []
    seen_ev = set()

    for league_slug in leagues:
        data = _fetch_espn_scoreboard_cached(espn_code, league_slug, d1, d2)
        if not data:
            continue
        league_label = (data.get('leagues', [{}])[0].get('name') or league_slug.upper())
        for ev in data.get('events', []):
            ev_id = str(ev.get('id') or '')
            ev_name = ev.get('name') or ev.get('shortName') or ''
            comp_list = list(ev.get('competitions', []) or [])
            for grp in (ev.get('groupings', []) or []):
                comp_list.extend(grp.get('competitions', []) or [])
            for comp in comp_list:
                c_date_str = comp.get('date') or ev.get('date')
                if not c_date_str:
                    continue
                dt = None
                clean_date = c_date_str.replace('Z', '').split('.')[0]
                for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
                    try:
                        dt = datetime.datetime.strptime(clean_date[:19], fmt)
                        break
                    except Exception:
                        continue
                if dt is None:
                    continue

                competitors = comp.get('competitors', [])
                matched_comp = None
                opp_comp = None
                for c in competitors:
                    ath_name = (c.get('athlete', {}).get('displayName') or c.get('displayName') or '').strip()
                    if not ath_name:
                        continue
                    norm_ath = normalize_player_name(ath_name)
                    if norm_ath == norm_target or (len(target_tokens) >= 2 and all(t in norm_ath.split() for t in target_tokens)):
                        matched_comp = c
                        break

                if not matched_comp:
                    continue

                comp_id = str(comp.get('id') or ev_id)
                if comp_id in seen_ev:
                    continue
                seen_ev.add(comp_id)

                st_type = comp.get('status', {}).get('type', {})
                state = st_type.get('state') or ('post' if st_type.get('completed') else 'pre')
                diff = (dt - now_utc).total_seconds() / 86400.0
                dt_vn = dt + datetime.timedelta(hours=7)

                if len(competitors) == 2:
                    opp_c = next((c for c in competitors if c is not matched_comp), None)
                    opp_name = (opp_c.get('athlete', {}).get('displayName') or 'Đối thủ') if opp_c else ev_name
                    match_title = f"vs {opp_name}"
                else:
                    match_title = comp.get('name') or ev_name or league_label

                # Extract real result/score from ESPN scoreboard if finished or live
                match_res = None
                if state in ["post", "in"]:
                    if len(competitors) == 2:
                        sc_list = []
                        has_any_sc = False
                        for c in competitors:
                            n = c.get('athlete', {}).get('shortName') or c.get('athlete', {}).get('displayName') or ''
                            sc = _extract_score_str(c)
                            if sc:
                                has_any_sc = True
                            sc_list.append(f"{n} {sc}".strip())
                        if has_any_sc:
                            match_res = " - ".join(sc_list) + f" ({st_type.get('shortDetail') or 'FT'})"
                        else:
                            # Tennis uses per-set linescores + winner flag instead of top-level score
                            ls0 = competitors[0].get("linescores") or []
                            ls1 = competitors[1].get("linescores") or []
                            if ls0 and ls1:
                                sets_txt = ", ".join(
                                    f"{int(float(a.get('value', 0)))}-{int(float(b.get('value', 0)))}"
                                    for a, b in zip(ls0, ls1)
                                    if a.get("value") is not None and b.get("value") is not None
                                )
                                win_c = next((c for c in competitors if c.get("winner")), None)
                                win_n = (win_c.get("athlete", {}).get("shortName") or win_c.get("athlete", {}).get("displayName")) if win_c else ""
                                if sets_txt:
                                    match_res = (f"{win_n} thắng ({sets_txt})" if win_n else f"Tỉ số: {sets_txt}")
                                elif win_n:
                                    match_res = f"{win_n} thắng ({st_type.get('shortDetail') or 'FT'})"
                    else:
                        ord_val = matched_comp.get('order')
                        sc_val = _extract_score_str(matched_comp)
                        parts_r = []
                        if ord_val:
                            parts_r.append(f"Hạng {ord_val}")
                        if sc_val:
                            parts_r.append(f"Điểm: {sc_val}")
                        if parts_r:
                            match_res = f"{match_title}: " + " • ".join(parts_r)

                tour_tag = get_tournament_tag(player_name, sport_name or espn_code, ev_name, league_label) or league_label
                matches.append({
                    "match_name": match_title,
                    "raw_match_name": ev_name or match_title,
                    "match_date_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "date_vn": dt_vn.strftime("%d/%m %H:%M"),
                    "date_full_vn": dt_vn.strftime("%d/%m/%Y %H:%M"),
                    "date_only_vn": dt_vn.strftime("%Y-%m-%d"),
                    "time_only_vn": dt_vn.strftime("%H:%M"),
                    "competition": tour_tag,
                    "event_id": comp_id,
                    "match_state": state,
                    "match_result": match_res,
                    "status_detail": match_res or dt_vn.strftime("%d/%m • %H:%M"),
                    "has_played": state in ["post", "in"],
                    "diff_days": diff,
                    "player_team": league_label,
                })

    # Supplement with ESPN athlete overview (recentTournaments / nextTournament / nextGame) for Golf, F1, Tennis, etc.
    try:
        ov_matches = _fetch_espn_athlete_overview_events(player_name, sport_name, espn_code, days_back=max(days_back, 60))
        existing_sig = {(m.get("date_only_vn"), (m.get("competition") or "").lower()) for m in matches}
        existing_ids = {str(m.get("event_id")) for m in matches if m.get("event_id")}
        for om in ov_matches:
            if str(om.get("event_id")) in existing_ids:
                continue
            if (om.get("date_only_vn"), (om.get("competition") or "").lower()) in existing_sig:
                continue
            matches.append(om)
    except Exception:
        pass
    matches.sort(key=lambda x: str(x.get("match_date_utc") or ""))
    return matches


def _fetch_espn_athlete_overview_events(player_name: str, sport_name: str = None, espn_code: str = None, days_back: int = 90) -> list:
    """Dynamically search ESPN athlete profile and extract recent/next tournaments or games (Golf, F1, MMA, Tennis, etc.)."""
    if not player_name:
        return []
    now_utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    norm_target = normalize_player_name(player_name)
    target_tokens = [t for t in norm_target.split() if len(t) >= 2]

    try:
        s_url = f"https://site.web.api.espn.com/apis/search/v2?query={urllib.parse.quote(player_name)}&limit=8"
        req = urllib.request.Request(s_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as r:
            s_data = json.loads(r.read().decode())
    except Exception:
        return []

    ath_hit = None
    for grp in s_data.get("results", []):
        for c in grp.get("contents", []):
            if c.get("type") != "player":
                continue
            dname = (c.get("displayName") or "").strip()
            c_sport = (c.get("sport") or "").lower()
            if espn_code and c_sport and c_sport != espn_code:
                continue
            n_ath = normalize_player_name(dname)
            if n_ath == norm_target or (len(target_tokens) >= 2 and all(t in n_ath.split() for t in target_tokens)):
                uid = str(c.get("uid") or "")
                m_aid = re.search(r"~a:(\d+)", uid)
                aid = m_aid.group(1) if m_aid else str(c.get("id") or "")
                league = (c.get("defaultLeagueSlug") or "").strip()
                if not league and espn_code in ESPN_INDIVIDUAL_SPORT_LEAGUES:
                    league = ESPN_INDIVIDUAL_SPORT_LEAGUES[espn_code][0]
                if aid and aid.isdigit() and c_sport and league:
                    ath_hit = (c_sport, league, aid)
                    break
        if ath_hit:
            break

    if not ath_hit:
        return []

    c_sport, league, aid = ath_hit
    try:
        ov_url = f"https://site.web.api.espn.com/apis/common/v3/sports/{c_sport}/{league}/athletes/{aid}/overview"
        req = urllib.request.Request(ov_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as r:
            ov = json.loads(r.read().decode())
    except Exception:
        return []

    raw_items = []
    for block in (ov.get("recentTournaments") or []):
        for es in (block.get("eventsStats") or []):
            raw_items.append((es, block.get("displayName") or league.upper()))
    nt_ev = ov.get("nextTournament")
    if isinstance(nt_ev, dict) and nt_ev.get("date"):
        raw_items.append((nt_ev, league.upper()))
    ng_ev = ov.get("nextGame")
    if isinstance(ng_ev, dict) and ng_ev.get("date"):
        raw_items.append((ng_ev, league.upper()))

    out = []
    seen = set()
    for ev, blk_lbl in raw_items:
        ev_id = str(ev.get("id") or "")
        d_str = ev.get("date")
        if not d_str:
            continue
        clean_d = d_str.replace("Z", "").split(".")[0].split("+")[0]
        dt = None
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d"):
            try:
                dt = datetime.datetime.strptime(clean_d[:19], fmt)
                break
            except Exception:
                continue
        if not dt:
            continue
        diff = (dt - now_utc).total_seconds() / 86400.0
        if diff < -days_back or diff > 60:
            continue
        if ev_id and ev_id in seen:
            continue
        if ev_id:
            seen.add(ev_id)

        ev_name = ev.get("name") or ev.get("shortName") or blk_lbl
        state = "post" if diff < -0.15 else "pre"
        res_str = None
        player_stats = None
        tags = [get_tournament_tag(player_name, sport_name or c_sport, ev_name, league.upper()) or ev_name]

        comps = ev.get("competitions") or []
        if comps and comps[0].get("competitors"):
            c0 = comps[0]["competitors"][0]
            sc_disp = (c0.get("score") or {}).get("displayValue") if isinstance(c0.get("score"), dict) else None
            ls = [str(int(it["value"])) for it in ((c0.get("linescores") or {}).get("items") or []) if isinstance(it, dict) and it.get("value") is not None]
            pos = (c0.get("status") or {}).get("position", {}).get("displayName")
            parts = []
            if pos:
                parts.append(f"Hạng {pos}")
            if sc_disp:
                parts.append(f"Điểm {sc_disp}")
            if ls:
                parts.append("Vòng: " + "-".join(ls))
            if parts:
                player_stats = " • ".join(parts)
                res_str = f"{ev_name}: {player_stats}"
                state = "post"

        dt_vn = dt + datetime.timedelta(hours=7)
        out.append({
            "match_name": ev_name,
            "raw_match_name": ev_name,
            "match_date_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "date_vn": dt_vn.strftime("%d/%m %H:%M"),
            "date_full_vn": dt_vn.strftime("%d/%m/%Y %H:%M"),
            "date_only_vn": dt_vn.strftime("%Y-%m-%d"),
            "time_only_vn": dt_vn.strftime("%H:%M"),
            "competition": ev_name,
            "event_id": f"espn_ov_{ev_id}" if ev_id else None,
            "match_state": state,
            "match_result": res_str,
            "status_detail": res_str or dt_vn.strftime("%d/%m • %H:%M"),
            "has_played": bool(res_str),
            "diff_days": diff,
            "player_team": league.upper(),
            "player_stats": player_stats,
            "tags": tags,
        })
    return out

def fetch_tennis_schedule(player_or_team_name: str) -> dict:
    upcoming = fetch_espn_individual_upcoming_30d(player_or_team_name, "Quần vợt", "tennis", days_back=1, days_fwd=30)
    if not upcoming:
        return None
    future = [m for m in upcoming if m.get("diff_days", 0) >= -0.2]
    pick = sorted(future or upcoming, key=lambda x: x.get("diff_days", 0))[0]
    dt = datetime.datetime.fromisoformat(pick["match_date_utc"].replace("Z", ""))
    return {
        "match_name": pick["match_name"],
        "match_date": dt,
        "match_state": pick["match_state"],
        "competition": pick["competition"],
        "event_id": pick.get("event_id"),
    }

def fetch_real_schedule(team_name: str, sport_name: str = None, player_name: str = None, gender: str = "Men") -> dict:
    if not team_name and not player_name:
        return None
        
    cache_key = (str(team_name).strip().lower(), str(sport_name or "").lower(), str(player_name or "").lower(), str(gender or "Men").lower())
    now_ts = datetime.datetime.now().timestamp()
    if cache_key in SCHEDULE_CACHE:
        cached_ts, cached_val = SCHEDULE_CACHE[cache_key]
        if now_ts - cached_ts < 300:
            return cached_val

    espn_code = resolve_espn_sport_code(sport_name)
    if espn_code in ESPN_INDIVIDUAL_SPORT_LEAGUES:
        items = fetch_espn_individual_upcoming_30d(player_name or team_name, sport_name, espn_code, days_back=1, days_fwd=30)
        if items:
            future = [m for m in items if m.get("diff_days", 0) >= -0.2]
            pick = sorted(future or items, key=lambda x: x.get("diff_days", 0))[0]
            dt = datetime.datetime.fromisoformat(pick["match_date_utc"].replace("Z", ""))
            sched = {
                "match_name": pick["match_name"],
                "raw_match_name": pick.get("raw_match_name"),
                "match_date": dt,
                "event_id": pick.get("event_id"),
                "match_state": pick.get("match_state", "pre"),
                "match_result": pick.get("match_result"),
                "competition": pick.get("competition"),
            }
            SCHEDULE_CACHE[cache_key] = (now_ts, sched)
            return sched
        SCHEDULE_CACHE[cache_key] = (now_ts, None)
        return None

    sched = fetch_espn_schedule(team_name, sport_name, gender=gender)
    SCHEDULE_CACHE[cache_key] = (now_ts, sched)
    return sched

def is_valid_first_team_event(ev: dict, sport: str = 'soccer') -> bool:
    if sport != 'soccer':
        return True
    name = (ev.get('name') or '').lower()
    youth_keywords = [
        'u17', 'u18', 'u19', 'u20', 'u21', 'u23', 
        'youth', 'junior', 'junioren', 'nachwuchs', 'reserves', 'reserve', 
        'ii', ' b ', ' u-19', ' u-21', ' u-23'
    ]
    comp_obj = ev.get('competitions', [{}])[0]
    for c in comp_obj.get('competitors', []):
        t_name = (c.get('team', {}).get('displayName') or '').lower()
        if any(yk in f' {t_name} ' for yk in youth_keywords):
            return False
            
    if any(yk in f' {name} ' for yk in youth_keywords):
        return False
        
    league_slug = (ev.get('league', {}).get('slug') or comp_obj.get('league', {}).get('slug') or '').lower()
    season_name = (ev.get('season', {}).get('displayName') or ev.get('seasonType', {}).get('name') or '').lower()
    league_name = (ev.get('league', {}).get('name') or comp_obj.get('league', {}).get('name') or '').lower()
    
    is_friendly = ('friendly' in league_slug or 'friendly' in season_name or 'friendly' in league_name or 'giao hữu' in league_name)
    if is_friendly:
        d_str = ev.get('date') or ''
        try:
            m = int(d_str[5:7])
            # Only allow summer pre-season friendlies (June, July, August)
            # In-season friendlies in European leagues are youth/academy fixtures
            if m not in [6, 7, 8]:
                return False
        except Exception:
            return False

    return True

def is_same_team(team_a: str, team_b: str) -> bool:
    if not team_a or not team_b: return False
    a = str(team_a).lower().strip()
    b = str(team_b).lower().strip()
    if a == b: return True

    ALIASES = [
        {"los angeles clippers", "la clippers", "clippers"},
        {"los angeles lakers", "la lakers", "lakers"},
        {"los angeles fc", "lafc", "la fc", "los angeles football club"},
        {"los angeles galaxy", "la galaxy", "galaxy"},
        {"schalke 04", "schalke", "fc schalke 04", "s04"},
        {"real sociedad", "sociedad", "la real"},
        {"porto", "fc porto"},
        {"eintracht frankfurt", "frankfurt", "sge"},
        {"mainz 05", "1. fsv mainz 05", "fsv mainz", "mainz"},
        {"beşiktaş", "besiktas", "bjk"},
        {"leeds united", "leeds"},
        {"boston red sox", "red sox"},
        {"chicago cubs", "cubs"},
        {"chicago white sox", "white sox", "chisox"},
        {"toronto blue jays", "blue jays", "jays"},
        {"los angeles dodgers", "la dodgers", "dodgers"},
        {"paris saint-germain", "paris saint germain", "psg", "paris"},
        {"manchester united", "man utd", "man united", "manchester u"},
        {"manchester city", "man city", "manchester c"},
        {"tottenham hotspur", "tottenham", "spurs"},
        {"wolverhampton wanderers", "wolverhampton", "wolves"},
        {"bayern munich", "bayern münchen", "bayern", "fc bayern"},
        {"borussia dortmund", "dortmund", "bvb"},
        {"internazionale", "inter milan", "inter"},
        {"ac milan", "milan"},
        {"atlético madrid", "atletico madrid", "atlético", "atletico"},
        {"real madrid", "r. madrid", "rma", "real madrid cf"},
        {"new york knicks", "ny knicks", "knicks"},
        {"golden state warriors", "gs warriors", "warriors"},
        {"portland trail blazers", "portland", "trail blazers", "blazers"},
        {"oklahoma city thunder", "okc thunder", "thunder"},
        {"brighton & hove albion", "brighton and hove albion", "brighton"},
        {"aston villa", "villa", "avfc"},
        {"ziraat bankkart", "ziraat bankasi", "ziraat"},
        {"borussia mönchengladbach", "monchengladbach", "mönchengladbach", "gladbach"},
    ]
    for group in ALIASES:
        in_a = any(term in a for term in group)
        in_b = any(term in b for term in group)
        if in_a and in_b:
            return True

    city_rivals = [
        ({"clippers"}, {"lakers"}),
        ({"lafc", "los angeles fc"}, {"la galaxy", "galaxy"}),
        ({"city", "manchester city"}, {"united", "manchester united"}),
        ({"ac milan", "milan"}, {"inter", "internazionale"}),
        ({"real madrid", "real madrid cf"}, {"atletico", "atlético", "atlético madrid"}),
        ({"white sox"}, {"cubs"}),
        ({"yankees"}, {"mets"}),
        ({"feyenoord"}, {"sparta rotterdam", "sparta"}),
        ({"eintracht", "eintracht frankfurt"}, {"fsv", "fsv frankfurt"}),
        ({"psv", "psv eindhoven"}, {"fc eindhoven"}),
        ({"real sociedad", "sociedad"}, {"real madrid", "real betis", "real oviedo", "real valladolid"}),
        ({"real betis", "betis"}, {"sevilla"}),
        ({"borussia dortmund", "dortmund", "bvb"}, {"borussia mönchengladbach", "monchengladbach", "mönchengladbach", "gladbach"}),
    ]
    for g1, g2 in city_rivals:
        if (any(k in a for k in g1) and any(k in b for k in g2)) or (any(k in a for k in g2) and any(k in b for k in g1)):
            return False

    STOP_WORDS = {
        'fc', 'cf', 'sc', 'the', 'de', 'la', 'los', 'san', 'st', 'jong',
        'angeles', 'city', 'york', 'town', 'club', 'united', 'real', 'madrid', 'milan',
        'athletic', 'atletico', 'borussia', 'inter', 'hotspur', 'wanderers',
        'rotterdam', 'frankfurt', 'eindhoven'
    }

    if a in b or b in a:
        shorter = a if len(a) <= len(b) else b
        if shorter not in STOP_WORDS and len(shorter) >= 4:
            return True

    words_a = [w for w in re.sub(r'[^a-zA-Z0-9\s]', '', a).split() if w not in STOP_WORDS]
    words_b = [w for w in re.sub(r'[^a-zA-Z0-9\s]', '', b).split() if w not in STOP_WORDS]
    if any(w in words_b for w in words_a if len(w) >= 4):
        return True
    return False

def extract_opponent_name(team_name: str, home_name: str, away_name: str, event_title: str = "") -> str:
    """
    Xác định chính xác đối thủ thi đấu:
    - 'vs {away_name}' nếu team_name là chủ nhà (home)
    - '@ {home_name}' nếu team_name là đội khách (away)
    - Đảm bảo TUYỆT ĐỐI đối thủ không bao giờ trùng với chính đội bóng của cầu thủ.
    """
    h_clean = (home_name or "").strip()
    a_clean = (away_name or "").strip()
    t_clean = (team_name or "").strip()

    is_home = is_same_team(t_clean, h_clean) or (h_clean and t_clean and (t_clean.lower() in h_clean.lower() or h_clean.lower() in t_clean.lower()))
    is_away = is_same_team(t_clean, a_clean) or (a_clean and t_clean and (t_clean.lower() in a_clean.lower() or a_clean.lower() in t_clean.lower()))

    if is_home and not is_away and a_clean:
        opp_name = f"vs {a_clean}"
    elif is_away and not is_home and h_clean:
        opp_name = f"@ {h_clean}"
    elif is_away and h_clean:
        opp_name = f"@ {h_clean}"
    else:
        ev = event_title or f"{h_clean} vs {a_clean}"
        if ' at ' in ev:
            p = ev.split(' at ')
            p0, p1 = p[0].strip(), p[1].strip()
            is_p0 = is_same_team(t_clean, p0) or (p0.lower() in t_clean.lower())
            opp_name = f"@ {p1}" if is_p0 else f"vs {p0}"
        elif ' vs ' in ev or ' vs. ' in ev:
            delim = ' vs. ' if ' vs. ' in ev else ' vs '
            p = ev.split(delim)
            p0, p1 = p[0].strip(), p[1].strip()
            is_p0 = is_same_team(t_clean, p0) or (p0.lower() in t_clean.lower())
            opp_name = f"vs {p1}" if is_p0 else f"@ {p0}"
        else:
            opp_name = f"vs {a_clean}" if a_clean else f"vs {ev}"

    # Strict safety check: opponent must NEVER be player's own team
    clean_opp = re.sub(r'^(@ |vs |vs\. )', '', opp_name).strip()
    if is_same_team(t_clean, clean_opp) or (clean_opp and t_clean and clean_opp.lower() == t_clean.lower()):
        if a_clean and not is_same_team(t_clean, a_clean):
            opp_name = f"vs {a_clean}"
        elif h_clean and not is_same_team(t_clean, h_clean):
            opp_name = f"@ {h_clean}"
        elif ' at ' in event_title:
            parts = event_title.split(' at ')
            other = parts[1].strip() if is_same_team(t_clean, parts[0]) else parts[0].strip()
            opp_name = f"@ {other}" if is_same_team(t_clean, parts[0]) else f"vs {other}"
        elif ' vs ' in event_title or ' vs. ' in event_title:
            delim = ' vs. ' if ' vs. ' in event_title else ' vs '
            parts = event_title.split(delim)
            other = parts[1].strip() if is_same_team(t_clean, parts[0]) else parts[0].strip()
            opp_name = f"vs {other}" if is_same_team(t_clean, parts[0]) else f"@ {other}"

    return opp_name


def _extract_espn_round_tag(event: dict, comp: dict, fallback_text: str = "") -> str:
    """Extract normalized round/stage tag from ESPN event/competition metadata."""
    wk = event.get("week") if isinstance(event, dict) else None
    wk_txt = ""
    if isinstance(wk, dict):
        wk_txt = wk.get("text") or (f"Week {wk['number']}" if wk.get("number") else "")
    st = event.get("seasonType") if isinstance(event, dict) else None
    st_txt = st.get("name", "") if isinstance(st, dict) else ""
    notes = comp.get("notes") if isinstance(comp, dict) else None
    note_txt = notes[0].get("headline", "") if isinstance(notes, list) and notes and isinstance(notes[0], dict) else ""
    return extract_round_stage_tag(wk_txt, st_txt, note_txt, fallback_text)


def fetch_espn_schedule(team_name: str, sport_name: str = None, gender: str = "Men") -> dict:
    if not team_name or team_name in ["Tự do", "Chưa rõ Đội"]: 
        return None
        
    try:
        team_info = get_espn_team_info(team_name, sport_name, gender=gender)
        if not team_info:
            return None
        
        sport = team_info.get('sport')
        league = team_info.get('league')
        team_id = team_info.get('id')
        
        if sport == 'soccer':
            urls_to_try = [
                f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{team_id}/schedule",
                f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{team_id}/schedule?fixture=true",
                f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/{team_id}/schedule",
                f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/{team_id}/schedule?fixture=true",
                f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{team_id}",
                f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/{team_id}"
            ]
        else:
            urls_to_try = [
                f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}",
                f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule"
            ]
        
        today_match = None
        upcoming_match = None
        past_match = None
        now_utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        today_ict = (now_utc + datetime.timedelta(hours=7)).date()
        
        for url in urls_to_try:
            req_team = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            try:
                with urllib.request.urlopen(req_team, timeout=5) as response:
                    data = json.loads(response.read().decode())
                    
                events = data.get('events', [])
                if not events and data.get('team', {}).get('nextEvent'):
                    events = data.get('team').get('nextEvent')
                    
                for event in events:
                    if not is_valid_first_team_event(event, sport):
                        continue
                    comp = event.get('competitions', [{}])[0]
                    status_type = comp.get('status', {}).get('type', {})
                    status_state = status_type.get('state', 'pre')
                    detail = status_type.get('shortDetail') or status_type.get('detail') or ''
                    date_str = event.get('date') 
                    if not date_str: continue

                    clean_date = date_str.replace('Z', '').replace('.000', '')
                    if clean_date.count(':') == 1: clean_date += ':00'
                    date_obj = datetime.datetime.strptime(clean_date[:19], "%Y-%m-%dT%H:%M:%S")
                    date_ict = date_obj + datetime.timedelta(hours=7)
                    diff_days = (date_ict.date() - today_ict).days

                    competitors = comp.get('competitors', [])
                    home = next((c for c in competitors if c.get('homeAway') == 'home'), None)
                    away = next((c for c in competitors if c.get('homeAway') == 'away'), None)
                    home_name = home.get('team', {}).get('displayName', '') if home else ''
                    away_name = away.get('team', {}).get('displayName', '') if away else ''
                    home_score = _extract_score_str(home)
                    away_score = _extract_score_str(away)

                    match_result = None
                    if status_state in ['in', 'post'] and (home_score != '' and away_score != ''):
                        match_result = f"{home_name} {home_score} - {away_score} {away_name} ({detail})"
                    elif status_state == 'post':
                        match_result = f"{event.get('name')} ({detail})"

                    ev_n = event.get('name', '')
                    opp_name = extract_opponent_name(team_name, home_name, away_name, ev_n)
                            
                    raw_comp = (
                        event.get('league', {}).get('name') or
                        event.get('league', {}).get('description') or
                        comp.get('league', {}).get('description') or 
                        comp.get('league', {}).get('name') or
                        event.get('season', {}).get('displayName') or
                        comp.get('type', {}).get('text') or 
                        data.get('season', {}).get('displayName', '')
                    )
                    clean_comp = get_tournament_tag(team_name, sport_name, opp_name, raw_comp)
                    comp_league = clean_comp or raw_comp or ""
                    round_tag = _extract_espn_round_tag(event, comp, raw_comp)
                    match_info = {
                        "match_name": opp_name,
                        "raw_match_name": ev_n,
                        "competition": comp_league,
                        "round_tag": round_tag,
                        "match_date": date_obj,
                        "event_id": str(event.get('id', '')),
                        "match_state": status_state,
                        "match_result": match_result,
                        "status_detail": detail,
                        "has_played": (status_state == 'post')
                    }

                    if -1 <= diff_days <= 1:
                        if not today_match:
                            today_match = match_info
                        else:
                            if abs((date_obj - now_utc).total_seconds()) < abs((today_match['match_date'] - now_utc).total_seconds()):
                                today_match = match_info
                    elif date_obj >= now_utc:
                        if not upcoming_match or date_obj < upcoming_match['match_date']:
                            upcoming_match = match_info
                    else:
                        if not past_match or date_obj > past_match['match_date']:
                            past_match = match_info
            except Exception:
                continue
                
        best_match = today_match or upcoming_match or past_match
        if best_match:
            return best_match
            
    except Exception:
        pass
    return None

def is_player_retired(player_name: str, team_name: str = "") -> bool:
    """
    Kiểm tra vận động viên đã chính thức giải nghệ khỏi đấu trường chuyên nghiệp / quốc tế dựa trên dữ liệu CLB/trạng thái thực.
    """
    if not team_name and not player_name:
        return False
    t_low = (team_name or "").strip().lower()
    if any(k in t_low for k in ["giải nghệ", "retired", "cựu vận động viên"]):
        return True
    return False

def fetch_non_espn_upcoming_30d(team_name: str, sport_name: str = None, player_name: str = None) -> list:
    """
    Chỉ trả về dữ liệu thực tế từ API (ESPN individual scoreboard nếu môn được ESPN hỗ trợ như Tennis, Golf, F1, UFC).
    Tuyệt đối không sinh lịch thi đấu giả/cố định cho các môn chưa có API miễn phí.
    """
    if is_player_retired(player_name, team_name):
        return []
    espn_code = resolve_espn_sport_code(sport_name)
    if espn_code in ESPN_INDIVIDUAL_SPORT_LEAGUES:
        return fetch_espn_individual_upcoming_30d(player_name or team_name, sport_name, espn_code)
    return []

def fetch_non_espn_schedule(team_name: str, sport_name: str = None, player_name: str = None) -> dict:
    upcoming = fetch_non_espn_upcoming_30d(team_name, sport_name, player_name)
    if not upcoming:
        return None
    nearest = upcoming[0]
    dt = datetime.datetime.fromisoformat(nearest["match_date_utc"].replace("Z", ""))
    return {
        "match_name": nearest["match_name"],
        "raw_match_name": nearest["raw_match_name"],
        "competition": nearest["competition"],
        "match_date": dt,
        "event_id": nearest.get("event_id"),
        "match_state": nearest.get("match_state", "pre"),
        "match_result": nearest.get("match_result"),
        "status_detail": nearest["date_vn"],
        "has_played": nearest.get("has_played", False),
    }

def get_player_transfer_history(player_name: str, current_team: str = None, sport_name: str = None) -> list:
    if not player_name:
        return None

    # Tự động khám phá lịch sử chuyển nhượng qua FotMob API cho bóng đá
    if sport_name in ["Bóng đá", "soccer", None]:
        try:
            from backend.core.services.fotmob_service import get_fotmob_player
            p_info = get_fotmob_player(player_name, current_team or "")
            if p_info and p_info.get("id"):
                url = f"https://www.fotmob.com/api/data/playerData?id={p_info['id']}"
                headers = {
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
                    'Referer': 'https://www.fotmob.com/',
                    'Accept': 'application/json, text/plain, */*'
                }
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=4) as r:
                    d = json.loads(r.read().decode())
                team_entries = d.get('careerHistory', {}).get('careerItems', {}).get('senior', {}).get('teamEntries', [])
                if team_entries:
                    periods = []
                    for te in team_entries:
                        t_name = te.get('team')
                        if not t_name: continue
                        if t_name.endswith(' B') or t_name.endswith(' II') or t_name.endswith(' U21') or t_name.endswith(' U23'):
                            continue
                        lower_t = t_name.lower()
                        if any(k in lower_t for k in ["all-star", "all star", "allstar", "world xi", "mls all-stars"]):
                            continue
                        start_d = te.get('startDate', '')[:10] if te.get('startDate') else None
                        end_d = te.get('endDate', '')[:10] if te.get('endDate') else None
                        if end_d and end_d < "2023-01-01":
                            continue
                        item = {"team": t_name, "sport": "Bóng đá"}
                        if start_d and start_d >= "2023-01-01":
                            item["from"] = start_d
                        if end_d:
                            item["until"] = end_d
                        periods.append(item)
                    if periods:
                        return periods
        except Exception:
            pass

    return None

def fetch_fotmob_team_schedule(team_name: str, player_name: str = None, gender: str = "Men") -> list:
    if not team_name:
        return []
    try:
        now_utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        q = team_name.strip()
        is_women = (gender or "Men").lower() == "women" or any(w in q.lower() for w in ["(nữ)", "(women)", "(w)", "women", "ladies", "frauen"])
        core_q = re.sub(r'\s*\((?:nữ|women|w)\)', '', q, flags=re.I).strip()

        FOTMOB_TEAM_MAP = {
            "c.d. nacional": 10214,
            "cd nacional": 10214,
            "nacional": 10214,
            "nacional da madeira": 10214,
            "jong az": 211477,
            "jong az alkmaar": 211477,
            "machida zelvia": 108398,
        }
        team_id = FOTMOB_TEAM_MAP.get(q.lower().strip())
        if is_women and not team_id:
            if "bayern" in q.lower():
                team_id = 671935
            elif "chelsea" in q.lower():
                team_id = 258661
            elif "arsenal" in q.lower():
                team_id = 258657

        if not team_id:
            search_queries = [core_q]
            try:
                for al in get_team_aliases_from_wiki(core_q):
                    if al not in search_queries:
                        search_queries.append(al)
            except Exception:
                pass

            team_candidates = []
            for sq in search_queries:
                url = f"https://www.fotmob.com/api/data/search/suggest?term={urllib.parse.quote(sq)}"
                req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
                try:
                    with urllib.request.urlopen(req, timeout=4) as r:
                        data = json.loads(r.read().decode())
                    for grp in data:
                        for s in grp.get('suggestions', []):
                            if s.get('type') == 'team':
                                t_name_fm = (s.get('name') or '').strip()
                                t_id_fm = s.get('id')
                                is_candidate_women = (
                                    t_name_fm.endswith('(W)') or 
                                    '(w)' in t_name_fm.lower() or 
                                    'women' in t_name_fm.lower() or 
                                    'ladies' in t_name_fm.lower() or 
                                    'frauen' in t_name_fm.lower() or 
                                    t_id_fm == 671935
                                )
                                team_candidates.append((t_id_fm, t_name_fm, is_candidate_women))
                except Exception:
                    continue
                if is_women and any(c[2] for c in team_candidates):
                    break

            # Deduplicate
            seen_ids = set()
            unique_candidates = []
            for c in team_candidates:
                if c[0] not in seen_ids:
                    seen_ids.add(c[0])
                    unique_candidates.append(c)

            # Pick the best match: women's team if gender=Women, men's team otherwise
            best = None
            for t_id_fm, t_name_fm, is_candidate_women in unique_candidates:
                if is_women and is_candidate_women:
                    best = t_id_fm
                    break
                elif not is_women and not is_candidate_women:
                    best = t_id_fm
                    break
            if not best and unique_candidates:
                best = unique_candidates[0][0]
            team_id = best

        if not team_id:
            return []

        team_url = f"https://www.fotmob.com/api/data/teams?id={team_id}"
        req = urllib.request.Request(team_url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as r:
            tdata = json.loads(r.read().decode())
        
        fixtures = tdata.get('fixtures', {}).get('allFixtures', {}).get('fixtures', [])
        matches = []
        for f in fixtures:
            status = f.get('status', {})
            d_raw = status.get('utcTime')
            if not d_raw:
                continue
            clean_d = d_raw.replace('Z', '').split('.')[0]
            dt = datetime.datetime.fromisoformat(clean_d)
            diff = (dt - now_utc).total_seconds() / 86400.0
            # Giữ lại toàn bộ các trận đấu từ 2024, 2025 đến 2026 (~1100 ngày trong quá khứ)
            if -1100 <= diff <= 300:
                home_name = f.get('home', {}).get('name', '')
                away_name = f.get('away', {}).get('name', '')
                opp_name = extract_opponent_name(team_name, home_name, away_name, f"{home_name} vs {away_name}")
                dt_vn = dt + datetime.timedelta(hours=7)
                is_finished = status.get('finished', False)
                score_str = status.get('scoreStr') or ''

                formatted_result = None
                if is_finished:
                    if score_str and home_name and away_name:
                        formatted_result = f"{home_name} {score_str} {away_name} (FT)"
                    elif score_str:
                        formatted_result = f"{score_str} (FT)"
                    else:
                        formatted_result = "Đã kết thúc (FT)"

                fm_round_raw = f.get('roundName') or (f"Vòng {f.get('round')}" if f.get('round') else "") or f.get('tournament', {}).get('round', '')
                fm_round_tag = extract_round_stage_tag(str(fm_round_raw))
                matches.append({
                    'match_name': opp_name,
                    'raw_match_name': f"{home_name} vs {away_name}",
                    'match_date_utc': dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
                    'date_vn': dt_vn.strftime('%d/%m %H:%M'),
                    'date_full_vn': dt_vn.strftime('%d/%m/%Y %H:%M'),
                    'date_only_vn': dt_vn.strftime('%Y-%m-%d'),
                    'time_only_vn': dt_vn.strftime('%H:%M'),
                    'competition': f.get('tournament', {}).get('name', ''),
                    'round_tag': fm_round_tag,
                    'event_id': f"fm_{f.get('id')}",
                    'match_state': 'post' if is_finished else 'pre',
                    'match_result': formatted_result,
                    'status_detail': formatted_result or dt_vn.strftime('%d/%m • %H:%M'),
                    'has_played': is_finished,
                    'diff_days': diff,
                    'player_team': team_name
                })
        matches.sort(key=lambda x: x["match_date_utc"])
        return matches
    except Exception:
        return []

def fetch_player_career_schedule(
    player_name: str,
    current_team: str,
    sport_name: str,
    force_refresh: bool = False,
    api_team_id: str = None,
    country_name: str = None,
    gender: str = "Men",
    nt_sched_cache: dict = None,
    include_deep_history: bool = False
) -> list:
    if is_player_retired(player_name, current_team):
        return []

    history = get_player_transfer_history(player_name, current_team, sport_name)
    all_matches = []
    seen_keys = set()

    if not history:
        club_matches = fetch_player_upcoming_schedule_30d(
            current_team, sport_name, player_name,
            force_refresh=force_refresh, api_team_id=api_team_id, gender=gender,
            include_deep_history=include_deep_history, country_name=country_name
        )
        for m in club_matches:
            d_vn = m.get("date_only_vn") or ""
            m_name = m.get("match_name") or ""
            key = (m.get("event_id"), d_vn, m_name)
            if key not in seen_keys:
                seen_keys.add(key)
                all_matches.append(dict(m))
    else:
        for period in history:
            t_name = period["team"]
            s_name = period.get("sport") or sport_name
            until_d = period.get("until")
            from_d = period.get("from")
            
            team_matches = fetch_player_upcoming_schedule_30d(
                t_name, s_name, player_name,
                force_refresh=force_refresh, api_team_id=api_team_id, gender=gender,
                include_deep_history=include_deep_history, country_name=country_name
            )
            for m in team_matches:
                d_vn = m.get("date_only_vn") or ""
                if until_d and d_vn > until_d:
                    continue
                if from_d and d_vn < from_d:
                    continue
                
                key = (m.get("event_id"), d_vn, m.get("match_name"))
                if key not in seen_keys:
                    seen_keys.add(key)
                    m_copy = dict(m)
                    m_copy["player_team"] = t_name
                    all_matches.append(m_copy)

    # ATHLETE-CENTRIC UNIFIED TIMELINE: Tự động gộp lịch thi đấu ĐTQG tương ứng vào timeline của VĐV
    if country_name and sport_name:
        try:
            from backend.modules.national_teams.services.national_teams_service import (
                get_matching_national_teams_for_player, fetch_national_team_schedule
            )
            matching_nts = get_matching_national_teams_for_player(sport_name, country_name, gender)
            for nt_info in matching_nts:
                tier = nt_info.get("tier", "Senior")
                nt_cache_k = (sport_name, country_name, gender, tier)
                if nt_sched_cache is not None and nt_cache_k in nt_sched_cache:
                    nt_matches = nt_sched_cache[nt_cache_k]
                else:
                    nt_matches = fetch_national_team_schedule(nt_info)
                    if nt_sched_cache is not None:
                        nt_sched_cache[nt_cache_k] = nt_matches

                for m in nt_matches:
                    d_vn = m.get("date_only_vn") or ""
                    m_name = m.get("match_name") or ""
                    key = (m.get("event_id"), d_vn, m_name)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        m_copy = dict(m)
                        flag = nt_info.get("flag", "🌐")
                        comp = m_copy.get("competition") or "Quốc tế"
                        tier_label = "ĐTQG" if tier == "Senior" else f"Tuyển trẻ {tier}"
                        m_copy["competition"] = f"{comp} • {flag} {tier_label}"
                        m_copy["is_national_team"] = True
                        m_copy["nt_tier"] = tier
                        all_matches.append(m_copy)
        except Exception:
            pass

    # Bổ sung lịch & thống kê Minor League Baseball (MiLB: Triple-A, Double-A, Rehab...) cho cầu thủ Bóng chày
    s_low_career = (sport_name or "").lower()
    if any(k in s_low_career for k in ["bóng chày", "baseball"]):
        try:
            from backend.modules.players.services.mlb_milb_service import fetch_mlb_milb_player_schedule
            milb_matches = fetch_mlb_milb_player_schedule(
                player_name=player_name,
                current_team=current_team or "",
                include_deep_history=include_deep_history,
            )
            existing_dates_names = {(m.get("date_only_vn"), (m.get("match_name") or "").lower()) for m in all_matches}
            for mm in milb_matches:
                sig = (mm.get("date_only_vn"), (mm.get("match_name") or "").lower())
                if sig not in existing_dates_names:
                    existing_dates_names.add(sig)
                    all_matches.append(mm)
        except Exception:
            pass

    # Bổ sung lịch & kết quả chính thức cho Judo (IJF JudoBase API) và Đấu kiếm (FIE)
    if "judo" in s_low_career:
        try:
            from backend.modules.players.services.combat_sports_service import fetch_judo_player_schedule
            judo_matches = fetch_judo_player_schedule(
                player_name=player_name,
                country_name=country_name or "",
                include_deep_history=include_deep_history,
            )
            existing_ev = {m.get("event_id") for m in all_matches if m.get("event_id")}
            for jm in judo_matches:
                if jm.get("event_id") not in existing_ev:
                    existing_ev.add(jm.get("event_id"))
                    all_matches.append(jm)
        except Exception:
            pass

    all_matches.sort(key=lambda x: str(x.get("match_date_utc") or ""))
    return all_matches

def _refresh_match_diff_days(matches: list) -> list:
    if not matches:
        return matches
    now_utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    refreshed = []
    for m in matches:
        m_copy = dict(m)
        m_utc = m_copy.get("match_date_utc")
        if m_utc:
            try:
                dt = datetime.datetime.strptime(m_utc[:19], "%Y-%m-%dT%H:%M:%S")
                diff = (dt - now_utc).total_seconds() / 86400.0
                m_copy["diff_days"] = diff
                if m_copy.get("match_state") == "post" or diff < -0.1:
                    m_copy["is_past"] = True
                elif diff > 0:
                    m_copy["is_past"] = False
            except Exception:
                pass
        refreshed.append(m_copy)
    return refreshed

_CLUB_FETCH_LOCK = threading.Lock()
_IN_FLIGHT_CLUB_EVENTS = {}

def fetch_player_upcoming_schedule_30d(
    team_name: str,
    sport_name: str = None,
    player_name: str = None,
    force_refresh: bool = False,
    api_team_id: str = None,
    gender: str = "Men",
    include_deep_history: bool = False,
    country_name: str = None
) -> list:
    if is_player_retired(player_name, team_name):
        return []

    from backend.core.config import resolve_flashscore_sport_slug
    espn_code = resolve_espn_sport_code(sport_name)
    fs_slug = resolve_flashscore_sport_slug(sport_name)
    _FS_INDIV_ONLY = {"badminton", "tennis", "table-tennis", "boxing", "mma", "snooker", "darts"}
    is_team_sport = (
        (bool(espn_code) and espn_code not in ESPN_INDIVIDUAL_SPORT_LEAGUES and espn_code != "boxing")
        or (fs_slug is not None and fs_slug not in _FS_INDIV_ONLY)
    )
    effective_gender = (gender or "Men").lower()
    if "(nữ)" in str(team_name).lower() or "(w)" in str(team_name).lower() or "women" in str(team_name).lower():
        gender = "Women"
        effective_gender = "women"

    cache_key = (
        str(team_name).strip().lower(),
        str(sport_name or "").lower(),
        f"__club_{effective_gender}" if is_team_sport else str(player_name or "").lower()
    )
    legacy_key = (str(team_name).strip().lower(), str(sport_name or "").lower(), str(player_name or "").lower())

    now_ts = datetime.datetime.now().timestamp()
    SCHED_TTL = 14400  # 4 hours cache (live matches updated via live_score_service)

    # Check shared club cache (or legacy player cache)
    if not force_refresh:
        for k_cand in ([cache_key, legacy_key] if is_team_sport else [cache_key]):
            if k_cand in SCHEDULE_30D_CACHE:
                cached_ts, cached_list = SCHEDULE_30D_CACHE[k_cand]
                if now_ts - cached_ts < SCHED_TTL:
                    # Nếu đang ở Phase 2 (include_deep_history=True), kiểm tra xem cache đã có dữ liệu quá khứ 2024/2025 chưa
                    if include_deep_history and is_team_sport:
                        has_24_25 = any((m.get("date_only_vn") or "") < "2026-01-01" for m in cached_list)
                        if has_24_25:
                            return _refresh_match_diff_days(cached_list)
                    elif include_deep_history and "bóng bàn" in str(sport_name or "").lower():
                        cutoff_45d = (datetime.datetime.now() - datetime.timedelta(days=46)).strftime("%Y-%m-%d")
                        if k_cand in _DEEP_NON_ESPN_FETCHED or any((m.get("date_only_vn") or "9999") < cutoff_45d for m in cached_list):
                            return _refresh_match_diff_days(cached_list)
                    else:
                        return _refresh_match_diff_days(cached_list)

    # Coalesce concurrent requests for the same club key so 5 players on the same team only fetch once!
    wait_event = None
    is_owner = False
    with _CLUB_FETCH_LOCK:
        if cache_key in _IN_FLIGHT_CLUB_EVENTS:
            wait_event = _IN_FLIGHT_CLUB_EVENTS[cache_key]
        else:
            wait_event = threading.Event()
            _IN_FLIGHT_CLUB_EVENTS[cache_key] = wait_event
            is_owner = True

    if not is_owner and wait_event:
        wait_event.wait(timeout=30)
        if cache_key in SCHEDULE_30D_CACHE:
            return _refresh_match_diff_days(SCHEDULE_30D_CACHE[cache_key][1])

    try:
        return _fetch_player_upcoming_schedule_30d_impl(
            team_name, sport_name, player_name, force_refresh, api_team_id, gender,
            include_deep_history, cache_key, legacy_key, now_ts, country_name=country_name
        )
    finally:
        if is_owner:
            with _CLUB_FETCH_LOCK:
                ev = _IN_FLIGHT_CLUB_EVENTS.pop(cache_key, None)
                if ev:
                    ev.set()


def _fetch_player_upcoming_schedule_30d_impl(
    team_name: str,
    sport_name: str,
    player_name: str,
    force_refresh: bool,
    api_team_id: str,
    gender: str,
    include_deep_history: bool,
    cache_key: tuple,
    legacy_key: tuple,
    now_ts: float,
    country_name: str = None
) -> list:
    now_utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    matches = []

    from backend.core.config import resolve_flashscore_sport_slug
    espn_code = resolve_espn_sport_code(sport_name)
    fs_slug = resolve_flashscore_sport_slug(sport_name)

    def _try_universal_flashscore():
        try:
            from backend.modules.players.services.multi_sport_service import fetch_multi_sport_schedule
            return fetch_multi_sport_schedule(
                player_name=player_name or "",
                team_name=team_name or "",
                sport_name=sport_name or "",
                country_name=country_name,
                gender=gender,
                include_deep_history=include_deep_history,
            )
        except Exception:
            return []

    # Lấy sẵn danh sách đã cache từ Giai đoạn 1 (nếu có) để Giai đoạn 2 KHÔNG BAO GIỜ làm mất trận đã nạp
    _prev_cached_list = []
    for _k_prev in (cache_key, legacy_key):
        if _k_prev in SCHEDULE_30D_CACHE and SCHEDULE_30D_CACHE[_k_prev][1]:
            _prev_cached_list = list(SCHEDULE_30D_CACHE[_k_prev][1])
            break

    if espn_code in ESPN_INDIVIDUAL_SPORT_LEAGUES:
        days_b = 120 if include_deep_history else 14
        indiv_list = fetch_espn_individual_upcoming_30d(player_name or team_name, sport_name, espn_code, days_back=days_b, days_fwd=30)
        if fs_slug is not None:
            fs_list = _try_universal_flashscore()
            seen_sig = {(m.get("date_only_vn"), (m.get("match_name") or "").lower()) for m in indiv_list}
            for fm in fs_list:
                sig = (fm.get("date_only_vn"), (fm.get("match_name") or "").lower())
                if sig not in seen_sig:
                    seen_sig.add(sig)
                    indiv_list.append(fm)
        if _prev_cached_list:
            seen_sig = {(m.get("date_only_vn"), (m.get("match_name") or "").lower()) for m in indiv_list}
            for pm in _prev_cached_list:
                sig = (pm.get("date_only_vn"), (pm.get("match_name") or "").lower())
                if sig not in seen_sig:
                    seen_sig.add(sig)
                    indiv_list.append(pm)
        indiv_list.sort(key=lambda x: str(x.get("match_date_utc") or ""))
        if indiv_list:
            SCHEDULE_30D_CACHE[cache_key] = (now_ts, indiv_list)
            _save_team_sched_cache()
        return indiv_list

    # Universal non-ESPN / Flashscore / WTT multi-sport resolution (works for ALL 27 Flashscore sports & Table Tennis)
    if not espn_code:
        if fs_slug is not None or any(k in str(sport_name or "").lower() for k in ["bóng bàn", "bong ban", "table tennis", "cầu lông", "cau long", "badminton", "bóng chuyền", "bong chuyen", "volleyball"]):
            rv_list = _try_universal_flashscore()
            if _prev_cached_list:
                seen_sig = {(m.get("date_only_vn"), (m.get("match_name") or "").lower()) for m in rv_list}
                for pm in _prev_cached_list:
                    sig = (pm.get("date_only_vn"), (pm.get("match_name") or "").lower())
                    if sig not in seen_sig:
                        seen_sig.add(sig)
                        rv_list.append(pm)
                rv_list.sort(key=lambda x: str(x.get("match_date_utc") or ""))
            if include_deep_history and rv_list:
                _DEEP_NON_ESPN_FETCHED.add(cache_key)
            if rv_list:
                SCHEDULE_30D_CACHE[cache_key] = (now_ts, rv_list)
                _save_team_sched_cache()
            return rv_list

        if _prev_cached_list:
            return _prev_cached_list
        return []
    else:
        team_info = None
        if api_team_id and str(api_team_id).strip().isdigit():
            team_info = get_espn_team_info(team_name, sport_name, api_team_id=api_team_id, gender=gender)
        if not team_info:
            team_info = get_espn_team_info(team_name, sport_name, gender=gender)

    if not team_info:
        if espn_code == "soccer" or sport_name in ["Bóng đá", "soccer", None]:
            fm_matches = fetch_fotmob_team_schedule(team_name, player_name, gender=gender)
            if fm_matches:
                SCHEDULE_30D_CACHE[cache_key] = (now_ts, fm_matches)
                _save_team_sched_cache()
                return fm_matches
        if fs_slug is not None:
            rv_list = _try_universal_flashscore()
            if rv_list:
                SCHEDULE_30D_CACHE[cache_key] = (now_ts, rv_list)
                _save_team_sched_cache()
                return rv_list
        if _prev_cached_list:
            return _prev_cached_list
        return []

    # 1. Tách và giữ lại các trận lịch sử bất biến (> 14 ngày trước hoặc thuộc các năm cũ)
    archived_historical_matches = []
    for k_old in (cache_key, legacy_key):
        if k_old in SCHEDULE_30D_CACHE:
            _, existing_list = SCHEDULE_30D_CACHE[k_old]
            if existing_list:
                archived_historical_matches = [
                    m for m in existing_list 
                    if (m.get("diff_days") is not None and m["diff_days"] < -14) or (m.get("date_only_vn") and m["date_only_vn"] < "2026-10-01")
                ]
                if archived_historical_matches:
                    break

    # Kiểm tra xem đội bóng này đã có sẵn dữ liệu lịch sử năm 2024 và 2025 chưa
    has_archived_2024_2025 = any(m.get("date_only_vn", "") < "2026-01-01" for m in archived_historical_matches)

    sport = team_info.get("sport")
    league = team_info.get("league")
    team_id = team_info.get("id")

    urls = []
    if sport == "soccer":
        # Phase 1: Gọi cả lịch sắp đá (?fixture=true) và lịch đã đá (không ?fixture=true) theo giải chính
        # để không bị mất trận vừa đá xong khi ESPN trả 403 ở /soccer/all/
        urls = [
            f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{team_id}/schedule?fixture=true",
            f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{team_id}/schedule",
        ]
        if league and league != "all":
            urls.insert(0, f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/{team_id}/schedule")
            urls.insert(0, f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/teams/{team_id}/schedule?fixture=true")

        # Phase 2 (include_deep_history=True): Mới truy vấn thêm mùa 2024, 2025, 2026 nếu chưa có trong archive
        if include_deep_history:
            urls.append(f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{team_id}/schedule?season=2026")
            if not has_archived_2024_2025:
                urls.extend([
                    f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{team_id}/schedule?season=2024",
                    f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/teams/{team_id}/schedule?season=2025",
                ])
    else:
        if sport == "baseball":
            urls = [
                f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule?seasontype=2",
                f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule?seasontype=3",
            ]
            if include_deep_history:
                urls.extend([
                    f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule?season=2026&seasontype=2",
                    f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule?season=2026&seasontype=3",
                ])
                if not has_archived_2024_2025:
                    urls.extend([
                        f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule?season=2024&seasontype=2",
                        f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule?season=2025&seasontype=2",
                        f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule?season=2025&seasontype=3",
                    ])
        else:
            urls = [
                f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule",
            ]
            if include_deep_history:
                urls.append(f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule?season=2026")
                if not has_archived_2024_2025:
                    urls.extend([
                        f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule?season=2024",
                        f"https://site.api.espn.com/apis/site/v2/sports/{sport}/{league}/teams/{team_id}/schedule?season=2025",
                    ])

    _espn_headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.9',
    }
    seen_match_keys = set()
    for u in urls:
        try:
            data = None
            for _attempt in range(2):
                try:
                    req = urllib.request.Request(u, headers=_espn_headers)
                    with urllib.request.urlopen(req, timeout=8) as resp:
                        data = json.loads(resp.read().decode())
                    break
                except Exception:
                    if _attempt == 0:
                        time.sleep(0.3)
            if not data:
                continue
            events = data.get("events", [])
            if not events and data.get("team", {}).get("nextEvent"):
                events = data.get("team").get("nextEvent")
            for ev in events:
                if not is_valid_first_team_event(ev, sport):
                    continue
                d_str = ev.get("date")
                if not d_str: continue
                clean_d = d_str.replace("Z", "").replace(".000", "")
                if clean_d.count(":") == 1: clean_d += ":00"
                dt = datetime.datetime.strptime(clean_d[:19], "%Y-%m-%dT%H:%M:%S")
                diff = (dt - now_utc).total_seconds() / 86400.0
                # Giữ lại toàn bộ các trận đấu từ 2024, 2025 đến 2026 (~1100 ngày)
                if -1100 <= diff <= 300:
                    name = ev.get("name") or ""
                    comp_obj = ev.get("competitions", [{}])[0]
                    competitors = comp_obj.get("competitors", [])
                    home = next((c for c in competitors if c.get('homeAway') == 'home'), None)
                    away = next((c for c in competitors if c.get('homeAway') == 'away'), None)
                    home_name = home.get('team', {}).get('displayName', '') if home else ''
                    away_name = away.get('team', {}).get('displayName', '') if away else ''
                    
                    home_aliases = []
                    if home:
                        h_t = home.get('team', {})
                        home_aliases = [h_t.get('displayName', ''), h_t.get('name', ''), h_t.get('shortDisplayName', ''), h_t.get('abbreviation', '')]
                    away_aliases = []
                    if away:
                        a_t = away.get('team', {})
                        away_aliases = [a_t.get('displayName', ''), a_t.get('name', ''), a_t.get('shortDisplayName', ''), a_t.get('abbreviation', '')]
                    
                    is_home = any(is_same_team(team_name, ha) for ha in home_aliases if ha)
                    is_away = any(is_same_team(team_name, aa) for aa in away_aliases if aa)
                    
                    if is_home and away_name:
                        opp_name = f"vs {away_name}"
                    elif is_away and home_name:
                        opp_name = f"@ {home_name}"
                    else:
                        if ' at ' in name:
                            p = name.split(' at ')
                            is_p0 = is_same_team(team_name, p[0])
                            opp_name = f"@ {p[1].strip()}" if is_p0 else f"vs {p[0].strip()}"
                        elif ' vs ' in name:
                            p = name.split(' vs ')
                            is_p0 = is_same_team(team_name, p[0])
                            opp_name = f"vs {p[1].strip()}" if is_p0 else f"@ {p[0].strip()}"
                        else:
                            opp_name = f"vs {name}"

                    # Strict safety check: opponent must NEVER be the player's own team
                    clean_opp = re.sub(r'^(@ |vs |vs\. )', '', opp_name).strip()
                    if is_same_team(team_name, clean_opp):
                        if ' at ' in name:
                            parts = name.split(' at ')
                            other = parts[1].strip() if is_same_team(team_name, parts[0]) else parts[0].strip()
                            opp_name = f"@ {other}" if is_same_team(team_name, parts[0]) else f"vs {other}"
                        elif ' vs ' in name or ' vs. ' in name:
                            delim = ' vs. ' if ' vs. ' in name else ' vs '
                            parts = name.split(delim)
                            other = parts[1].strip() if is_same_team(team_name, parts[0]) else parts[0].strip()
                            opp_name = f"vs {other}" if is_same_team(team_name, parts[0]) else f"@ {other}"

                    dedup_key = (dt.strftime("%Y-%m-%d"), opp_name.lower())
                    if dedup_key not in seen_match_keys:
                        seen_match_keys.add(dedup_key)
                        dt_vn = dt + datetime.timedelta(hours=7)
                        
                        raw_comp = (
                            ev.get("league", {}).get("name") or 
                            comp_obj.get("league", {}).get("description") or 
                            comp_obj.get("league", {}).get("name") or
                            ev.get("season", {}).get("displayName") or 
                            data.get("season", {}).get("displayName") or ""
                        )
                        clean_comp = get_tournament_tag(team_name, sport, opp_name, raw_comp)
                        comp_name = clean_comp or raw_comp or ""
                        round_tag = _extract_espn_round_tag(ev, comp_obj, raw_comp)

                        status_type = comp_obj.get("status", {}).get("type", {})
                        status_state = status_type.get("state", "pre")
                        detail = status_type.get("shortDetail") or status_type.get("detail", "FT")
                        
                        match_result = None
                        if status_state in ["in", "post"] or diff < -0.1:
                            h_sc = _extract_score_str(home)
                            a_sc = _extract_score_str(away)
                            if h_sc != '' and a_sc != '':
                                match_result = f"{home_name} {h_sc} - {a_sc} {away_name} ({detail})"
                            else:
                                match_result = f"Đã kết thúc ({detail})"

                        matches.append({
                            "match_name": opp_name,
                            "raw_match_name": name,
                            "match_date_utc": dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                            "date_vn": dt_vn.strftime("%d/%m %H:%M"),
                            "date_full_vn": dt_vn.strftime("%d/%m/%Y %H:%M"),
                            "date_only_vn": dt_vn.strftime("%Y-%m-%d"),
                            "competition": comp_name,
                            "round_tag": round_tag,
                            "match_state": status_state if status_state in ["in", "post"] else ("post" if diff < -0.1 else "pre"),
                            "match_result": match_result,
                            "is_past": (diff < 0 or status_state == "post"),
                            "event_id": ev.get("id"),
                            "diff_days": diff
                        })
        except Exception:
            continue

    # Bổ sung trận hôm nay/hôm qua từ live_scores_map nếu ESPN schedule endpoint bị 403 bỏ sót trận vừa đá xong
    try:
        from backend.core.services.live_score_service import get_live_scores_map, find_matching_live_score
        ls_map = get_live_scores_map()
        ls_hit = find_matching_live_score(ls_map, team_name)
        if ls_hit and ls_hit.get("event_id"):
            ls_ev = str(ls_hit["event_id"])
            if not any(str(m.get("event_id") or "") == ls_ev for m in matches):
                ls_date_raw = ls_hit.get("match_date") or ""
                ls_dt = None
                if ls_date_raw:
                    try:
                        c_d = str(ls_date_raw).replace("Z", "").replace(".000", "")
                        if c_d.count(":") == 1:
                            c_d += ":00"
                        ls_dt = datetime.datetime.strptime(c_d[:19], "%Y-%m-%dT%H:%M:%S")
                    except Exception:
                        ls_dt = None
                if not ls_dt:
                    ls_dt = now_utc
                ls_dt_vn = ls_dt + datetime.timedelta(hours=7)
                ls_diff = (ls_dt - now_utc).total_seconds() / 86400.0
                ls_opp = ls_hit.get("match_name") or ""
                if not ls_opp and ls_hit.get("home_team") and ls_hit.get("away_team"):
                    if is_same_team(team_name, ls_hit["home_team"]):
                        ls_opp = f"vs {ls_hit['away_team']}"
                    else:
                        ls_opp = f"@ {ls_hit['home_team']}"
                if ls_opp:
                    ls_state = ls_hit.get("state") or ("post" if ls_diff < -0.1 else "pre")
                    matches.append({
                        "match_name": ls_opp,
                        "raw_match_name": f"{ls_hit.get('home_team', '')} vs {ls_hit.get('away_team', '')}".strip(),
                        "match_date_utc": ls_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "date_vn": ls_dt_vn.strftime("%d/%m %H:%M"),
                        "date_full_vn": ls_dt_vn.strftime("%d/%m/%Y %H:%M"),
                        "date_only_vn": ls_dt_vn.strftime("%Y-%m-%d"),
                        "competition": get_tournament_tag(team_name, sport, ls_opp, ls_hit.get("competition", "")) or ls_hit.get("competition", ""),
                        "round_tag": "",
                        "match_state": ls_state,
                        "match_result": ls_hit.get("match_result"),
                        "is_past": (ls_state == "post" or ls_diff < -0.1),
                        "event_id": ls_ev,
                        "diff_days": ls_diff,
                    })
    except Exception:
        pass

    # Bổ sung lịch giải quốc nội (Frauen-Bundesliga, WE League, WK League...) từ Flashscore cho Bóng đá nữ
    is_women_soccer = (
        (sport == "soccer" or sport_name in ["Bóng đá", "soccer", None])
        and (
            (gender or "Men").lower() == "women"
            or any(w in (team_name or "").lower() for w in ["(nữ)", "(women)", "(w)", "women", "frauen", "ladies"])
        )
    )
    if is_women_soccer:
        try:
            from backend.modules.players.services.multi_sport_service import fetch_women_soccer_flashscore_schedule
            fs_w_matches = fetch_women_soccer_flashscore_schedule(team_name, player_name=player_name or "")
            existing_w_dates = {m.get("date_only_vn") for m in matches if m.get("date_only_vn")}
            for fm in fs_w_matches:
                if fm.get("date_only_vn") and fm["date_only_vn"] not in existing_w_dates:
                    existing_w_dates.add(fm["date_only_vn"])
                    matches.append(fm)
        except Exception:
            pass

    if not matches and (sport == "soccer" or sport_name in ["Bóng đá", "soccer", None]):
        fm_matches = fetch_fotmob_team_schedule(team_name, player_name, gender=gender)
        if fm_matches:
            SCHEDULE_30D_CACHE[cache_key] = (now_ts, fm_matches)
            _save_team_sched_cache()
            return fm_matches

    # Hợp nhất dữ liệu lịch sử bất biến đã lưu với các trận mới được cào về
    all_final_matches = list(archived_historical_matches)
    seen_match_ids = {m.get("event_id") for m in all_final_matches if m.get("event_id")}
    seen_match_dates = {(m.get("date_only_vn"), m.get("match_name")) for m in all_final_matches}

    for m in matches:
        ev = m.get("event_id")
        dn = (m.get("date_only_vn"), m.get("match_name"))
        if (ev and ev in seen_match_ids) or (dn in seen_match_dates):
            continue
        if ev: seen_match_ids.add(ev)
        seen_match_dates.add(dn)
        all_final_matches.append(m)

    # Bảo vệ chống mất trận Giai đoạn 1 khi Giai đoạn 2 bị ESPN 403/timeout ở URL mùa hiện tại:
    # Nếu dữ liệu mới cào không có trận gần đây/sắp tới (diff_days >= -14) trong khi cache trước đó có, giữ nguyên lại!
    if _prev_cached_list:
        has_fresh_recent = any((m.get("diff_days") is not None and m["diff_days"] >= -14) for m in matches)
        if not has_fresh_recent:
            for pm in _prev_cached_list:
                ev = pm.get("event_id")
                dn = (pm.get("date_only_vn"), pm.get("match_name"))
                if (ev and ev in seen_match_ids) or (dn in seen_match_dates):
                    continue
                if ev: seen_match_ids.add(ev)
                seen_match_dates.add(dn)
                all_final_matches.append(pm)
        elif is_women_soccer:
            # Giữ lại các trận Flashscore giải nữ nếu lần cào Giai đoạn 2 bị timeout
            for pm in _prev_cached_list:
                if str(pm.get("event_id") or "").startswith("fs_"):
                    ev = pm.get("event_id")
                    dn = (pm.get("date_only_vn"), pm.get("match_name"))
                    if (ev and ev in seen_match_ids) or (dn in seen_match_dates):
                        continue
                    if ev: seen_match_ids.add(ev)
                    seen_match_dates.add(dn)
                    all_final_matches.append(pm)

    all_final_matches.sort(key=lambda x: x["match_date_utc"])
    if all_final_matches:
        SCHEDULE_30D_CACHE[cache_key] = (now_ts, all_final_matches)
        _save_team_sched_cache()
    else:
        SCHEDULE_30D_CACHE.pop(cache_key, None)
    return all_final_matches

INJURY_KEYWORDS = [
    # Tiếng Việt
    "chấn thương", "nghỉ thi đấu", "vắng mặt", "phẫu thuật", "rách cơ", "đau cơ", "quá tải cơ", "gãy xương", "bong gân", "dây chằng", "đầu gối", "mắt cá",
    # English (handled with word boundaries \b)
    "injury", "injured", "out with", "miss out", "sidelined", "surgery", "sprain", "torn", "acl", "hamstring", "concussion", "fracture", "illness", "calf strain", "knee soreness", "ankle", "groin",
    # Tiếng Hàn (Korean)
    "부상", "결장", "수술", "십자인대", "골절", "근육 과부하", "통증", "이탈",
    # Tiếng Nhật (Japanese)
    "怪我", "負傷", "離脱", "欠場", "手術", "靭帯", "肉離れ", "骨折", "休養"
]

FALSE_INJURY_PHRASES = [
    "not surgery", "no surgery", "offseason rest", "off-season rest", "avoids injury", 
    "avoid injury", "past injury", "healed", "cleared", "injury scare cleared", 
    "không phải phẫu thuật", "tránh chấn thương", "nghỉ ngơi sau mùa", "hết mùa giải"
]

def matches_injury_kw(kw: str, text: str) -> bool:
    if not kw or not text: return False
    if re.match(r'^[a-zA-Z0-9\s\-]+$', kw):
        return bool(re.search(r'\b' + re.escape(kw) + r'\b', text, re.IGNORECASE))
    return kw in text

LEAGUE_INJURIES_CACHE = {}

def fetch_league_injuries(sport_name: str) -> list:
    espn_sport = {"Bóng đá": "soccer", "Bóng rổ": "basketball", "Bóng chày": "baseball"}.get(sport_name, (sport_name or "").lower())
    if espn_sport not in ["basketball", "baseball"]:
        return []

    league = "nba" if espn_sport == "basketball" else "mlb"
    cache_key = f"{espn_sport}_{league}"
    now_ts = datetime.datetime.now().timestamp()
    if cache_key in LEAGUE_INJURIES_CACHE:
        cached_ts, cached_data = LEAGUE_INJURIES_CACHE[cache_key]
        if now_ts - cached_ts < 3600:
            return cached_data

    url = f"https://site.api.espn.com/apis/site/v2/sports/{espn_sport}/{league}/injuries"
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode())
            inj_list = data.get("injuries", [])
            LEAGUE_INJURIES_CACHE[cache_key] = (now_ts, inj_list)
            return inj_list
    except Exception:
        return []

def get_player_official_injury(player_name: str, sport_name: str) -> dict:
    inj_teams = fetch_league_injuries(sport_name)
    p_parts = [p.lower() for p in (player_name or "").split() if len(p) >= 2]
    if not p_parts:
        return None

    for team_item in inj_teams:
        for inj in team_item.get("injuries", []):
            ath_name = inj.get("athlete", {}).get("displayName", "").lower()
            if any(part in ath_name for part in p_parts):
                status_raw = str(inj.get("status") or inj.get("type", {}).get("description") or "Out")
                details = inj.get("details", {}) or {}
                inj_type = details.get("type") or ""
                inj_detail = details.get("detail") or ""
                return_date = details.get("returnDate") or ""
                side = details.get("side") or ""
                
                status_upper = status_raw.upper().replace("-", " ")
                if "QUESTIONABLE" in status_upper:
                    tag_label = "Questionable"
                    severity = "Chấn thương nhẹ (~50% cơ hội thi đấu)"
                elif "PROBABLE" in status_upper:
                    tag_label = "Probable"
                    severity = "Khả năng cao ra sân (~75% cơ hội thi đấu)"
                elif "DOUBTFUL" in status_upper:
                    tag_label = "Doubtful"
                    severity = "Khó ra sân (~25% cơ hội thi đấu)"
                elif "10 DAY" in status_upper or "IL10" in status_upper:
                    tag_label = "10-Day IL"
                    severity = "Danh sách chấn thương 10 ngày (IL10)"
                elif "15 DAY" in status_upper or "IL15" in status_upper:
                    tag_label = "15-Day IL"
                    severity = "Danh sách chấn thương 15 ngày (IL15)"
                elif "60 DAY" in status_upper or "IL60" in status_upper:
                    tag_label = "60-Day IL"
                    severity = "Chấn thương nặng / Nghỉ dài hạn (IL60)"
                elif "OFS" in status_upper or "SEASON" in status_upper:
                    tag_label = "Out For Season"
                    severity = "Chấn thương nặng (Nghỉ hết mùa giải)"
                elif "DAY TO DAY" in status_upper:
                    tag_label = "Day-To-Day"
                    severity = "Chấn thương nhẹ (Theo dõi hàng ngày)"
                else:
                    tag_label = "Chấn thương (Out)"
                    severity = "Chấn thương (Nghỉ thi đấu)"

                desc_parts = []
                if side: desc_parts.append(f"bên {side.lower()}")
                if inj_type: desc_parts.append(inj_type)
                if inj_detail: desc_parts.append(f"({inj_detail})")
                injury_desc = " ".join(desc_parts) if desc_parts else "Chấn thương thể lực"

                tip = f"Chấn thương: {injury_desc} | Trạng thái: {severity}"
                if return_date:
                    tip += f" | Dự kiến trở lại: {return_date}"

                return {
                    "has_injury": True,
                    "tag_label": tag_label,
                    "tooltip": tip,
                    "formatted_tag": f"{tag_label}::{tip}",
                    "status": status_raw,
                    "severity": severity,
                    "injury_desc": injury_desc,
                    "injury_type": inj_type,
                    "injury_detail": inj_detail,
                    "side": side,
                    "return_date": return_date,
                    "is_severe": any(k in status_upper for k in ["SEASON", "60", "OUT", "IL"])
                }
    return None

SUSPENSION_KEYWORDS = [
    "treo giò", "thẻ đỏ", "cấm thi đấu", "suspension", "suspended", "banned", "red card", "징계", "출장정지", "退場", "出場停止"
]

REST_KEYWORDS = [
    "xoay tua", "nghỉ ngơi", "được cho nghỉ", "rotation", "rested", "rest", "휴식", "로테이션", "休養", "温存"
]

def get_player_recent_news_titles(player_name: str) -> list:
    try:
        from backend.core.db.session import SessionLocal
        from backend.core.db.models import Player, PlayerNews
        db = SessionLocal()
        try:
            p = db.query(Player).filter(Player.name.ilike(f"%{player_name}%")).first()
            if p:
                news = db.query(PlayerNews).filter(PlayerNews.player_id == p.id).order_by(PlayerNews.published_at.desc()).limit(25).all()
                return [n.title for n in news]
        finally:
            db.close()
    except Exception:
        pass
    return []

def detect_player_absence_reason(player_name: str, news_titles: list = None, summary_injuries: list = None, ath_reason: str = None) -> str:
    if ath_reason:
        ar_low = ath_reason.lower()
        if any(matches_injury_kw(kw, ar_low) for kw in ["injury", "sprain", "strain", "soreness", "knee", "calf", "ankle", "back", "illness", "surgery", "out", "concussion"]):
            return 'injury'
        if "decision" in ar_low or "dnp-cd" in ar_low:
            return 'decision'

    p_parts = [p.lower() for p in (player_name or "").split() if len(p) >= 2]

    if summary_injuries is not None:
        for team_inj in summary_injuries:
            for inj_item in team_inj.get("injuries", []):
                ath_name = inj_item.get("athlete", {}).get("displayName", "").lower()
                if any(part in ath_name for part in p_parts):
                    return 'injury'
        return 'bench'

    if not news_titles:
        news_titles = get_player_recent_news_titles(player_name)

    if news_titles:
        for t in news_titles:
            t_low = t.lower()
            if any(fp in t_low for fp in FALSE_INJURY_PHRASES):
                continue
            if any(matches_injury_kw(kw, t_low) for kw in SUSPENSION_KEYWORDS):
                return 'suspension'
            if any(matches_injury_kw(kw, t_low) for kw in INJURY_KEYWORDS):
                return 'injury'
            if any(matches_injury_kw(kw, t_low) for kw in REST_KEYWORDS):
                return 'rest'

    return 'unknown'

ESPN_SUMMARY_CACHE = {}

def fetch_espn_summary(url: str, event_id: str, fallback_leagues: list = None) -> dict:
    import time
    ev_str = str(event_id)
    if ev_str in ESPN_SUMMARY_CACHE:
        return ESPN_SUMMARY_CACHE[ev_str]
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'en-US,en;q=0.9',
    }
    urls_to_try = [url]
    if "/soccer/all/summary" in url:
        extra_lgs = list(fallback_leagues or []) + [
            "eng.1", "eng.2", "esp.1", "ger.1", "ita.1", "fra.1",
            "ned.1", "por.1", "sco.1", "tur.1",
            "uefa.champions", "uefa.europa", "uefa.wchampions",
            "eng.league_cup", "eng.fa", "esp.copa_del_rey", "ned.cup"
        ]
        seen_u = {url}
        for lg in extra_lgs:
            if not lg or lg == "all":
                continue
            cand_u = url.replace("/soccer/all/summary", f"/soccer/{lg}/summary")
            if cand_u not in seen_u:
                seen_u.add(cand_u)
                urls_to_try.append(cand_u)

    try:
        import httpx
    except ImportError:
        httpx = None

    for try_u in urls_to_try:
        for _attempt in range(2):
            try:
                data = None
                if httpx is not None:
                    r = httpx.get(try_u, headers=headers, timeout=8)
                    if r.status_code == 200:
                        data = r.json()
                    elif r.status_code == 403:
                        if _attempt == 0:
                            time.sleep(0.25)
                            continue
                        break
                else:
                    req = urllib.request.Request(try_u, headers=headers)
                    with urllib.request.urlopen(req, timeout=6) as resp:
                        data = json.loads(resp.read().decode())
                if data and ("boxscore" in data or "rosters" in data):
                    ESPN_SUMMARY_CACHE[ev_str] = data
                    return data
                break
            except Exception:
                if _attempt == 0:
                    time.sleep(0.25)
    return {}

CACHE_FILE = os.path.join(os.path.dirname(__file__), "match_stats_cache.json")
MATCH_STATS_CACHE = {}

if os.path.exists(CACHE_FILE):
    try:
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            MATCH_STATS_CACHE = json.load(f)
    except Exception:
        MATCH_STATS_CACHE = {}

def _save_match_stats_cache():
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(MATCH_STATS_CACHE, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def fetch_player_match_stats(player_name: str, sport_name: str, team_name: str, event_id: str = None, match_state: str = "pre", news_titles: list = None, match_date_utc: str = None, match_name: str = None) -> dict:
    if event_id:
        ev_s = str(event_id)
        try:
            if ev_s.startswith("milb_"):
                from backend.modules.players.services.mlb_milb_service import get_milb_match_stats
                ml_stats = get_milb_match_stats(ev_s, player_name=player_name)
                if ml_stats:
                    return dict(ml_stats)
            elif ev_s.startswith(("ijf_", "fie_")):
                from backend.modules.players.services.combat_sports_service import get_combat_match_stats
                cb_stats = get_combat_match_stats(ev_s, player_name=player_name)
                if cb_stats:
                    return dict(cb_stats)
            from backend.modules.players.services.multi_sport_service import get_multi_sport_match_stats
            ms_stats = get_multi_sport_match_stats(ev_s, player_name=player_name)
            if ms_stats:
                return dict(ms_stats)
        except Exception:
            pass

    cache_key = f"{player_name}_{event_id}_{match_state}" if event_id else None
    if cache_key and cache_key in MATCH_STATS_CACHE:
        cached_entry = MATCH_STATS_CACHE[cache_key]
        # Only use cache if it already has detailed_stats or player didn't play
        if cached_entry and ("detailed_stats" in cached_entry or not cached_entry.get("has_played")):
            return cached_entry

    res = _fetch_player_match_stats_impl(
        player_name, sport_name, team_name, event_id, match_state, news_titles,
        match_date_utc=match_date_utc, match_name=match_name
    )
    if cache_key:
        if match_state == "post":
            MATCH_STATS_CACHE[cache_key] = res
            _save_match_stats_cache()
        elif match_state == "in":
            MATCH_STATS_CACHE[cache_key] = res
    return res

def _fetch_fotmob_match_summary(player_name: str, team_name: str, event_id: str, match_state: str = "post", news_titles: list = None) -> dict:
    try:
        from backend.core.services.fotmob_service import get_fotmob_player, HEADERS
        match_id = str(event_id).replace("fm_", "").strip()
        url = f"https://www.fotmob.com/api/data/matchDetails?matchId={match_id}"
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode())

        teams = data.get("header", {}).get("teams", [])
        h_t = teams[0] if len(teams) > 0 else {}
        a_t = teams[1] if len(teams) > 1 else {}
        h_name = h_t.get("name", "")
        a_name = a_t.get("name", "")
        h_score = h_t.get("score")
        a_score = a_t.get("score")
        formatted_result = f"{h_name} {h_score} - {a_score} {a_name} (FT)" if (h_score is not None and a_score is not None) else None

        player_info = get_fotmob_player(player_name, team_name)
        p_id = str(player_info.get("id")) if player_info else None

        norm_p = normalize_player_name(player_name)
        lineup = data.get("content", {}).get("lineup", {})
        matched_in_lineup = None
        is_starter = False
        is_subbed = False
        is_bench = False

        for side in ["homeTeam", "awayTeam"]:
            team_lineup = lineup.get(side, {})
            for p in team_lineup.get("starters", []):
                if (p_id and str(p.get("id")) == p_id) or normalize_player_name(p.get("name", "")) == norm_p:
                    matched_in_lineup = p
                    is_starter = True
                    break
            if matched_in_lineup: break
            for p in team_lineup.get("subs", []):
                if (p_id and str(p.get("id")) == p_id) or normalize_player_name(p.get("name", "")) == norm_p:
                    matched_in_lineup = p
                    if p.get("timeSubbedIn") or p.get("minutesPlayed", 0) > 0:
                        is_subbed = True
                    else:
                        is_bench = True
                    break
            if matched_in_lineup: break

        player_stats_map = data.get("content", {}).get("playerStats", {})
        p_stat_obj = None
        if p_id and p_id in player_stats_map:
            p_stat_obj = player_stats_map[p_id]
        elif matched_in_lineup and str(matched_in_lineup.get("id")) in player_stats_map:
            p_stat_obj = player_stats_map[str(matched_in_lineup.get("id"))]

        stats_dict = {}
        if p_stat_obj:
            for grp in p_stat_obj.get("stats", []):
                for k, v in grp.get("stats", {}).items():
                    stats_dict[k] = v.get("stat", {})

        raw_rating = stats_dict.get("FotMob rating", {}).get("value")
        rating = round(float(raw_rating), 1) if raw_rating is not None else None
        minutes_played = stats_dict.get("Minutes played", {}).get("value") or (90 if is_starter else (25 if is_subbed else 0))
        goals = int(stats_dict.get("Goals", {}).get("value", 0) or 0)
        assists = int(stats_dict.get("Assists", {}).get("value", 0) or 0)
        chances_created = int(stats_dict.get("Chances created", {}).get("value", 0) or 0)
        total_shots = int(stats_dict.get("Total shots", {}).get("value", 0) or 0)

        has_played = is_starter or is_subbed or (minutes_played and minutes_played > 0) or (rating is not None)

        if not has_played:
            if is_bench:
                tag_name = "Dự bị (Không vào sân)"
            else:
                reason = detect_player_absence_reason(player_name, news_titles=news_titles)
                if reason == 'injury':
                    tag_name = "Không đăng ký (Chấn thương)"
                elif reason == 'rest':
                    tag_name = "Không đăng ký (Xoay tua / Nghỉ ngơi)"
                else:
                    tag_name = "Không đăng ký thi đấu"
            return {"stats_text": "", "rating": None, "tags": [tag_name], "has_played": False, "match_result": formatted_result}

        tags = []
        if match_state == "in":
            tags.append("Đang thi đấu")
        if is_starter:
            tags.append("Đá chính")
        elif is_subbed:
            tags.append("Vào sân")
        if minutes_played and minutes_played > 0:
            tags.append(f"{minutes_played} phút")

        if goals == 1: tags.append("1 bàn")
        elif goals == 2: tags.append("Cú đúp")
        elif goals >= 3: tags.append("Hattrick")

        if assists == 1: tags.append("1 kiến tạo")
        elif assists >= 2: tags.append(f"{assists} kiến tạo")

        if chances_created >= 4:
            tags.append(f"Tạo cơ hội nhiều nhất trận ({chances_created} lần)")
        elif chances_created >= 2:
            tags.append(f"{chances_created} tạo cơ hội")

        summary_parts = []
        if chances_created > 0: summary_parts.append(f"{chances_created} tạo cơ hội")
        if total_shots > 0: summary_parts.append(f"{total_shots} sút")
        if goals > 0: summary_parts.insert(0, f"{goals} bàn")
        if assists > 0: summary_parts.insert(1, f"{assists} kiến tạo")
        st_text = ", ".join(summary_parts)

        detailed_stats = {
            "source": "FotMob",
            "fotmob_rating": rating,
            "rating": rating,
            "summary": st_text,
            "minutes_played": minutes_played,
            "goals": goals,
            "assists": assists,
            "fun_facts": [t for t in tags if "Tạo cơ hội" in t or "bàn" in t]
        }
        stats_storage = json.dumps({"summary": st_text, "details": detailed_stats}, ensure_ascii=False)

        return {
            "stats_text": stats_storage,
            "rating": rating,
            "tags": tags,
            "has_played": True,
            "detailed_stats": detailed_stats,
            "match_result": formatted_result
        }
    except Exception:
        return None

def _fetch_player_match_stats_impl(player_name: str, sport_name: str, team_name: str, event_id: str = None, match_state: str = "pre", news_titles: list = None, match_date_utc: str = None, match_name: str = None) -> dict:
    if event_id:
        try:
            from backend.modules.players.services.multi_sport_service import get_multi_sport_match_stats
            ms_stats = get_multi_sport_match_stats(str(event_id), player_name=player_name)
            if ms_stats:
                return dict(ms_stats)
        except Exception:
            pass

    espn_sport = resolve_espn_sport_code(sport_name) or (sport_name or "").lower()

    norm_target = normalize_player_name(player_name)
    target_tokens = [t for t in norm_target.split() if len(t) >= 2]
    target_last_name = target_tokens[-1] if target_tokens else norm_target
    p_parts = [p.lower() for p in (player_name or "").split() if len(p) >= 2]

    # Bổ sung tên bản địa (tiếng Nhật / tiếng Hàn...) vào p_parts để nhận diện tin tức
    try:
        from backend.modules.players.services.news_service import PLAYER_NATIVE_NAMES
        p_name_low = (player_name or "").strip().lower()
        if p_name_low in PLAYER_NATIVE_NAMES:
            for nn in PLAYER_NATIVE_NAMES[p_name_low]:
                if nn.lower() not in p_parts:
                    p_parts.append(nn.lower())
    except Exception:
        pass

    def _matches_athlete(ath_display_name: str) -> bool:
        if not ath_display_name:
            return False
        norm_ath = normalize_player_name(ath_display_name)
        if norm_ath == norm_target:
            return True
        ath_tokens = set(norm_ath.split())
        if target_last_name in ath_tokens:
            if len(target_tokens) > 1:
                other_tokens = target_tokens[:-1]
                first_initial = other_tokens[0][0]
                if any(t in ath_tokens for t in other_tokens) or any(t.startswith(first_initial) for t in ath_tokens):
                    return True
                if any(t.startswith(other_tokens[0]) or other_tokens[0].startswith(t) for t in ath_tokens):
                    return True
            else:
                return True
        return False

    # Pre-match injury check: strictly check official league injuries first
    if match_state == "pre":
        off_inj = get_player_official_injury(player_name, sport_name)
        if off_inj:
            return {"stats_text": "", "rating": None, "tags": [off_inj["formatted_tag"]], "has_played": False}
        return {"stats_text": "", "rating": None, "tags": [], "has_played": False}

    official_header_res = None
    if event_id and match_state in ["post", "in"]:
        try:
            ev_id_str = str(event_id)
            is_nt_event = ev_id_str.startswith("espn_nt_")
            clean_ev_id = ev_id_str[len("espn_nt_"):] if is_nt_event else ev_id_str

            # 0. RACKET / VOLLEYBALL REAL SOURCES (WTT Official API & Flashscore)
            if ev_id_str.startswith(("wtt_", "fs_")):
                rv_stats = None
                try:
                    from backend.modules.players.services.multi_sport_service import get_multi_sport_match_stats
                    rv_stats = get_multi_sport_match_stats(ev_id_str, player_name=player_name)
                except Exception:
                    pass
                if not rv_stats:
                    # Fallback to cached schedule item ONLY for this specific player (avoid opponent perspective collision)
                    p_low_key = (player_name or "").strip().lower()
                    for _ck, (_cts, _clist) in list(SCHEDULE_30D_CACHE.items()):
                        if p_low_key and p_low_key not in str(_ck).lower():
                            continue
                        if isinstance(_clist, list):
                            for _it in _clist:
                                if str(_it.get("event_id") or "") == ev_id_str and (_it.get("player_stats") or _it.get("match_result")):
                                    rv_stats = {
                                        "stats_text": _it.get("player_stats") or "",
                                        "rating": _it.get("rating"),
                                        "tags": list(_it.get("tags") or []),
                                        "has_played": bool(_it.get("has_played")),
                                        "match_result": _it.get("match_result"),
                                    }
                                    break
                        if rv_stats:
                            break
                if rv_stats:
                    m_res = str(rv_stats.get("match_result") or "")
                    if re.search(r'\b(wo|w/o|walkover|retired|ret\.)\b', m_res, re.I):
                        return {"stats_text": rv_stats.get("stats_text") or m_res, "rating": None, "tags": ["Bỏ cuộc / Walkover (WO)"], "has_played": False, "match_result": m_res}
                    if match_state == "post" and m_res and not re.search(r'(cancelled|postponed|abandoned|hủy|hoãn)', m_res, re.I):
                        rv_stats = dict(rv_stats)
                        rv_stats["has_played"] = True
                        rv_stats["tags"] = [t for t in (rv_stats.get("tags") or []) if "không thi đấu" not in str(t).lower()]
                    return rv_stats

            # 1. SOCCER SUMMARY
            if espn_sport == "soccer":
                if ev_id_str.startswith("fm_"):
                    fm_res = _fetch_fotmob_match_summary(player_name, team_name, ev_id_str, match_state, news_titles)
                    if fm_res:
                        return fm_res

                t_info_sum = get_espn_team_info(team_name, sport_name) if team_name else None
                pref_lg = (t_info_sum or {}).get("league")
                if pref_lg and pref_lg != "all":
                    sum_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{pref_lg}/summary?event={clean_ev_id}"
                    data = fetch_espn_summary(sum_url, clean_ev_id)
                    if not data:
                        data = fetch_espn_summary(f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/summary?event={clean_ev_id}", clean_ev_id, fallback_leagues=[pref_lg])
                else:
                    sum_url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/all/summary?event={clean_ev_id}"
                    data = fetch_espn_summary(sum_url, clean_ev_id)
                
                try:
                    comp_hdr = data.get('header', {}).get('competitions', [{}])[0]
                    cmps = comp_hdr.get('competitors', [])
                    h_c = next((c for c in cmps if c.get('homeAway') == 'home'), None)
                    a_c = next((c for c in cmps if c.get('homeAway') == 'away'), None)
                    if h_c and a_c:
                        h_nm = h_c.get('team', {}).get('displayName', '')
                        a_nm = a_c.get('team', {}).get('displayName', '')
                        h_sc = _extract_score_str(h_c)
                        a_sc = _extract_score_str(a_c)
                        det = comp_hdr.get('status', {}).get('type', {}).get('shortDetail') or comp_hdr.get('status', {}).get('type', {}).get('detail') or 'FT'
                        if h_sc != '' and a_sc != '':
                            official_header_res = f"{h_nm} {h_sc} - {a_sc} {a_nm} ({det})"
                except Exception:
                    pass

                matched_p = None
                matched_team_name = ""
                is_starter = False
                is_bench = False
                for r in data.get('rosters', []):
                    for p in r.get('roster', []):
                        ath_name = p.get('athlete', {}).get('displayName', '')
                        if _matches_athlete(ath_name):
                            matched_p = p
                            matched_team_name = r.get('team', {}).get('displayName', '')
                            if p.get('starter', False):
                                is_starter = True
                            else:
                                is_bench = True
                            break
                    if not matched_p:
                        for p in r.get('substitutes', []):
                            ath_name = p.get('athlete', {}).get('displayName', '')
                            if _matches_athlete(ath_name):
                                matched_p = p
                                matched_team_name = r.get('team', {}).get('displayName', '')
                                is_bench = True
                                break
                    if matched_p: break
                
                if matched_p:
                    starter = matched_p.get('starter', False) or is_starter
                    subbed = matched_p.get('subbedIn', False)
                    st_map = {}
                    for s in matched_p.get('stats', []):
                        k = s.get('name') or s.get('abbreviation')
                        if k: st_map[k] = s.get('displayValue', '0')
                    
                    apps = int(float(st_map.get('appearances', 0) or 0))
                    played = starter or subbed or (apps > 0)
                    
                    if not played:
                        reason = detect_player_absence_reason(player_name, news_titles=news_titles)
                        if reason == 'injury':
                            tag_name = "Dự bị (Chấn thương nhẹ / Đau cơ)"
                        elif reason == 'rest':
                            tag_name = "Dự bị (Nghỉ ngơi)"
                        elif match_state == "in":
                            tag_name = "Dự bị (Sẵn sàng)"
                        else:
                            tag_name = "Dự bị (Không vào sân)"
                        return {"stats_text": "", "rating": None, "tags": [tag_name], "has_played": False, "match_result": official_header_res}
                    
                    g = int(float(st_map.get('totalGoals', 0) or st_map.get('G', 0) or 0))
                    a = int(float(st_map.get('goalAssists', 0) or 0))
                    shots = int(float(st_map.get('shotsOnTarget', 0) or st_map.get('totalShots', 0) or 0))
                    yellow = int(float(st_map.get('yellowCards', 0) or 0))
                    red = int(float(st_map.get('redCards', 0) or 0))
                    saves = int(float(st_map.get('saves', 0) or 0))
                    goals_conceded = int(float(st_map.get('goalsConceded', 0) or 0))
                    clean_sheet = int(float(st_map.get('cleanSheets', 0) or 0)) if ('cleanSheets' in st_map) else (1 if (apps > 0 and goals_conceded == 0 and 'goalsConceded' in st_map) else 0)

                    tags = []
                    if match_state == "in":
                        tags.append("Đang thi đấu")
                    if starter: tags.append("Đá chính")
                    elif subbed: tags.append("Vào sân")

                    # Calculate minutes played for soccer
                    minutes_played = None
                    for min_key in ['minutesPlayed', 'minutes', 'MIN']:
                        if min_key in st_map and st_map[min_key]:
                            try:
                                m_val = int(float(st_map[min_key]))
                                if m_val > 0:
                                    minutes_played = m_val
                                    break
                            except Exception:
                                pass

                    if minutes_played is None:
                        plays = matched_p.get('plays') or []
                        sub_events = []
                        red_event = None
                        for pl in plays:
                            clk_str = pl.get('clock', {}).get('displayValue', '')
                            clk_m = None
                            if clk_str:
                                m_match = re.search(r'(\d+)', clk_str)
                                if m_match:
                                    clk_m = int(m_match.group(1))
                            if pl.get('substitution') and clk_m is not None:
                                sub_events.append(clk_m)
                            if pl.get('redCard') and clk_m is not None:
                                red_event = clk_m

                        if starter:
                            if matched_p.get('subbedOut'):
                                minutes_played = min(sub_events) if sub_events else 60
                            elif red_event:
                                minutes_played = red_event
                            else:
                                minutes_played = 90
                        elif subbed:
                            if sub_events:
                                in_min = min(sub_events)
                                out_min = max(sub_events) if (len(sub_events) > 1 and matched_p.get('subbedOut')) else 90
                                minutes_played = max(1, out_min - in_min)
                            else:
                                minutes_played = 25
                        elif apps > 0:
                            minutes_played = 90

                    if minutes_played and minutes_played > 0:
                        tags.append(f"{minutes_played} phút")
                    
                    ath_obj = matched_p.get('athlete', {})
                    pos_obj = matched_p.get('position') or ath_obj.get('position') or {}
                    pos_abbr = str(pos_obj.get('abbreviation') or '').upper()
                    pos_name = str(pos_obj.get('name') or pos_obj.get('displayName') or '').lower()
                    formation_place = matched_p.get('formationPlace')
                    try:
                        formation_place = int(formation_place)
                    except (TypeError, ValueError):
                        formation_place = None

                    is_gk = (
                        (pos_abbr in ['G', 'GK']) or
                        ('goalkeeper' in pos_name) or
                        ('thủ môn' in pos_name) or
                        (pos_name == 'keeper') or
                        (formation_place == 1) or
                        (saves >= 1 and g == 0 and a == 0 and shots == 0)
                    )
                    if is_gk:
                        if saves >= 5: tags.append(f"{saves} pha cứu thua xuất sắc")
                        if clean_sheet > 0 or (goals_conceded == 0 and apps > 0): tags.append("Sạch lưới")
                    else:
                        if g == 1: tags.append("1 bàn")
                        elif g == 2: tags.append("Cú đúp")
                        elif g >= 3: tags.append("Hattrick")
                        
                        if a == 1: tags.append("1 kiến tạo")
                        elif a >= 2: tags.append(f"{a} kiến tạo")
                        
                    if yellow > 0: tags.append("1 thẻ vàng")
                    if red > 0: tags.append("Thẻ đỏ")

                    # Điểm số & chỉ số bóng đá chính thức tính trực tiếp từ ESPN Boxscore
                    # (FotMob đã đóng API nội bộ bằng HTTP 401; giữ biến None để dùng công thức ESPN chuẩn)
                    fotmob_stats = None

                    if fotmob_stats and fotmob_stats.get("rating"):
                        rating = fotmob_stats["rating"]
                        if fotmob_stats.get("fun_facts"):
                            for ff in fotmob_stats["fun_facts"]:
                                if ff not in tags:
                                    tags.append(ff)
                        # MVP chỉ được gán khi chính API FotMob xác nhận cầu thủ là Player of the Match
                        if fotmob_stats.get("is_player_of_the_match"):
                            if "Cầu thủ xuất sắc nhất (MVP)" not in tags:
                                tags.append("Cầu thủ xuất sắc nhất (MVP)")
                    else:
                        # Trích xuất kết quả chung cuộc của đội để tính điểm đóng góp (Team Result Factor)
                        our_score = None
                        opp_score = None
                        try:
                            comp_hdr0 = data.get('header', {}).get('competitions', [{}])[0]
                            ref_team = (matched_team_name or team_name or "").lower()
                            for c in comp_hdr0.get('competitors', []):
                                t_disp = c.get('team', {}).get('displayName', '').lower()
                                sc_val = c.get('score')
                                try:
                                    sc_int = int(sc_val)
                                except (TypeError, ValueError):
                                    continue
                                if ref_team and (ref_team in t_disp or t_disp in ref_team):
                                    our_score = sc_int
                                else:
                                    opp_score = sc_int
                        except Exception:
                            pass

                        team_factor = 0.0
                        clean_sheet_bonus = 0.0
                        if our_score is not None and opp_score is not None:
                            if our_score > opp_score:
                                team_factor = 0.3
                                if our_score - opp_score >= 3:
                                    team_factor += 0.2  # Thắng cách biệt lớn
                            elif our_score < opp_score:
                                team_factor = -0.3
                                if opp_score - our_score >= 3:
                                    team_factor -= 0.2  # Thua đậm
                            if opp_score == 0:
                                clean_sheet_bonus = 0.4

                        if is_gk:
                            # Chấm điểm chuẩn cho Thủ môn khi không có FotMob:
                            # Cơ sở: 6.5
                            # Cứu thua: +0.3 điểm/pha (>= 5 pha thưởng thêm +0.4)
                            # Giữ sạch lưới: thưởng +0.6
                            # Bàn thua: trừ 0.2 nếu lọt lưới từ 2 bàn trở lên
                            rating = 6.5 + team_factor + (0.3 * saves)
                            if saves >= 5:
                                rating += 0.4
                            if clean_sheet > 0 or (goals_conceded == 0 and apps > 0) or clean_sheet_bonus > 0:
                                rating += 0.6
                            elif goals_conceded >= 2:
                                rating -= 0.2 * (goals_conceded - 1)
                            rating -= (0.5 * yellow) + (1.5 * red)
                        else:
                            # Cầu thủ tuyến trên: Hậu vệ, Tiền vệ, Tiền đạo
                            pos_low = (pos_name or "").lower()
                            is_df = (pos_abbr in ['D', 'CB', 'LB', 'RB', 'WB']) or ('defender' in pos_low) or ('hậu vệ' in pos_low)
                            is_mf = (pos_abbr in ['M', 'CM', 'DM', 'AM', 'LM', 'RM']) or ('midfielder' in pos_low) or ('tiền vệ' in pos_low)

                            cs_factor = clean_sheet_bonus if is_df else (clean_sheet_bonus * 0.5 if is_mf else 0.0)
                            base_rating = 6.4 + team_factor + cs_factor
                            if apps > 0 or formation_place is not None:
                                base_rating += 0.1  # Thưởng ra sân thi đấu

                            # Đóng góp tấn công & kỷ luật theo chuẩn phân tích bóng đá
                            rating = base_rating + (1.1 * g) + (0.7 * a) + (0.1 * min(4, shots)) - (0.4 * yellow) - (1.5 * red)
                            if g >= 1 and our_score is not None and opp_score is not None and our_score == opp_score + 1:
                                rating += 0.2  # Thưởng bàn thắng ấn định chiến thắng
                        
                        rating = round(min(9.8, max(5.2, rating)), 1)

                    if g >= 1:
                        # Phân loại chính xác vai trò bàn thắng: Bàn mở tỉ số, Bàn ấn định tỉ số...
                        key_events = data.get('keyEvents', []) or []
                        scoring_events = []
                        for k in key_events:
                            t_text = k.get('type', {}).get('text', '').lower()
                            k_text = k.get('text', '').lower()
                            if k.get('scoringPlay') or 'goal' in t_text or 'goal' in k_text or t_text == 'goal':
                                scoring_events.append(k)

                        goal_tag = None
                        if scoring_events:
                            first_event = scoring_events[0]
                            first_parts = [p.get('athlete', {}).get('displayName', '').lower() for p in first_event.get('participants', [])]
                            first_text = first_event.get('text', '').lower()
                            is_first_goal = any(any(part in ath_name for part in p_parts) for ath_name in first_parts) or any(part in first_text for part in p_parts)

                            if is_first_goal:
                                goal_tag = "Bàn mở tỉ số"
                            elif len(scoring_events) > 1:
                                last_event = scoring_events[-1]
                                last_parts = [p.get('athlete', {}).get('displayName', '').lower() for p in last_event.get('participants', [])]
                                last_text = last_event.get('text', '').lower()
                                is_last_goal = any(any(part in ath_name for part in p_parts) for ath_name in last_parts) or any(part in last_text for part in p_parts)
                                if is_last_goal:
                                    goal_tag = "Bàn ấn định tỉ số"

                        if not goal_tag and news_titles:
                            for nt in news_titles[:15]:
                                nt_low = nt.lower()
                                if any(part in nt_low for part in p_parts):
                                    if any(kw in nt_low for kw in ["mở tỉ số", "mở tỷ số", "khai thông", "first goal", "opener", "opening goal", "선제골", "선제점", "결승포", "결승골"]):
                                        goal_tag = "Bàn mở tỉ số"
                                        break
                                    elif any(kw in nt_low for kw in ["ấn định", "chốt hạ", "seals win", "sealed win", "final goal"]):
                                        goal_tag = "Bàn ấn định tỉ số"
                                        break

                        if not goal_tag:
                            goal_tag = "Bàn mở tỉ số" if g == 1 else "Ghi bàn"

                        if goal_tag and goal_tag not in tags:
                            tags.append(goal_tag)
                    
                    if not news_titles:
                        news_titles = get_player_recent_news_titles(player_name)
                    if news_titles:
                        for nt in news_titles[:15]:
                            nt_low = nt.lower()
                            if any(part in nt_low for part in p_parts):
                                if any(kw in nt_low for kw in ["siêu phẩm", "wonder goal", "screamer"]):
                                    if "Siêu phẩm" not in tags: tags.append("Siêu phẩm")
                                if any(kw in nt_low for kw in ["phá kỷ lục", "kỷ lục mới", "new record", "record-breaking", "career-high", "career high", "breaks record", "broke record", "sets record", "신기록", "대기록", "기록 경신", "新記録", "記録更新"]):
                                    if "Phá kỷ lục" not in tags: tags.append("Phá kỷ lục")
                                if is_gk:
                                    m_sv = re.search(r'(\d+)\s*(?:セーブ|cứu thua|saves)', nt_low)
                                    if m_sv:
                                        n_sv = int(m_sv.group(1))
                                        if n_sv > saves:
                                            for idx, t in enumerate(tags):
                                                if "cứu thua xuất sắc" in t:
                                                    tags[idx] = f"{n_sv} pha cứu thua xuất sắc"
                                            if not any("cứu thua xuất sắc" in t for t in tags) and n_sv >= 5:
                                                tags.append(f"{n_sv} pha cứu thua xuất sắc")
                                            saves = n_sv

                    # Generate stats text for soccer
                    if is_gk:
                        st_text = f"{saves} cứu thua"
                        if goals_conceded > 0:
                            st_text += f", {goals_conceded} bàn thua"
                    elif fotmob_stats and fotmob_stats.get("summary"):
                        fm_sum = fotmob_stats["summary"]
                        fm_a = int(fotmob_stats.get("assists") or 0)
                        fm_g = int(fotmob_stats.get("goals") or 0)
                        if fm_a > 0 and "kiến tạo" not in fm_sum:
                            fm_sum = f"{fm_a} kiến tạo, " + fm_sum
                        if fm_g > 0 and "bàn" not in fm_sum:
                            fm_sum = f"{fm_g} bàn, " + fm_sum
                        st_text = fm_sum
                    else:
                        st_parts = []
                        if g > 0: st_parts.append(f"{g} bàn")
                        if a > 0: st_parts.append(f"{a} kiến tạo")
                        if shots > 0: st_parts.append(f"{shots} cú sút")
                        st_text = ", ".join(st_parts) if st_parts else ""

                    stats_storage = json.dumps({"summary": st_text, "details": fotmob_stats}, ensure_ascii=False) if fotmob_stats else st_text

                    return {"stats_text": stats_storage, "rating": rating, "tags": tags, "has_played": True, "detailed_stats": fotmob_stats}
                else:
                    # Fallback check: Before declaring player absent, verify with FotMob using exact date & opponent
                    try:
                        from backend.core.services.fotmob_service import fetch_fotmob_detailed_stats
                        comp_hdr0 = data.get('header', {}).get('competitions', [{}])[0]
                        espn_ev_date = comp_hdr0.get('date') or match_date_utc
                        opp_t_name = ""
                        ref_team = (team_name or "").lower()
                        for c in comp_hdr0.get('competitors', []):
                            cand_name = c.get('team', {}).get('displayName', '')
                            if cand_name:
                                cand_low = cand_name.lower()
                                if cand_low not in ref_team and ref_team not in cand_low:
                                    opp_t_name = cand_name
                                    break
                        if not opp_t_name and match_name:
                            opp_t_name = re.sub(r'^(@ |vs |vs\. )', '', str(match_name)).strip()
                        if espn_ev_date or opp_t_name:
                            fm_check = fetch_fotmob_detailed_stats(
                                player_name, team_name=team_name, opponent_name=opp_t_name, event_date_utc=espn_ev_date
                            )
                            if fm_check and fm_check.get("rating") and fm_check.get("minutes_played", 0) > 0:
                                m_min = fm_check.get("minutes_played", 90)
                                m_rating = fm_check.get("rating")
                                fm_tags = ["Đá chính" if m_min >= 60 else "Vào sân", f"{m_min} phút"]
                                for ff in fm_check.get("fun_facts", []):
                                    if ff not in fm_tags: fm_tags.append(ff)
                                fm_summary = fm_check.get("summary", "")
                                fm_storage = json.dumps({"summary": fm_summary, "details": fm_check}, ensure_ascii=False)
                                return {"stats_text": fm_storage, "rating": m_rating, "tags": fm_tags, "has_played": True, "detailed_stats": fm_check, "match_result": official_header_res}
                    except Exception:
                        pass

                    has_roster_data = any(
                        r.get('roster') or r.get('substitutes')
                        for r in (data.get('rosters') or [])
                    )
                    reason = detect_player_absence_reason(player_name, news_titles=news_titles)
                    if not has_roster_data:
                        # No public lineup data (cups/friendlies/youth): do NOT fabricate "Không đăng ký thi đấu"
                        if reason == 'injury':
                            off_inj = get_player_official_injury(player_name, sport_name)
                            if off_inj:
                                return {"stats_text": "", "rating": None, "tags": [off_inj["formatted_tag"]], "has_played": False, "match_result": official_header_res}
                        return {"stats_text": "", "rating": None, "tags": ["Đang thi đấu"] if match_state == "in" else [], "has_played": (match_state == "post"), "match_result": official_header_res, "no_lineup_data": True}

                    if is_nt_event:
                        if reason == 'injury':
                            tag_name = "Vắng mặt ĐTQG (Chấn thương)"
                        elif reason == 'suspension':
                            tag_name = "Treo giò (Vắng mặt)"
                        else:
                            tag_name = "Không lên tuyển"
                    else:
                        if reason == 'injury':
                            tag_name = "Không đăng ký (Chấn thương)"
                        elif reason == 'suspension':
                            tag_name = "Treo giò (Vắng mặt)"
                        elif reason == 'rest':
                            tag_name = "Không đăng ký (Xoay tua / Nghỉ ngơi)"
                        else:
                            tag_name = "Không đăng ký thi đấu"
                    return {"stats_text": "", "rating": None, "tags": [tag_name], "has_played": False, "match_result": official_header_res}

            # 2. BASKETBALL (NBA / FIBA) SUMMARY
            elif espn_sport == "basketball":
                lg_bball = "fiba" if is_nt_event else "nba"
                sum_url = f"https://site.api.espn.com/apis/site/v2/sports/basketball/{lg_bball}/summary?event={clean_ev_id}"
                data = fetch_espn_summary(sum_url, clean_ev_id)
                if is_nt_event and not data.get("boxscore", {}).get("players"):
                    sum_url_fb = f"https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={clean_ev_id}"
                    data_fb = fetch_espn_summary(sum_url_fb, clean_ev_id)
                    if data_fb:
                        data = data_fb

                matched_ath = None
                st_map = {}
                boxscore = data.get("boxscore", {})
                has_boxscore_data = bool(boxscore.get("players"))
                for t in boxscore.get("players", []):
                    for stat in t.get("statistics", []):
                        labels = stat.get("labels", [])
                        for ath in stat.get("athletes", []):
                            ath_name = ath.get("athlete", {}).get("displayName", "")
                            if _matches_athlete(ath_name):
                                matched_ath = ath
                                stats_vals = ath.get("stats", [])
                                for idx, lbl in enumerate(labels):
                                    if idx < len(stats_vals):
                                        st_map[lbl] = stats_vals[idx]
                                break
                        if matched_ath: break
                    if matched_ath: break

                if matched_ath:
                    starter = matched_ath.get("starter", False)
                    dnp = matched_ath.get("didNotPlay", False)
                    reason_txt = matched_ath.get("reason", "")
                    min_val = st_map.get("MIN", "0")
                    pts = int(st_map.get("PTS", 0) or 0)
                    reb = int(st_map.get("REB", 0) or 0)
                    ast = int(st_map.get("AST", 0) or 0)
                    stl = int(st_map.get("STL", 0) or 0)
                    blk = int(st_map.get("BLK", 0) or 0)
                    threes_str = st_map.get("3PT", "0-0")
                    tpm = int(threes_str.split('-')[0]) if '-' in str(threes_str) else 0

                    played = (not dnp) and (min_val not in ["--", "0", "0:00", "DNP"] or starter)
                    if played:
                        tags = []
                        if match_state == "in":
                            tags.append("Đang thi đấu")
                        tags.append("Đội hình xuất phát (Starting 5)" if starter else "Vào sân (Dự bị)")
                        
                        clean_min = str(min_val).split(":")[0].strip() if ":" in str(min_val) else str(min_val).strip()
                        if clean_min and clean_min not in ["--", "0", "0:00", "DNP"]:
                            tags.append(f"{clean_min} phút")

                        # Full basic stats
                        if pts > 0: tags.append(f"{pts} điểm")
                        if reb > 0: tags.append(f"{reb} REB")
                        if ast > 0: tags.append(f"{ast} AST")
                        if stl > 0: tags.append(f"{stl} STL")
                        if blk > 0: tags.append(f"{blk} BLK")

                        # Highlight tags
                        stat_counts_10 = sum(1 for val in [pts, reb, ast, stl, blk] if val >= 10)
                        if stat_counts_10 >= 3:
                            tags.append("Triple-Double")
                        elif stat_counts_10 >= 2:
                            tags.append("Double-Double")
                        
                        if pts >= 30:
                            tags.append(f"{pts}+ điểm")
                        if tpm >= 4:
                            tags.append("Mưa 3 điểm")
                        elif tpm >= 2:
                            tags.append(f"{tpm} quả 3PT")

                        article_text = (data.get("article", {}).get("headline", "") + " " + data.get("article", {}).get("description", "")).lower()
                        if any(kw in article_text for kw in ["game-winner", "game winner", "buzzer beater"]):
                            tags.append("Game Winner")
                        elif any(kw in article_text for kw in ["clutch", "clutch 3"]):
                            tags.append("Clutch 3")
                        if any(kw in article_text for kw in ["career-high", "career high", "franchise record", "nba record", "kỷ lục mới", "phá kỷ lục"]):
                            tags.append("Phá kỷ lục")

                        # Realistic NBA performance rating calibration (Hollinger Game Score proportional):
                        # Base 5.5 for active participation. Role-player performance (12-16 pts, 4-6 reb) lands naturally at 7.0 - 7.8
                        # All-Star performance (25+ pts, 8+ reb) reaches 8.8 - 9.3; 35+ pts historic MVP games reach 9.5 - 9.9
                        rating = 5.5 + (0.08 * pts) + (0.07 * reb) + (0.12 * ast) + (0.25 * stl) + (0.25 * blk)
                        try:
                            c_min = int(str(min_val).split(":")[0].strip())
                            if c_min < 10 and pts < 4:
                                rating = min(6.2, rating)
                        except Exception:
                            pass
                        rating = round(min(9.9, max(5.5, rating)), 1)
                        stats_text = f"{pts} PTS, {reb} REB, {ast} AST ({min_val} phút)"
                        nba_metrics = [
                            {"label": "Điểm số (PTS)", "value": f"{pts} điểm", "highlight": pts >= 20},
                            {"label": "Bắt bóng bật bảng (REB)", "value": f"{reb} REB", "highlight": reb >= 8},
                            {"label": "Kiến tạo (AST)", "value": f"{ast} AST", "highlight": ast >= 6},
                        ]
                        if "FG" in st_map:
                            nba_metrics.append({"label": "Ném rổ thành công (FG)", "value": str(st_map["FG"])})
                        if "3PT" in st_map:
                            nba_metrics.append({"label": "Ném 3 điểm (3PT)", "value": str(st_map["3PT"])})
                        if "FT" in st_map:
                            nba_metrics.append({"label": "Ném phạt (FT)", "value": str(st_map["FT"])})
                        if stl > 0:
                            nba_metrics.append({"label": "Cướp bóng (STL)", "value": f"{stl} lần", "highlight": stl >= 2})
                        if blk > 0:
                            nba_metrics.append({"label": "Chắn bóng (BLK)", "value": f"{blk} lần", "highlight": blk >= 2})
                        if "TO" in st_map:
                            nba_metrics.append({"label": "Mất bóng (Turnovers)", "value": f"{st_map['TO']} lần"})
                        if clean_min:
                            nba_metrics.append({"label": "Thời gian thi đấu", "value": f"{clean_min} phút"})

                        nba_details = {
                            "source": "NBA Official / ESPN",
                            "rating": rating,
                            "metrics": nba_metrics,
                            "fun_facts": []
                        }
                        stats_storage = json.dumps({"summary": stats_text, "details": nba_details}, ensure_ascii=False)
                        return {"stats_text": stats_storage, "rating": rating, "tags": tags, "has_played": True, "detailed_stats": nba_details}
                    else:
                        reason = detect_player_absence_reason(player_name, news_titles=news_titles, summary_injuries=data.get("injuries", []), ath_reason=reason_txt)
                        if reason == 'injury':
                            tag_name = "Dự bị (Chấn thương nhẹ)"
                        elif reason == 'decision':
                            tag_name = "Dự bị (Quyết định HLV)"
                        elif match_state == "in":
                            tag_name = "Dự bị (Sẵn sàng)"
                        else:
                            tag_name = "Dự bị (Không vào sân)"
                        return {"stats_text": "", "rating": None, "tags": [tag_name], "has_played": False, "match_result": official_header_res}
                else:
                    reason = detect_player_absence_reason(player_name, news_titles=news_titles, summary_injuries=data.get("injuries", []))
                    if not has_boxscore_data:
                        if reason == 'injury':
                            off_inj = get_player_official_injury(player_name, sport_name)
                            if off_inj:
                                return {"stats_text": "", "rating": None, "tags": [off_inj["formatted_tag"]], "has_played": False, "match_result": official_header_res}
                        return {"stats_text": "", "rating": None, "tags": ["Đang thi đấu"] if match_state == "in" else [], "has_played": (match_state == "post"), "match_result": official_header_res, "no_lineup_data": True}
                    if is_nt_event:
                        tag_name = "Vắng mặt ĐTQG (Chấn thương)" if reason == 'injury' else "Không lên tuyển"
                    elif reason == 'injury':
                        tag_name = "Không đăng ký (Chấn thương)"
                    elif reason == 'suspension':
                        tag_name = "Treo giò (Vắng mặt)"
                    else:
                        tag_name = "Không đăng ký thi đấu"
                    return {"stats_text": "", "rating": None, "tags": [tag_name], "has_played": False, "match_result": official_header_res}

            # 3. BASEBALL (MLB / WBC / NT) SUMMARY
            elif espn_sport == "baseball":
                lg_bball_base = "world-baseball-classic" if is_nt_event else "mlb"
                sum_url = f"https://site.api.espn.com/apis/site/v2/sports/baseball/{lg_bball_base}/summary?event={clean_ev_id}"
                data = fetch_espn_summary(sum_url, clean_ev_id)
                if is_nt_event and not data.get("boxscore", {}).get("players"):
                    sum_url_fb = f"https://site.api.espn.com/apis/site/v2/sports/baseball/mlb/summary?event={clean_ev_id}"
                    data_fb = fetch_espn_summary(sum_url_fb, clean_ev_id)
                    if data_fb:
                        data = data_fb

                boxscore = data.get("boxscore", {})
                has_boxscore_data = bool(boxscore.get("players"))
                matched_bat = None
                bat_ath = None
                matched_pitch = None
                pitch_ath = None

                for t in boxscore.get("players", []):
                    for stat in t.get("statistics", []):
                        labels = stat.get("labels", [])
                        st_type = stat.get("type")
                        for ath in stat.get("athletes", []):
                            ath_name = ath.get("athlete", {}).get("displayName", "")
                            if _matches_athlete(ath_name):
                                s_map = {}
                                vals = ath.get("stats", [])
                                for idx, lbl in enumerate(labels):
                                    if idx < len(vals): s_map[lbl] = vals[idx]
                                if st_type == "batting":
                                    matched_bat = s_map
                                    bat_ath = ath
                                elif st_type == "pitching":
                                    matched_pitch = s_map
                                    pitch_ath = ath

                # Check if player actually played
                played_pitch = False
                if matched_pitch:
                    ip_raw = str(matched_pitch.get("IP", "0")).strip()
                    try:
                        ip_num = float(ip_raw)
                    except Exception:
                        ip_num = 0.0
                    if ip_num > 0 or (pitch_ath and pitch_ath.get("starter", False)):
                        played_pitch = True

                played_bat = False
                if matched_bat:
                    ab_num = int(matched_bat.get("AB", 0) or 0)
                    h_num = int(matched_bat.get("H", 0) or 0)
                    r_num = int(matched_bat.get("R", 0) or 0)
                    bb_num = int(matched_bat.get("BB", 0) or 0)
                    if ab_num > 0 or bb_num > 0 or r_num > 0 or h_num > 0 or (bat_ath and bat_ath.get("starter", False)):
                        played_bat = True

                if played_pitch or played_bat:
                    # Determine Starter vs Substitute
                    is_starter = False
                    if played_pitch and pitch_ath and pitch_ath.get("starter", False):
                        is_starter = True
                    if played_bat and bat_ath and bat_ath.get("starter", False):
                        is_starter = True

                    tags = []
                    if match_state == "in": tags.append("Đang thi đấu")
                    tags.append("Xuất phát" if is_starter else "Vào sân")

                    pos_tags = []
                    if played_pitch:
                        is_sp = pitch_ath.get("starter", False)
                        pos_tags.append("SP" if is_sp else "RP")

                    if played_bat and bat_ath:
                        raw_pos = bat_ath.get("position", {}).get("abbreviation", "").strip()
                        if raw_pos:
                            for p_item in re.split(r'[-/,\s]+', raw_pos):
                                clean_p = p_item.strip().upper()
                                if clean_p and clean_p not in ["P"] and clean_p not in pos_tags:
                                    pos_tags.append(clean_p)
                        for extra_pos in bat_ath.get("positions", []):
                            if isinstance(extra_pos, dict):
                                ab = extra_pos.get("abbreviation", "").upper()
                                if ab and ab not in ["P"] and ab not in pos_tags:
                                    pos_tags.append(ab)
                            elif isinstance(extra_pos, str) and extra_pos.upper() not in pos_tags:
                                pos_tags.append(extra_pos.upper())

                    for pt in pos_tags:
                        if pt not in tags:
                            tags.append(pt)

                    st_parts = []
                    rating = 6.5

                    if played_pitch:
                        notes = pitch_ath.get("notes") or []
                        decision = ""
                        for n in notes:
                            if n.get("type") == "pitchingDecision":
                                decision = n.get("text", "")
                        if "W" in decision: tags.append("Thắng trận (W)")
                        elif "S" in decision: tags.append("Cứu thua (Save / SV)")
                        elif "H" in decision: tags.append("Giữ điểm (Hold / HLD)")
                        elif "L" in decision: tags.append("Thua trận (L)")

                        ip_str = matched_pitch.get("IP", "0")
                        er = int(matched_pitch.get("ER", 0) or 0)
                        k = int(matched_pitch.get("K", 0) or 0)
                        bb_allowed = int(matched_pitch.get("BB", 0) or 0)
                        try:
                            ip_val = float(ip_str)
                        except Exception:
                            ip_val = 0.0

                        is_sp = pitch_ath.get("starter", False)
                        if is_sp and ip_val >= 6.0 and er <= 3:
                            tags.append("Quality Start")
                        if k >= 8:
                            tags.append(f"{k} Strikeouts")

                        st_parts.append(f"{ip_str} IP, {er} ER, {k} K")
                        rating += (0.5 * (ip_val - 5.0)) - (0.6 * er) + (0.2 * k) - (0.2 * bb_allowed) + (1.0 if "W" in decision else (-0.5 if "L" in decision else 0.0))

                    if played_bat:
                        h_ab = matched_bat.get("H-AB", "")
                        h = int(matched_bat.get("H", 0) or 0)
                        hr = int(matched_bat.get("HR", 0) or 0)
                        rbi = int(matched_bat.get("RBI", 0) or 0)
                        bb = int(matched_bat.get("BB", 0) or 0)
                        sb = int(matched_bat.get("SB", 0) or 0)

                        if hr >= 2: tags.append("Multi-HR")
                        elif hr == 1: tags.append("Home Run")
                        if h >= 3: tags.append("3+ Hit")
                        elif h == 2: tags.append("Multi-hit")
                        if rbi >= 4: tags.append(f"{rbi} RBI (Grand Slam)" if hr >= 1 else f"{rbi} RBI")
                        elif rbi >= 2: tags.append(f"{rbi} RBI")
                        if sb >= 1: tags.append(f"{sb} Cướp gôn")

                        bat_st = f"{h_ab}" if h_ab else f"{h}-{matched_bat.get('AB', 0)}"
                        if hr > 0: bat_st += f", {hr} HR"
                        if rbi > 0: bat_st += f", {rbi} RBI"
                        if bb > 0: bat_st += f", {bb} BB"
                        st_parts.append(bat_st)
                        rating += (0.7 * h) + (1.2 * hr) + (0.5 * rbi) + (0.3 * bb)

                    if not news_titles:
                        news_titles = get_player_recent_news_titles(player_name)
                    if news_titles:
                        for nt in news_titles[:10]:
                            nt_low = nt.lower()
                            if "walk-off" in nt_low or "game-winner" in nt_low:
                                if "Home Run quyết định" not in tags: tags.append("Home Run quyết định")
                            if "50-50" in nt_low or "kỷ lục" in nt_low or "record" in nt_low:
                                if "Phá kỷ lục" not in tags: tags.append("Phá kỷ lục")

                    rating = round(min(9.8, max(5.5, rating)), 1)
                    return {"stats_text": " | ".join(st_parts) if st_parts else "", "rating": rating, "tags": tags, "has_played": True}
                else:
                    reason = detect_player_absence_reason(player_name, news_titles=news_titles, summary_injuries=data.get("injuries", []))
                    if not has_boxscore_data:
                        if reason == 'injury':
                            off_inj = get_player_official_injury(player_name, sport_name)
                            if off_inj:
                                return {"stats_text": "", "rating": None, "tags": [off_inj["formatted_tag"]], "has_played": False, "match_result": official_header_res}
                        return {"stats_text": "", "rating": None, "tags": ["Đang thi đấu"] if match_state == "in" else [], "has_played": (match_state == "post"), "match_result": official_header_res, "no_lineup_data": True}
                    if is_nt_event:
                        tag_name = "Vắng mặt ĐTQG (Chấn thương)" if reason == 'injury' else "Không lên tuyển"
                    elif reason == 'injury':
                        off_inj = get_player_official_injury(player_name, sport_name)
                        tag_name = off_inj["formatted_tag"] if off_inj else "Không đăng ký (Chấn thương)"
                    else:
                        tag_name = "Dự bị (Không thi đấu)" if match_state == "post" else "Dự bị"
                    return {"stats_text": "", "rating": None, "tags": [tag_name], "has_played": False, "match_result": official_header_res}

            # 4. ESPN INDIVIDUAL SPORTS (Tennis, Golf, Racing/F1, MMA/UFC) - chỉ lấy thông số thực từ Scoreboard/Overview
            elif espn_sport in ESPN_INDIVIDUAL_SPORT_LEAGUES:
                real_events = fetch_espn_individual_upcoming_30d(player_name, sport_name, espn_sport, days_back=90, days_fwd=30)
                matched_ev = next((ev for ev in real_events if str(ev.get("event_id")) == ev_id_str), None)
                if matched_ev and (matched_ev.get("match_result") or matched_ev.get("player_stats") or matched_ev.get("match_state") in ("post", "in")):
                    tags_ind = list(matched_ev.get("tags") or [])
                    if not tags_ind:
                        tags_ind = ["Đang thi đấu"] if match_state == "in" else ["Hoàn thành"]
                        if matched_ev.get("competition"):
                            tags_ind.append(matched_ev["competition"])
                    return {
                        "stats_text": matched_ev.get("player_stats") or matched_ev.get("match_result") or "Đã thi đấu",
                        "rating": None,
                        "tags": tags_ind,
                        "has_played": True,
                        "match_result": matched_ev.get("match_result"),
                    }

            # 5. GENERIC ESPN TEAM SPORT BOXSCORE (NHL Hockey, NFL, Rugby, Cricket, Lacrosse, etc.)
            elif espn_sport not in {"soccer", "basketball", "baseball"} and clean_ev_id.isdigit():
                t_info = get_espn_team_info(team_name, sport_name)
                lg_slug = (t_info or {}).get("league") or {"hockey": "nhl", "football": "nfl"}.get(espn_sport, "all")
                sum_url = f"https://site.api.espn.com/apis/site/v2/sports/{espn_sport}/{lg_slug}/summary?event={clean_ev_id}"
                data = fetch_espn_summary(sum_url, clean_ev_id)
                if data:
                    boxscore = data.get("boxscore", {})
                    for t in boxscore.get("players", []):
                        for stat_grp in t.get("statistics", []):
                            labels = stat_grp.get("labels", []) or stat_grp.get("names", []) or []
                            for ath in stat_grp.get("athletes", []):
                                ath_name = ath.get("athlete", {}).get("displayName", "")
                                if _matches_athlete(ath_name):
                                    vals = ath.get("stats", [])
                                    pairs = [f"{lbl}: {val}" for lbl, val in zip(labels, vals) if str(val).strip() not in ("", "0", "0.0", "--", "-")]
                                    st_txt = ", ".join(pairs[:5]) or "Đã thi đấu"
                                    return {"stats_text": st_txt, "rating": None, "tags": ["Đã thi đấu"], "has_played": True}

        except Exception:
            pass

    reason = detect_player_absence_reason(player_name, news_titles=news_titles)
    if reason == 'injury':
        off_inj = get_player_official_injury(player_name, sport_name)
        if off_inj:
            return {"stats_text": "", "rating": None, "tags": [off_inj["formatted_tag"]], "has_played": False, "match_result": official_header_res}
    elif reason == 'suspension':
        return {"stats_text": "", "rating": None, "tags": ["Treo giò (Vắng mặt)"], "has_played": False, "match_result": official_header_res}
    if match_state == "in":
        return {"stats_text": "", "rating": None, "tags": ["Đang thi đấu"], "has_played": False, "match_result": official_header_res}
    if match_state == "post":
        # No boxscore/roster evidence of absence -> never falsely tag "Không thi đấu"
        return {"stats_text": "", "rating": None, "tags": [], "has_played": True, "match_result": official_header_res, "no_lineup_data": True}

    return {"stats_text": "", "rating": None, "tags": [], "has_played": False, "match_result": official_header_res}

MATCH_RECAP_CACHE = {}

def build_espn_match_url(event_id: str, sport_name: str, fallback_query: str = "") -> str:
    """Build a valid sport-scoped ESPN match URL, or a Google Search fallback if non-ESPN/unsupported."""
    ev_clean = str(event_id or "").strip()
    if ev_clean.startswith("espn_nt_"):
        ev_clean = ev_clean[len("espn_nt_"):]
    s_low = (sport_name or "").lower()
    if ev_clean.isdigit():
        if "bóng đá" in s_low or "soccer" in s_low or "football" in s_low:
            return f"https://www.espn.com/soccer/match/_/gameId/{ev_clean}"
        if "bóng rổ" in s_low or "basketball" in s_low or "nba" in s_low:
            return f"https://www.espn.com/nba/game/_/gameId/{ev_clean}"
        if "bóng chày" in s_low or "baseball" in s_low or "mlb" in s_low:
            return f"https://www.espn.com/mlb/game/_/gameId/{ev_clean}"
    clean_q = urllib.parse.quote((fallback_query or ev_clean or "sports match").strip())
    return f"https://www.google.com/search?q={clean_q}"

def fetch_match_recap_news(event_id: str, sport_name: str, team_name: str, player_name: str, match_name: str, match_date_str: str, match_result: str = None, comp_name: str = None) -> list:
    if not match_date_str:
        return []
    
    cache_key = f"{event_id}_{player_name}_{match_date_str}"
    if cache_key in MATCH_RECAP_CACHE:
        return MATCH_RECAP_CACHE[cache_key]

    espn_sport = resolve_espn_sport_code(sport_name)
    fallback_q = f"{player_name} {team_name} {match_name} {comp_name or ''}".strip()
    fallback_match_url = build_espn_match_url(event_id, sport_name, fallback_q)
    articles = []

    # Fast path: check pre-fetched ESPN summary cache in memory without outbound network latency
    if event_id and not str(event_id).startswith("non_espn_") and espn_sport:
        ev_str = str(event_id)
        if ev_str in ESPN_SUMMARY_CACHE:
            try:
                data = ESPN_SUMMARY_CACHE[ev_str]
                art = data.get("article")
                if art and art.get("headline"):
                    links_web = art.get("links", {}).get("web", {})
                    web_url = (links_web.get("href") if isinstance(links_web, dict) else None) or fallback_match_url
                    articles.append({
                        "title": art.get("headline"),
                        "url": web_url,
                        "news_type": "Thi đấu",
                        "region": "US"
                    })
                
                for item in data.get("news", {}).get("articles", [])[:2]:
                    if item.get("headline"):
                        item_links = item.get("links", {}).get("web", {})
                        item_url = (item_links.get("href") if isinstance(item_links, dict) else None) or (art.get("links", {}).get("web", {}).get("href") if art else None) or fallback_match_url
                        if not any(a["title"] == item.get("headline") for a in articles):
                            articles.append({
                                "title": item.get("headline"),
                                "url": item_url,
                                "news_type": "Thi đấu",
                                "region": "US"
                            })
            except Exception:
                pass

    if not articles:
        res_text = f" ({match_result})" if match_result else ""
        c_text = f" [{comp_name}]" if comp_name else ""
        clean_query = urllib.parse.quote(f"{player_name} {team_name} {match_name} {comp_name or ''}".strip())
        articles.append({
            "title": f"Điểm tin trận đấu: {player_name} ({team_name}) {match_name}{res_text}{c_text}",
            "url": f"https://www.google.com/search?q={clean_query}",
            "news_type": "Thi đấu",
            "region": "Quốc tế"
        })

    MATCH_RECAP_CACHE[cache_key] = articles
    return articles


