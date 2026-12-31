import urllib.request
import urllib.parse
import json
import datetime
import concurrent.futures
import collections
from sqlalchemy.orm import Session, joinedload

from backend.core.db.session import SessionLocal
from backend.core.db.models import Player, MatchPerformance, PlayerNews
from backend.modules.players.services.espn_service import (
    fetch_real_schedule,
    fetch_player_match_stats,
    fetch_player_upcoming_schedule_30d,
    get_espn_team_info,
    SCHEDULE_CACHE,
    SCHEDULE_30D_CACHE
)
from backend.modules.players.services.news_service import fetch_player_news_entries

TOP_LEAGUES = [
    "uefa.champions",
    "uefa.europa",
    "uefa.euro.conf",
    "eng.1",
    "esp.1",
    "ger.1",
    "ita.1",
    "fra.1",
    "usa.1"
]

def fetch_bulk_scoreboards() -> dict:
    """
    Tải hàng loạt bảng điểm của các giải đấu lớn trong 1 lượt (Bulk League Scoreboard).
    Trả về bản đồ: { team_name_lower: event_dict } giúp tra cứu kết quả/lịch đấu trong O(1).
    """
    now_utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
    dates_to_check = [
        (now_utc - datetime.timedelta(days=1)).strftime("%Y%m%d"),
        now_utc.strftime("%Y%m%d"),
        (now_utc + datetime.timedelta(days=1)).strftime("%Y%m%d")
    ]

    scoreboard_map = {}
    headers = {'User-Agent': 'Mozilla/5.0'}

    def _fetch_league_date(item):
        league, dt_str = item
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{league}/scoreboard?dates={dt_str}"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=4) as resp:
                data = json.loads(resp.read().decode())
            return league, data.get("events", [])
        except Exception:
            return league, []

    tasks = [(lg, dt_str) for lg in TOP_LEAGUES for dt_str in dates_to_check]
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        results = list(ex.map(_fetch_league_date, tasks))

    for league, events in results:
        for ev in events:
            comp_obj = ev.get("competitions", [{}])[0]
            competitors = comp_obj.get("competitors", [])
            league_name = (
                comp_obj.get("league", {}).get("description") or
                ev.get("season", {}).get("displayName") or
                ev.get("league", {}).get("name") or
                league
            )
            status_desc = ev.get("status", {}).get("type", {}).get("description", "Scheduled")
            is_completed = ev.get("status", {}).get("type", {}).get("completed", False)
            state = "post" if is_completed else ("in" if "in progress" in status_desc.lower() or "half" in status_desc.lower() else "pre")

            for c in competitors:
                t_name = c.get("team", {}).get("displayName", "")
                t_short = c.get("team", {}).get("name", "")
                score = c.get("score")
                
                info = {
                    "event_id": ev.get("id"),
                    "match_name": ev.get("name"),
                    "date": ev.get("date"),
                    "state": state,
                    "status_desc": status_desc,
                    "competition": league_name,
                    "score": score,
                    "competitors": competitors
                }
                if t_name:
                    scoreboard_map[t_name.lower().strip()] = info
                if t_short and t_short.lower().strip() not in scoreboard_map:
                    scoreboard_map[t_short.lower().strip()] = info

    return scoreboard_map

def prefetch_unique_team_schedules(unique_teams: list):
    """
    Gom nhóm theo câu lạc bộ (Team-Level Batching):
    Chỉ gọi ESPN 1 lần duy nhất cho mỗi đội bóng và lưu vào cache bộ nhớ.
    """
    def _fetch_one(item):
        t_name, s_name, g_val = item if len(item) == 3 else (item[0], item[1], "Men")
        if not t_name:
            return
        try:
            fetch_real_schedule(t_name, s_name, gender=g_val)
            fetch_player_upcoming_schedule_30d(t_name, s_name, gender=g_val)
        except Exception:
            pass

    workers_count = min(3, max(1, len(unique_teams)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers_count) as ex:
        list(ex.map(_fetch_one, unique_teams))

from backend.core.services.live_score_service import get_live_scores_map, find_matching_live_score
import threading

def is_same_club_alias(team_a: str, team_b: str) -> bool:
    if not team_a or not team_b:
        return False
    import unicodedata, re
    def _clean(t: str) -> str:
        s = unicodedata.normalize("NFKD", t)
        s = "".join(c for c in s if not unicodedata.combining(c)).lower().strip()
        s = re.sub(r'\s*\((?:nu|women|w)\)\s*$', '', s).strip()
        s = re.sub(r'[^a-z0-9\s]', ' ', s)
        s = re.sub(r'\s+', ' ', s).strip()
        return s

    a = _clean(team_a)
    b = _clean(team_b)
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    COMMON_ALIASES = [
        {"lafc", "los angeles fc"},
        {"la clippers", "los angeles clippers"},
        {"la lakers", "los angeles lakers"},
        {"bayern munich", "bayern munchen", "fc bayern munchen", "fc bayern munich"},
        {"atletico madrid", "atletico de madrid", "club atletico de madrid"},
        {"psg", "paris saint germain"},
        {"man united", "manchester united", "man utd"},
        {"man city", "manchester city"},
        {"spurs", "tottenham", "tottenham hotspur"},
        {"wolves", "wolverhampton", "wolverhampton wanderers"},
        {"brighton", "brighton hove albion", "brighton and hove albion"},
        {"inter", "inter milan", "internazionale", "fc internazionale milano"},
        {"mainz", "mainz 05", "1 fsv mainz 05", "fsv mainz 05"},
        {"stuttgart", "vfb stuttgart"},
        {"freiburg", "sc freiburg"},
        {"frankfurt", "eintracht frankfurt"},
        {"gladbach", "monchengladbach", "borussia monchengladbach"},
        {"st pauli", "fc st pauli"},
        {"feyenoord", "feyenoord rotterdam"},
        {"psv", "psv eindhoven"},
        {"az", "az alkmaar"},
        {"ajax", "afc ajax"},
        {"besiktas", "besiktas jk"},
    ]
    for grp in COMMON_ALIASES:
        if a in grp and b in grp:
            return True
    return False

_TRANSFER_CHECK_LAST_RUN = 0.0
_TRANSFER_CHECK_INTERVAL = 6 * 3600  # Kiểm tra chuyển nhượng qua ESPN mỗi 6 tiếng 1 lần

def _espn_lookup_player_club(player_name: str, sport_name: str, gender: str = "Men") -> tuple:
    """
    Tra cứu CLB hiện tại của VĐV qua ESPN Public Search API (hỗ trợ Bóng đá, Bóng rổ NBA/WNBA, Bóng chày MLB).
    Trả về (clean_team_name, espn_team_id, espn_player_id) hoặc (None, None, None).
    """
    import re, unicodedata, urllib.parse, urllib.request, json

    s_low = (sport_name or "").lower()
    if "bóng đá" in s_low or "soccer" in s_low:
        target_sport = "soccer"
    elif "bóng rổ" in s_low or "basketball" in s_low:
        target_sport = "basketball"
    elif "bóng chày" in s_low or "baseball" in s_low:
        target_sport = "baseball"
    else:
        return None, None, None

    def _norm_tokens(s: str) -> set:
        s = unicodedata.normalize("NFKD", str(s or ""))
        s = "".join(c for c in s if not unicodedata.combining(c)).lower()
        s = re.sub(r'[^a-z0-9\s]', ' ', s)
        return {t for t in s.split() if len(t) > 1}

    p_tokens = _norm_tokens(player_name)
    if len(p_tokens) < 2:
        return None, None, None

    is_women = (gender or "Men").lower() == "women"
    url = f"https://site.web.api.espn.com/apis/common/v3/search?query={urllib.parse.quote(player_name)}&limit=5&type=player"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            if resp.status != 200:
                return None, None, None
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None, None, None

    NATIONAL_TEAM_NAMES = {
        "japan", "south korea", "korea republic", "china", "vietnam", "thailand",
        "australia", "usa", "united states", "england", "france", "germany",
        "spain", "italy", "brazil", "argentina", "netherlands", "portugal",
        "belgium", "croatia", "mexico", "canada", "colombia", "uruguay", "switzerland"
    }

    for item in data.get("items", []):
        if (item.get("sport") or "").lower() != target_sport:
            continue
        espn_name = item.get("displayName") or ""
        if _norm_tokens(espn_name) != p_tokens:
            continue

        league = (item.get("league") or "").lower()
        # Chỉ nhận giải chuyên nghiệp chính thức (bỏ qua NCAA/G-League/Minor League/ĐTQG)
        if target_sport == "basketball" and league not in ("nba", "wnba"):
            continue
        if target_sport == "baseball" and league != "mlb":
            continue
        if target_sport == "soccer":
            if any(k in league for k in ("fifa.", "afc.", "uefa.nations", "olympic", "friendly", "concacaf.gold", "conmebol.america")):
                continue

        # Cách ly giới tính nghiêm ngặt
        is_item_women = any(w in league for w in (".w.", "wchampions", "nwsl", "wnba", "women"))
        if is_women and not is_item_women:
            continue
        if not is_women and is_item_women:
            continue

        rels = item.get("teamRelationships") or []
        if not rels:
            continue
        rel = rels[0]
        raw_team = (rel.get("displayName") or (rel.get("core") or {}).get("displayName") or "").strip()
        # ESPN soccer trả về dạng "Crystal Palace (English Premier League)" -> bỏ phần ngoặc tên giải
        clean_team = re.sub(r'\s*\([^)]*\)\s*$', '', raw_team).strip()
        if not clean_team or clean_team.lower() in ("free agent", "unattached", "retired", "tự do"):
            continue
        if clean_team.lower() in NATIONAL_TEAM_NAMES:
            continue

        espn_team_id = str((rel.get("core") or {}).get("id") or "").strip() or None
        espn_player_id = str(item.get("id") or "").strip() or None
        return clean_team, espn_team_id, espn_player_id

    return None, None, None

def auto_detect_player_transfers(db: Session, players: list, force: bool = False, dry_run: bool = False) -> list:
    """
    Tự động phát hiện chuyển nhượng CLB mới cho VĐV ở cả 3 môn: Bóng đá, Bóng rổ (NBA/WNBA), Bóng chày (MLB)
    thông qua ESPN Public Search API. Xác minh chặt chẽ tên, môn, giới tính và chặn ghi đè sang đội trẻ/ĐTQG.
    """
    global _TRANSFER_CHECK_LAST_RUN
    import time
    now_ts = time.time()
    if not force and (now_ts - _TRANSFER_CHECK_LAST_RUN) < _TRANSFER_CHECK_INTERVAL:
        return []
    if not dry_run:
        _TRANSFER_CHECK_LAST_RUN = now_ts

    import re
    from backend.core.db.models import Club
    _youth_rx = re.compile(r'\b(II|III|U17|U18|U19|U20|U21|U23|B|Reserves|Youth|Castilla|Atlético B|Jong|G League)\b', re.IGNORECASE)

    eligible = [p for p in players if p.sport_name in ("Bóng đá", "Bóng rổ", "Bóng chày")]
    if not eligible:
        return []

    def _check_one(p):
        p_gender = getattr(p, "gender", "Men") or "Men"
        return p, _espn_lookup_player_club(p.name, p.sport_name, p_gender)

    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for p, (new_team, espn_tid, espn_pid) in ex.map(_check_one, eligible):
            if not new_team:
                continue
            try:
                curr_team = (p.club.name if p.club else "").strip()
                p_gender = getattr(p, "gender", "Men") or "Men"
                if p_gender.lower() == "women" and not any(w in new_team.lower() for w in ["(nữ)", "(women)", "(w)", "women", "frauen", "ladies"]):
                    new_team = f"{new_team} (Nữ)"
                # Không bao giờ tự động hạ cấp CLB đội 1 hiện tại sang đội dự bị / đội II / U21 / Jong
                if curr_team and curr_team not in ["Tự do", "Chưa rõ CLB"] and not _youth_rx.search(curr_team) and _youth_rx.search(new_team):
                    continue
                if curr_team and not is_same_club_alias(curr_team, new_team):
                    results.append((p.id, p.name, p.sport_name, curr_team, new_team, espn_tid, espn_pid))
                    if not dry_run:
                        new_club = db.query(Club).filter(
                            Club.name.ilike(new_team),
                            Club.sport_id == p.sport_id,
                            Club.gender == p_gender,
                        ).first()
                        if not new_club:
                            new_club = Club(
                                name=new_team,
                                sport_id=p.sport_id,
                                country_id=p.country_id,
                                gender=p_gender,
                                api_team_id=espn_tid,
                            )
                            db.add(new_club)
                            db.flush()
                        elif espn_tid and not new_club.api_team_id:
                            new_club.api_team_id = espn_tid
                        p.club_id = new_club.id
                        if espn_tid:
                            p.api_team_id = espn_tid
                        if espn_pid and (not p.api_player_id or str(p.api_player_id).startswith(("wiki_", "local_"))):
                            p.api_player_id = espn_pid
                        # Dọn các bản ghi "Không đăng ký thi đấu" (has_played=False) trong 14 ngày gần đây của CLB cũ
                        # để lịch và thông số của CLB mới được nạp sạch ngay lập tức
                        try:
                            import datetime
                            from backend.core.db.models import MatchPerformance
                            cutoff_clean = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(days=14)
                            old_dnp_rows = db.query(MatchPerformance).filter(
                                MatchPerformance.player_id == p.id,
                                MatchPerformance.has_played == False,
                                MatchPerformance.match_date >= cutoff_clean,
                            ).all()
                            for row in old_dnp_rows:
                                if curr_team and row.match_result and is_same_club_alias(curr_team, row.match_result):
                                    db.delete(row)
                                elif not row.match_result or "không đăng ký" in str(row.impression_tags or "").lower():
                                    db.delete(row)
                        except Exception:
                            pass
                        db.commit()
            except Exception:
                try:
                    db.rollback()
                except Exception:
                    pass
    if results and not dry_run:
        try:
            from backend.core.routers.dashboard import invalidate_dashboard_cache
            invalidate_dashboard_cache()
        except Exception:
            pass
    return results

_SYNC_LOCK = threading.Lock()

def execute_batched_sync(db: Session, update_news: bool = True) -> dict:
    """
    Tiến trình đồng bộ tối ưu hóa kiến trúc:
    1. Lấy danh sách vận động viên.
    2. Gom nhóm câu lạc bộ duy nhất (Team Batching).
    3. Tải scoreboard trực tiếp thời gian thực (Live Scores).
    4. Cập nhật dữ liệu trận đấu và tin tức trong 24h qua.
    """
    if not _SYNC_LOCK.acquire(blocking=False):
        return {"count": 0, "status": "already_syncing", "message": "Quá trình đồng bộ đang chạy ngầm, không chạy trùng lặp"}

    try:
        players = db.query(Player).options(
            joinedload(Player.sport),
            joinedload(Player.nationality),
            joinedload(Player.club)
        ).all()
        if not players:
            return {"count": 0, "status": "no_players"}

        # Tự động kiểm tra và cập nhật CLB nếu cầu thủ chuyển nhượng trong tương lai
        auto_detect_player_transfers(db, players)

        player_data = [
            (p.id, p.name, p.team_name, p.country_name, p.sport_name, p.name_aliases or "", getattr(p, "gender", "Men") or "Men")
            for p in players
        ]

        # Trả kết nối DB về pool trước khi cào mạng nhiều phút để Supabase PgBouncer không ngắt SSL giữa chừng
        try:
            db.rollback()
        except Exception:
            pass

        # 1. Gom nhóm câu lạc bộ (tách biệt theo giới tính Nam/Nữ)
        unique_teams = list({(t_name, s_name, g_val) for _, _, t_name, _, s_name, _, g_val in player_data if t_name})
        prefetch_unique_team_schedules(unique_teams)

        # 2. Tải bảng điểm trực tiếp các giải lớn
        live_map = get_live_scores_map()

        # 3. Quét tin tức và dữ liệu trận đấu
        def _sync_player(task):
            p_id, p_name, p_team, p_country, p_sport, p_aliases, p_gender = task
            try:
                sched = fetch_real_schedule(p_team, p_sport, player_name=p_name, gender=p_gender)
                m_name = sched["match_name"] if sched else "Chưa có dữ liệu lịch đấu"
                m_date = sched["match_date"] if sched else None
                m_state = sched.get("match_state", "pre") if sched else "pre"
                m_res = sched.get("match_result") if sched else None
                h_played = sched.get("has_played", False) if sched else False
                ev_id = sched.get("event_id") if sched else None
                m_comp = sched.get("competition") if sched else ""

                # Bổ sung thông tin từ live_map an toàn (whole-word + đối chiếu event_id & đối thủ)
                live_info = find_matching_live_score(live_map, p_team, event_id=ev_id, match_name=m_name)

                if live_info:
                    if not ev_id:
                        ev_id = live_info.get("event_id")
                    if not m_comp or m_comp == "Giải đấu":
                        m_comp = live_info.get("competition", m_comp)
                    if live_info.get("state") in ["in", "post"]:
                        m_state = live_info.get("state")
                    if live_info.get("match_result"):
                        m_res = live_info.get("match_result")

                news_entries = []
                if update_news:
                    news_entries = fetch_player_news_entries(p_name, p_aliases, p_country, sport_name=p_sport)

                p_news_titles = [ne['title'] for ne in news_entries] if news_entries else None
                stats_info = fetch_player_match_stats(
                    p_name, p_sport, p_team, event_id=ev_id, match_state=m_state, news_titles=p_news_titles,
                    match_date_utc=m_date.strftime("%Y-%m-%dT%H:%M:%SZ") if m_date else None,
                    match_name=m_name
                )

                return (p_id, m_name, m_date, m_state, m_res, h_played, stats_info, m_comp, news_entries, ev_id)
            except Exception:
                return (p_id, None, None, "pre", None, False, {}, "", [], None)

        player_workers = min(3, max(1, len(player_data)))
        with concurrent.futures.ThreadPoolExecutor(max_workers=player_workers) as ex:
            results = list(ex.map(_sync_player, player_data))

        # Ghi nhận kết quả vào cơ sở dữ liệu bằng phiên DB mới (tránh lỗi SSL unexpected eof sau khi cào mạng lâu)
        from backend.core.db.session import SessionLocal, engine
        from sqlalchemy.exc import OperationalError

        def _persist_results(write_db: Session):
            all_p_ids = [r[0] for r in results]
            cutoff_30d = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(days=30)
            existing_perfs = write_db.query(MatchPerformance).filter(
                MatchPerformance.player_id.in_(all_p_ids),
                MatchPerformance.match_date >= cutoff_30d
            ).all() if all_p_ids else []
            perf_map = {(p.player_id, p.match_name): p for p in existing_perfs}

            # Chỉ tải 3 cột nhẹ (player_id, title, source_url) trong 30 ngày gần nhất để lọc trùng siêu nhanh, tránh rớt SSL
            existing_news_rows = write_db.query(
                PlayerNews.player_id, PlayerNews.title, PlayerNews.source_url
            ).filter(
                PlayerNews.player_id.in_(all_p_ids),
                PlayerNews.published_at >= cutoff_30d
            ).all() if all_p_ids else []
            news_urls_by_player = collections.defaultdict(set)
            news_titles_by_player = collections.defaultdict(set)
            from backend.modules.players.services.news_service import normalize_news_title
            for n_pid, n_title, n_url in existing_news_rows:
                if n_url:
                    news_urls_by_player[n_pid].add(n_url)
                if n_title:
                    nt_norm = normalize_news_title(n_title)
                    if nt_norm:
                        news_titles_by_player[n_pid].add(nt_norm)

            for p_id, m_name, m_date, m_state, m_res, h_played, stats_info, m_comp, news_entries, ev_id in results:
                now_utc = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
                is_future = bool(m_date and m_date >= now_utc)
                # Chỉ lưu vào match_performances khi trận đã/đang diễn ra (in/post); không tạo bản ghi nháp rỗng 'pre'
                if m_name and not is_future and m_state in ("in", "post"):
                    actual_played = stats_info.get("has_played", h_played)
                    m_date_str = (m_date + datetime.timedelta(hours=7)).strftime("%Y-%m-%d") if m_date else None
                    p_rating = stats_info.get("rating")
                    p_stats = stats_info.get("stats_text")
                    p_tags = stats_info.get("tags", [])
                    ev_id_str = str(ev_id) if ev_id else None

                    perf = perf_map.get((p_id, m_name))
                    if not perf:
                        perf = MatchPerformance(
                            player_id=p_id,
                            match_name=m_name,
                            match_date=m_date,
                            date_str=m_date_str,
                            match_state=m_state,
                            match_result=m_res,
                            has_played=actual_played,
                            performance_rating=p_rating,
                            player_stats=p_stats,
                            impression_tags=", ".join(p_tags),
                            competition=m_comp,
                            event_id=ev_id_str,
                        )
                        write_db.add(perf)
                        perf_map[(p_id, m_name)] = perf
                    else:
                        perf.match_name = m_name
                        perf.match_date = m_date
                        perf.date_str = m_date_str
                        perf.match_state = m_state
                        perf.match_result = m_res
                        perf.has_played = actual_played
                        perf.performance_rating = p_rating
                        perf.player_stats = p_stats
                        perf.impression_tags = ", ".join(p_tags)
                        perf.competition = m_comp
                        if ev_id_str and not perf.event_id:
                            perf.event_id = ev_id_str

                if news_entries:
                    existing_urls = news_urls_by_player[p_id]
                    existing_titles = news_titles_by_player[p_id]
                    for item in news_entries:
                        norm_t = normalize_news_title(item["title"])
                        if item["source_url"] in existing_urls:
                            continue
                        if norm_t and norm_t in existing_titles:
                            continue
                        news_item = PlayerNews(
                            player_id=p_id,
                            title=item["title"],
                            source_url=item["source_url"],
                            news_type=item["news_type"],
                            region=item["region"],
                            published_at=item["published_at"]
                        )
                        write_db.add(news_item)
                        existing_urls.add(item["source_url"])
                        if norm_t:
                            existing_titles.add(norm_t)

            write_db.commit()
            # Tự động dọn dẹp các bài báo cũ quá 30 ngày để tối ưu kích thước DB và bộ nhớ RAM
            try:
                cleanup_expired_news(write_db, days=30)
            except Exception:
                pass

        for _attempt in range(2):
            fresh_db = SessionLocal()
            try:
                _persist_results(fresh_db)
                break
            except OperationalError:
                try:
                    fresh_db.rollback()
                except Exception:
                    pass
                engine.dispose()
                if _attempt == 1:
                    raise
            finally:
                fresh_db.close()

        try:
            from backend.core.routers.dashboard import invalidate_dashboard_cache
            invalidate_dashboard_cache()
        except Exception:
            pass
        import gc
        gc.collect()
        try:
            import ctypes
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except Exception:
            pass
        return {"count": len(players), "status": "completed"}
    finally:
        _SYNC_LOCK.release()


def cleanup_expired_news(db: Session, days: int = 30) -> int:
    """
    Dọn dẹp tự động (Retention Policy): Xóa các bản tin cũ hơn `days` ngày (mặc định 30 ngày)
    trong bảng PlayerNews và NationalTeamNews để tránh cồng kềnh database và giảm thiểu dung lượng RAM.
    """
    try:
        from backend.core.db.models import PlayerNews, NationalTeamNews
        cutoff_dt = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) - datetime.timedelta(days=days)
        deleted_players = db.query(PlayerNews).filter(PlayerNews.published_at < cutoff_dt).delete(synchronize_session=False)
        deleted_nts = db.query(NationalTeamNews).filter(NationalTeamNews.published_at < cutoff_dt).delete(synchronize_session=False)
        db.commit()
        return deleted_players + deleted_nts
    except Exception:
        db.rollback()
        return 0

