const REGION_FLAGS = {
    'US': { flag: '🇺🇸', label: 'Báo Quốc Tế (US)' },
    'JP': { flag: '🇯🇵', label: 'Báo Nhật Bản (JP)' },
    'KR': { flag: '🇰🇷', label: 'Báo Hàn Quốc (KR)' },
    'FR': { flag: '🇫🇷', label: 'Báo Pháp (FR)' },
    'ES': { flag: '🇪🇸', label: 'Báo Tây Ban Nha (ES)' },
    'GB': { flag: '🇬🇧', label: 'Báo Anh (GB)' },
    'DE': { flag: '🇩🇪', label: 'Báo Đức (DE)' },
    'IT': { flag: '🇮🇹', label: 'Báo Ý (IT)' },
    'BR': { flag: '🇧🇷', label: 'Báo Brazil (BR)' },
    'AR': { flag: '🇦🇷', label: 'Báo Argentina (AR)' },
    'PT': { flag: '🇵🇹', label: 'Báo Bồ Đào Nha (PT)' },
    'VN': { flag: '🇻🇳', label: 'Báo Việt Nam (VN)' }
};

window.activePlayersMap = {};

const NEWS_CATEGORIES = {
    match: { label: 'Thi đấu', icon: '⚽', color: 'bg-emerald-950/80 text-emerald-300 border-emerald-800/80' },
    transfer: { label: 'Chuyển nhượng', icon: '🔄', color: 'bg-rose-950/80 text-rose-300 border-rose-800/80' },
    transfer_rumor: { label: 'Chuyển nhượng', icon: '🔄', color: 'bg-rose-950/80 text-rose-300 border-rose-800/80' },
    statement: { label: 'Phát biểu', icon: '🎙️', color: 'bg-purple-950/80 text-purple-300 border-purple-800/80' },
    analysis: { label: 'Chuyên môn', icon: '📊', color: 'bg-blue-950/80 text-blue-300 border-blue-800/80' },
    side_news: { label: 'Bên lề', icon: '📰', color: 'bg-gray-800/80 text-gray-300 border-gray-700/80' }
};

let selectedNewsCategories = new Set(); // Rỗng = "Tất cả"

function renderCardNewsBadges(p, customNewsList = null, customMatch = null) {
    let count = 0;
    
    if (customNewsList !== null) {
        count = customNewsList.length;
    } else if (customMatch) {
        count = (customMatch.news || []).length;
    } else if (p) {
        const matchNews = (p.details && p.details.news) ? p.details.news : [];
        if (matchNews.length > 0) {
            count = matchNews.length;
        } else {
            // Cơ chế fallback: Nếu trận đấu hôm nay chưa diễn ra hoặc chưa có bài viết riêng,
            // lấy số lượng tin tức 24h qua và hiển thị chuẩn theo số bài báo (📰 X bài báo)
            const news24h = (p.details && p.details.news_24h) ? p.details.news_24h : [];
            if (news24h.length > 0) {
                count = news24h.length;
            }
        }
    }

    if (count === 0) {
        return '<span class="text-xs text-gray-500">Chưa có tin mới</span>';
    }

    const badgeClass = 'bg-blue-900/60 text-blue-300 border border-blue-700/60 font-semibold';
    return `<span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs ${badgeClass} shadow-sm" title="Báo chí liên quan (xoay quanh trận đấu hoặc tin tức mới trong 24h)">
        <span>📰</span>
        <span>${count} bài báo</span>
    </span>`;
}

const IANA_TZ_MAP = {
    'JST': 'Asia/Tokyo',
    'KST': 'Asia/Seoul',
    'ICT': 'Asia/Ho_Chi_Minh',
    'VN': 'Asia/Ho_Chi_Minh',
    'CET': 'Europe/Paris',
    'CEST': 'Europe/Berlin',
    'BST': 'Europe/London',
    'EDT': 'America/New_York',
    'EST': 'America/New_York',
    'PDT': 'America/Los_Angeles',
    'PST': 'America/Los_Angeles',
    'CDT': 'America/Chicago',
    'CST': 'America/Chicago',
    'ART': 'America/Argentina/Buenos_Aires',
    'BRT': 'America/Sao_Paulo',
};

function formatMatchTimezones(utcDateStr, targetTz, flagStr) {
    if (!utcDateStr) return { vnTime: 'N/A', localTime: 'N/A', tzLabel: 'Giờ bản địa', countryFlag: flagStr || '📍' };
    
    // Đảm bảo định dạng UTC chuẩn ISO-8601 (có hậu tố Z) để trình duyệt không diễn giải nhầm thành giờ địa phương
    let s = String(utcDateStr).trim();
    if (!s.endsWith('Z') && !/[+-]\d{2}(:\d{2})?$/.test(s)) {
        s += 'Z';
    }
    const d = new Date(s);
    if (isNaN(d.getTime())) return { vnTime: 'N/A', localTime: 'N/A', tzLabel: 'Giờ bản địa', countryFlag: flagStr || '📍' };

    const vnTime = new Intl.DateTimeFormat('vi-VN', {
        timeZone: 'Asia/Ho_Chi_Minh',
        hour: '2-digit', minute: '2-digit',
        day: '2-digit', month: '2-digit', year: 'numeric',
        hour12: false
    }).format(d);

    const tzKey = (targetTz || '').trim();
    let resolvedIana = IANA_TZ_MAP[tzKey] || (tzKey.includes('/') ? tzKey : null);
    if (!resolvedIana) {
        const utcMatch = tzKey.match(/^(?:UTC|GMT)\s*([+-])\s*(\d{1,2})(?::?00)?$/i);
        if (utcMatch) {
            const sign = utcMatch[1] === '+' ? '-' : '+'; // Etc/GMT signs are inverted vs UTC
            const hrs = parseInt(utcMatch[2], 10);
            resolvedIana = hrs === 0 ? 'UTC' : `Etc/GMT${sign}${hrs}`;
        } else {
            resolvedIana = 'Asia/Ho_Chi_Minh';
        }
    }
    let tzLabel = `Giờ ${tzKey ? tzKey.split('/').pop().replace('_', ' ') : 'bản địa'}`;
    let countryFlag = flagStr || '📍';
    
    let localTime = 'N/A';
    try {
        localTime = new Intl.DateTimeFormat('vi-VN', {
            timeZone: resolvedIana,
            hour: '2-digit', minute: '2-digit',
            day: '2-digit', month: '2-digit', year: 'numeric',
            hour12: false
        }).format(d);
    } catch(e) {
        localTime = vnTime;
    }

    return { vnTime, localTime, tzLabel, countryFlag };
}

// Modal Helpers complying with HTML dialog standard (modern-web-guidance)
function showNativeModal(el) {
    if (!el) return;
    if (typeof el.showModal === 'function') {
        if (!el.open) el.showModal();
    } else {
        el.classList.remove('hidden');
    }
}

function closeNativeModal(el) {
    if (!el) return;
    if (typeof el.close === 'function') {
        if (el.open) el.close();
    } else {
        el.classList.add('hidden');
    }
}

let currentActiveTab = 'active';

function switchTab(tab) {
    const applyTabSwitch = () => {
        currentActiveTab = tab;
        
        // Clear date filter results panel
        const dateResults = document.getElementById('dateFilteredResultsPanel');
        if (dateResults && !dateResults.classList.contains('hidden')) {
            dateResults.classList.add('hidden');
        }
        const badgeLabel = document.getElementById('activeDateBadgeLabel');

        if (tab === 'active') {
            // When clicking Today's Activities, date filter jumps directly to Today
            const todayStr = getTodayVNDateStr();
            const todayParts = todayStr.split('-');
            const todayYear = parseInt(todayParts[0], 10) || 2026;

            selectedCalendarDate = todayStr;
            if (selectedCalendarYear !== todayYear) {
                selectedCalendarYear = todayYear;
                renderCalendarTimeline();
            }

            const picker = document.getElementById('topDatePicker');
            if (picker) picker.value = todayStr;
            const displayInput = document.getElementById('topDatePickerDisplay');
            if (displayInput) displayInput.value = `${todayParts[2]}/${todayParts[1]}/${todayParts[0]}`;
            const yearSelect = document.getElementById('calendarYearSelect');
            if (yearSelect) yearSelect.value = String(todayYear);

            if (badgeLabel) {
                badgeLabel.innerText = `Hôm nay: ${todayParts[2]}/${todayParts[1]}/${todayParts[0]}`;
                badgeLabel.classList.remove('hidden');
            }

            const container = document.getElementById('topDateStripContainer');
            if (container) {
                container.querySelectorAll('button').forEach(btn => {
                    const btnDate = btn.getAttribute('data-date');
                    const isToday = (btnDate === todayStr);
                    btn.className = isToday 
                        ? "scroll-snap-item shrink-0 flex flex-col items-center justify-center min-w-[58px] sm:min-w-[62px] p-2 rounded-xl border text-center transition-all cursor-pointer border-emerald-500 bg-emerald-950/80 ring-2 ring-emerald-500/50 shadow-md shadow-emerald-500/20"
                        : "scroll-snap-item shrink-0 flex flex-col items-center justify-center min-w-[58px] sm:min-w-[62px] p-2 rounded-xl border text-center transition-all cursor-pointer border-gray-800 bg-gray-900/60 hover:border-gray-700 hover:bg-gray-800/80";
                });
                const activeBtn = document.getElementById(`topDateBtn_${todayStr}`);
                if (activeBtn) {
                    activeBtn.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
                }
            }
        } else {
            if (badgeLabel) badgeLabel.classList.add('hidden');
            selectedCalendarDate = null;
            const picker = document.getElementById('topDatePicker');
            if (picker) picker.value = '';
            const displayInput = document.getElementById('topDatePickerDisplay');
            if (displayInput) displayInput.value = '';

            const container = document.getElementById('topDateStripContainer');
            if (container) {
                container.querySelectorAll('button').forEach(btn => {
                    const isToday = btn.getAttribute('data-today') === 'true';
                    btn.className = isToday 
                        ? "scroll-snap-item shrink-0 flex flex-col items-center justify-center min-w-[58px] sm:min-w-[62px] p-2 rounded-xl border text-center transition-all cursor-pointer border-emerald-500/80 bg-gray-900/90 hover:bg-gray-800" 
                        : "scroll-snap-item shrink-0 flex flex-col items-center justify-center min-w-[58px] sm:min-w-[62px] p-2 rounded-xl border text-center transition-all cursor-pointer border-gray-800 bg-gray-900/60 hover:border-gray-700 hover:bg-gray-800/80";
                });
            }
        }

        const activeTabBtn = document.getElementById('tabActiveBtn');
        const upcomingTabBtn = document.getElementById('tabUpcomingBtn');
        const noMatchTabBtn = document.getElementById('tabNoMatchBtn');
        const scheduleTabBtn = document.getElementById('tabScheduleBtn');
        const news24hTabBtn = document.getElementById('tabNews24hBtn');

        const activePanel = document.getElementById('activeTabPanel');
        const upcomingPanel = document.getElementById('upcomingTabPanel');
        const noMatchPanel = document.getElementById('noMatchTabPanel');
        const schedulePanel = document.getElementById('scheduleTabPanel');
        const news24hPanel = document.getElementById('news24hTabPanel');

        const activeClass = "tab-btn py-3 px-1 border-b-2 font-semibold text-sm flex items-center gap-2 border-blue-500 text-blue-400 transition-colors duration-150";
        const inactiveClass = "tab-btn py-3 px-1 border-b-2 font-semibold text-sm flex items-center gap-2 border-transparent text-gray-400 hover:text-gray-200 hover:border-gray-700 transition-colors duration-150";

        if (activeTabBtn) activeTabBtn.className = tab === 'active' ? activeClass : inactiveClass;
        if (upcomingTabBtn) upcomingTabBtn.className = tab === 'upcoming' ? activeClass : inactiveClass;
        if (noMatchTabBtn) noMatchTabBtn.className = tab === 'no_match' ? activeClass : inactiveClass;
        if (scheduleTabBtn) scheduleTabBtn.className = tab === 'schedule' ? activeClass : inactiveClass;
        if (news24hTabBtn) news24hTabBtn.className = tab === 'news24h' ? activeClass : inactiveClass;

        [activePanel, upcomingPanel, noMatchPanel, schedulePanel, news24hPanel].forEach(p => {
            if (p) p.classList.add('hidden');
        });

        if (tab === 'active' && activePanel) activePanel.classList.remove('hidden');
        else if (tab === 'upcoming' && upcomingPanel) upcomingPanel.classList.remove('hidden');
        else if (tab === 'no_match' && noMatchPanel) noMatchPanel.classList.remove('hidden');
        else if (tab === 'schedule' && schedulePanel) schedulePanel.classList.remove('hidden');
        else if (tab === 'news24h' && news24hPanel) {
            news24hPanel.classList.remove('hidden');
            renderNews24hTab();
        }
    };

    if (document.startViewTransition) {
        document.startViewTransition(applyTabSwitch);
    } else {
        applyTabSwitch();
    }
}

function isSameTeamName(teamA, teamB) {
    if (!teamA || !teamB) return false;
    const a = String(teamA).toLowerCase().trim();
    const b = String(teamB).toLowerCase().trim();
    if (a === b) return true;

    const aliases = [
        ['los angeles clippers', 'la clippers', 'clippers'],
        ['los angeles lakers', 'la lakers', 'lakers'],
        ['los angeles fc', 'lafc', 'la fc', 'los angeles football club'],
        ['los angeles galaxy', 'la galaxy', 'galaxy'],
        ['manchester united', 'man utd', 'man united'],
        ['manchester city', 'man city'],
        ['ac milan', 'milan'],
        ['internazionale', 'inter milan', 'inter'],
        ['real madrid', 'real'],
        ['atletico madrid', 'atlético madrid', 'atletico'],
        ['bayern munich', 'bayern münchen', 'bayern', 'fc bayern'],
        ['schalke 04', 'schalke', 'fc schalke 04', 's04'],
        ['real sociedad', 'sociedad', 'la real'],
        ['brighton & hove albion', 'brighton and hove albion', 'brighton'],
        ['aston villa', 'villa', 'avfc'],
        ['eintracht frankfurt', 'frankfurt', 'sge'],
        ['mainz 05', 'fsv mainz', 'mainz'],
        ['beşiktaş', 'besiktas', 'bjk'],
        ['chicago white sox', 'white sox', 'chisox'],
        ['chicago cubs', 'cubs'],
        ['boston red sox', 'red sox'],
        ['los angeles dodgers', 'la dodgers', 'dodgers'],
        ['toronto blue jays', 'blue jays', 'jays']
    ];
    for (const group of aliases) {
        if (group.some(x => a.includes(x)) && group.some(x => b.includes(x))) return true;
    }
    const cityPairs = [
        [['clippers'], ['lakers']],
        [['lafc', 'los angeles fc'], ['la galaxy', 'galaxy']],
        [['city', 'manchester city'], ['united', 'manchester united']],
        [['ac milan'], ['inter']],
        [['real'], ['atletico']],
        [['white sox'], ['cubs']],
        [['dortmund', 'bvb'], ['mönchengladbach', 'monchengladbach', 'gladbach']]
    ];
    for (const [g1, g2] of cityPairs) {
        if ((g1.some(x => a.includes(x)) && g2.some(x => b.includes(x))) ||
            (g2.some(x => a.includes(x)) && g1.some(x => b.includes(x)))) {
            return false;
        }
    }
    const stopWords = ['fc', 'cf', 'sc', 'the', 'de', 'la', 'los', 'san', 'st', 'angeles', 'city', 'york', 'town', 'club', 'united', 'real', 'madrid', 'milan', 'borussia'];
    const wA = a.replace(/[^a-z0-9\s]/g, '').split(/\s+/).filter(w => !stopWords.includes(w));
    const wB = b.replace(/[^a-z0-9\s]/g, '').split(/\s+/).filter(w => !stopWords.includes(w));
    return wA.some(w => w.length >= 4 && wB.includes(w));
}

function getOpponentName(matchName, playerTeam) {
    if (!matchName) return 'Chưa rõ đối thủ';
    let raw = matchName.trim();
    if (raw.startsWith('@ ') || raw.startsWith('vs ') || raw.startsWith('vs. ')) {
        const prefix = raw.startsWith('@ ') ? '@ ' : 'vs ';
        const opponent = raw.substring(prefix.length).trim();
        if (playerTeam && isSameTeamName(opponent, playerTeam)) {
            return 'Chưa rõ đối thủ';
        }
        return raw;
    }
    let parts = [];
    let isAway = false;
    if (raw.includes(' at ')) {
        parts = raw.split(' at ');
        isAway = true;
    } else if (raw.includes(' vs. ')) {
        parts = raw.split(' vs. ');
    } else if (raw.includes(' vs ')) {
        parts = raw.split(' vs ');
    } else if (raw.includes(' - ')) {
        parts = raw.split(' - ');
    }

    if (parts.length === 2) {
        const p1 = parts[0].trim();
        const p2 = parts[1].trim();
        const p1IsPlayer = playerTeam && isSameTeamName(p1, playerTeam);
        const p2IsPlayer = playerTeam && isSameTeamName(p2, playerTeam);
        
        if (p1IsPlayer && !p2IsPlayer) {
            return isAway ? `@ ${p2}` : `vs ${p2}`;
        } else if (p2IsPlayer && !p1IsPlayer) {
            return isAway ? `vs ${p1}` : `@ ${p1}`;
        } else {
            return isAway ? `@ ${p2}` : `vs ${p2}`;
        }
    }
    return raw.startsWith('@ ') || raw.startsWith('vs ') ? raw : `vs ${raw}`;
}

function renderTagBadge(tag) {
    if (!tag) return '';
    const t = tag.trim();

    let label = t;
    let customTooltip = null;
    if (t.includes('::')) {
        const parts = t.split('::');
        label = parts[0].trim();
        customTooltip = parts[1].trim();
    }

    // Clean simplified tier badge (ĐTQG, U23, U21, U20, U19, U18, U17, Tuyển trẻ) - Bỏ JP/KR thừa
    let cleanTier = label.replace(/^(JP|KR)\s*[-•:]*\s*/i, '').trim();
    if (cleanTier.toLowerCase() === 'senior' || cleanTier.toLowerCase().includes('đội tuyển quốc gia')) {
        cleanTier = 'ĐTQG';
    } else if (cleanTier.toLowerCase().includes('u23')) {
        cleanTier = 'U23';
    } else if (cleanTier.toLowerCase().includes('u20')) {
        cleanTier = 'U20';
    } else if (cleanTier.toLowerCase().includes('u19')) {
        cleanTier = 'U19';
    } else if (cleanTier.toLowerCase().includes('u18')) {
        cleanTier = 'U18';
    } else if (cleanTier.toLowerCase().includes('u17')) {
        cleanTier = 'U17';
    } else if (cleanTier.toLowerCase().includes('u21')) {
        cleanTier = 'U21';
    } else if (cleanTier.toLowerCase().includes('tuyển trẻ') || cleanTier.toLowerCase() === 'youth') {
        cleanTier = 'Tuyển trẻ';
    }

    if (['ĐTQG', 'U23', 'U21', 'U20', 'U19', 'U18', 'U17', 'Tuyển trẻ'].includes(cleanTier)) {
        return '';
    }

    const tLow = label.toLowerCase();
    if (['đánh đôi', 'đôi', 'đôi nam nữ', 'sân nhà', 'sân khách'].includes(tLow)) {
        return '';
    }

    // 1. Chấn thương (Phân biệt rõ nhẹ vs nặng theo NBA, MLB, Bóng đá với Tooltip chi tiết)
    const isInjury = (
        tLow.includes('chấn thương') || tLow.includes('questionable') || tLow.includes('probable') || 
        tLow.includes('doubtful') || tLow.includes('day-to-day') || tLow.includes('nghi ngờ') ||
        tLow.includes('-day il') || tLow.includes('il10') || tLow.includes('il15') || tLow.includes('il60') || 
        tLow.includes('out for season') || tLow.includes('out') || tLow.includes('treo giò') || 
        tLow.includes('vắng mặt') || tLow.includes('không đăng ký') || tLow.includes('quá tải')
    );

    if (isInjury) {
        let tooltip = customTooltip;
        if (!tooltip) {
            if (tLow.includes('questionable')) tooltip = 'Questionable (50% cơ hội thi đấu): Đang chấn thương nhẹ hoặc đau cơ, cần đánh giá trước giờ bóng lăn';
            else if (tLow.includes('probable')) tooltip = 'Probable (75% cơ hội thi đấu): Chấn thương nhẹ, khả năng cao sẽ thi đấu';
            else if (tLow.includes('doubtful')) tooltip = 'Doubtful (25% cơ hội thi đấu): Chấn thương tiến triển chậm, khả năng ra sân rất thấp';
            else if (tLow.includes('day-to-day')) tooltip = 'Day-To-Day: Chấn thương nhẹ, theo dõi tiến độ hồi phục từng ngày';
            else if (tLow.includes('10-day il') || tLow.includes('il10')) tooltip = '10-Day IL: Danh sách chấn thương 10 ngày (Chấn thương trung bình)';
            else if (tLow.includes('15-day il') || tLow.includes('il15')) tooltip = '15-Day IL: Danh sách chấn thương 15 ngày dành cho Pitcher (MLB)';
            else if (tLow.includes('60-day il') || tLow.includes('il60')) tooltip = '60-Day IL: Danh sách chấn thương 60 ngày (Nghỉ dài hạn)';
            else if (tLow.includes('out for season')) tooltip = 'Out For Season: Chấn thương nghiêm trọng phải phẫu thuật hoặc nghỉ hết mùa giải';
            else if (tLow.includes('out')) tooltip = 'Out: Xác nhận vắng mặt, không thể thi đấu trận này';
            else if (tLow.includes('không đăng ký')) tooltip = 'Không có tên trong danh sách đăng ký thi đấu';
            else if (tLow.includes('treo giò')) tooltip = 'Bị treo giò do án phạt thẻ phạt hoặc kỷ luật';
            else tooltip = 'Tình trạng sức khỏe & chấn thương của vận động viên';
        }

        const isMild = tLow.includes('questionable') || tLow.includes('probable') || tLow.includes('day-to-day') || tLow.includes('đau nhẹ') || tLow.includes('nghi ngờ');
        const colorClass = isMild 
            ? "bg-amber-950/80 text-amber-300 border-amber-700/80 shadow-amber-900/20" 
            : "bg-rose-950/80 text-rose-300 border-rose-800/80 shadow-rose-900/20";
        const icon = isMild ? "⚠️" : "🚨";

        return `<span title="${escapeHtml(tooltip)}" class="inline-flex items-center gap-1 ${colorClass} text-[11px] px-2.5 py-1 rounded-md border font-semibold shadow-sm cursor-help transition-transform hover:scale-105">
            <span>${icon}</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    // 2. Dự bị, Không vào sân, Quyết định HLV, Nghỉ ngơi (Hổ phách / Amber)
    if (tLow.includes('dự bị') || tLow.includes('xoay tua') || tLow.includes('không vào sân') || tLow.includes('nghỉ ngơi') || tLow.includes('không thi đấu')) {
        return `<span class="inline-flex items-center gap-1 bg-amber-950/60 text-amber-300 text-[11px] px-2.5 py-1 rounded-md border border-amber-800/60 font-medium shadow-sm">
            <span>⏱️</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    // 3. Highlight / Milestone / Game Winner / Clutch / MVP / Double-Double / Triple-Double / Phá kỷ lục / Volleyball / Badminton Highlights (Vàng kim rực rỡ kèm giải thích)
    if (tLow.includes('game winner') || tLow.includes('clutch') || tLow.includes('kỷ lục') || tLow.includes('mvp') || 
        tLow.includes('double-double') || tLow.includes('triple-double') || tLow.includes('hattrick') || tLow.includes('cú đúp') || 
        tLow.includes('siêu phẩm') || tLow.includes('bàn quyết định') || tLow.includes('bàn mở tỉ số') || tLow.includes('bàn mở tỷ số') || tLow.includes('bàn ấn định') || tLow.includes('grand slam') || tLow.includes('mưa 3') || 
        tLow.includes('monster block') || tLow.includes('ace') || tLow.includes('top ghi điểm') || tLow.includes('hiệu suất tấn công') ||
        tLow.includes('lội ngược dòng') || tLow.includes('match-point') || tLow.includes('tấn công áp đảo') ||
        tLow.includes('30+') || tLow.includes('40+') || tLow.includes('nghẹt thở')) {
        let icon = '🔥';
        let tooltip = customTooltip || 'Thành tích nổi bật trong trận đấu';
        if (tLow.includes('bàn mở tỉ số') || tLow.includes('bàn mở tỷ số') || tLow.includes('bàn quyết định')) {
            icon = '⚽';
            label = 'Bàn mở tỉ số';
            tooltip = 'Ghi bàn thắng mở tỉ số trận đấu (Khai thông thế bế tắc)';
        } else if (tLow.includes('bàn ấn định')) {
            icon = '🔒';
            tooltip = 'Ghi bàn thắng ấn định kết quả chung cuộc của trận đấu';
        } else if (tLow.includes('game winner')) {
            icon = '🎯';
            tooltip = 'Pha bóng / bàn thắng định đoạt trận đấu (Game Winner / Clutch)';
        } else if (tLow.includes('kỷ lục')) {
            icon = '📜';
            tooltip = 'Kỷ lục thi đấu: Cột mốc hoặc kỷ lục thành tích mới trong sự nghiệp (Career-High / Record-Breaking)';
        } else if (tLow.includes('mvp')) {
            icon = '⭐';
            tooltip = 'Cầu thủ xuất sắc nhất trận đấu (MVP)';
        } else if (tLow.includes('monster block')) {
            icon = '🧱';
            tooltip = 'Pha chắn bóng đơn điểm ghi điểm trực tiếp ngoạn mục (Monster Block)';
        } else if (tLow.includes('ace')) {
            icon = '⚡';
            tooltip = 'Phát bóng ghi điểm trực tiếp (Ace Service)';
        } else if (tLow.includes('top ghi điểm')) {
            icon = '👑';
            tooltip = 'Vận động viên ghi nhiều điểm nhất toàn trận đấu';
        } else if (tLow.includes('lội ngược dòng')) {
            icon = '🌪️';
            tooltip = 'Lội ngược dòng ngoạn mục sau khi bị dẫn trước';
        } else if (tLow.includes('clutch')) {
            icon = '🏹';
            tooltip = 'Thể hiện bản lĩnh ghi điểm ở thời khắc nghẹt thở cuối trận';
        }
        return `<span title="${escapeHtml(tooltip)}" class="inline-flex items-center gap-1 bg-gradient-to-r from-amber-950/90 to-yellow-950/90 text-yellow-300 text-[11px] px-2.5 py-1 rounded-md border border-yellow-600/70 font-bold shadow-sm cursor-help transition-transform hover:scale-105">
            <span>${icon}</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    // 4. Đội tuyển Quốc gia & Đội trẻ: Giao hữu, Kết quả (Thắng/Hòa/Thua), Giữ sạch lưới, Vòng đấu, Địa điểm (Sân nhà/khách)
    if (tLow === 'giao hữu' || tLow.includes('giao hữu')) {
        return `<span title="Trận đấu giao hữu quốc tế / thử nghiệm đội hình" class="inline-flex items-center gap-1 bg-slate-800 text-slate-200 text-[11px] px-2.5 py-1 rounded-md border border-slate-700 font-semibold shadow-sm">
            <span>🤝</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.startsWith('thắng ') || tLow === 'thắng' || tLow.includes('chiến thắng')) {
        return `<span title="Đội tuyển giành chiến thắng chung cuộc" class="inline-flex items-center gap-1 bg-emerald-950/90 text-emerald-300 text-[11px] px-2.5 py-1 rounded-md border border-emerald-700/80 font-bold shadow-sm">
            <span>🏆</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.startsWith('hòa ') || tLow === 'hòa') {
        return `<span title="Trận đấu kết thúc với tỉ số hòa" class="inline-flex items-center gap-1 bg-gray-800 text-gray-300 text-[11px] px-2.5 py-1 rounded-md border border-gray-700 font-medium shadow-sm">
            <span>🤝</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.startsWith('thua ') || tLow === 'thua') {
        return `<span title="Đội tuyển thất bại ở trận đấu này" class="inline-flex items-center gap-1 bg-rose-950/70 text-rose-300 text-[11px] px-2.5 py-1 rounded-md border border-rose-900/60 font-medium shadow-sm">
            <span>🔻</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('sạch lưới')) {
        return `<span title="Hàng thủ xuất sắc không để thủng lưới bàn nào (Clean Sheet)" class="inline-flex items-center gap-1 bg-teal-950/80 text-teal-300 text-[11px] px-2.5 py-1 rounded-md border border-teal-800/80 font-semibold shadow-sm">
            <span>🛡️</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('thắng đậm')) {
        return `<span title="Chiến thắng cách biệt lớn từ 3 bàn/điểm trở lên" class="inline-flex items-center gap-1 bg-amber-950/90 text-amber-300 text-[11px] px-2.5 py-1 rounded-md border border-amber-700/80 font-bold shadow-sm">
            <span>🔥</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow === 'không lên tuyển') {
        return `<span title="VĐV không được triệu tập lên Đội tuyển Quốc gia ở đợt tập trung / giải đấu này" class="inline-flex items-center gap-1 bg-slate-900/90 text-slate-300 text-[11px] px-2.5 py-1 rounded-md border border-slate-700/80 font-medium shadow-sm">
            <span>🚫</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('vắng mặt đtqg')) {
        return `<span title="Vắng mặt đợt tập trung ĐTQG do chấn thương" class="inline-flex items-center gap-1 bg-amber-950/80 text-amber-300 text-[11px] px-2.5 py-1 rounded-md border border-amber-700/70 font-medium shadow-sm">
            <span>🚑</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('walkover') || tLow.includes('bỏ cuộc')) {
        return `<span title="Trận đấu kết thúc do bỏ cuộc (Walkover)" class="inline-flex items-center gap-1 bg-gray-900/90 text-gray-300 text-[11px] px-2.5 py-1 rounded-md border border-gray-700 font-medium shadow-sm">
            <span>🏳️</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('chung kết') || tLow.includes('bán kết') || tLow.includes('tứ kết')) {
        return `<span class="inline-flex items-center gap-1 bg-purple-950/80 text-purple-300 text-[11px] px-2.5 py-1 rounded-md border border-purple-800/80 font-bold shadow-sm">
            <span>🎖️</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (/^vòng\s+(\d+|1\/\d+)/.test(tLow) || tLow.includes('vòng bảng') || tLow.includes('vòng loại') || tLow.includes('play-off') || tLow.includes('super round') || tLow.includes('tranh hạng 3')) {
        return `<span class="inline-flex items-center gap-1 bg-indigo-950/80 text-indigo-300 text-[11px] px-2.5 py-1 rounded-md border border-indigo-800/70 font-semibold shadow-sm">
            <span>🏅</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow === 'sân nhà' || tLow.includes('sân nhà') || tLow === 'sân khách' || tLow.includes('sân khách')) {
        return '';
    }

    if (tLow.includes('triệu tập')) {
        return `<span title="Danh sách tập trung ĐTQG / Tuyển trẻ" class="inline-flex items-center gap-1 bg-cyan-950/80 text-cyan-300 text-[11px] px-2.5 py-1 rounded-md border border-cyan-800/80 font-semibold shadow-sm">
            <span>📋</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('chờ lịch') || tLow.includes('nghỉ đợt')) {
        return `<span class="inline-flex items-center gap-1 bg-gray-900/90 text-gray-400 text-[11px] px-2.5 py-1 rounded-md border border-gray-800 font-medium shadow-sm">
            <span>⏳</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow === 'sắp thi đấu' || tLow === 'sắp diễn ra') {
        return `<span class="inline-flex items-center gap-1 bg-sky-950/80 text-sky-300 text-[11px] px-2.5 py-1 rounded-md border border-sky-800/60 font-medium shadow-sm">
            <span>⏱️</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    // 5. Vị trí đặc thù Bóng chuyền, Cầu lông, Bóng bàn: OH, OP, MB, S, L, Đơn nam, Đơn nữ
    if (tLow.includes('chủ công') || tLow.includes('đối chuyền') || tLow.includes('phụ công') || 
        tLow.includes('chuyền hai') || tLow.includes('libero') || tLow.includes('đơn nam') || tLow.includes('đơn nữ') ||
        tLow.includes('tứ kết') || tLow.includes('bán kết')) {
        let icon = '🏐';
        if (tLow.includes('đơn nam') || tLow.includes('đơn nữ') || tLow.includes('tứ kết') || tLow.includes('bán kết')) {
            icon = tLow.includes('bàn') ? '🏓' : '🏸';
        }
        return `<span class="inline-flex items-center gap-1 bg-indigo-950/80 text-indigo-300 text-[11px] px-2.5 py-1 rounded-md border border-indigo-800/70 font-semibold shadow-sm">
            <span>${icon}</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    // 6. Sự kiện trận đấu đặc biệt: Thẻ đỏ, Thẻ vàng, Phản lưới, Cứu thua, Bàn thắng, Kiến tạo
    if (tLow.includes('thẻ đỏ') || tLow.includes('red card')) {
        return `<span title="Bị phạt thẻ đỏ truất quyền thi đấu" class="inline-flex items-center gap-1 bg-rose-950/90 text-rose-300 text-[11px] px-2.5 py-1 rounded-md border border-rose-700/80 font-bold shadow-sm">
            <span>🟥</span><span>Thẻ đỏ</span>
        </span>`;
    }

    if (tLow.includes('thẻ vàng') || tLow.includes('yellow card')) {
        return `<span title="Nhận thẻ vàng cảnh cáo" class="inline-flex items-center gap-1 bg-amber-950/80 text-amber-300 text-[11px] px-2.5 py-1 rounded-md border border-amber-700/70 font-semibold shadow-sm">
            <span>🟨</span><span>Thẻ vàng</span>
        </span>`;
    }

    if (tLow.includes('phản lưới') || tLow.includes('own goal')) {
        return `<span title="Bàn phản lưới nhà (Own Goal)" class="inline-flex items-center gap-1 bg-rose-950/80 text-rose-300 text-[11px] px-2.5 py-1 rounded-md border border-rose-800/80 font-bold shadow-sm">
            <span>⚠️</span><span>Phản lưới</span>
        </span>`;
    }

    if (tLow.includes('cứu thua') || tLow.includes('saves') || tLow.includes('save')) {
        return `<span title="Số pha cứu thua của thủ môn trong trận đấu" class="inline-flex items-center gap-1 bg-emerald-950/80 text-emerald-300 text-[11px] px-2.5 py-1 rounded-md border border-emerald-800/80 font-semibold shadow-sm">
            <span>🧤</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('bàn thắng') || tLow.includes('kiến tạo') || (tLow.includes('bàn') && !tLow.includes('bóng bàn') && !tLow.includes('vòng bảng')) || tLow.includes('assist')) {
        let icon = (tLow.includes('kiến tạo') || tLow.includes('assist')) ? '👟' : '⚽';
        return `<span class="inline-flex items-center gap-1 bg-emerald-950/80 text-emerald-300 text-[11px] px-2.5 py-1 rounded-md border border-emerald-800/80 font-bold shadow-sm">
            <span>${icon}</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    // 7. Vai trò ra sân, Danh hiệu cá nhân & Kỷ lục
    if (tLow.includes('mvp') || tLow.includes('xuất sắc nhất') || tLow.includes('man of the match') || tLow.includes('player of the match')) {
        return `<span title="Cầu thủ xuất sắc nhất trận đấu" class="inline-flex items-center gap-1 bg-amber-950/90 text-amber-300 text-[11px] px-2.5 py-1 rounded-md border border-amber-600/80 font-bold shadow-sm ring-1 ring-amber-500/30">
            <span>⭐</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('kỷ lục') || tLow.includes('cột mốc') || tLow.includes('milestone') || tLow.includes('record')) {
        return `<span title="Thiết lập cột mốc / kỷ lục ấn tượng" class="inline-flex items-center gap-1 bg-purple-950/80 text-purple-300 text-[11px] px-2.5 py-1 rounded-md border border-purple-800/80 font-bold shadow-sm">
            <span>🎖️</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('đá chính') || tLow.includes('xuất phát') || tLow.includes('starting')) {
        return `<span title="Có tên trong đội hình xuất phát chính thức" class="inline-flex items-center gap-1 bg-emerald-950/80 text-emerald-300 text-[11px] px-2.5 py-1 rounded-md border border-emerald-800/70 font-semibold shadow-sm">
            <span>🟢</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('vào sân')) {
        return `<span title="Được tung vào sân từ ghế dự bị" class="inline-flex items-center gap-1 bg-blue-950/80 text-blue-300 text-[11px] px-2.5 py-1 rounded-md border border-blue-800/70 font-semibold shadow-sm">
            <span>🔄</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('dự bị')) {
        return `<span title="Dự bị" class="inline-flex items-center gap-1 bg-gray-900/80 text-gray-400 text-[11px] px-2.5 py-1 rounded-md border border-gray-700/60 font-medium shadow-sm">
            <span>🪑</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('không đăng ký')) {
        return `<span title="Không có tên trong danh sách đăng ký thi đấu" class="inline-flex items-center gap-1 bg-gray-900/80 text-gray-400 text-[11px] px-2.5 py-1 rounded-md border border-gray-700/60 font-medium shadow-sm">
            <span>⛔</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('chấn thương')) {
        return `<span title="Chấn thương / đang điều trị hồi phục" class="inline-flex items-center gap-1 bg-rose-950/80 text-rose-300 text-[11px] px-2.5 py-1 rounded-md border border-rose-800/70 font-semibold shadow-sm">
            <span>🚑</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    // 8. In-game Stats & Kỹ thuật: Tạo cơ hội, Tắc bóng, Đánh chặn, Thu hồi bóng, Rê bóng, Chuyền bóng
    if (tLow.includes('tạo cơ hội') || tLow.includes('key pass')) {
        return `<span class="inline-flex items-center gap-1 bg-emerald-950/80 text-emerald-300 text-[11px] px-2.5 py-1 rounded-md border border-emerald-800/70 font-medium shadow-sm">
            <span>🎯</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('tắc bóng') || tLow.includes('tackle')) {
        return `<span class="inline-flex items-center gap-1 bg-teal-950/80 text-teal-300 text-[11px] px-2.5 py-1 rounded-md border border-teal-800/70 font-medium shadow-sm">
            <span>🛑</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('đánh chặn') || tLow.includes('interception')) {
        return `<span class="inline-flex items-center gap-1 bg-teal-950/80 text-teal-300 text-[11px] px-2.5 py-1 rounded-md border border-teal-800/70 font-medium shadow-sm">
            <span>🛡️</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('thu hồi bóng') || tLow.includes('recoveries')) {
        return `<span class="inline-flex items-center gap-1 bg-cyan-950/80 text-cyan-300 text-[11px] px-2.5 py-1 rounded-md border border-cyan-800/70 font-medium shadow-sm">
            <span>🔄</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('rê bóng') || tLow.includes('dribble')) {
        return `<span class="inline-flex items-center gap-1 bg-indigo-950/80 text-indigo-300 text-[11px] px-2.5 py-1 rounded-md border border-indigo-800/70 font-medium shadow-sm">
            <span>⚡</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('chuyền bóng') || tLow.includes('chuyền') || tLow.includes('pass')) {
        return `<span class="inline-flex items-center gap-1 bg-emerald-950/80 text-emerald-300 text-[11px] px-2.5 py-1 rounded-md border border-emerald-800/70 font-medium shadow-sm">
            <span>👟</span><span>${escapeHtml(label)}</span>
        </span>`;
    }

    if (tLow.includes('điểm') || tLow.includes('pts') || tLow.includes('reb') || tLow.includes('ast') || 
        tLow.includes('stl') || tLow.includes('blk') || tLow.includes('phút') || 
        tLow.includes('hit') || tLow.includes('home run') || tLow.includes('rbi') || 
        tLow.includes('+/-') || tLow.includes('3pt')) {
        return `<span class="inline-flex items-center gap-1 bg-emerald-950/80 text-emerald-300 text-[11px] px-2.5 py-1 rounded-md border border-emerald-800/70 font-medium shadow-sm">
            <span>${escapeHtml(label)}</span>
        </span>`;
    }

    // 9. Giải đấu chính thức & Mặc định: NBA, Champions League, FIFA U-17 World Cup, WBC, VNL...
    let tourneyIcon = '🏆';
    if (tLow.includes('nba') || tLow.includes('bóng rổ')) tourneyIcon = '🏀';
    else if (tLow.includes('mlb') || tLow.includes('bóng chày') || tLow.includes('wbc')) tourneyIcon = '⚾';
    else if (tLow.includes('vnl') || tLow.includes('bóng chuyền') || tLow.includes('superlega') || tLow.includes('sv.league')) tourneyIcon = '🏐';
    else if (tLow.includes('cầu lông') || tLow.includes('bwf')) tourneyIcon = '🏸';
    else if (tLow.includes('bóng bàn') || tLow.includes('wtt')) tourneyIcon = '🏓';

    return `<span class="inline-flex items-center gap-1 bg-blue-950/80 text-blue-300 text-[11px] px-2.5 py-1 rounded-md border border-blue-800/60 font-semibold shadow-sm">
        <span>${tourneyIcon}</span><span>${escapeHtml(label)}</span>
    </span>`;
}

let currentEntityTypeFilter = 'all'; // 'all' | 'player' | 'national_team'
let currentDashboardSearchQuery = '';

function normalizeNewsTitle(title) {
    if (!title) return '';
    // Loại bỏ tên nguồn/tòa soạn ở cuối tiêu đề (ví dụ: " - VNExpress", " - Chosun Ilbo", " | Báo Thanh Niên")
    const cleaned = title.trim().replace(/\s*[-–|]\s*[^-–|]+$/, '');
    const target = cleaned.length >= 15 ? cleaned : title.trim();
    return target.toLowerCase().replace(/\s+/g, ' ');
}

function normalizeSearchText(str) {
    if (!str) return '';
    return str
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .toLowerCase()
        .trim();
}

function entityMatchesQuery(item, query) {
    if (!query) return true;
    const cleanQuery = normalizeSearchText(query);
    if (!cleanQuery) return true;

    const name = normalizeSearchText(item.name || '');
    const aliases = normalizeSearchText(item.name_aliases || '');
    const shortName = normalizeSearchText(item.short_name || '');
    const team = normalizeSearchText(item.team || '');
    const sport = normalizeSearchText(item.sport || '');
    const country = normalizeSearchText(item.country || '');
    const matchName = normalizeSearchText(item.details?.match || item.next_match || '');

    return name.includes(cleanQuery) ||
           aliases.includes(cleanQuery) ||
           shortName.includes(cleanQuery) ||
           team.includes(cleanQuery) ||
           sport.includes(cleanQuery) ||
           country.includes(cleanQuery) ||
           matchName.includes(cleanQuery);
}

function onDashboardSearchInput(val) {
    currentDashboardSearchQuery = (val || '').trim();
    const clearBtn = document.getElementById('dashboardSearchClearBtn');
    if (clearBtn) {
        if (currentDashboardSearchQuery.length > 0) clearBtn.classList.remove('hidden');
        else clearBtn.classList.add('hidden');
    }

    // Đồng bộ sang thanh tìm kiếm của Tin nhanh 24h để người dùng không phải gõ lại
    const news24hInput = document.getElementById('news24hSearchInput');
    if (news24hInput && news24hInput.value !== val) {
        news24hInput.value = val || '';
        const nClearBtn = document.getElementById('news24hSearchClearBtn');
        if (nClearBtn) {
            if ((val || '').trim().length > 0) nClearBtn.classList.remove('hidden');
            else nClearBtn.classList.add('hidden');
        }
    }

    if (window._fullDashboardRawData) {
        renderDashboardData(window._fullDashboardRawData, false);
    }
}

function clearDashboardSearch() {
    const input = document.getElementById('dashboardSearchInput');
    if (input) input.value = '';
    onDashboardSearchInput('');
}

function onNews24hSearchInput(val) {
    const nClearBtn = document.getElementById('news24hSearchClearBtn');
    if (nClearBtn) {
        if ((val || '').trim().length > 0) nClearBtn.classList.remove('hidden');
        else nClearBtn.classList.add('hidden');
    }

    // Đồng bộ sang thanh tìm kiếm dashboard
    const dashInput = document.getElementById('dashboardSearchInput');
    if (dashInput && dashInput.value !== val) {
        dashInput.value = val || '';
        const dClearBtn = document.getElementById('dashboardSearchClearBtn');
        if (dClearBtn) {
            if ((val || '').trim().length > 0) dClearBtn.classList.remove('hidden');
            else dClearBtn.classList.add('hidden');
        }
        currentDashboardSearchQuery = (val || '').trim();
        if (window._fullDashboardRawData) {
            renderDashboardData(window._fullDashboardRawData, false);
        }
    }

    renderNews24hTab();
}

function clearNews24hSearch() {
    const input = document.getElementById('news24hSearchInput');
    if (input) input.value = '';
    onNews24hSearchInput('');
}

function onDashboardFilterChange() {
    if (window._fullDashboardRawData) {
        renderDashboardData(window._fullDashboardRawData, false);
    } else {
        loadDashboard(false);
    }
}

function showEntityLoadingState(typeLabel = "dữ liệu") {
    const activeContainer = document.getElementById('activeContainer');
    const inactiveContainer = document.getElementById('inactiveContainer');
    const noMatchContainer = document.getElementById('noMatchContainer');
    const scheduleContainer = document.getElementById('scheduleContainer');
    
    const loadingHtml = `
        <div class="col-span-full py-16 flex flex-col items-center justify-center bg-gray-900/60 rounded-2xl border border-gray-800 text-center shadow-lg my-4">
            <div class="relative w-12 h-12 mb-3">
                <div class="w-12 h-12 rounded-full border-4 border-blue-500/20 border-t-blue-500 animate-spin"></div>
            </div>
            <p class="text-sm font-bold text-gray-200">Đang nạp dữ liệu ${escapeHtml(typeLabel)}, vui lòng đợi trong giây lát...</p>
            <p class="text-xs text-gray-400 mt-1">Hệ thống đang đồng bộ và nạp danh sách trực tiếp từ máy chủ</p>
        </div>
    `;
    if (activeContainer) activeContainer.innerHTML = loadingHtml;
    if (inactiveContainer) inactiveContainer.innerHTML = loadingHtml;
    if (noMatchContainer) noMatchContainer.innerHTML = loadingHtml;
    if (scheduleContainer) scheduleContainer.innerHTML = loadingHtml;
}

function setEntityTypeFilter(type) {
    currentEntityTypeFilter = type;
    const allBtn = document.getElementById('entityFilterAllBtn');
    const playersBtn = document.getElementById('entityFilterPlayersBtn');
    const nationalBtn = document.getElementById('entityFilterNationalBtn');

    const activeClass = "px-3.5 py-1.5 rounded-xl text-xs sm:text-sm font-bold flex items-center gap-2 transition-all bg-blue-600 text-white shadow-md shadow-blue-600/30";
    const inactiveClass = "px-3.5 py-1.5 rounded-xl text-xs sm:text-sm font-semibold flex items-center gap-2 transition-all text-gray-400 hover:text-gray-200 hover:bg-gray-800/80";

    if (allBtn) allBtn.className = (type === 'all') ? activeClass : inactiveClass;
    if (playersBtn) playersBtn.className = (type === 'player') ? activeClass : inactiveClass;
    if (nationalBtn) nationalBtn.className = (type === 'national_team') ? activeClass : inactiveClass;

    const typeLabel = (type === 'player') ? 'Vận động viên' : (type === 'national_team' ? 'Đội tuyển & Đội trẻ' : 'Tất cả đối tượng');

    // Nếu đã có cache đầy đủ -> lọc và hiển thị tức thì (0ms)
    if (window._fullDashboardRawData) {
        renderDashboardData(window._fullDashboardRawData, false);
        return;
    }

    showEntityLoadingState(typeLabel);
    loadDashboard(false);
}

let currentTimePhaseFilter = 'all'; // 'all' | 'today' | 'yesterday_evening' | 'yesterday_morning'

function updateTimePhaseFilterBadges(activeList) {
    const counts = {
        all: (activeList || []).length,
        today: 0,
        yesterday_evening: 0,
        yesterday_morning: 0
    };
    (activeList || []).forEach(p => {
        const ph = p.time_phase;
        if (ph === 'today' || ph === 'live') counts.today++;
        else if (ph === 'yesterday_evening') counts.yesterday_evening++;
        else if (ph === 'yesterday_morning') counts.yesterday_morning++;
    });

    const bAll = document.getElementById('phaseCountAllBadge');
    if (bAll) bAll.innerText = counts.all;
    const bToday = document.getElementById('phaseCountTodayBadge');
    if (bToday) bToday.innerText = counts.today;
    const bEve = document.getElementById('phaseCountEveningBadge');
    if (bEve) bEve.innerText = counts.yesterday_evening;
    const bMorn = document.getElementById('phaseCountMorningBadge');
    if (bMorn) bMorn.innerText = counts.yesterday_morning;
}

window.setActiveTimePhaseFilter = function(phase) {
    currentTimePhaseFilter = phase;
    const btnMap = {
        'all': 'phaseFilterAllBtn',
        'today': 'phaseFilterTodayBtn',
        'yesterday_evening': 'phaseFilterEveningBtn',
        'yesterday_morning': 'phaseFilterMorningBtn'
    };
    const activeClasses = ['bg-blue-600', 'text-white', 'border-blue-400', 'shadow-sm'];
    const inactiveClasses = ['bg-gray-950/80', 'text-gray-400', 'border-gray-800'];

    Object.keys(btnMap).forEach(key => {
        const btn = document.getElementById(btnMap[key]);
        if (!btn) return;
        if (key === phase) {
            btn.classList.add(...activeClasses);
            btn.classList.remove(...inactiveClasses);
        } else {
            btn.classList.remove(...activeClasses);
            btn.classList.add(...inactiveClasses);
        }
    });

    if (window.renderActiveCards) {
        window.renderActiveCards(currentTimePhaseFilter);
    }
};

async function loadDashboard(refreshDropdowns = true) {
    if (!window._fullDashboardRawData) {
        const typeLabel = (currentEntityTypeFilter === 'player') ? 'Vận động viên' : (currentEntityTypeFilter === 'national_team' ? 'Đội tuyển & Đội trẻ' : 'Tất cả đối tượng');
        showEntityLoadingState(typeLabel);
    }

    try {
        const res = await fetch('/api/dashboard');
        if (!res.ok) {
            throw new Error(`HTTP ${res.status}: ${res.statusText}`);
        }
        const data = await res.json();
        window._dashboardRetryAttempted = false;
        window._fullDashboardRawData = data;

        renderDashboardData(data, refreshDropdowns);

        // AUTO-HYDRATION GIAI ĐOẠN 2:
        // Sau khi nạp siêu tốc Giai đoạn 1 (D-7 đến D+30), nếu is_full_load = false,
        // Frontend tự động gọi ngầm trong nền /api/dashboard?full=true để nạp trọn vẹn quá khứ sâu & tương lai xa.
        // Cập nhật dữ liệu ngầm mượt mà 100% không reload hay làm gián đoạn người dùng.
        if (data && data.is_full_load === false && !window._isHydratingPhase2) {
            window._isHydratingPhase2 = true;
            console.log("[Auto-Hydration] Đang kích hoạt nạp ngầm Giai đoạn 2 (Toàn bộ quá khứ sâu & tương lai xa)...");
            setTimeout(async () => {
                try {
                    const fullRes = await fetch('/api/dashboard?full=true');
                    if (fullRes.ok) {
                        const fullData = await fullRes.json();
                        if (fullData && fullData.is_full_load) {
                            console.log("[Auto-Hydration] Giai đoạn 2 hoàn tất! Đã cập nhật đầy đủ 100% dữ liệu quá khứ và tương lai.");
                            window._fullDashboardRawData = fullData;
                            renderDashboardData(fullData, false);
                        }
                    }
                } catch (hErr) {
                    console.warn("[Auto-Hydration] Lỗi nạp ngầm Giai đoạn 2:", hErr);
                } finally {
                    window._isHydratingPhase2 = false;
                }
            }, 3000);
        }
    } catch (err) {
        console.error("Lỗi khi tải dữ liệu dashboard:", err);
        if (!window._dashboardRetryAttempted) {
            window._dashboardRetryAttempted = true;
            console.log("Đang tự động kết nối lại sau 2.5 giây...");
            setTimeout(() => {
                loadDashboard(refreshDropdowns);
            }, 2500);
        }
    }
}

function renderDashboardData(data, refreshDropdowns = true) {
    if (!data) return;
    try {

    if (data.today_date_vn) {
        window.serverTodayVNDate = data.today_date_vn;
    }

    if (data.server_time_vn) {
        const timeEl = document.getElementById('lastUpdatedTimeText');
        const badgeEl = document.getElementById('lastUpdatedBadge');
        if (timeEl) timeEl.innerText = data.server_time_vn;
        if (badgeEl) badgeEl.classList.remove('hidden');
    }

    const sportSelect = document.getElementById('sportFilter');
    const countrySelect = document.getElementById('countryFilter');

    if (refreshDropdowns && sportSelect && countrySelect) {
        if (data.sports_list) {
            const curSport = sportSelect.value;
            const hasSport = data.sports_list.some(s => s.name === curSport);
            sportSelect.innerHTML = '<option value="">Tất cả môn</option>' + 
                data.sports_list.map(s => `<option value="${escapeHtml(s.name)}" ${(hasSport && s.name === curSport) ? 'selected' : ''}>${escapeHtml(s.name)}</option>`).join('');
            if (!hasSport) {
                sportSelect.value = "";
            }
            window._knownSportsList = data.sports_list.map(s => s.name);
            if (typeof syncSportsDatalist === 'function') syncSportsDatalist(window._knownSportsList);
        }
        if (data.countries_list) {
            const curCountry = countrySelect.value;
            const hasCountry = data.countries_list.some(c => c.name === curCountry);
            countrySelect.innerHTML = '<option value="">Tất cả quốc tịch</option>' + 
                data.countries_list.map(c => `<option value="${escapeHtml(c.name)}" ${(hasCountry && c.name === curCountry) ? 'selected' : ''}>${escapeHtml(c.name)}</option>`).join('');
            if (!hasCountry) {
                countrySelect.value = "";
            }
        }
    }

    const curSportVal = sportSelect ? sportSelect.value : '';
    const curCountryVal = countrySelect ? countrySelect.value : '';

    function filterEntity(list) {
        if (!list || !Array.isArray(list)) return [];
        return list.filter(item => {
            // 1. Lọc theo loại đối tượng (Tất cả / VĐV / Đội tuyển)
            if (currentEntityTypeFilter && currentEntityTypeFilter !== 'all') {
                if (item.entity_type !== currentEntityTypeFilter) return false;
            }
            // 2. Lọc theo Môn thể thao
            if (curSportVal && item.sport !== curSportVal) {
                return false;
            }
            // 3. Lọc theo Quốc tịch
            if (curCountryVal && item.country !== curCountryVal) {
                return false;
            }
            // 4. Lọc theo Thanh tìm kiếm (Tên, CLB, Đội tuyển, Môn, Biệt danh)
            if (currentDashboardSearchQuery && !entityMatchesQuery(item, currentDashboardSearchQuery)) {
                return false;
            }
            return true;
        });
    }

    const activeList = filterEntity(data.active_players || []);
    const upcomingList = filterEntity(data.upcoming_players || data.inactive_players || []);
    const noMatchList = filterEntity(data.no_match_players || []);
    const scheduleList = filterEntity(data.schedule_players || []);

        document.getElementById('activeCountBadge').innerText = activeList.length;
        document.getElementById('upcomingCountBadge').innerText = upcomingList.length;
        document.getElementById('noMatchCountBadge').innerText = noMatchList.length;
        if (document.getElementById('scheduleCountBadge')) {
            document.getElementById('scheduleCountBadge').innerText = scheduleList.length;
        }

        const totalP = (data.total_players !== undefined) ? data.total_players : 0;
        const totalNT = (data.total_national_teams !== undefined) ? data.total_national_teams : 0;
        const totalAll = (data.total_all !== undefined) ? data.total_all : (totalP + totalNT);
        const pTotalBadge = document.getElementById('playersTotalBadge');
        if (pTotalBadge) pTotalBadge.innerText = totalP;
        const ntTotalBadge = document.getElementById('nationalTotalBadge');
        if (ntTotalBadge) ntTotalBadge.innerText = totalNT;
        const allTotalBadge = document.getElementById('allEntitiesTotalBadge');
        if (allTotalBadge) allTotalBadge.innerText = totalAll;

        window.activePlayersMap = {};
        [...scheduleList, ...noMatchList, ...upcomingList, ...activeList].forEach(p => {
            if (p.details && p.details.all_matches && !p.all_matches) {
                p.all_matches = p.details.all_matches;
            }
            window.activePlayersMap[p.id] = p;
        });

        // Tính tổng số bài báo 24h qua của toàn bộ đối tượng theo dõi
        const allUniqueEntities = Object.values(window.activePlayersMap);
        const totalNews24h = allUniqueEntities.reduce((sum, p) => {
            const count = (p.news_24h_count !== undefined) 
                ? p.news_24h_count 
                : ((p.details && p.details.news_24h) ? p.details.news_24h.length : 0);
            return sum + count;
        }, 0);
        const news24hBadge = document.getElementById('news24hCountBadge');
        if (news24hBadge) {
            news24hBadge.innerText = totalNews24h;
        }

        function getRatingBadge(rating, isFallback = false) {
            if (rating === null || rating === undefined || rating === '' || isNaN(rating) || Number(rating) <= 0) {
                return '';
            }
            const r = Number(rating);
            let colorClass = 'bg-emerald-600 text-white';
            if (r >= 7.5) {
                colorClass = 'bg-emerald-600 text-white';
            } else if (r >= 6.5) {
                colorClass = 'bg-amber-500 text-black';
            } else {
                colorClass = 'bg-rose-600 text-white';
            }
            const fallbackBadge = isFallback 
                ? `<span class="text-[9px] px-1 py-0.2 rounded bg-amber-950/80 text-amber-300 border border-amber-600/50" title="Điểm ước tính tạm thời theo diễn biến (Đang chờ FotMob chốt điểm chính thức)">ước tính</span>` 
                : '';
            const tooltip = isFallback
                ? "Điểm ước tính tạm thời theo diễn biến trận đấu (Sẽ tự động cập nhật khi FotMob có điểm chính thức)"
                : "Điểm đánh giá chính thức từ FotMob (Opta)";
            return `<span class="${colorClass} font-bold px-2 py-0.5 rounded-md text-xs shadow-sm flex items-center gap-1 shrink-0 whitespace-nowrap" title="${tooltip}">★ ${r.toFixed(1)}${fallbackBadge}</span>`;
        }

        window.rawActiveList = activeList;
        updateTimePhaseFilterBadges(activeList);

        window.renderActiveCards = function(phaseFilter = 'all') {
            const activeContainer = document.getElementById('activeContainer');
            if (!activeContainer) return;

            let filteredList = window.rawActiveList || [];
            if (phaseFilter === 'today') {
                filteredList = filteredList.filter(p => p.time_phase === 'today' || p.time_phase === 'live');
            } else if (phaseFilter === 'yesterday_evening') {
                filteredList = filteredList.filter(p => p.time_phase === 'yesterday_evening');
            } else if (phaseFilter === 'yesterday_morning') {
                filteredList = filteredList.filter(p => p.time_phase === 'yesterday_morning');
            }

            if (filteredList.length === 0) {
                activeContainer.innerHTML = `
                    <div class="col-span-full py-12 text-center bg-gray-900/40 rounded-2xl border border-gray-800">
                        <span class="text-3xl">📭</span>
                        <p class="text-gray-400 mt-2 text-sm font-medium">Không có trận đấu nào trong khung giờ này.</p>
                    </div>`;
                return;
            }

            activeContainer.innerHTML = filteredList.map(p => {
                const tagsHtml = (p.tags || []).filter(t => !t.toLowerCase().includes('tin tức')).map(t => renderTagBadge(t)).join('');

                const ratingBadge = getRatingBadge(p.rating, p.is_fallback_rating);
                const tz = p.details && p.details.match_date_utc ? formatMatchTimezones(p.details.match_date_utc, p.country_timezone, p.country_flag) : null;

                const newsBadge = renderCardNewsBadges(p);

                const mState = p.match_state || (p.details && p.details.match_state) || 'pre';
                const oppName = getOpponentName(p.details ? p.details.match : '', p.team);
                let mResult = p.match_result || (p.details && p.details.match_result);
                if (mResult) {
                    const cleanScore = mResult.replace(/\(.*?\)/g, '').trim();
                    if (/^\d+\s*-\s*\d+$/.test(cleanScore)) {
                        const team = p.team || 'Đội nhà';
                        const oppClean = oppName ? oppName.replace(/^(vs|@)\s+/i, '') : 'Đối thủ';
                        const isAway = (p.details && p.details.match) ? p.details.match.startsWith('@') : false;
                        mResult = isAway ? `${oppClean} ${cleanScore} ${team} (FT)` : `${team} ${cleanScore} ${oppClean} (FT)`;
                    }
                }
                const pStats = p.player_stats || (p.details && p.details.player_stats);

                let matchBoxHtml = '';
                if (mState === 'post') {
                    matchBoxHtml = `
                        <div class="flex items-center justify-between text-xs gap-2">
                            <span class="w-16 shrink-0 text-gray-400">Đối thủ:</span> 
                            <span class="font-semibold text-gray-100 truncate text-right">${escapeHtml(oppName)}</span>
                        </div>
                        <div class="pt-1.5 border-t border-gray-800/80 flex items-center justify-between text-xs gap-2">
                            <span class="w-16 shrink-0 text-gray-400">Kết quả:</span>
                            <span class="text-emerald-400 font-bold font-mono truncate text-right">${escapeHtml(mResult || 'Đã kết thúc (FT)')}</span>
                        </div>
                        ${p.match_time_vn ? `
                        <div class="pt-1 border-t border-gray-800/60 flex items-center justify-between text-[11px] gap-2">
                            <span class="shrink-0 text-gray-400 flex items-center gap-1">🕒 Giờ đá:</span>
                            <span class="text-emerald-400 font-mono truncate text-right">${escapeHtml(p.match_time_vn)}</span>
                        </div>` : ''}
                        ${(pStats && pStats.trim() && pStats.trim() !== 'Sạch lưới') ? `
                        <div class="pt-1 border-t border-gray-800/60 flex items-center justify-between text-xs gap-2">
                            <span class="w-16 shrink-0 text-blue-400">Thông số:</span>
                            <span class="text-gray-200 font-mono text-[11px] truncate text-right">${escapeHtml(pStats)}</span>
                        </div>` : ''}`;
                } else if (mState === 'in') {
                    matchBoxHtml = `
                        <div class="flex items-center justify-between text-xs gap-2">
                            <span class="w-16 shrink-0 text-gray-400">Đối thủ:</span> 
                            <span class="font-semibold text-gray-100 truncate text-right">${escapeHtml(oppName)}</span>
                        </div>
                        <div class="pt-1.5 border-t border-gray-800/80 flex items-center justify-between text-xs gap-2">
                            <span class="w-24 shrink-0 text-rose-400 font-semibold flex items-center gap-1"><span class="animate-ping w-2 h-2 rounded-full bg-rose-500 inline-block"></span> TRỰC TIẾP:</span>
                            <span class="text-amber-300 font-bold font-mono truncate text-right">${escapeHtml(mResult || 'Đang diễn ra')}</span>
                        </div>`;
                } else {
                    matchBoxHtml = `
                        <div class="flex items-center justify-between text-xs gap-2">
                            <span class="w-16 shrink-0 text-gray-400">Đối thủ:</span> 
                            <span class="font-semibold text-gray-100 truncate text-right">${escapeHtml(oppName)}</span>
                        </div>
                        <div class="pt-1.5 border-t border-gray-800/80 flex items-center justify-between text-xs gap-2">
                            <span class="w-20 shrink-0 text-sky-400 font-semibold flex items-center gap-1">⏳ Trạng thái:</span>
                            <span class="text-sky-300 font-medium truncate text-right">Chưa diễn ra (Sắp thi đấu)</span>
                        </div>
                        ${tz ? `
                        <div class="pt-1.5 border-t border-gray-800/80 space-y-1">
                            <div class="flex items-center justify-between text-[11px] gap-2">
                                <span class="shrink-0 text-gray-400 flex items-center gap-1"><span>🇻🇳</span> Giờ VN (UTC+7):</span>
                                <span class="text-emerald-400 font-mono font-semibold truncate text-right">${escapeHtml(tz.vnTime)}</span>
                            </div>
                            <div class="flex items-center justify-between text-[11px] gap-2">
                                <span class="shrink-0 text-gray-400 flex items-center gap-1"><span>${escapeHtml(tz.countryFlag)}</span> ${escapeHtml(tz.tzLabel)}:</span>
                                <span class="text-blue-400 font-mono font-semibold truncate text-right">${escapeHtml(tz.localTime)}</span>
                            </div>
                        </div>` : ''}`;
                }

                const isNT = (p.entity_type === 'national_team');
                const cardTitle = isNT 
                    ? `<span class="text-xl mr-1.5">${p.country_flag || '🌐'}</span>${escapeHtml(p.name)}`
                    : `${escapeHtml(p.name)} <span class="text-gray-400 font-normal text-xs sm:text-sm">- ${escapeHtml(p.team || '')}</span>`;
                const cardSub = isNT 
                    ? `<span>${escapeHtml(p.sport)}</span>`
                    : `<span>${escapeHtml(p.sport)}</span> • <span>${escapeHtml(p.country)}</span>`;

                return `
                    <div onclick="openPlayerModal('${p.id}')" 
                        class="group bg-gray-900/80 hover:bg-gray-900 p-5 rounded-2xl border border-gray-800 hover:border-blue-500/70 shadow-sm hover:shadow-xl hover:shadow-blue-500/10 cursor-pointer transition-all duration-200 flex flex-col justify-between h-full">
                        <div class="flex flex-col flex-1">
                            <div class="flex items-start justify-between gap-2.5 mb-2 min-w-0 min-h-[46px]">
                                <div class="min-w-0 flex-1">
                                    <h3 class="font-bold text-base text-white group-hover:text-blue-400 transition-colors truncate" title="${escapeHtml(p.name)} - ${escapeHtml(p.team || '')}">
                                        ${cardTitle}
                                    </h3>
                                    <div class="text-xs text-gray-400 flex items-center gap-1.5 mt-0.5 truncate">
                                        ${cardSub}
                                    </div>
                                </div>
                                <div class="flex items-center gap-1.5 shrink-0 whitespace-nowrap pt-0.5">
                                    ${ratingBadge}
                                    <button onclick="deletePlayer(event, '${p.id}', '${escapeHtml(p.name)}')" title="Xóa" class="text-gray-500 hover:text-red-400 p-1 rounded-lg hover:bg-red-950/40 transition">
                                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>
                                    </button>
                                </div>
                            </div>
                            <div class="text-xs text-gray-300 bg-gray-950/60 p-3 rounded-xl border border-gray-800/80 my-2.5 min-h-[82px] flex flex-col justify-center space-y-1.5">
                                ${matchBoxHtml}
                            </div>
                            <div class="flex flex-wrap gap-1.5 mt-2 min-h-[64px] max-h-[88px] overflow-hidden content-start items-start">
                                ${tagsHtml}
                            </div>
                        </div>
                        <div class="mt-4 pt-3 border-t border-gray-800/80 flex items-center justify-between">
                            ${newsBadge}
                            <span class="text-xs text-blue-400 group-hover:translate-x-0.5 transition-transform font-medium flex items-center gap-1">Chi tiết &rarr;</span>
                        </div>
                    </div>`;
            }).join('');
        };

        window.renderActiveCards(currentTimePhaseFilter);

        const inactiveContainer = document.getElementById('inactiveContainer');
        if (!upcomingList || upcomingList.length === 0) {
            inactiveContainer.innerHTML = `
                <div class="col-span-full py-12 text-center bg-gray-900/40 rounded-2xl border border-gray-800">
                    <span class="text-3xl">🗓️</span>
                    <p class="text-gray-400 mt-2 text-sm font-medium">Không có lịch thi đấu trong 30 ngày sắp tới.</p>
                </div>`;
        } else {
            inactiveContainer.innerHTML = upcomingList.map(p => {
                const tz = formatMatchTimezones(p.match_date_utc, p.country_timezone, p.country_flag);
                const newsBadge = renderCardNewsBadges(p);

                const ratingBadge = getRatingBadge(p.rating, p.is_fallback_rating);
                const tagsHtml = (p.tags || []).filter(t => !t.toLowerCase().includes('tin tức')).map(t => renderTagBadge(t)).join('');

                const isNT = (p.entity_type === 'national_team');
                const cardTitle = isNT 
                    ? `<span class="text-xl mr-1.5">${p.country_flag || '🌐'}</span>${escapeHtml(p.name)}`
                    : `${escapeHtml(p.name)} <span class="text-gray-400 font-normal text-xs sm:text-sm">- ${escapeHtml(p.team || '')}</span>`;
                const cardSub = isNT 
                    ? `<span>${escapeHtml(p.sport)}</span>`
                    : `<span>${escapeHtml(p.sport)}</span> • <span>${escapeHtml(p.country)}</span>`;

                return `
                <div onclick="openPlayerModal('${p.id}')" 
                    class="group bg-gray-900/80 hover:bg-gray-900 p-5 rounded-2xl border border-gray-800 hover:border-blue-500/70 shadow-sm hover:shadow-xl hover:shadow-blue-500/10 cursor-pointer transition-all duration-200 flex flex-col justify-between h-full">
                    <div class="flex flex-col flex-1">
                        <div class="flex items-start justify-between gap-2.5 mb-2 min-w-0 min-h-[46px]">
                            <div class="min-w-0 flex-1">
                                <h3 class="font-bold text-base text-gray-200 group-hover:text-blue-400 transition-colors truncate" title="${escapeHtml(p.name)} - ${escapeHtml(p.team || '')}">
                                    ${cardTitle}
                                </h3>
                                <div class="text-xs text-gray-400 flex items-center gap-1.5 mt-0.5 truncate">
                                    ${cardSub}
                                </div>
                            </div>
                            <div class="flex items-center gap-1.5 shrink-0 whitespace-nowrap pt-0.5">
                                ${ratingBadge}
                                <button onclick="deletePlayer(event, '${p.id}', '${escapeHtml(p.name)}')" title="Xóa" class="text-gray-500 hover:text-red-400 p-1 rounded-lg hover:bg-red-950/40 transition">
                                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>
                                </button>
                            </div>
                        </div>
                        <div class="text-xs bg-gray-950/60 p-3 rounded-xl border border-gray-800 my-2.5 min-h-[82px] flex flex-col justify-center space-y-1.5">
                            <div class="flex items-center justify-between text-xs gap-2">
                                <span class="w-20 shrink-0 text-gray-400">Trận kế tiếp:</span>
                                <span class="font-semibold text-white truncate text-right">${escapeHtml(getOpponentName((p.next_match || '').replace(/\s*\([^)]*\)\s*$/, '').trim(), p.team))}</span>
                            </div>
                            <div class="pt-1.5 border-t border-gray-800/80 space-y-1">
                                <div class="flex items-center justify-between text-[11px] gap-2">
                                    <span class="shrink-0 text-gray-400 flex items-center gap-1"><span>🇻🇳</span> Giờ VN (UTC+7):</span>
                                    <span class="text-emerald-400 font-mono font-semibold truncate text-right">${escapeHtml(tz.vnTime)}</span>
                                </div>
                                <div class="flex items-center justify-between text-[11px] gap-2">
                                    <span class="shrink-0 text-gray-400 flex items-center gap-1"><span>${escapeHtml(tz.countryFlag)}</span> ${escapeHtml(tz.tzLabel)}:</span>
                                    <span class="text-blue-400 font-mono font-semibold truncate text-right">${escapeHtml(tz.localTime)}</span>
                                </div>
                            </div>
                        </div>
                        <div class="flex flex-wrap gap-1.5 mt-2 min-h-[64px] max-h-[88px] overflow-hidden content-start items-start">
                            ${tagsHtml}
                        </div>
                    </div>
                    <div class="mt-4 pt-3 border-t border-gray-800/80 flex items-center justify-between">
                        ${newsBadge}
                        <span class="text-xs text-blue-400 group-hover:translate-x-0.5 transition-transform font-medium flex items-center gap-1">Chi tiết &rarr;</span>
                    </div>
                </div>`;
            }).join('');
        }

        // TAB 3: NO MATCH
        const noMatchContainer = document.getElementById('noMatchContainer');
        if (!noMatchList || noMatchList.length === 0) {
            noMatchContainer.innerHTML = `
                <div class="col-span-full py-12 text-center bg-gray-900/40 rounded-2xl border border-gray-800">
                    <span class="text-3xl">🎉</span>
                    <p class="text-gray-400 mt-2 text-sm font-medium">Tất cả đối tượng đều có lịch thi đấu sắp tới!</p>
                </div>`;
        } else {
            noMatchContainer.innerHTML = noMatchList.map(p => {
                const newsBadge = renderCardNewsBadges(p);
                const tagsHtml = (p.tags || []).filter(t => !t.toLowerCase().includes('tin tức')).map(t => renderTagBadge(t)).join('');
                const ratingBadge = getRatingBadge(p.rating, p.is_fallback_rating);

                const isNT = (p.entity_type === 'national_team');
                const cardTitle = isNT 
                    ? `<span class="text-xl mr-1.5">${p.country_flag || '🌐'}</span>${escapeHtml(p.name)}`
                    : `${escapeHtml(p.name)} <span class="text-gray-400 font-normal text-xs sm:text-sm">- ${escapeHtml(p.team || '')}</span>`;
                const cardSub = isNT 
                    ? `<span>${escapeHtml(p.sport)}</span>`
                    : `<span>${escapeHtml(p.sport)}</span> • <span>${escapeHtml(p.country)}</span>`;

                return `
                <div onclick="openPlayerModal('${p.id}')" 
                    class="group bg-gray-900/80 hover:bg-gray-900 p-5 rounded-2xl border border-gray-800 hover:border-amber-500/50 shadow-sm hover:shadow-xl hover:shadow-amber-500/10 cursor-pointer transition-all duration-200 flex flex-col justify-between h-full">
                    <div class="flex flex-col flex-1">
                        <div class="flex items-start justify-between gap-2.5 mb-2 min-w-0 min-h-[46px]">
                            <div class="min-w-0 flex-1">
                                <h3 class="font-bold text-base text-gray-200 group-hover:text-amber-400 transition-colors truncate" title="${escapeHtml(p.name)} - ${escapeHtml(p.team || '')}">
                                    ${cardTitle}
                                </h3>
                                <div class="text-xs text-gray-400 flex items-center gap-1.5 mt-0.5 truncate">
                                    ${cardSub}
                                </div>
                            </div>
                            <div class="flex items-center gap-1.5 shrink-0 whitespace-nowrap pt-0.5">
                                ${ratingBadge}
                                <button onclick="deletePlayer(event, '${p.id}', '${escapeHtml(p.name)}')" title="Xóa" class="text-gray-500 hover:text-red-400 p-1 rounded-lg hover:bg-red-950/40 transition">
                                    <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>
                                </button>
                            </div>
                        </div>
                        <div class="text-xs bg-gray-950/60 p-3.5 rounded-xl border border-gray-800 my-2.5 flex-1 flex flex-col justify-center space-y-1.5">
                            <div class="flex items-center justify-between text-gray-300">
                                <span class="text-gray-400">Trạng thái:</span>
                                <span class="font-semibold text-amber-400/90 truncate ml-2 text-right">${escapeHtml(p.next_match)}</span>
                            </div>
                            <div class="pt-1.5 border-t border-gray-800/80 text-[11px] text-gray-500 italic">
                                Không có lịch thi đấu chính thức trong 30 ngày sắp tới.
                            </div>
                        </div>
                        ${tagsHtml ? `
                        <div class="flex flex-wrap gap-1.5 mt-1 min-h-[36px] max-h-[64px] overflow-hidden content-start items-start">
                            ${tagsHtml}
                        </div>` : ''}
                    </div>
                    <div class="mt-4 pt-3 border-t border-gray-800/80 flex items-center justify-between">
                        ${newsBadge}
                        <span class="text-xs text-amber-400 group-hover:translate-x-0.5 transition-transform font-medium flex items-center gap-1">Chi tiết &rarr;</span>
                    </div>
                </div>`;
            }).join('');
        }

        // TAB 4: SCHEDULE
        const scheduleContainer = document.getElementById('scheduleContainer');
        if (scheduleContainer) {
            if (!scheduleList || scheduleList.length === 0) {
                scheduleContainer.innerHTML = `
                    <div class="col-span-full py-12 text-center bg-gray-900/40 rounded-2xl border border-gray-800">
                        <span class="text-3xl">📅</span>
                        <p class="text-gray-400 mt-2 text-sm font-medium">Chưa có dữ liệu lịch thi đấu cho các đối tượng theo dõi.</p>
                    </div>`;
            } else {
                scheduleContainer.innerHTML = scheduleList.map(p => {
                    const newsBadge = renderCardNewsBadges(p);

                    const sched3 = p.upcoming_3_matches || [];
                    let sched3Html = '';
                    if (sched3.length > 0) {
                        sched3Html = sched3.map((m, idx) => `
                            <div class="flex items-center justify-between text-xs py-1.5 ${idx > 0 ? 'border-t border-gray-800/50' : ''} gap-2">
                                <div class="flex items-center gap-2 min-w-0 flex-1">
                                    <span class="text-blue-400 font-mono text-[11px] font-semibold shrink-0">#${idx+1}</span>
                                    <span class="text-gray-200 font-medium truncate text-xs" title="${escapeHtml(m.match_name)}">${escapeHtml(getOpponentName(m.match_name, p.team))}</span>
                                </div>
                                <span class="text-emerald-400 font-mono text-xs font-semibold shrink-0 text-right">${escapeHtml(m.date_vn)}</span>
                            </div>
                        `).join('');
                    } else {
                        sched3Html = `<div class="text-xs text-gray-500 italic py-2 text-center">Chưa có lịch thi đấu trong 30 ngày tới</div>`;
                    }

                    const isNT = (p.entity_type === 'national_team');
                    const cardTitle = isNT 
                        ? `<span class="text-xl mr-1.5">${p.country_flag || '🌐'}</span>${escapeHtml(p.name)}`
                        : `${escapeHtml(p.name)} <span class="text-gray-400 font-normal text-xs sm:text-sm">- ${escapeHtml(p.team || '')}</span>`;
                    const cardSub = isNT 
                        ? `<span>${escapeHtml(p.sport)}</span>`
                        : `<span>${escapeHtml(p.sport)}</span> • <span>${escapeHtml(p.country)}</span>`;

                    return `
                    <div onclick="openPlayerModal('${p.id}')" 
                        class="group bg-gray-900/80 hover:bg-gray-900 p-5 rounded-2xl border border-gray-800 hover:border-blue-500/70 shadow-sm hover:shadow-xl hover:shadow-blue-500/10 cursor-pointer transition-all duration-200 flex flex-col justify-between h-full">
                        <div class="flex flex-col flex-1">
                            <div class="flex items-start justify-between gap-2.5 mb-2 min-w-0 min-h-[46px]">
                                <div class="min-w-0 flex-1">
                                    <h3 class="font-bold text-base text-gray-200 group-hover:text-blue-400 transition-colors truncate" title="${escapeHtml(p.name)} - ${escapeHtml(p.team || '')}">
                                        ${cardTitle}
                                    </h3>
                                    <div class="text-xs text-gray-400 flex items-center gap-1.5 mt-0.5 truncate">
                                        ${cardSub}
                                    </div>
                                </div>
                                <div class="flex items-center gap-1.5 shrink-0 whitespace-nowrap pt-0.5">
                                    <button onclick="deletePlayer(event, '${p.id}', '${escapeHtml(p.name)}')" title="Xóa" class="text-gray-500 hover:text-red-400 p-1 rounded-lg hover:bg-red-950/40 transition">
                                        <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>
                                    </button>
                                </div>
                            </div>
                            <div class="text-xs bg-gray-950/60 p-3.5 rounded-xl border border-gray-800/80 my-2.5 flex-1 flex flex-col justify-start space-y-1.5">
                                <div class="text-[11px] font-semibold text-gray-400 mb-1 flex items-center justify-between">
                                    <span class="flex items-center gap-1.5"><span class="text-blue-400">📅</span> 3 Trận Sắp Tới (Giờ VN)</span>
                                </div>
                                ${sched3Html}
                            </div>
                        </div>
                        <div class="mt-4 pt-3 border-t border-gray-800/80 flex items-center justify-between">
                            ${newsBadge}
                            <span class="text-xs text-blue-400 group-hover:translate-x-0.5 transition-transform font-medium flex items-center gap-1">Lịch 30 ngày &rarr;</span>
                        </div>
                    </div>`;
                }).join('');
            }
        }

        window.calendarAllPlayers = [...activeList, ...upcomingList, ...noMatchList];
        window.calendarCounts = data.calendar_counts || {};
        renderCalendarTimeline();
        if (selectedCalendarDate) {
            renderCalendarCards(selectedCalendarDate);
        }
    } catch (err) {
        console.error("Lỗi khi kết xuất giao diện dashboard:", err);
    }
}

let selectedCalendarDate = null;
window.calendarAllPlayers = [];
window.calendarCounts = {};
window.activePlayerMatchMap = {};

function getTodayVNDateStr() {
    if (window.serverTodayVNDate) {
        return window.serverTodayVNDate;
    }
    const now = new Date();
    const utcMs = now.getTime() + (now.getTimezoneOffset() * 60000);
    const vnDate = new Date(utcMs + (7 * 3600000));
    const yyyy = vnDate.getFullYear();
    const mm = String(vnDate.getMonth() + 1).padStart(2, '0');
    const dd = String(vnDate.getDate()).padStart(2, '0');
    return `${yyyy}-${mm}-${dd}`;
}

function getMatchVnDateOnly(m) {
    if (!m) return '';
    if (m.date_only_vn) return m.date_only_vn;
    if (m.match_date_utc) {
        try {
            let s = String(m.match_date_utc).trim();
            if (!s.endsWith('Z') && !/[+-]\d{2}(:\d{2})?$/.test(s)) s += 'Z';
            const dt = new Date(s);
            const vnFormatter = new Intl.DateTimeFormat('en-CA', {
                timeZone: 'Asia/Ho_Chi_Minh',
                year: 'numeric', month: '2-digit', day: '2-digit'
            });
            return vnFormatter.format(dt);
        } catch (e) {}
    }
    return '';
}

function formatDateToVietnameseLabel(dateStr) {
    if (!dateStr) return '';
    const parts = dateStr.split('-');
    if (parts.length !== 3) return dateStr;
    const y = parseInt(parts[0], 10);
    const m = parseInt(parts[1], 10) - 1;
    const d = parseInt(parts[2], 10);
    const dateObj = new Date(y, m, d);
    const dayNames = ['Chủ Nhật', 'Thứ Hai', 'Thứ Ba', 'Thứ Tư', 'Thứ Năm', 'Thứ Sáu', 'Thứ Bảy'];
    const dayOfWeek = dayNames[dateObj.getDay()];
    return `${dayOfWeek}, ngày ${String(d).padStart(2, '0')}/${String(m + 1).padStart(2, '0')}/${y}`;
}

function scrollDateStrip(offset) {
    const container = document.getElementById('topDateStripContainer');
    if (container) {
        container.scrollBy({ left: offset, behavior: 'smooth' });
    }
}

function jumpToCalendarToday() {
    switchTab('active');
    const todayStr = getTodayVNDateStr();
    const activeBtn = document.getElementById(`topDateBtn_${todayStr}`);
    if (activeBtn) {
        activeBtn.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
    }
}

function onTopDatePicked(dateVal) {
    if (dateVal) {
        onCustomDateSelected(dateVal);
    }
}

function onCustomDateSelected(val) {
    if (!val) {
        clearDateFilter();
        return;
    }
    const clean = val.trim();
    // Giá trị từ <input type="date"> luôn có dạng chuẩn YYYY-MM-DD
    const parts = clean.split('-');
    if (parts.length === 3) {
        const displayInput = document.getElementById('topDatePickerDisplay');
        if (displayInput) displayInput.value = `${parts[2]}/${parts[1]}/${parts[0]}`;
        selectCalendarDate(clean);
    }
}

function onCustomDateInput(val) {
    if (!val) {
        clearDateFilter();
        return;
    }
    const clean = val.trim();
    const parts = clean.split(/[\/\-\.]/);
    if (parts.length === 3) {
        let d = parseInt(parts[0], 10);
        let m = parseInt(parts[1], 10);
        let y = parseInt(parts[2], 10);
        if (y < 100) y += 2000;
        if (!isNaN(d) && !isNaN(m) && !isNaN(y) && d >= 1 && d <= 31 && m >= 1 && m <= 12 && y >= 2000) {
            const isoStr = `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;
            selectCalendarDate(isoStr);
            return;
        }
    }
    // If invalid format, revert to current selection if any
    if (selectedCalendarDate) {
        const p = selectedCalendarDate.split('-');
        if (p.length === 3) {
            const displayInput = document.getElementById('topDatePickerDisplay');
            if (displayInput) displayInput.value = `${p[2]}/${p[1]}/${p[0]}`;
        }
    }
}

function clearDateFilter() {
    selectedCalendarDate = null;
    const dateResults = document.getElementById('dateFilteredResultsPanel');
    if (dateResults) dateResults.classList.add('hidden');
    const badgeLabel = document.getElementById('activeDateBadgeLabel');
    if (badgeLabel) badgeLabel.classList.add('hidden');
    const picker = document.getElementById('topDatePicker');
    if (picker) picker.value = '';
    const displayInput = document.getElementById('topDatePickerDisplay');
    if (displayInput) displayInput.value = '';

    // Remove active ring from strip
    const container = document.getElementById('topDateStripContainer');
    if (container) {
        const todayStr = getTodayVNDateStr();
        container.querySelectorAll('button').forEach(btn => {
            const btnDate = btn.getAttribute('data-date');
            const isToday = (btnDate === todayStr);
            btn.className = isToday 
                ? "shrink-0 flex flex-col items-center justify-center min-w-[64px] p-2.5 rounded-xl border text-center transition-all cursor-pointer border-emerald-500/80 bg-gray-900/90 hover:bg-gray-800"
                : "shrink-0 flex flex-col items-center justify-center min-w-[64px] p-2.5 rounded-xl border text-center transition-all cursor-pointer border-gray-800 bg-gray-900/60 hover:border-gray-700 hover:bg-gray-800/80";
        });
    }

    // Restore active tab panel
    switchTab(currentActiveTab || 'active');
}

function selectCalendarDate(dateStr) {
    if (!dateStr) return;
    const todayStr = getTodayVNDateStr();

    // If selecting today's date, switch directly to Today's Activities tab
    if (dateStr === todayStr) {
        switchTab('active');
        const activeBtn = document.getElementById(`topDateBtn_${todayStr}`);
        if (activeBtn) {
            activeBtn.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
        }
        return;
    }

    selectedCalendarDate = dateStr;

    const parts = dateStr.split('-');
    if (parts.length === 3) {
        const y = parseInt(parts[0], 10);
        if (y && y !== selectedCalendarYear) {
            selectedCalendarYear = y;
            const yearSelect = document.getElementById('calendarYearSelect');
            if (yearSelect) yearSelect.value = String(y);
            renderCalendarTimeline();
        }
    }

    const picker = document.getElementById('topDatePicker');
    if (picker) picker.value = dateStr;
    const displayInput = document.getElementById('topDatePickerDisplay');
    if (displayInput && dateStr) {
        const p = dateStr.split('-');
        if (p.length === 3) {
            displayInput.value = `${p[2]}/${p[1]}/${p[0]}`;
        }
    }

    // Deselect all standard tab buttons so none is mistakenly highlighted with blue active underline
    const inactiveClass = "tab-btn py-3 px-1 border-b-2 font-semibold text-sm flex items-center gap-2 border-transparent text-gray-400 hover:text-gray-200 hover:border-gray-700 transition-colors duration-150";
    ['tabActiveBtn', 'tabUpcomingBtn', 'tabNoMatchBtn', 'tabScheduleBtn'].forEach(id => {
        const btn = document.getElementById(id);
        if (btn) btn.className = inactiveClass;
    });

    // Show date filter results panel and hide standard tabs
    const dateResults = document.getElementById('dateFilteredResultsPanel');
    if (dateResults) dateResults.classList.remove('hidden');

    ['activeTabPanel', 'upcomingTabPanel', 'noMatchTabPanel', 'scheduleTabPanel'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.classList.add('hidden');
    });

    // Update active badge in top bar
    const badgeLabel = document.getElementById('activeDateBadgeLabel');
    if (badgeLabel) {
        badgeLabel.innerText = `Đang lọc: ${formatDateToVietnameseLabel(dateStr)}`;
        badgeLabel.classList.remove('hidden');
    }

    // Highlight button in strip
    const container = document.getElementById('topDateStripContainer');
    if (container) {
        container.querySelectorAll('button').forEach(btn => {
            const btnDate = btn.getAttribute('data-date');
            const isToday = btn.getAttribute('data-today') === 'true';
            if (btnDate === dateStr) {
                btn.className = "shrink-0 flex flex-col items-center justify-center min-w-[58px] sm:min-w-[62px] p-2 rounded-xl border text-center transition-all cursor-pointer border-blue-500 bg-blue-950/90 shadow-md shadow-blue-500/20 ring-2 ring-blue-500/50";
            } else if (isToday) {
                btn.className = "shrink-0 flex flex-col items-center justify-center min-w-[58px] sm:min-w-[62px] p-2 rounded-xl border text-center transition-all cursor-pointer border-emerald-500/80 bg-gray-900/90 hover:bg-gray-800";
            } else {
                btn.className = "shrink-0 flex flex-col items-center justify-center min-w-[58px] sm:min-w-[62px] p-2 rounded-xl border text-center transition-all cursor-pointer border-gray-800 bg-gray-900/60 hover:border-gray-700 hover:bg-gray-800/80";
            }
        });

        const activeBtn = document.getElementById(`topDateBtn_${dateStr}`);
        if (activeBtn) {
            activeBtn.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
        }
    }

    const performCalendarRender = () => {
        renderCalendarCards(dateStr);
    };

    if (document.startViewTransition) {
        document.startViewTransition(performCalendarRender);
    } else {
        performCalendarRender();
    }
}

let selectedCalendarYear = 2026;

function changeCalendarYear(yearVal) {
    selectedCalendarYear = parseInt(yearVal, 10) || 2026;
    renderCalendarTimeline();
}

function renderCalendarTimeline() {
    const container = document.getElementById('topDateStripContainer');
    if (!container) return;

    const todayStr = getTodayVNDateStr();
    const todayParts = todayStr.split('-');
    const todayYear = parseInt(todayParts[0], 10) || 2026;
    if (!selectedCalendarYear) {
        selectedCalendarYear = todayYear;
    }

    const yearSelect = document.getElementById('calendarYearSelect');
    if (yearSelect && yearSelect.value != String(selectedCalendarYear)) {
        yearSelect.value = String(selectedCalendarYear);
    }

    // Hiển thị đầy đủ từ 01/01 đến 31/12 của năm được chọn
    const sortedDates = [];
    const isLeapYear = (selectedCalendarYear % 4 === 0 && selectedCalendarYear % 100 !== 0) || (selectedCalendarYear % 400 === 0);
    const daysInMonths = [31, isLeapYear ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

    for (let m = 1; m <= 12; m++) {
        const mm = String(m).padStart(2, '0');
        const numDays = daysInMonths[m - 1];
        for (let d = 1; d <= numDays; d++) {
            const dd = String(d).padStart(2, '0');
            sortedDates.push(`${selectedCalendarYear}-${mm}-${dd}`);
        }
    }

    const dayNames = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7'];
    let html = '';

    sortedDates.forEach(dStr => {
        const parts = dStr.split('-');
        if (parts.length !== 3) return;
        const cur = new Date(parseInt(parts[0], 10), parseInt(parts[1], 10) - 1, parseInt(parts[2], 10));
        const dayName = dayNames[cur.getDay()];
        const isToday = (dStr === todayStr);
        const isSelected = (dStr === selectedCalendarDate);
        const count = (window.calendarCounts && window.calendarCounts[dStr]) ? window.calendarCounts[dStr] : 0;

        let borderClass = isSelected 
            ? "border-blue-500 bg-blue-950/90 shadow-md shadow-blue-500/20 ring-2 ring-blue-500/50" 
            : (isToday ? "border-emerald-500/80 bg-gray-900/90 hover:bg-gray-800" : "border-gray-800 bg-gray-900/60 hover:border-gray-700 hover:bg-gray-800/80");

        let badgeHtml = count > 0 
            ? `<span class="mt-1 px-1.5 py-0.5 rounded-full text-[10px] font-bold ${isSelected ? 'bg-blue-500 text-white' : (isToday ? 'bg-emerald-500 text-black font-extrabold' : 'bg-blue-950 text-blue-300 border border-blue-800')}">${count}</span>`
            : `<span class="mt-1 px-1.5 py-0.5 rounded-full text-[10px] font-medium text-gray-500 bg-gray-950/40 border border-gray-800/60">0</span>`;

        // Định dạng dd/mm (01/01 đến 31/12), không dài dòng có /2026 ở sau
        html += `
            <button id="topDateBtn_${dStr}" data-date="${dStr}" data-today="${isToday}" onclick="selectCalendarDate('${dStr}')"
                class="scroll-snap-item shrink-0 flex flex-col items-center justify-center min-w-[58px] sm:min-w-[62px] p-2 rounded-xl border text-center transition-all cursor-pointer ${borderClass}">
                <span class="text-[10px] font-semibold uppercase ${isToday ? 'text-emerald-400 font-bold' : (isSelected ? 'text-blue-300 font-bold' : 'text-gray-400')}">
                    ${isToday ? 'Hôm nay' : dayName}
                </span>
                <span class="text-[11px] font-bold font-mono mt-0.5 ${isSelected ? 'text-white' : (isToday ? 'text-emerald-300 font-bold' : 'text-gray-200')} whitespace-nowrap">
                    ${parts[2]}/${parts[1]}
                </span>
                ${badgeHtml}
            </button>`;
    });

    container.innerHTML = html;

    setTimeout(() => {
        const targetBtn = document.getElementById(`topDateBtn_${selectedCalendarDate || todayStr}`);
        if (targetBtn) {
            targetBtn.scrollIntoView({ behavior: 'smooth', inline: 'center', block: 'nearest' });
        }
    }, 150);
}

function renderCalendarCards(dateStr) {
    const calendarContainer = document.getElementById('dateFilteredCardsContainer');
    const selectedTitleElem = document.getElementById('selectedDateTitle');
    const selectedBadgeElem = document.getElementById('selectedDateCountBadge');
    if (!calendarContainer) return;

    const todayStr = getTodayVNDateStr();
    const isToday = (dateStr === todayStr);
    const formattedTitle = formatDateToVietnameseLabel(dateStr) + (isToday ? ' (Hôm nay)' : '');
    if (selectedTitleElem) selectedTitleElem.innerText = formattedTitle;

    const matchedEntries = [];
    const seenPlayerMatch = new Set();
    window.activePlayerMatchMap = {};

    (window.calendarAllPlayers || []).forEach(p => {
        const allMatches = p.all_matches || p.matches_60d || (p.details && (p.details.all_matches || p.details.upcoming_matches_30d)) || [];
        allMatches.forEach(m => {
            if (m.nt_callup_status === 'not_called_up' || m.nt_callup_status === 'injured_withdrawal' || m.is_not_called_up) {
                return;
            }
            const mDate = getMatchVnDateOnly(m);
            if (mDate === dateStr) {
                const uniqueKey = `${p.id}_${m.match_name}_${mDate}`;
                if (!seenPlayerMatch.has(uniqueKey)) {
                    seenPlayerMatch.add(uniqueKey);
                    matchedEntries.push({ player: p, match: m });
                    window.activePlayerMatchMap[uniqueKey] = { player: p, match: m };
                }
            }
        });
    });

    if (selectedBadgeElem) {
        selectedBadgeElem.innerText = `${matchedEntries.length} trận`;
    }

    // Sort matched entries matching Today's Activities hierarchy:
    // 0. National teams & youth teams first (for all days)
    // 1. Rating high to low (9.5 > 8.0 > 6.7)
    // 2. News count (descending)
    // 3. State priority (in > post > pre)
    // 4. Time
    matchedEntries.sort((a, b) => {
        const aIsNt = (a.player && a.player.entity_type === 'national_team') ? 1 : 0;
        const bIsNt = (b.player && b.player.entity_type === 'national_team') ? 1 : 0;
        if (aIsNt !== bIsNt) return bIsNt - aIsNt;

        const getRating = (entry) => {
            const r = (entry.match && entry.match.rating !== undefined && entry.match.rating !== null) 
                ? entry.match.rating 
                : (dateStr === todayStr ? entry.player.rating : null);
            return (r !== null && r !== undefined && !isNaN(r) && Number(r) > 0) ? Number(r) : 0;
        };
        const aR = getRating(a);
        const bR = getRating(b);
        const aHasR = aR > 0 ? 1 : 0;
        const bHasR = bR > 0 ? 1 : 0;
        if (aHasR !== bHasR) return bHasR - aHasR;
        if (aHasR && aR !== bR) return bR - aR;

        const aN = (a.match.news || []).length;
        const bN = (b.match.news || []).length;
        if (aN !== bN) return bN - aN;

        const getStatePriority = (entry) => {
            const state = entry.match.match_state || (entry.match.is_past ? 'post' : 'pre');
            if (state === 'in') return 3;
            if (state === 'post') return 2;
            return 1;
        };
        const aState = getStatePriority(a);
        const bState = getStatePriority(b);
        if (aState !== bState) return bState - aState;

        const aTime = a.match.match_date_utc || '';
        const bTime = b.match.match_date_utc || '';
        return aTime.localeCompare(bTime);
    });

    if (matchedEntries.length === 0) {
        calendarContainer.innerHTML = `
            <div class="col-span-full py-12 text-center bg-gray-900/40 rounded-2xl border border-gray-800">
                <span class="text-3xl">📭</span>
                <p class="text-gray-300 mt-2 text-sm font-semibold">Không có vận động viên nào thi đấu vào ngày ${formattedTitle}.</p>
                <p class="text-gray-500 text-xs mt-1">Gợi ý: Hãy nhấp vào các ngày có huy hiệu số phía trên để xem các trận đấu trong mùa giải.</p>
            </div>`;
        return;
    }

    function getRatingBadge(rating, isFallback = false) {
        if (rating === null || rating === undefined || rating === '' || isNaN(rating) || Number(rating) <= 0) {
            return '';
        }
        const r = Number(rating);
        let colorClass = 'bg-emerald-600 text-white';
        if (r >= 7.5) colorClass = 'bg-emerald-600 text-white';
        else if (r >= 6.5) colorClass = 'bg-amber-500 text-black';
        else colorClass = 'bg-rose-600 text-white';
        const fallbackBadge = isFallback 
            ? `<span class="text-[9px] px-1 py-0.2 rounded bg-amber-950/80 text-amber-300 border border-amber-600/50" title="Điểm ước tính tạm thời theo diễn biến (Đang chờ FotMob chốt điểm chính thức)">ước tính</span>` 
            : '';
        const tooltip = isFallback
            ? "Điểm ước tính tạm thời theo diễn biến trận đấu (Sẽ tự động cập nhật khi FotMob có điểm chính thức)"
            : "Điểm đánh giá chính thức từ FotMob (Opta)";
        return `<span class="${colorClass} font-bold px-2 py-0.5 rounded-md text-xs shadow-sm flex items-center gap-1 shrink-0 whitespace-nowrap" title="${tooltip}">★ ${r.toFixed(1)}${fallbackBadge}</span>`;
    }

    window.activeCalendarEntries = matchedEntries;

    calendarContainer.innerHTML = matchedEntries.map(({ player: p, match: m }, idx) => {
        const isPastOrLive = m.is_past || m.match_state === 'post' || m.match_state === 'in' || (dateStr < todayStr);
        const tagsHtml = (m.tags || []).filter(t => !t.toLowerCase().includes('tin tức')).map(t => renderTagBadge(t)).join('');
        const newsBadge = renderCardNewsBadges(p, m.news || [], m);
        const oppName = getOpponentName(m.match_name, p.team);

        // CRITICAL: Rating ONLY applies to completed/live matches, NEVER to upcoming matches!
        const ratingBadge = isPastOrLive ? getRatingBadge(m.rating, m.is_fallback_rating) : '';

        let matchBoxHtml = '';
        if (isPastOrLive) {
            if (m.match_state === 'in') {
                matchBoxHtml = `
                    <div class="flex items-center justify-between text-xs gap-2">
                        <span class="w-16 shrink-0 text-gray-400">Đối thủ:</span> 
                        <span class="font-semibold text-gray-100 truncate text-right">${escapeHtml(oppName)}</span>
                    </div>
                    <div class="pt-1.5 border-t border-gray-800/80 flex items-center justify-between text-xs gap-2">
                        <span class="w-24 shrink-0 text-rose-400 font-semibold flex items-center gap-1"><span class="animate-ping w-2 h-2 rounded-full bg-rose-500 inline-block"></span> TRỰC TIẾP:</span>
                        <span class="text-amber-300 font-bold font-mono truncate text-right">${escapeHtml(m.match_result || 'Đang diễn ra')}</span>
                    </div>`;
            } else {
                let displayResult = m.match_result || 'Đã kết thúc (FT)';
                const cleanScore = displayResult.replace(/\(.*?\)/g, '').trim();
                if (/^\d+\s*-\s*\d+$/.test(cleanScore)) {
                    const team = m.player_team || (p && p.team) || 'Đội nhà';
                    const oppClean = oppName ? oppName.replace(/^(vs|@)\s+/i, '') : 'Đối thủ';
                    const isAway = m.match_name ? m.match_name.startsWith('@') : false;
                    displayResult = isAway ? `${oppClean} ${cleanScore} ${team} (FT)` : `${team} ${cleanScore} ${oppClean} (FT)`;
                }
                matchBoxHtml = `
                    <div class="flex items-center justify-between text-xs gap-2">
                        <span class="w-16 shrink-0 text-gray-400">Đối thủ:</span> 
                        <span class="font-semibold text-gray-100 truncate text-right">${escapeHtml(oppName)}</span>
                    </div>
                    <div class="pt-1.5 border-t border-gray-800/80 flex items-center justify-between text-xs gap-2">
                        <span class="w-16 shrink-0 text-gray-400">Kết quả:</span>
                        <span class="text-emerald-400 font-bold font-mono truncate text-right">${escapeHtml(displayResult)}</span>
                    </div>
                    ${(m.player_stats && m.player_stats.trim() && m.player_stats.trim() !== 'Sạch lưới') ? `
                    <div class="pt-1 border-t border-gray-800/60 flex items-center justify-between text-xs gap-2">
                        <span class="w-16 shrink-0 text-blue-400">Thông số:</span>
                        <span class="text-gray-200 font-mono text-[11px] truncate text-right">${escapeHtml(m.player_stats)}</span>
                    </div>` : ''}`;
            }
        } else {
            // UPCOMING MATCH: No rating, no in-game stats!
            matchBoxHtml = `
                <div class="flex items-center justify-between text-xs gap-2">
                    <span class="w-20 shrink-0 text-gray-400">Trận đấu:</span>
                    <span class="font-semibold text-white truncate text-right">${escapeHtml(oppName)}</span>
                </div>
                <div class="pt-1.5 border-t border-gray-800/80 space-y-1">
                    <div class="flex items-center justify-between text-[11px] gap-2">
                        <span class="shrink-0 text-gray-400 flex items-center gap-1"><span>🇻🇳</span> Giờ VN (UTC+7):</span>
                        <span class="text-emerald-400 font-mono font-semibold truncate text-right">${escapeHtml(m.date_full_vn || m.date_vn)}</span>
                    </div>
                    <div class="flex items-center justify-between text-[11px] gap-2">
                        <span class="shrink-0 text-gray-400 flex items-center gap-1"><span>🏆</span> Giải đấu:</span>
                        <span class="text-blue-400 font-medium truncate text-right">${escapeHtml(m.competition || 'Giải chính thức')}</span>
                    </div>
                </div>`;
        }

        const isNT = (p.entity_type === 'national_team');
        const cardTitle = isNT 
            ? `<span class="text-xl mr-1.5">${p.country_flag || '🌐'}</span>${escapeHtml(p.name)}`
            : `${escapeHtml(p.name)} <span class="text-gray-400 font-normal text-xs sm:text-sm">- ${escapeHtml(p.team || '')}</span>`;
        const cardSub = isNT 
            ? `<span>${escapeHtml(p.sport)}</span>`
            : `<span>${escapeHtml(p.sport)}</span> • <span>${escapeHtml(p.country)}</span>`;

        return `
            <div onclick="openCalendarMatchByIndex(${idx})" 
                class="group bg-gray-900/80 hover:bg-gray-900 p-5 rounded-2xl border border-gray-800 hover:border-blue-500/70 shadow-sm hover:shadow-xl hover:shadow-blue-500/10 cursor-pointer transition-all duration-200 flex flex-col justify-between h-full">
                <div class="flex flex-col flex-1">
                    <div class="flex items-start justify-between gap-2.5 mb-2 min-w-0 min-h-[46px]">
                        <div class="min-w-0 flex-1">
                            <h3 class="font-bold text-base text-white group-hover:text-blue-400 transition-colors truncate" title="${escapeHtml(p.name)} - ${escapeHtml(p.team || '')}">
                                ${cardTitle}
                            </h3>
                            <div class="text-xs text-gray-400 flex items-center gap-1.5 mt-0.5 truncate">
                                ${cardSub}
                            </div>
                        </div>
                        <div class="flex items-center gap-1.5 shrink-0 whitespace-nowrap pt-0.5">
                            ${ratingBadge}
                            <button onclick="deletePlayer(event, '${p.id}', '${escapeHtml(p.name)}')" title="Xóa" class="text-gray-500 hover:text-red-400 p-1 rounded-lg hover:bg-red-950/40 transition">
                                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"></path></svg>
                            </button>
                        </div>
                    </div>
                    <div class="text-xs text-gray-300 bg-gray-950/60 p-3 rounded-xl border border-gray-800/80 my-2.5 min-h-[82px] flex flex-col justify-center space-y-1.5">
                        ${matchBoxHtml}
                    </div>
                    <div class="flex flex-wrap gap-1.5 mt-2 min-h-[64px] max-h-[88px] overflow-hidden content-start items-start">
                        ${tagsHtml}
                    </div>
                </div>
                <div class="mt-4 pt-3 border-t border-gray-800/80 flex items-center justify-between">
                    ${newsBadge}
                    <span class="text-xs text-blue-400 group-hover:translate-x-0.5 transition-transform font-medium flex items-center gap-1">Chi tiết &rarr;</span>
                </div>
            </div>`;
    }).join('');
}

function openCalendarMatchByIndex(idx) {
    const entry = (window.activeCalendarEntries || [])[idx];
    if (entry && entry.player && entry.match) {
        openModal(entry.player, true, entry.match);
    }
}

function openPlayerModalWithMatch(playerId, matchName, matchDate) {
    const key = `${playerId}_${matchName}_${matchDate}`;
    let entry = (window.activePlayerMatchMap || {})[key];
    if (!entry) {
        // Fallback: Tìm trong details.all_matches của player
        const p = window.activePlayersMap[playerId] || Object.values(window.activePlayersMap || {}).find(x => String(x.id) === String(playerId));
        if (p && p.details && p.details.all_matches) {
            const m = p.details.all_matches.find(item => 
                (getMatchVnDateOnly(item) === matchDate) || 
                (item.match_name && matchName && (item.match_name.includes(matchName) || matchName.includes(item.match_name)))
            );
            if (m) entry = { player: p, match: m };
        }
    }
    if (entry) {
        openModal(entry.player, true, entry.match);
    } else {
        openPlayerModal(playerId);
    }
}

function openPlayerModal(playerId) {
    const player = window.activePlayersMap[playerId] || Object.values(window.activePlayersMap || {}).find(x => String(x.id) === String(playerId));
    if (player) openModal(player, true, null);
}

function openModal(player, resetFilter = true, customMatch = null) {
    if (typeof player === 'number' || typeof player === 'string') {
        player = window.activePlayersMap[player];
    }
    if (!player) return;

    window.currentModalPlayer = player;

    if (player.entity_type === 'national_team') {
        const flag = player.country_flag || '🌐';
        document.getElementById('modalPlayerName').innerText = `${flag} ${player.name}`;
        document.getElementById('modalPlayerSub').innerText = `${player.sport}`;
        const aliasesElem = document.getElementById('modalPlayerAliases');
        if (aliasesElem) {
            aliasesElem.innerText = '';
            aliasesElem.classList.add('hidden');
        }
        const teamRow = document.getElementById('modalPlayerTeamRow');
        if (teamRow) teamRow.classList.add('hidden');
    } else {
        document.getElementById('modalPlayerName').innerText = `${player.name} - ${player.team || ''}`;
        document.getElementById('modalPlayerSub').innerText = `${player.sport} • Quốc tịch: ${player.country}`;
        const aliasesElem = document.getElementById('modalPlayerAliases');
        if (aliasesElem) {
            if (player.name_aliases) {
                aliasesElem.innerText = `🏷️ Biến thể tên: ${player.name_aliases}`;
                aliasesElem.classList.remove('hidden');
            } else {
                aliasesElem.classList.add('hidden');
            }
        }
        const teamRow = document.getElementById('modalPlayerTeamRow');
        const teamBadge = document.getElementById('modalPlayerTeamBadge');
        if (teamRow && teamBadge) {
            teamBadge.innerText = `CLB: ${player.team || 'Tự do'}${player.competition ? ' • 🏆 ' + player.competition : ''}`;
            teamRow.classList.remove('hidden');
        }
    }

    let opp = customMatch ? getOpponentName(customMatch.match_name, player.team) : getOpponentName(player.details.match, player.team);
    let matchText = opp || "Không có thông tin lịch đấu";
    let mResult = customMatch ? customMatch.match_result : (player.match_result || (player.details && player.details.match_result));
    if (mResult) {
        const cleanScore = mResult.replace(/\(.*?\)/g, '').trim();
        if (/^\d+\s*-\s*\d+$/.test(cleanScore)) {
            const team = player.team || 'Đội nhà';
            const oppClean = opp ? opp.replace(/^(vs|@)\s+/i, '') : 'Đối thủ';
            const isAway = (customMatch ? customMatch.match_name : (player.details && player.details.match))?.startsWith('@');
            mResult = isAway ? `${oppClean} ${cleanScore} ${team} (FT)` : `${team} ${cleanScore} ${oppClean} (FT)`;
        }
        matchText += ` • Kết quả: ${mResult}`;
    }
    const mStats = customMatch ? customMatch.player_stats : (player.player_stats || (player.details && player.details.player_stats));
    if (mStats && mStats.trim() && mStats.trim() !== 'Sạch lưới') {
        matchText += ` • Thông số: ${mStats}`;
    }
    document.getElementById('modalMatchName').innerText = matchText;

    const ratingContainer = document.getElementById('modalRatingContainer');
    const displayRating = customMatch ? customMatch.rating : player.rating;
    const isFallback = customMatch ? customMatch.is_fallback_rating : (player.is_fallback_rating || (player.details && player.details.is_fallback_rating));
    if (ratingContainer) {
        if (displayRating && Number(displayRating) > 0) {
            const r = Number(displayRating);
            let colorClass = 'bg-emerald-600 text-white';
            if (r >= 7.5) colorClass = 'bg-emerald-600 text-white';
            else if (r >= 6.5) colorClass = 'bg-amber-500 text-black';
            else colorClass = 'bg-rose-600 text-white';
            const labelText = isFallback 
                ? `Điểm ước tính tạm thời: ★ ${r.toFixed(1)} (Chờ FotMob chốt điểm chính thức)` 
                : `Điểm đánh giá chính thức (FotMob): ★ ${r.toFixed(1)}`;
            ratingContainer.innerHTML = `<span class="${colorClass} font-bold px-2.5 py-0.5 rounded text-xs inline-flex items-center gap-1.5 shadow-sm">${labelText}</span>`;
            ratingContainer.classList.remove('hidden');
        } else {
            ratingContainer.innerHTML = '';
            ratingContainer.classList.add('hidden');
        }
    }

    const tagsContainer = document.getElementById('modalTagsContainer');
    let tagsList = (customMatch ? (customMatch.tags || []) : (player.tags || [])).filter(t => !t.toLowerCase().includes('tin tức'));
    let tagsHtml = tagsList.map(t => renderTagBadge(t)).join('');
    
    const recordTag = tagsList.find(t => t.toLowerCase().includes('kỷ lục') || t.toLowerCase().includes('game winner'));
    if (recordTag) {
        tagsHtml += `
            <div class="w-full mt-2 p-2.5 rounded-xl bg-amber-950/40 border border-yellow-600/50 flex items-start gap-2 text-xs">
                <span class="text-base shrink-0">📜</span>
                <div>
                    <span class="font-bold text-yellow-300">Điểm nhấn: ${escapeHtml(recordTag)}</span>
                    <p class="text-gray-300 text-[11px] mt-0.5">Vận động viên đạt cột mốc / kỷ lục thi đấu cá nhân ấn tượng (career-high / record-breaking) được ghi nhận qua các thông số và bài báo thể thao chính thống gần nhất.</p>
                </div>
            </div>`;
    }
    tagsContainer.innerHTML = tagsHtml;

    // SECTION: THỐNG KÊ CHI TIẾT & ĐIỂM SỐ CÁ NHÂN (OPTICAL METRICS / FOTMOB / NBA STATS)
    const detailedContainer = document.getElementById('modalDetailedStatsContainer');
    const sourceBadge = document.getElementById('modalDetailedStatsSource');
    const specialRatingsRow = document.getElementById('modalSpecialRatingsRow');
    const metricsGrid = document.getElementById('modalMetricsGrid');

    const dtStats = customMatch ? customMatch.detailed_stats : (player.detailed_stats || (player.details && player.details.detailed_stats));

    if (detailedContainer && dtStats && dtStats.metrics && dtStats.metrics.length > 0) {
        detailedContainer.classList.remove('hidden');
        if (sourceBadge) {
            sourceBadge.innerText = dtStats.source || 'Chuyên trang thể thao';
        }

        // Render ratings row (e.g. FotMob Rating)
        if (specialRatingsRow) {
            let rHtml = '';
            if (dtStats.fotmob_rating) {
                const fmR = Number(dtStats.fotmob_rating);
                let fmBg = 'bg-emerald-950/80 border-emerald-700/60 text-emerald-300';
                if (fmR < 6.5) fmBg = 'bg-rose-950/80 border-rose-700/60 text-rose-300';
                else if (fmR < 7.2) fmBg = 'bg-amber-950/80 border-amber-700/60 text-amber-300';

                rHtml += `
                    <div class="px-3 py-1.5 rounded-lg border ${fmBg} flex items-center gap-2 text-xs font-semibold">
                        <span>⭐ FotMob Rating:</span>
                        <span class="font-bold text-sm font-mono">${fmR.toFixed(1)} / 10</span>
                    </div>`;
            }
            specialRatingsRow.innerHTML = rHtml;
            if (!rHtml) specialRatingsRow.classList.add('hidden');
            else specialRatingsRow.classList.remove('hidden');
        }

        // Render metrics grid
        if (metricsGrid) {
            metricsGrid.innerHTML = dtStats.metrics.map(met => {
                const isHighlight = met.highlight;
                const borderClass = isHighlight ? 'border-indigo-600/60 bg-indigo-950/30' : 'border-gray-800/80 bg-gray-900/60';
                const labelColor = isHighlight ? 'text-indigo-300 font-semibold' : 'text-gray-400';
                const valColor = isHighlight ? 'text-amber-300 font-bold' : 'text-gray-200 font-medium';

                return `
                    <div class="p-2.5 rounded-lg border ${borderClass} flex items-center justify-between gap-2">
                        <span class="${labelColor} truncate">${escapeHtml(met.label)}:</span>
                        <span class="${valColor} font-mono shrink-0 text-right">${escapeHtml(met.value)}</span>
                    </div>`;
            }).join('');
        }
    } else if (detailedContainer) {
        detailedContainer.classList.add('hidden');
    }

    // SECTION: THÔNG TIN CHẤN THƯƠNG & THỂ LỰC (DÀNH CHO TẤT CẢ CÁC MÔN)
    const injurySec = document.getElementById('modalInjurySection');
    const injuryIcon = document.getElementById('modalInjuryIcon');
    const injuryTitle = document.getElementById('modalInjuryTitle');
    const injuryBadge = document.getElementById('modalInjuryBadge');
    const injuryDetails = document.getElementById('modalInjuryDetails');

    if (injurySec && injuryDetails) {
        if (player.entity_type === 'national_team') {
            injurySec.classList.add('hidden');
        } else {
            let inj = (player.details && player.details.injury) ? player.details.injury : player.injury;
        
        if (!inj || !inj.has_injury) {
            const rawInjTag = tagsList.find(t => {
                const low = t.toLowerCase();
                return low.includes('chấn thương') || low.includes('questionable') || low.includes('probable') ||
                       low.includes('doubtful') || low.includes('day-to-day') || low.includes('-day il') ||
                       low.includes('out for season') || low.includes('nghi ngờ') || low.includes('đau nhẹ');
            });
            if (rawInjTag) {
                let lbl = rawInjTag;
                let tip = '';
                if (rawInjTag.includes('::')) {
                    const p = rawInjTag.split('::');
                    lbl = p[0].trim();
                    tip = p[1].trim();
                }
                inj = {
                    has_injury: true,
                    tag_label: lbl,
                    tooltip: tip || `Tình trạng chấn thương: ${lbl}`,
                    severity: tip || lbl,
                    status: lbl,
                    injury_desc: tip || 'Đang theo dõi y tế / điều trị phục hồi',
                    return_date: 'Đang cập nhật'
                };
            }
        }

        if (inj && inj.has_injury) {
            injurySec.classList.remove('hidden');
            const isSevere = inj.is_severe || /season|60|out|phẫu thuật|dài hạn|il/i.test(inj.status || '') || /il/i.test(inj.tag_label || '');
            if (isSevere) {
                injurySec.className = "rounded-xl p-4 border bg-rose-950/40 border-rose-800/80 text-rose-200 shadow-lg shadow-rose-950/30 transition-all";
                if (injuryIcon) injuryIcon.innerText = "🚨";
                if (injuryTitle) injuryTitle.className = "text-rose-300 font-bold";
                if (injuryBadge) injuryBadge.className = "text-[11px] px-2.5 py-0.5 rounded-full font-bold bg-rose-900/90 text-rose-200 border border-rose-700";
            } else {
                injurySec.className = "rounded-xl p-4 border bg-amber-950/40 border-amber-700/80 text-amber-200 shadow-lg shadow-amber-950/30 transition-all";
                if (injuryIcon) injuryIcon.innerText = "⚠️";
                if (injuryTitle) injuryTitle.className = "text-amber-300 font-bold";
                if (injuryBadge) injuryBadge.className = "text-[11px] px-2.5 py-0.5 rounded-full font-bold bg-amber-900/90 text-amber-200 border border-amber-600";
            }
            if (injuryBadge) injuryBadge.innerText = inj.tag_label || inj.status || 'Chấn thương';

            let descText = inj.injury_desc || inj.injury_type || 'Đang trong quá trình hồi phục y tế';
            if (inj.side) descText += ` (bên ${inj.side.toLowerCase()})`;
            if (inj.injury_detail && !descText.includes(inj.injury_detail)) descText += ` - ${inj.injury_detail}`;

            let detailHtml = `
                <div class="grid grid-cols-1 sm:grid-cols-2 gap-2 mt-2">
                    <div class="bg-black/40 p-2.5 rounded-lg border border-white/5">
                        <span class="text-[10px] uppercase font-semibold text-gray-400 block mb-0.5">Vấn đề / Loại chấn thương</span>
                        <span class="font-medium text-white">${escapeHtml(descText)}</span>
                    </div>
                    <div class="bg-black/40 p-2.5 rounded-lg border border-white/5">
                        <span class="text-[10px] uppercase font-semibold text-gray-400 block mb-0.5">Mức độ & Khả năng ra sân</span>
                        <span class="font-medium text-white">${escapeHtml(inj.severity || inj.status || 'Nghỉ thi đấu')}</span>
                    </div>
                </div>
            `;
            if (inj.return_date) {
                detailHtml += `
                    <div class="mt-2 bg-black/40 p-2.5 rounded-lg border border-white/5 flex items-center justify-between">
                        <div>
                            <span class="text-[10px] uppercase font-semibold text-gray-400 block">Dự kiến ngày tái xuất</span>
                            <span class="font-bold text-emerald-400">${escapeHtml(inj.return_date)}</span>
                        </div>
                        <span class="text-[11px] text-gray-400 italic">Báo cáo y tế chính thức</span>
                    </div>
                `;
            }
            injuryDetails.innerHTML = detailHtml;
        } else {
            injurySec.classList.remove('hidden');
            injurySec.className = "rounded-xl p-3 border bg-emerald-950/25 border-emerald-800/60 text-emerald-300 transition-all";
            if (injuryIcon) injuryIcon.innerText = "🟢";
            if (injuryTitle) injuryTitle.className = "text-emerald-400 font-bold";
            if (injuryBadge) {
                injuryBadge.className = "text-[11px] px-2.5 py-0.5 rounded-full font-bold bg-emerald-900/60 text-emerald-200 border border-emerald-700/60";
                injuryBadge.innerText = "Khỏe mạnh";
            }
            injuryDetails.innerHTML = `
                <div class="text-xs text-gray-300 flex items-center gap-2 mt-1">
                    <span>Thể lực hoàn toàn đảm bảo, sẵn sàng ra sân thi đấu (không có báo cáo chấn thương hiện tại).</span>
                </div>
            `;
        }
        }
    }

    // Lazy-load chi tiết thông số và rating cho trận đấu quá khứ sâu (> 7 ngày) nếu người dùng bấm xem
    const lazySpinner = document.getElementById('modalLazyStatsSpinner');
    if (customMatch && customMatch.needs_lazy_load && !customMatch.player_stats && !customMatch.detailed_stats && customMatch.event_id && player.id) {
        if (lazySpinner) lazySpinner.classList.remove('hidden');
        fetch(`/api/players/${player.id}/match-detail?event_id=${encodeURIComponent(customMatch.event_id)}&match_date=${encodeURIComponent(customMatch.date_only_vn || '')}`)
            .then(res => res.json())
            .then(data => {
                if (lazySpinner) lazySpinner.classList.add('hidden');
                if (data && data.status === 'success') {
                    customMatch.needs_lazy_load = false;
                    customMatch.player_stats = data.player_stats;
                    customMatch.detailed_stats = data.detailed_stats;
                    customMatch.rating = data.rating;
                    if (data.tags && data.tags.length > 0) {
                        customMatch.tags = data.tags;
                    }
                    updateModalStatsAfterLazyLoad(player, customMatch);
                }
            })
            .catch(() => {
                if (lazySpinner) lazySpinner.classList.add('hidden');
            });
    } else if (lazySpinner) {
        lazySpinner.classList.add('hidden');
    }

    // SECTION: LỊCH THI ĐẤU & KẾT QUẢ CÁC TRẬN ĐÃ ĐẤU (TABS SẮP TỚI / ĐÃ ĐẤU)
    window.currentModalPlayer = player;
    window.currentModalCustomMatch = customMatch;
    window.currentModalMatchesTab = window.currentModalMatchesTab || 'upcoming';
    switchModalMatchesTab(window.currentModalMatchesTab);

    // Cập nhật số lượng bài trên các tab nguồn tin trong modal
    const matchNews = customMatch ? (customMatch.news || []) : ((player.details && player.details.news) ? player.details.news : []);
    const news24h = (player.details && player.details.news_24h) ? player.details.news_24h : [];
    const allNews = (player.details && player.details.all_news) ? player.details.all_news : [];

    const cntMatch = document.getElementById('sourceCountMatch');
    const cnt24h = document.getElementById('sourceCount24h');
    const cntAll = document.getElementById('sourceCountAll');
    if (cntMatch) cntMatch.innerText = `(${matchNews.length})`;
    if (cnt24h) cnt24h.innerText = `(${news24h.length})`;
    if (cntAll) cntAll.innerText = `(${allNews.length})`;

    // Luôn mặc định mở tab "Báo theo trận đấu" (match) để đồng nhất với thẻ Today's Activities và các trận đấu
    let defaultSource = 'match';
    switchModalNewsSource(defaultSource);

    const apiMeta = document.getElementById('modalApiMeta');
    if (apiMeta) apiMeta.innerText = player.api_player_id ? `API ID: ${player.api_player_id}` : '';
    showNativeModal(document.getElementById('detailModal'));
}

function updateModalStatsAfterLazyLoad(player, customMatch) {
    if (!customMatch) return;
    
    // 1. Cập nhật rating
    const ratingContainer = document.getElementById('modalRatingContainer');
    const displayRating = customMatch.rating;
    if (ratingContainer) {
        if (displayRating && Number(displayRating) > 0) {
            const r = Number(displayRating);
            let colorClass = 'bg-emerald-600 text-white';
            if (r >= 7.5) colorClass = 'bg-emerald-600 text-white';
            else if (r >= 6.5) colorClass = 'bg-amber-500 text-black';
            else colorClass = 'bg-rose-600 text-white';
            const labelText = `Điểm đánh giá chính thức (FotMob): ★ ${r.toFixed(1)}`;
            ratingContainer.innerHTML = `<span class="${colorClass} font-bold px-2.5 py-0.5 rounded text-xs inline-flex items-center gap-1.5 shadow-sm">${labelText}</span>`;
            ratingContainer.classList.remove('hidden');
        }
    }
    
    // 2. Cập nhật tags
    const tagsContainer = document.getElementById('modalTagsContainer');
    if (tagsContainer && customMatch.tags) {
        let tagsList = (customMatch.tags || []).filter(t => !t.toLowerCase().includes('tin tức'));
        tagsContainer.innerHTML = tagsList.map(t => renderTagBadge(t)).join('');
    }
    
    // 3. Cập nhật detailed metrics
    const detailedContainer = document.getElementById('modalDetailedStatsContainer');
    const sourceBadge = document.getElementById('modalDetailedStatsSource');
    const specialRatingsRow = document.getElementById('modalSpecialRatingsRow');
    const metricsGrid = document.getElementById('modalMetricsGrid');
    const dtStats = customMatch.detailed_stats;
    
    if (detailedContainer && dtStats && dtStats.metrics && dtStats.metrics.length > 0) {
        detailedContainer.classList.remove('hidden');
        if (sourceBadge) {
            sourceBadge.innerText = dtStats.source || 'Chuyên trang thể thao';
        }
        if (specialRatingsRow && dtStats.fotmob_rating) {
            const fmR = Number(dtStats.fotmob_rating);
            let fmBg = 'bg-emerald-950/80 border-emerald-700/60 text-emerald-300';
            if (fmR < 6.5) fmBg = 'bg-rose-950/80 border-rose-700/60 text-rose-300';
            else if (fmR < 7.2) fmBg = 'bg-amber-950/80 border-amber-700/60 text-amber-300';
            specialRatingsRow.innerHTML = `
                <div class="px-3 py-1.5 rounded-lg border ${fmBg} flex items-center gap-2 text-xs font-semibold">
                    <span>⭐ FotMob Rating:</span>
                    <span class="font-bold text-sm font-mono">${fmR.toFixed(1)} / 10</span>
                </div>`;
            specialRatingsRow.classList.remove('hidden');
        }
        if (metricsGrid) {
            metricsGrid.innerHTML = dtStats.metrics.map(met => {
                const isHighlight = met.highlight;
                const borderClass = isHighlight ? 'border-indigo-600/60 bg-indigo-950/30' : 'border-gray-800/80 bg-gray-900/60';
                const labelColor = isHighlight ? 'text-indigo-300 font-semibold' : 'text-gray-400';
                const valColor = isHighlight ? 'text-amber-300 font-bold' : 'text-gray-200 font-medium';
                return `
                    <div class="p-2.5 rounded-lg border ${borderClass} flex items-center justify-between gap-2">
                        <span class="${labelColor} truncate">${escapeHtml(met.label)}:</span>
                        <span class="${valColor} font-mono shrink-0 text-right">${escapeHtml(met.value)}</span>
                    </div>`;
            }).join('');
        }
    }
}

window.switchModalNewsSource = function(source) {
    const player = window.currentModalPlayer;
    if (!player) return;

    window.currentModalNewsSource = source;
    const tabMatch = document.getElementById('tabSourceMatch');
    const tab24h = document.getElementById('tabSource24h');
    const tabAll = document.getElementById('tabSourceAll');
    const iconElem = document.getElementById('modalNewsIcon');
    const titleElem = document.getElementById('modalNewsTitleText');

    const activeClass = 'px-2.5 py-1 rounded-md font-semibold transition bg-blue-600 text-white shadow-sm cursor-pointer';
    const inactiveClass = 'px-2.5 py-1 rounded-md font-semibold transition text-gray-400 hover:text-gray-200 hover:bg-gray-800 cursor-pointer';

    if (tabMatch) tabMatch.className = (source === 'match') ? activeClass : inactiveClass;
    if (tab24h) tab24h.className = (source === '24h') ? activeClass : inactiveClass;
    if (tabAll) tabAll.className = (source === 'all') ? activeClass : inactiveClass;

    let targetNews = [];
    const customMatch = window.currentModalCustomMatch;
    const matchNews = customMatch ? (customMatch.news || []) : ((player.details && player.details.news) ? player.details.news : []);
    const news24h = (player.details && player.details.news_24h) ? player.details.news_24h : [];
    const allNews = (player.details && player.details.all_news) ? player.details.all_news : [];

    if (source === 'match') {
        targetNews = matchNews;
        if (iconElem) iconElem.innerText = '⚽';
        if (titleElem) titleElem.innerText = 'Báo theo trận đấu';
    } else if (source === '24h') {
        targetNews = news24h;
        if (iconElem) iconElem.innerText = '⚡';
        if (titleElem) titleElem.innerText = 'Tin tức 24 giờ qua';
    } else {
        targetNews = allNews;
        if (iconElem) iconElem.innerText = '📚';
        if (titleElem) titleElem.innerText = 'Toàn bộ bài báo lưu trữ';
    }

    window.currentModalNews = targetNews;
    selectedNewsCategories.clear();
    renderModalNews();
    triggerNewsUrlsPredecode(targetNews);
};

window.switchModalMatchesTab = function(tab) {
    window.currentModalMatchesTab = tab;
    const tabUpcoming = document.getElementById('tabUpcomingMatches');
    const tabPast = document.getElementById('tabPastMatches');
    if (tabUpcoming && tabPast) {
        if (tab === 'past') {
            tabPast.className = 'px-2.5 py-0.5 rounded-md font-medium text-emerald-400 bg-gray-800 transition shadow-sm';
            tabUpcoming.className = 'px-2.5 py-0.5 rounded-md font-medium text-gray-400 hover:text-gray-200 transition';
        } else {
            tabUpcoming.className = 'px-2.5 py-0.5 rounded-md font-medium text-emerald-400 bg-gray-800 transition shadow-sm';
            tabPast.className = 'px-2.5 py-0.5 rounded-md font-medium text-gray-400 hover:text-gray-200 transition';
        }
    }
    renderModalScheduleList(tab);
};

function selectPastMatchInModal(idx) {
    const player = window.currentModalPlayer;
    if (!player) return;
    const allMatches = player.all_matches || (player.details && player.details.all_matches) || [];
    const pastMatches = allMatches.filter(m => (m.is_past || m.match_state === 'post' || (m.diff_days !== undefined && m.diff_days < -0.05))).slice().reverse();
    const targetMatch = pastMatches[idx];
    if (targetMatch) {
        openModal(player, true, targetMatch);
    }
}

function renderModalScheduleList(tab) {
    const player = window.currentModalPlayer;
    if (!player) return;
    const modalSchedCount = document.getElementById('modalScheduleCount');
    const modalSchedList = document.getElementById('modalScheduleList');
    if (!modalSchedCount || !modalSchedList) return;

    const allMatches = player.all_matches || (player.details && player.details.all_matches) || [];
    
    if (tab === 'past') {
        const pastMatches = allMatches.filter(m => (m.is_past || m.match_state === 'post' || (m.diff_days !== undefined && m.diff_days < -0.05))).slice().reverse();
        modalSchedCount.innerText = `${pastMatches.length} trận`;
        if (pastMatches.length > 0) {
            modalSchedList.innerHTML = pastMatches.map((m, idx) => {
                const ratingVal = (m.rating !== undefined && m.rating !== null && !isNaN(m.rating)) ? Number(m.rating) : null;
                let ratingBadge = '';
                if (ratingVal && ratingVal > 0) {
                    const rColor = ratingVal >= 8.0 ? 'bg-amber-950/80 border-amber-500/60 text-amber-300' : (ratingVal >= 7.0 ? 'bg-emerald-950/80 border-emerald-500/60 text-emerald-300' : 'bg-blue-950/80 border-blue-500/60 text-blue-300');
                    ratingBadge = `<span class="px-2 py-0.5 rounded-full border text-[11px] font-mono font-bold ${rColor}">${ratingVal.toFixed(1)}</span>`;
                } else if (m.has_played === false) {
                    const mTagsLow = (m.tags || []).map(t => String(t).toLowerCase());
                    let absLabel = 'Không ra sân';
                    if (mTagsLow.some(t => t.includes('không lên tuyển'))) absLabel = 'Không lên tuyển';
                    else if (mTagsLow.some(t => t.includes('vắng mặt đtqg'))) absLabel = 'Vắng mặt (Chấn thương)';
                    else if (mTagsLow.some(t => t.includes('walkover') || t.includes('bỏ cuộc'))) absLabel = 'Walkover (WO)';
                    ratingBadge = `<span class="px-1.5 py-0.5 rounded text-[10px] bg-gray-800 text-gray-400 border border-gray-700/60">${absLabel}</span>`;
                }
                const scoreText = m.match_result || 'Đã kết thúc';
                const tagPreview = (m.tags && m.tags.length > 0) 
                    ? `<div class="flex flex-wrap gap-1 mt-1.5">${m.tags.filter(t => t !== m.competition && !t.includes('::')).slice(0, 3).map(t => `<span class="px-1.5 py-0.5 rounded bg-gray-800/90 border border-gray-700/50 text-[10px] text-gray-300">${escapeHtml(t)}</span>`).join('')}</div>` 
                    : '';

                return `
                <div onclick="selectPastMatchInModal(${idx})" class="p-2.5 rounded-lg bg-gray-900/80 border border-gray-800/80 hover:border-gray-600 transition cursor-pointer text-xs group">
                    <div class="flex items-center justify-between gap-2">
                        <div class="flex items-center gap-2.5 min-w-0 flex-1">
                            <span class="w-5 h-5 rounded-full bg-gray-800 border border-gray-700 text-gray-400 font-mono text-[10px] flex items-center justify-center shrink-0 group-hover:border-blue-500 group-hover:text-blue-400 transition">${idx + 1}</span>
                            <div class="min-w-0 flex-1">
                                <div class="flex items-center gap-2">
                                    <span class="font-semibold text-gray-200 truncate group-hover:text-white transition" title="${escapeHtml(m.match_name)}">${escapeHtml(getOpponentName(m.match_name, player.team))}</span>
                                    ${ratingBadge}
                                </div>
                                <span class="text-[11px] text-emerald-400 block truncate font-medium mt-0.5">${escapeHtml(scoreText)}</span>
                                <span class="text-[10px] text-gray-500 block truncate">${escapeHtml(m.competition || 'Giải đấu')}</span>
                                ${tagPreview}
                            </div>
                        </div>
                        <div class="text-right shrink-0 ml-2">
                            <span class="text-gray-300 font-mono font-medium block text-[11px]">${escapeHtml(m.date_full_vn || m.date_vn)}</span>
                            <span class="text-[10px] text-gray-500 font-mono">Giờ VN</span>
                        </div>
                    </div>
                </div>`;
            }).join('');
        } else {
            modalSchedList.innerHTML = `
                <div class="text-xs text-gray-500 italic py-3 text-center">
                    Chưa có dữ liệu các trận đã đấu trong mùa này.
                </div>`;
        }
    } else {
        const upcoming30d = (player.details && player.details.upcoming_matches_30d) ? player.details.upcoming_matches_30d : [];
        const schedList = (upcoming30d && upcoming30d.length > 0)
            ? upcoming30d
            : ((player.details && player.details.all_upcoming_matches)
                ? player.details.all_upcoming_matches.filter(m => (m.diff_days >= 0 && m.diff_days <= 30))
                : []);
        modalSchedCount.innerText = `${schedList.length} trận`;
        if (schedList.length > 0) {
            modalSchedList.innerHTML = schedList.map((m, idx) => `
                <div class="flex items-center justify-between p-2.5 rounded-lg bg-gray-900/80 border border-gray-800/80 text-xs">
                    <div class="flex items-center gap-2.5 min-w-0 flex-1">
                        <span class="w-5 h-5 rounded-full bg-blue-950 border border-blue-800 text-blue-400 font-mono text-[10px] flex items-center justify-center shrink-0">${idx + 1}</span>
                        <div class="min-w-0 flex-1">
                            <span class="font-semibold text-gray-200 block truncate" title="${escapeHtml(m.match_name)}">${escapeHtml(getOpponentName(m.match_name, player.team))}</span>
                            <span class="text-[10px] text-gray-500 block truncate">${escapeHtml(m.competition || 'Giải đấu')}</span>
                        </div>
                    </div>
                    <div class="text-right shrink-0 ml-3">
                        <span class="text-emerald-400 font-mono font-medium block">${escapeHtml(m.date_full_vn || m.date_vn)}</span>
                        <span class="text-[10px] text-gray-500 font-mono">Giờ VN (UTC+7)</span>
                    </div>
                </div>
            `).join('');
        } else {
            modalSchedList.innerHTML = `
                <div class="text-xs text-gray-500 italic py-2 text-center">
                    Không có lịch thi đấu chính thức trong 30 ngày sắp tới.
                </div>`;
        }
    }
}

function isMatchFinishedOrPlayed(match, player) {
    if (match) {
        if (match.has_played === true) return true;
        if (match.is_past === true) return true;
        if (match.match_state === 'post') return true;
        if (match.diff_days !== undefined && match.diff_days < 0) return true;
        const res = (match.match_result || '').toLowerCase().trim();
        if (res && !res.includes('chưa') && !res.includes('vs') && res !== '-') return true;
        return false;
    }
    if (player) {
        if (player.match_state === 'post') return true;
        if (player.rating && Number(player.rating) > 0) return true;
        const stats = (player.player_stats || '').toLowerCase().trim();
        if (stats && !stats.includes('chưa có thông số') && !stats.includes('sạch lưới') && stats !== '-') return true;
        if (player.details && player.details.match_state === 'post') return true;
        const pRes = (player.match_result || (player.details && player.details.match_result) || '').toLowerCase().trim();
        if (pRes && !pRes.includes('chưa') && !pRes.includes('vs') && pRes !== '-') return true;
    }
    return false;
}

function toggleNewsCategoryFilter(catId) {
    if (catId === 'all') {
        selectedNewsCategories.clear();
    } else {
        if (selectedNewsCategories.has(catId)) {
            selectedNewsCategories.delete(catId);
        } else {
            selectedNewsCategories.add(catId);
        }
        if (selectedNewsCategories.size === 5) {
            selectedNewsCategories.clear();
        }
    }
    renderModalNews();
}

function renderModalNews() {
    const player = window.currentModalPlayer;
    if (!player) return;
    const allNews = Array.isArray(window.currentModalNews)
        ? window.currentModalNews
        : ((player.details && player.details.news) ? player.details.news : []);
    window.currentModalNews = allNews;

    const normalizedNews = allNews.map(n => {
        let t = n.news_type;
        if (t === 'transfer_rumor') t = 'transfer';
        if (!NEWS_CATEGORIES[t]) t = 'side_news';
        return { ...n, type: t };
    });

    const counts = { all: normalizedNews.length, match: 0, transfer: 0, statement: 0, analysis: 0, side_news: 0 };
    normalizedNews.forEach(n => {
        if (counts[n.type] !== undefined) counts[n.type]++;
        else counts.side_news++;
    });

    const isAll = selectedNewsCategories.size === 0;

    const tabsContainer = document.getElementById('modalNewsFilterTabs');
    if (tabsContainer) {
        const catOrder = [
            { id: 'all', label: 'Tất cả', icon: '📑' },
            { id: 'match', label: 'Thi đấu', icon: '⚽' },
            { id: 'transfer', label: 'Chuyển nhượng', icon: '🔄' },
            { id: 'statement', label: 'Phát biểu', icon: '🎙️' },
            { id: 'analysis', label: 'Chuyên môn', icon: '📊' },
            { id: 'side_news', label: 'Bên lề', icon: '📰' }
        ];

        tabsContainer.innerHTML = catOrder.map(c => {
            const count = counts[c.id] || 0;
            const isSelected = (c.id === 'all') ? isAll : selectedNewsCategories.has(c.id);
            const activeClass = isSelected 
                ? 'bg-blue-600 text-white border-blue-400 font-semibold shadow-md ring-2 ring-blue-500/30'
                : 'bg-gray-900/90 hover:bg-gray-800 text-gray-400 hover:text-gray-200 border-gray-800';
            const checkIcon = (!isAll && isSelected) ? '<span class="text-[10px] text-emerald-300 font-bold">✓</span> ' : '';

            return `
                <button type="button" onclick="toggleNewsCategoryFilter('${c.id}')"
                    class="px-3 py-1.5 text-xs rounded-lg border transition duration-150 flex items-center gap-1.5 cursor-pointer active:scale-95 ${activeClass}"
                    title="${c.id === 'all' ? 'Hiển thị tất cả bài báo' : 'Bấm để chọn/bỏ chọn (chọn được nhiều danh mục cùng lúc)'}">
                    <span>${c.icon}</span>
                    <span>${checkIcon}${c.label}</span>
                    <span class="text-[10px] px-1.5 py-0.2 rounded-full font-mono ${isSelected ? 'bg-blue-800 text-white' : 'bg-gray-800 text-gray-400'}">${count}</span>
                </button>
            `;
        }).join('');
    }

    const filteredNews = isAll
        ? normalizedNews
        : normalizedNews.filter(n => selectedNewsCategories.has(n.type));

    // Lưu chính xác danh sách bài báo thực tế hiển thị trên màn hình
    window.currentRenderedModalNews = filteredNews;

    const newsContainer = document.getElementById('modalNewsContainer');
    const newsCount = document.getElementById('modalNewsCount');
    if (newsCount) {
        if (isAll) {
            newsCount.innerText = `${allNews.length} bài báo`;
        } else {
            const names = Array.from(selectedNewsCategories)
                .map(c => NEWS_CATEGORIES[c] ? NEWS_CATEGORIES[c].label : c)
                .join(' + ');
            newsCount.innerText = `${filteredNews.length}/${allNews.length} bài (${names})`;
        }
    }

    if (filteredNews.length > 0) {
        newsContainer.innerHTML = filteredNews.map(n => {
            const regionInfo = REGION_FLAGS[n.region] || { flag: '🌐', label: 'Báo Quốc Tế' };
            const catInfo = NEWS_CATEGORIES[n.type] || NEWS_CATEGORIES.side_news;
            const typeBadge = `<span class="${catInfo.color} border text-[10px] px-2 py-0.5 rounded font-semibold inline-flex items-center gap-1">${catInfo.icon} ${catInfo.label}</span>`;
            const currentUrl = (window.decodedUrlCache && window.decodedUrlCache[n.url] && !window.decodedUrlCache[n.url].includes('news.google.com')) 
                ? window.decodedUrlCache[n.url] 
                : n.url;

            return `
                <a href="${escapeHtml(currentUrl)}" target="_blank" rel="noopener noreferrer" 
                    class="group block p-3.5 rounded-xl bg-gray-950/80 hover:bg-gray-950 border border-gray-800 hover:border-blue-500/60 transition duration-150">
                    <div class="flex items-start gap-3">
                        <span class="text-2xl select-none" title="${regionInfo.label}">${regionInfo.flag}</span>
                        <div class="flex-1 min-w-0">
                            <span class="text-sm font-medium text-blue-400 group-hover:text-blue-300 group-hover:underline line-clamp-2 leading-relaxed">
                                ${escapeHtml(n.title)}
                            </span>
                            <div class="flex items-center gap-2 mt-1.5">
                                <span class="text-[11px] text-gray-400">${regionInfo.label}</span>
                                ${typeBadge}
                            </div>
                        </div>
                        <div class="flex items-center gap-1 shrink-0 mt-0.5">
                            <button type="button" class="p-1 rounded-md text-gray-400 hover:text-white hover:bg-gray-800 transition text-xs" title="Sao chép liên kết bài báo này" onclick="event.preventDefault(); event.stopPropagation(); copySingleNewsLink('${escapeHtml(n.url)}', this);">📋</button>
                            <span class="text-gray-500 group-hover:text-blue-400 text-xs" title="Mở bài báo">↗</span>
                        </div>
                    </div>
                </a>`;
        }).join('');
    } else {
        const emptyMsg = "Không tìm thấy bài báo nào phù hợp thuộc danh mục đã chọn.";
        newsContainer.innerHTML = `
            <div class="p-4 rounded-xl bg-gray-950/50 border border-gray-800 text-center text-gray-500 text-xs italic">
                ${emptyMsg}
            </div>`;
    }
}

window.decodedUrlCache = window.decodedUrlCache || {};
let inFlightDecodePromise = null;

// Bộ lọc tổng quát loại bỏ các link trang Video / Clip / Thư viện ảnh / MXH không phải bài báo văn bản
// (NotebookLM không đọc được video ngoài YouTube và dễ hốt rác sidebar gây lỗi bộ lọc an toàn)
function isNotebookLMCompatibleUrl(url) {
    if (!url || typeof url !== 'string') return false;
    const u = url.trim();
    if (!/^https?:\/\//i.test(u)) return false;
    const low = u.toLowerCase();
    if (low.includes('news.google.com') || low.includes('consent.google.com')) return false;
    try {
        const parsed = new URL(u);
        const host = parsed.hostname.toLowerCase();
        const path = parsed.pathname.toLowerCase();
        // Cho phép YouTube chuẩn (NotebookLM hỗ trợ transcript YouTube)
        if (host.includes('youtube.com') || host.includes('youtu.be')) {
            return !path.startsWith('/shorts/');
        }
        // Chặn MXH dạng video ngắn / bài đăng không có thân bài báo
        const blockedHosts = ['tiktok.com', 'instagram.com', 'facebook.com', 'fb.watch', 'x.com', 'twitter.com', 'threads.net', 'dailymotion.com', 'vimeo.com', 'twitch.tv'];
        if (blockedHosts.some(h => host === h || host.endsWith('.' + h))) return false;
        // Chặn các đường dẫn trang video / clip / phát sóng / thư viện ảnh tổng quát
        if (/\/(video|videos|movie|movies|clip|clips|watch|live|tv|podcast|podcasts|photo|photos|gallery|galleries|shorts)(\/|$)/i.test(path)) {
            return false;
        }
        return true;
    } catch (e) {
        return false;
    }
}

async function copySingleNewsLink(rawUrl, btnElem) {
    if (!rawUrl) return;
    const resolvePromise = (async () => {
        if (window.decodedUrlCache && window.decodedUrlCache[rawUrl] && !window.decodedUrlCache[rawUrl].includes('news.google.com')) {
            return window.decodedUrlCache[rawUrl];
        }
        if (!rawUrl.includes('news.google.com')) {
            return rawUrl;
        }
        if (btnElem) btnElem.innerText = "⏳";
        try {
            const res = await fetch('/api/news/decode-urls', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ urls: [rawUrl] })
            });
            if (res.ok) {
                const data = await res.json();
                if (data && data.decoded_urls && data.decoded_urls[0] && !data.decoded_urls[0].includes('news.google.com')) {
                    const dec = data.decoded_urls[0];
                    window.decodedUrlCache[rawUrl] = dec;
                    document.querySelectorAll(`a[href="${rawUrl}"]`).forEach(a => { a.href = dec; });
                    return dec;
                }
            }
        } catch (e) {
            console.warn("Decode single error", e);
        }
        return rawUrl;
    })();

    let copied = false;
    if (navigator.clipboard && navigator.clipboard.write && typeof ClipboardItem !== 'undefined') {
        try {
            const blobPromise = resolvePromise.then(u => {
                if (!isNotebookLMCompatibleUrl(u)) {
                    throw new Error("UNSUPPORTED_URL");
                }
                return new Blob([u], { type: 'text/plain' });
            });
            await navigator.clipboard.write([
                new ClipboardItem({ 'text/plain': blobPromise })
            ]);
            copied = true;
        } catch (e) {
            if (e && e.message === "UNSUPPORTED_URL") {
                showToast("Link này là trang video/RSS không tương thích với NotebookLM nên đã được chặn.", "warning");
                if (btnElem) btnElem.innerText = "📋";
                return;
            }
        }
    }

    const targetUrl = await resolvePromise;
    if (!isNotebookLMCompatibleUrl(targetUrl)) {
        showToast("Link này là trang video/RSS không tương thích với NotebookLM nên đã được chặn.", "warning");
        if (btnElem) btnElem.innerText = "📋";
        return;
    }

    if (!copied && navigator.clipboard && navigator.clipboard.writeText) {
        try {
            await navigator.clipboard.writeText(targetUrl);
            copied = true;
        } catch (e) {}
    }
    if (!copied) {
        const textarea = document.createElement("textarea");
        textarea.value = targetUrl;
        textarea.style.position = "fixed";
        textarea.style.opacity = "0";
        document.body.appendChild(textarea);
        textarea.focus();
        textarea.select();
        try { copied = document.execCommand("copy"); } catch (e) {}
        document.body.removeChild(textarea);
    }

    if (copied) {
        showToast("Đã sao chép liên kết gốc của bài báo!", "success");
        if (btnElem) {
            btnElem.innerText = "✅";
            setTimeout(() => { btnElem.innerText = "📋"; }, 2000);
        }
    }
}

function triggerNewsUrlsPredecode(newsList) {
    if (!newsList || newsList.length === 0) return;
    const urlsToDecode = newsList
        .map(n => n.url)
        .filter(u => u && u.includes('news.google.com') && (!window.decodedUrlCache[u] || window.decodedUrlCache[u].includes('news.google.com')));

    if (urlsToDecode.length === 0) return;

    inFlightDecodePromise = fetch('/api/news/decode-urls', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ urls: urlsToDecode })
    })
    .then(res => res.ok ? res.json() : null)
    .then(data => {
        if (data && data.decoded_urls) {
            urlsToDecode.forEach((raw, idx) => {
                const dec = data.decoded_urls[idx];
                if (dec && !dec.includes('news.google.com')) {
                    window.decodedUrlCache[raw] = dec;
                    newsList.forEach(n => {
                        if (n && n.url === raw) n.url = dec;
                    });
                    document.querySelectorAll(`a[href="${raw}"]`).forEach(a => {
                        a.href = dec;
                    });
                }
            });
        }
    })
    .catch(err => console.warn("Pre-decode error", err))
    .finally(() => {
        inFlightDecodePromise = null;
    });
}

async function copyLinksToNotebookLM(validUrls, btnId, labelId, iconId, defaultLabel, successMessage) {
    if (!validUrls || validUrls.length === 0) {
        showToast("Không có bài báo nào để sao chép liên kết!", "warning");
        return;
    }

    const copyBtn = document.getElementById(btnId);
    const copyLabel = document.getElementById(labelId);
    const copyIcon = document.getElementById(iconId);

    // Hàm lấy URL đã giải mã (tái sử dụng inFlightDecodePromise nếu có hoặc gọi bổ sung)
    const getFinalUrls = async () => {
        if (inFlightDecodePromise) {
            try { await inFlightDecodePromise; } catch (e) {}
        }
        const missing = validUrls.filter(u => u && u.includes('news.google.com') && (!window.decodedUrlCache[u] || window.decodedUrlCache[u].includes('news.google.com')));
        if (missing.length > 0) {
            try {
                const res = await fetch('/api/news/decode-urls', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ urls: missing })
                });
                if (res.ok) {
                    const data = await res.json();
                    if (data && data.decoded_urls) {
                        missing.forEach((raw, idx) => {
                            const dec = data.decoded_urls[idx];
                            if (dec && !dec.includes('news.google.com')) {
                                window.decodedUrlCache[raw] = dec;
                                document.querySelectorAll(`a[href="${raw}"]`).forEach(a => { a.href = dec; });
                            }
                        });
                    }
                }
            } catch (e) {
                console.warn("Decode request error", e);
            }
        }
        return validUrls.map(u => {
            const dec = window.decodedUrlCache[u];
            return (dec && !dec.includes('news.google.com')) ? dec : u;
        });
    };

    // Kiểm tra xem đã giải mã trước đó xong chưa (fast-path: 0ms)
    const alreadyDecoded = validUrls.every(u => !u.includes('news.google.com') || (window.decodedUrlCache[u] && !window.decodedUrlCache[u].includes('news.google.com')));

    if (!alreadyDecoded) {
        if (copyBtn) copyBtn.disabled = true;
        if (copyIcon) copyIcon.innerText = "⏳";
        if (copyLabel) copyLabel.innerText = "Đang giải mã URL cho NotebookLM...";
    }

    try {
        let textPromise;
        let cleanUrls = [];
        let skippedRssCount = 0;

        if (alreadyDecoded) {
            const rawFinalUrls = validUrls.map(u => {
                const dec = window.decodedUrlCache[u];
                return (dec && !dec.includes('news.google.com')) ? dec : u;
            });
            cleanUrls = Array.from(new Set(rawFinalUrls.filter(u => isNotebookLMCompatibleUrl(u))));
            skippedRssCount = rawFinalUrls.filter(u => u && !isNotebookLMCompatibleUrl(u)).length;
            textPromise = Promise.resolve(cleanUrls.join('\n'));
        } else {
            textPromise = getFinalUrls().then(urls => {
                cleanUrls = Array.from(new Set(urls.filter(u => isNotebookLMCompatibleUrl(u))));
                skippedRssCount = urls.filter(u => u && !isNotebookLMCompatibleUrl(u)).length;
                return cleanUrls.join('\n');
            });
        }

        let copied = false;

        // Trình duyệt hiện đại: truyền Promise<Blob> trực tiếp vào ClipboardItem NGAY LÚC CLICK
        // để giữ nguyên User Gesture token ngay cả khi API decode trên Render mất nhiều giây!
        if (navigator.clipboard && navigator.clipboard.write && typeof ClipboardItem !== 'undefined') {
            try {
                const blobPromise = textPromise.then(text => {
                    if (!text || !text.trim()) {
                        throw new Error("NO_VALID_URLS");
                    }
                    return new Blob([text], { type: 'text/plain' });
                });
                await navigator.clipboard.write([
                    new ClipboardItem({ 'text/plain': blobPromise })
                ]);
                copied = true;
            } catch (e) {
                if (e && e.message === "NO_VALID_URLS") {
                    showToast("Không có liên kết gốc hợp lệ nào để sao chép sang NotebookLM.", "warning");
                    return;
                }
                console.warn("ClipboardItem Promise write failed, trying fallback writeText", e);
            }
        }

        const textToCopy = await textPromise;

        if (!cleanUrls || cleanUrls.length === 0) {
            showToast("Không có liên kết gốc hợp lệ nào để sao chép sang NotebookLM.", "warning");
            return;
        }

        if (!copied) {
            if (navigator.clipboard && navigator.clipboard.writeText) {
                try {
                    await navigator.clipboard.writeText(textToCopy);
                    copied = true;
                } catch (e) {
                    console.warn("clipboard.writeText failed, trying execCommand", e);
                }
            }

            if (!copied) {
                const textarea = document.createElement("textarea");
                textarea.value = textToCopy;
                textarea.style.position = "fixed";
                textarea.style.opacity = "0";
                document.body.appendChild(textarea);
                textarea.focus();
                textarea.select();
                try {
                    copied = document.execCommand("copy");
                } catch (e) {
                    console.error("execCommand error", e);
                }
                document.body.removeChild(textarea);
            }
        }

        if (copied) {
            if (skippedRssCount > 0) {
                showToast(`Đã sao chép ${cleanUrls.length} liên kết gốc cho NotebookLM (${skippedRssCount} bài bị gỡ/không hỗ trợ đã được lọc bỏ)!`, "warning");
            } else {
                showToast(successMessage || `Đã sao chép thành công ${cleanUrls.length} liên kết gốc cho NotebookLM!`, "success");
            }
            if (copyIcon) copyIcon.innerText = "✅";
            if (copyLabel) copyLabel.innerText = "Đã chép link cho NotebookLM!";
            setTimeout(() => {
                if (copyIcon) copyIcon.innerText = "📋";
                if (copyLabel) copyLabel.innerText = defaultLabel;
            }, 2500);
        } else {
            showToast(`Đã giải mã xong ${cleanUrls.length} link! Bấm nút Sao chép thêm 1 lần nữa để copy ngay.`, "info");
        }
    } catch (err) {
        console.error("copyLinksToNotebookLM unexpected error", err);
        showToast("Có lỗi xảy ra khi sao chép liên kết.", "error");
    } finally {
        if (copyBtn) copyBtn.disabled = false;
        if (copyLabel && !copyLabel.innerText.includes("Đã chép")) {
            if (copyIcon) copyIcon.innerText = "📋";
            if (copyLabel) copyLabel.innerText = defaultLabel;
        }
    }
}

async function copyAllNewsLinks() {
    if (!window.currentModalPlayer) return;
    // Lấy chính xác danh sách bài báo đang được hiển thị thực tế trên giao diện Modal
    const newsList = window.currentRenderedModalNews || window.currentModalNews || [];
    const validUrls = newsList.map(n => n.url).filter(Boolean);
    await copyLinksToNotebookLM(
        validUrls,
        'btnCopyNewsLinksBottom',
        'copyBtnLabel',
        'copyIcon',
        'Copy link báo cho NotebookLM',
        `Đã sao chép thành công ${validUrls.length} liên kết bài báo cho NotebookLM!`
    );
}

function closeModal() {
    closeNativeModal(document.getElementById('detailModal'));
}

function handleBackdropClick(event) {
    if (event.target === document.getElementById('detailModal')) closeModal();
}

function openAddPlayerModal() {
    document.getElementById('inputPlayerName').value = '';
    showNativeModal(document.getElementById('addPlayerModal'));
    setTimeout(() => document.getElementById('inputPlayerName').focus(), 100);
}

function closeAddPlayerModal() {
    const modal = document.getElementById('addPlayerModal');
    if (modal) closeNativeModal(modal);
    const input = document.getElementById('inputPlayerName');
    if (input) input.value = '';
    const box = document.getElementById('disambiguationBox');
    if (box) box.classList.add('hidden');
    const inputSection = document.getElementById('inputFormSection');
    if (inputSection) inputSection.classList.remove('hidden');
    const submitBtn = document.getElementById('submitBtn');
    if (submitBtn) {
        submitBtn.classList.remove('hidden');
        submitBtn.disabled = false;
    }
}

function handleAddBackdropClick(event) {
    if (event.target === document.getElementById('addPlayerModal')) closeAddPlayerModal();
}

function setPlayerName(name) {
    document.getElementById('inputPlayerName').value = name;
}

async function deletePlayer(event, playerId, playerName) {
    if (event) event.stopPropagation();
    if (!confirm(`Bạn có chắc chắn muốn xóa "${playerName}" khỏi cơ sở dữ liệu không?`)) {
        return;
    }
    try {
        let url = `/api/players/${playerId}`;
        if (typeof playerId === 'string' && playerId.startsWith('nt_')) {
            const teamDbId = playerId.replace('nt_', '');
            url = `/api/national-teams/${teamDbId}`;
        }
        const res = await fetch(url, { method: 'DELETE' });
        const data = await res.json();
        if (res.ok) {
            showToast(data.message || `Đã xóa "${playerName}" thành công!`, 'success');
            await loadDashboard();
        } else {
            showToast(data.detail || 'Không thể xóa.', 'error');
        }
    } catch (err) {
        showToast("Lỗi khi kết nối để xóa.", 'error');
    }
}

async function syncAllPlayersData() {
    const syncBtn = document.getElementById('syncBtn');
    const syncSpinner = document.getElementById('syncSpinner');
    const syncIcon = document.getElementById('syncIcon');
    
    syncSpinner.classList.remove('hidden');
    syncIcon.classList.add('hidden');
    syncBtn.disabled = true;
    window._fullDashboardRawData = null;
    showToast("Đang đồng bộ lại câu lạc bộ, lịch thi đấu và quét tin tức 24h...", "info");

    try {
        const res = await fetch('/api/players/sync', { method: 'POST' });
        const data = await res.json();
        if (res.ok && data.success) {
            showToast(data.message || "Đã đồng bộ dữ liệu thành công!", "success");
            await loadDashboard(true);
        } else {
            showToast(data.detail || data.message || "Có lỗi khi đồng bộ dữ liệu.", "error");
        }
    } catch (err) {
        showToast("Lỗi kết nối khi đồng bộ dữ liệu.", "error");
    } finally {
        syncSpinner.classList.add('hidden');
        syncIcon.classList.remove('hidden');
        syncBtn.disabled = false;
    }
}

window.addPlayerQueue = [];
window.addPlayerTotal = 0;
window.currentDisambigCandidate = null;
window._currentCandidateList = [];

async function submitAddPlayer(event) {
    if (event) event.preventDefault();
    const rawInput = document.getElementById('inputPlayerName').value.trim();
    if (!rawInput) return;

    const names = rawInput.split(/[\n,;]+/).map(s => s.trim()).filter(Boolean);
    if (names.length === 0) return;

    window.addPlayerQueue = names;
    window.addPlayerTotal = names.length;

    await processNextPlayerInQueue();
}

async function processNextPlayerInQueue() {
    const box = document.getElementById('disambiguationBox');
    const inputSection = document.getElementById('inputFormSection');
    const submitBtn = document.getElementById('submitBtn');
    const spinner = document.getElementById('submitSpinner');
    const btnText = document.getElementById('submitBtnText');

    if (window.addPlayerQueue.length === 0) {
        box.classList.add('hidden');
        inputSection.classList.remove('hidden');
        submitBtn.classList.remove('hidden');
        submitBtn.disabled = false;
        spinner.classList.add('hidden');
        btnText.innerText = "Tìm Kiếm & Thêm";
        closeAddPlayerModal();
        showToast("Đã hoàn tất quy trình thêm cầu thủ!", "success");
        await loadDashboard();
        return;
    }

    const currentQuery = window.addPlayerQueue.shift();
    const currentIdx = window.addPlayerTotal - window.addPlayerQueue.length;
    
    submitBtn.disabled = true;
    spinner.classList.remove('hidden');
    btnText.innerText = `Đang tìm "${currentQuery}" (${currentIdx}/${window.addPlayerTotal})...`;

    try {
        const res = await fetch(`/api/players/candidates?query=${encodeURIComponent(currentQuery)}`);
        const data = await res.json();
        const candidates = data.candidates || [];

        const shouldShowReview = (candidates.length > 1) || (candidates.length === 1 && window.addPlayerTotal === 1);
        if (shouldShowReview && candidates.length >= 1) {
            box.classList.remove('hidden');
            inputSection.classList.add('hidden');
            submitBtn.classList.add('hidden');

            document.getElementById('disambigQueryName').innerText = currentQuery;
            document.getElementById('disambigProgressBadge').innerText = `${currentIdx}/${window.addPlayerTotal}`;
            
            window.currentDisambigCandidate = candidates[0];
            window._currentCandidateList = candidates;

            const listEl = document.getElementById('disambigList');
            listEl.innerHTML = candidates.map((c, i) => `
                <div class="p-3 bg-gray-900 border border-gray-800 hover:border-blue-500/80 rounded-xl flex items-center justify-between gap-3 transition">
                    <div class="min-w-0 flex-1">
                        <div class="flex items-center gap-2 flex-wrap">
                            <span class="font-bold text-white text-sm truncate">${escapeHtml(c.name)}</span>
                            <input type="text" list="knownSportsDatalist" id="candSportInput_${i}" value="${escapeHtml(c.sport || 'Môn khác')}"
                                onchange="if(window._currentCandidateList && window._currentCandidateList[${i}]) window._currentCandidateList[${i}].sport = this.value.trim() || 'Môn khác';"
                                oninput="if(window._currentCandidateList && window._currentCandidateList[${i}]) window._currentCandidateList[${i}].sport = this.value.trim() || 'Môn khác';"
                                title="Bấm để sửa hoặc nhập tên môn thể thao bất kỳ"
                                class="text-xs bg-blue-950 text-blue-300 border border-blue-800/60 focus:border-blue-400 focus:outline-none px-2 py-0.5 rounded font-medium w-32" />
                            <span class="text-xs bg-gray-800 text-gray-300 px-1.5 py-0.5 rounded">${escapeHtml(c.country_flag || '🌐')} ${escapeHtml(c.country)}</span>
                            ${(c.gender === 'Women' || (c.team && c.team.includes('(Nữ)'))) ? '<span class="text-xs bg-pink-950/80 text-pink-300 border border-pink-700/60 px-1.5 py-0.5 rounded font-semibold">🌸 Nữ</span>' : ''}
                        </div>
                        <div class="text-xs text-gray-400 mt-1 flex items-center gap-2 flex-wrap">
                            <span>CLB: <b class="text-emerald-400 font-semibold" id="candTeamDisplay_${i}">${escapeHtml(c.team || 'Tự do')}</b></span>
                            <span id="candLeagueBadge_${i}" class="${c.team_league ? 'bg-blue-950/70 text-blue-300 border border-blue-800/50 px-2 py-0.5 rounded text-[11px]' : 'hidden'}">
                                🏆 ${escapeHtml(c.team_league || '')}
                            </span>
                            <button type="button" onclick="openTeamSelectForCandidate(${i})" 
                                class="text-[11px] text-blue-400 hover:text-blue-300 hover:underline cursor-pointer flex items-center gap-1 bg-gray-800/80 px-2 py-0.5 rounded border border-gray-700 transition">
                                <span>🔍</span> Đổi CLB / Giải đấu
                            </button>
                        </div>
                    </div>
                    <button type="button" onclick="confirmSelectCandidate(${i})" 
                        class="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg shrink-0 transition shadow-sm active:scale-95 cursor-pointer">
                        ${candidates.length === 1 ? 'Xác nhận thêm VĐV' : 'Chọn VĐV này'}
                    </button>
                </div>
            `).join('');
        } else if (candidates.length >= 1) {
            await addConfirmedCandidate(candidates[0]);
            await processNextPlayerInQueue();
        } else {
            await fallbackAddPlayer(currentQuery);
            await processNextPlayerInQueue();
        }
    } catch (err) {
        console.error("Error searching candidate:", err);
        await fallbackAddPlayer(currentQuery);
        await processNextPlayerInQueue();
    }
}

async function confirmSelectCandidate(index) {
    if (window._currentCandidateList && window._currentCandidateList[index]) {
        const candidate = window._currentCandidateList[index];
        
        // Đóng ngay modal nếu đây là cầu thủ duy nhất/cuối cùng trong hàng đợi để người dùng không phải tự đóng
        const isLastInQueue = (window.addPlayerQueue.length === 0);
        if (isLastInQueue) {
            closeAddPlayerModal();
        } else {
            const box = document.getElementById('disambiguationBox');
            const inputSection = document.getElementById('inputFormSection');
            const submitBtn = document.getElementById('submitBtn');
            if (box) box.classList.add('hidden');
            if (inputSection) inputSection.classList.remove('hidden');
            if (submitBtn) submitBtn.classList.remove('hidden');
        }

        try {
            await addConfirmedCandidate(candidate);
        } catch (err) {
            console.error("Error adding confirmed candidate:", err);
        }

        await processNextPlayerInQueue();
    }
}

async function addConfirmedCandidate(cand) {
    showToast(`Đang thêm ${cand.name} và cập nhật lịch đấu...`, 'info');
    try {
        const res = await fetch('/api/players/add-confirmed', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                name: cand.name,
                team: cand.team || 'Tự do',
                sport: cand.sport || 'Môn khác',
                country: cand.country || 'Quốc tế',
                aliases: cand.aliases || cand.name,
                league: cand.team_league || '',
                espn_team_id: cand.espn_team_id || '',
                espn_league_slug: cand.espn_league_slug || '',
                gender: cand.gender || (cand.team && cand.team.includes('(Nữ)') ? 'Women' : 'Men')
            })
        });
        const data = await res.json();
        if (res.ok) {
            showToast(data.message || `Đã thêm ${cand.name} thành công!`, 'success');
        } else {
            showToast(data.detail || `Không thể thêm ${cand.name}`, 'error');
        }
    } catch (e) {
        showToast(`Lỗi kết nối khi thêm ${cand.name}`, 'error');
    }
}

async function fallbackAddPlayer(playerName) {
    showToast(`Đang quét dữ liệu cho "${playerName}"...`, 'info');
    try {
        const res = await fetch('/api/players/add', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ player_name: playerName })
        });
        const data = await res.json();
        if (res.ok) {
            showToast(data.message || `Đã thêm thành công!`, 'success');
        } else {
            showToast(data.detail || `Không tìm thấy thông tin cho "${playerName}".`, 'error');
        }
    } catch (err) {
        showToast(`Lỗi kết nối khi thêm "${playerName}".`, 'error');
    }
}

function skipCandidateItem() {
    const box = document.getElementById('disambiguationBox');
    const inputSection = document.getElementById('inputFormSection');
    const submitBtn = document.getElementById('submitBtn');
    if (box) box.classList.add('hidden');
    if (inputSection) inputSection.classList.remove('hidden');
    if (submitBtn) submitBtn.classList.remove('hidden');
    if (window.addPlayerQueue.length === 0) {
        closeAddPlayerModal();
    }
    processNextPlayerInQueue();
}

function promptCustomTeam() {
    if (!window.currentDisambigCandidate) return;
    openTeamSelectForCandidate(0);
}

// ==========================================
// HỘP LỰA CHỌN CLB & GIẢI ĐẤU (TEAM DISAMBIGUATION)
// ==========================================
window.currentTeamSelectTarget = null; // { type: 'candidate', index: i } or { type: 'player', playerId: id }
window._teamOptionsCache = {};
window._currentTeamOptions = [];
window._currentTeamSportFilter = '';
let teamSearchDebounceTimer = null;

function getSportIcon(sportName) {
    const s = (sportName || '').toLowerCase();
    if (s.includes('bóng đá') || s.includes('soccer') || s.includes('football')) return '⚽';
    if (s.includes('bóng chày') || s.includes('baseball')) return '⚾';
    if (s.includes('bóng rổ') || s.includes('basketball')) return '🏀';
    if (s.includes('bóng chuyền') || s.includes('volleyball')) return '🏐';
    if (s.includes('cầu lông') || s.includes('badminton')) return '🏸';
    if (s.includes('bóng bàn') || s.includes('table tennis') || s.includes('ping pong')) return '🏓';
    if (s.includes('quần vợt') || s.includes('tennis')) return '🎾';
    if (s.includes('golf')) return '⛳';
    if (s.includes('bơi') || s.includes('swim')) return '🏊';
    if (s.includes('điền kinh') || s.includes('athletic')) return '🏃';
    if (s.includes('đua xe') || s.includes('f1') || s.includes('racing')) return '🏎️';
    if (s.includes('mma') || s.includes('ufc') || s.includes('quyền anh') || s.includes('boxing')) return '🥊';
    if (s.includes('khúc côn cầu') || s.includes('hockey')) return '🏒';
    if (s.includes('esport')) return '🎮';
    return '🏅';
}

function syncSportsDatalist(dbSports) {
    const dl = document.getElementById('knownSportsDatalist');
    if (!dl) return;
    const base = [
        'Bóng đá', 'Bóng chày', 'Bóng rổ', 'Bóng chuyền', 'Cầu lông', 'Bóng bàn',
        'Quần vợt', 'Golf', 'Bơi lội', 'Điền kinh', 'Đua xe F1', 'MMA / UFC',
        'Quyền anh', 'Khúc côn cầu', 'Trượt băng nghệ thuật', 'Thể dục dụng cụ', 'Esports'
    ];
    const merged = [...base];
    (dbSports || []).forEach(s => {
        if (s && !merged.some(x => x.toLowerCase() === s.toLowerCase())) merged.push(s);
    });
    dl.innerHTML = merged.map(s => `<option value="${escapeHtml(s)}"></option>`).join('');
}

function renderDynamicTeamSportPills() {
    const container = document.getElementById('teamSportFilterPills');
    if (!container) return;
    const sportsSet = new Set(window._knownSportsList || ['Bóng đá', 'Bóng chày', 'Bóng rổ', 'Bóng chuyền']);
    (window._currentTeamOptions || []).forEach(t => { if (t.sport) sportsSet.add(t.sport); });
    if (window._currentTeamSportFilter) sportsSet.add(window._currentTeamSportFilter);

    let html = `<button type="button" onclick="filterTeamOptionsBySport('')" class="team-filter-pill px-2.5 py-1 rounded-lg bg-gray-800 text-gray-300 hover:bg-gray-700 shrink-0 cursor-pointer" data-sport="">Tất cả môn</button>`;
    sportsSet.forEach(sp => {
        html += `<button type="button" onclick="filterTeamOptionsBySport('${escapeHtml(sp)}')" class="team-filter-pill px-2.5 py-1 rounded-lg bg-gray-800 text-gray-300 hover:bg-gray-700 shrink-0 cursor-pointer" data-sport="${escapeHtml(sp)}">${getSportIcon(sp)} ${escapeHtml(sp)}</button>`;
    });
    container.innerHTML = html;
    updateTeamFilterPillUI();
}

function openTeamSelectForCandidate(index) {
    if (!window._currentCandidateList || !window._currentCandidateList[index]) return;
    const cand = window._currentCandidateList[index];
    window.currentTeamSelectTarget = { type: 'candidate', index: index };
    
    const teamInput = document.getElementById('teamSearchInput');
    teamInput.value = (cand.team && cand.team !== 'Tự do') ? cand.team : cand.name;
    window._currentTeamSportFilter = cand.sport || '';
    
    document.getElementById('manualTeamName').value = cand.team || '';
    const manualSp = document.getElementById('manualSportName');
    if (manualSp) manualSp.value = cand.sport || '';
    document.getElementById('manualLeagueName').value = cand.team_league || '';
    
    showNativeModal(document.getElementById('teamSelectModal'));
    renderDynamicTeamSportPills();
    fetchAndRenderTeamOptions(teamInput.value, window._currentTeamSportFilter);
}

function openTeamSelectFromDetail() {
    if (!window.currentModalPlayer) return;
    const player = window.currentModalPlayer;
    window.currentTeamSelectTarget = { type: 'player', playerId: player.id };
    
    const teamInput = document.getElementById('teamSearchInput');
    teamInput.value = (player.team && player.team !== 'Tự do') ? player.team : '';
    window._currentTeamSportFilter = player.sport || '';
    
    document.getElementById('manualTeamName').value = player.team || '';
    const manualSp = document.getElementById('manualSportName');
    if (manualSp) manualSp.value = player.sport || '';
    document.getElementById('manualLeagueName').value = player.competition || '';
    
    showNativeModal(document.getElementById('teamSelectModal'));
    renderDynamicTeamSportPills();
    fetchAndRenderTeamOptions(teamInput.value, window._currentTeamSportFilter);
}

function closeTeamSelectModal() {
    closeNativeModal(document.getElementById('teamSelectModal'));
    window.currentTeamSelectTarget = null;
}

function handleTeamBackdropClick(event) {
    if (event.target === document.getElementById('teamSelectModal')) {
        closeTeamSelectModal();
    }
}

function updateTeamFilterPillUI() {
    document.querySelectorAll('#teamSportFilterPills .team-filter-pill').forEach(btn => {
        const s = btn.getAttribute('data-sport') || '';
        if (s.toLowerCase() === (window._currentTeamSportFilter || '').toLowerCase()) {
            btn.className = "team-filter-pill px-2.5 py-1 rounded-lg bg-blue-600 text-white font-medium shrink-0 cursor-pointer";
        } else {
            btn.className = "team-filter-pill px-2.5 py-1 rounded-lg bg-gray-800 text-gray-300 hover:bg-gray-700 shrink-0 cursor-pointer";
        }
    });
}

function filterTeamOptionsBySport(sport) {
    window._currentTeamSportFilter = sport;
    updateTeamFilterPillUI();
    renderTeamOptionsList();
}

function onSearchTeamInput(val) {
    if (teamSearchDebounceTimer) clearTimeout(teamSearchDebounceTimer);
    teamSearchDebounceTimer = setTimeout(() => {
        fetchAndRenderTeamOptions(val, window._currentTeamSportFilter);
    }, 300);
}

async function fetchAndRenderTeamOptions(query, sport) {
    const q = (query || "").trim();
    const listEl = document.getElementById('teamOptionsList');
    const loadingEl = document.getElementById('teamOptionsLoading');

    if (!q || q.length < 2) {
        listEl.innerHTML = `
            <div class="py-8 text-center text-xs text-gray-500">
                Nhập tên CLB vào ô tìm kiếm ở trên để tra cứu danh sách đội...
            </div>
        `;
        return;
    }
    
    loadingEl.classList.remove('hidden');
    listEl.classList.add('hidden');
    
    try {
        const cacheKey = `${q.toLowerCase()}`;
        let teams = window._teamOptionsCache[cacheKey];
        if (!teams) {
            const res = await fetch(`/api/players/team-options?query=${encodeURIComponent(q)}`);
            const data = await res.json();
            teams = data.teams || [];
            window._teamOptionsCache[cacheKey] = teams;
        }
        window._currentTeamOptions = teams;
        renderDynamicTeamSportPills();
        renderTeamOptionsList();
    } catch (err) {
        console.error("Error fetching team options:", err);
        listEl.innerHTML = `<div class="py-6 text-center text-xs text-red-400">Lỗi khi tải danh sách đội. Vui lòng thử lại.</div>`;
    } finally {
        loadingEl.classList.add('hidden');
        listEl.classList.remove('hidden');
    }
}

function renderTeamOptionsList() {
    const listEl = document.getElementById('teamOptionsList');
    let teams = window._currentTeamOptions || [];
    if (window._currentTeamSportFilter) {
        teams = teams.filter(t => t.sport.toLowerCase() === window._currentTeamSportFilter.toLowerCase());
    }
    
    if (teams.length === 0) {
        listEl.innerHTML = `
            <div class="py-8 text-center text-xs text-gray-400">
                Không tìm thấy đội nào phù hợp. Bạn có thể tự nhập ở phần "Tự nhập CLB thủ công" bên dưới.
            </div>
        `;
        return;
    }
    
    listEl.innerHTML = teams.map((t, idx) => {
        const sportBadgeClass = t.sport === 'Bóng đá' ? 'bg-blue-950 text-blue-300 border-blue-800/60' :
                               (t.sport === 'Bóng chày' ? 'bg-amber-950 text-amber-300 border-amber-800/60' :
                               (t.sport === 'Bóng rổ' ? 'bg-orange-950 text-orange-300 border-orange-800/60' : 'bg-gray-800 text-gray-300 border-gray-700'));
        const genderBadgeClass = t.gender === 'Nữ' ? 'bg-pink-950 text-pink-300 border-pink-800/60' : 'bg-gray-800 text-gray-400 border-gray-700';
        
        return `
            <div class="p-3 bg-gray-950 border border-gray-800 hover:border-blue-500/80 rounded-xl flex items-center justify-between gap-3 transition">
                <div class="min-w-0 flex-1">
                    <div class="flex items-center gap-2 flex-wrap">
                        <span class="font-bold text-white text-sm truncate">${escapeHtml(t.name)}</span>
                        <span class="text-[10px] ${sportBadgeClass} border px-2 py-0.5 rounded font-medium">${escapeHtml(t.sport)}</span>
                        <span class="text-[10px] ${genderBadgeClass} border px-1.5 py-0.5 rounded">${escapeHtml(t.gender)}</span>
                    </div>
                    <div class="text-xs text-gray-400 mt-1 flex items-center gap-2 flex-wrap">
                        <span class="text-emerald-400 font-medium">🏆 ${escapeHtml(t.league || 'Giải đấu')}</span>
                        ${t.subtitle && t.subtitle !== t.league ? `<span class="text-gray-500 text-[11px]">• ${escapeHtml(t.subtitle)}</span>` : ''}
                    </div>
                </div>
                <button type="button" onclick="chooseTeamOption(${idx})" 
                    class="px-3 py-1.5 bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold rounded-lg shrink-0 transition shadow-sm active:scale-95 cursor-pointer">
                    Chọn đội này
                </button>
            </div>
        `;
    }).join('');
}

async function chooseTeamOption(teamIdx) {
    let teams = window._currentTeamOptions || [];
    if (window._currentTeamSportFilter) {
        teams = teams.filter(t => t.sport.toLowerCase() === window._currentTeamSportFilter.toLowerCase());
    }
    const teamObj = teams[teamIdx];
    if (!teamObj || !window.currentTeamSelectTarget) return;

    const target = window.currentTeamSelectTarget;
    if (target.type === 'candidate') {
        const cand = window._currentCandidateList[target.index];
        if (cand) {
            cand.team = teamObj.name;
            cand.sport = teamObj.sport;
            cand.team_league = teamObj.league;
            cand.espn_team_id = teamObj.team_id;
            cand.espn_league_slug = teamObj.league_slug;

            const nameEl = document.getElementById(`candTeamDisplay_${target.index}`);
            if (nameEl) nameEl.innerText = teamObj.name;

            const spInput = document.getElementById(`candSportInput_${target.index}`);
            if (spInput) spInput.value = teamObj.sport || spInput.value;

            const leagueEl = document.getElementById(`candLeagueBadge_${target.index}`);
            if (leagueEl) {
                leagueEl.innerText = `🏆 ${teamObj.league}`;
                leagueEl.classList.remove('hidden');
            }
            showToast(`Đã chọn: ${teamObj.name} (${teamObj.league})`, 'success');
        }
        closeTeamSelectModal();
    } else if (target.type === 'player') {
        showToast(`Đang chuyển CLB sang "${teamObj.name}" và cập nhật lịch đấu...`, 'info');
        try {
            const res = await fetch(`/api/players/${target.playerId}/change-team`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    team: teamObj.name,
                    sport: teamObj.sport,
                    league: teamObj.league,
                    espn_team_id: teamObj.team_id,
                    espn_league_slug: teamObj.league_slug
                })
            });
            const data = await res.json();
            if (res.ok && data.success) {
                showToast(data.message || `Đã chuyển CLB thành công!`, 'success');
                closeTeamSelectModal();
                closeModal();
                await loadDashboard(true);
            } else {
                showToast(data.detail || data.message || `Không thể chuyển CLB`, 'error');
            }
        } catch (err) {
            showToast(`Lỗi kết nối khi chuyển CLB`, 'error');
        }
    }
}

async function applyManualTeam() {
    const customTeam = document.getElementById('manualTeamName').value.trim();
    const customSportEl = document.getElementById('manualSportName');
    const customSport = customSportEl ? customSportEl.value.trim() : '';
    const customLeague = document.getElementById('manualLeagueName').value.trim();
    if (!customTeam) {
        showToast("Vui lòng nhập tên CLB", "warning");
        return;
    }
    
    if (!window.currentTeamSelectTarget) return;
    const target = window.currentTeamSelectTarget;

    if (target.type === 'candidate') {
        const cand = window._currentCandidateList[target.index];
        if (cand) {
            cand.team = customTeam;
            if (customSport) cand.sport = customSport;
            if (customLeague) cand.team_league = customLeague;

            const nameEl = document.getElementById(`candTeamDisplay_${target.index}`);
            if (nameEl) nameEl.innerText = customTeam;

            const spInput = document.getElementById(`candSportInput_${target.index}`);
            if (spInput && customSport) spInput.value = customSport;

            const leagueEl = document.getElementById(`candLeagueBadge_${target.index}`);
            if (leagueEl && customLeague) {
                leagueEl.innerText = `🏆 ${customLeague}`;
                leagueEl.classList.remove('hidden');
            }
            showToast(`Đã áp dụng CLB: ${customTeam}`, 'success');
        }
        closeTeamSelectModal();
    } else if (target.type === 'player') {
        showToast(`Đang cập nhật CLB cho cầu thủ...`, 'info');
        try {
            const payload = {
                team: customTeam,
                league: customLeague
            };
            if (customSport) payload.sport = customSport;
            const res = await fetch(`/api/players/${target.playerId}/change-team`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (res.ok && data.success) {
                showToast(data.message || "Đã cập nhật CLB thành công!", "success");
                closeTeamSelectModal();
                closeModal();
                await loadDashboard(true);
            } else {
                showToast(data.detail || "Không thể cập nhật CLB", "error");
            }
        } catch (err) {
            showToast("Lỗi kết nối khi cập nhật CLB", "error");
        }
    }
}

function showToast(msg, type = 'success') {
    const toast = document.getElementById('toastAlert');
    const toastMsg = document.getElementById('toastMsg');
    toastMsg.innerText = msg;
    if (type === 'success') {
        toast.className = "mb-4 p-3.5 rounded-lg text-sm flex items-center justify-between transition-all bg-emerald-950/80 border border-emerald-800 text-emerald-200";
    } else {
        toast.className = "mb-4 p-3.5 rounded-lg text-sm flex items-center justify-between transition-all bg-red-950/80 border border-red-800 text-red-200";
    }
    toast.classList.remove('hidden');
    setTimeout(() => hideToast(), 5000);
}

function hideToast() {
    document.getElementById('toastAlert').classList.add('hidden');
}

document.addEventListener('keydown', function(event) {
    if (event.key === 'Escape') {
        closeModal();
        closeAddPlayerModal();
    }
});

function escapeHtml(str) {
    if (!str) return '';
    return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

async function initApp() {
    // 1. Render immediately from cached database so UI appears with zero delay
    await loadDashboard(true);

    // 2. Automatically sync in background on initial page load / visit if more than 5 minutes since last sync
    const lastSync = localStorage.getItem('last_auto_sync_ts');
    const now = Date.now();
    const shouldSync = !lastSync || (now - parseInt(lastSync, 10)) > 5 * 60 * 1000;

    if (shouldSync) {
        setTimeout(async () => {
            console.log('[Auto-Sync] Tự động cập nhật kết quả và tin tức realtime...');
            const syncSpinner = document.getElementById('syncSpinner');
            const syncIcon = document.getElementById('syncIcon');
            if (syncSpinner && syncIcon) {
                syncSpinner.classList.remove('hidden');
                syncIcon.classList.add('hidden');
            }

            try {
                const res = await fetch('/api/players/sync', { method: 'POST' });
                if (res.ok) {
                    localStorage.setItem('last_auto_sync_ts', Date.now().toString());
                    await loadDashboard(false);
                }
            } catch (e) {
                console.warn('[Auto-Sync Error]', e);
            } finally {
                if (syncSpinner && syncIcon) {
                    syncSpinner.classList.add('hidden');
                    syncIcon.classList.remove('hidden');
                }
            }
        }, 3000);
    }
}

window.onload = initApp;

// ==========================================
// THÊM THEO DÕI: VẬN ĐỘNG VIÊN & ĐỘI TUYỂN / ĐỘI TRẺ
// ==========================================
function openAddModal() {
    const modal = document.getElementById('addPlayerModal');
    if (!modal) return;
    showNativeModal(modal);
    switchAddModalTab('player');
    const input = document.getElementById('inputPlayerName');
    if (input) {
        input.value = '';
        setTimeout(() => input.focus(), 100);
    }
}

function openAddPlayerModal() {
    openAddModal();
}

function switchAddModalTab(tab) {
    const playerTabBtn = document.getElementById('modalTabPlayerBtn');
    const nationalTabBtn = document.getElementById('modalTabNationalBtn');
    const playerSec = document.getElementById('addPlayerTabSection');
    const nationalSec = document.getElementById('addNationalTabSection');

    if (tab === 'player') {
        if (playerTabBtn) playerTabBtn.className = "px-3.5 py-1.5 rounded-lg text-xs font-bold transition bg-blue-600 text-white shadow-sm";
        if (nationalTabBtn) nationalTabBtn.className = "px-3.5 py-1.5 rounded-lg text-xs font-semibold transition text-gray-400 hover:text-gray-200";
        if (playerSec) playerSec.classList.remove('hidden');
        if (nationalSec) nationalSec.classList.add('hidden');
    } else {
        if (nationalTabBtn) nationalTabBtn.className = "px-3.5 py-1.5 rounded-lg text-xs font-bold transition bg-blue-600 text-white shadow-sm";
        if (playerTabBtn) playerTabBtn.className = "px-3.5 py-1.5 rounded-lg text-xs font-semibold transition text-gray-400 hover:text-gray-200";
        if (nationalSec) nationalSec.classList.remove('hidden');
        if (playerSec) playerSec.classList.add('hidden');
        loadNationalCatalog();
    }
}

window.nationalCatalogData = [];

async function loadNationalCatalog() {
    const container = document.getElementById('nationalCatalogList');
    if (!container) return;
    container.innerHTML = `<div class="py-8 text-center text-xs text-gray-400"><span class="animate-spin inline-block mr-2 text-base">🔄</span>Đang tải danh mục đội tuyển chính thức...</div>`;
    try {
        const res = await fetch('/api/national-teams/catalog');
        if (!res.ok) throw new Error('Không thể tải catalog');
        window.nationalCatalogData = await res.json();
        renderNationalCatalog(window.nationalCatalogData);
    } catch (err) {
        container.innerHTML = `<div class="py-6 text-center text-xs text-rose-400">Không thể tải danh mục. Vui lòng thử lại.</div>`;
    }
}

function renderNationalCatalog(list) {
    const container = document.getElementById('nationalCatalogList');
    const countBadge = document.getElementById('catalogCountBadge');
    if (countBadge) countBadge.innerText = `${list ? list.length : 0} đội`;
    if (!container) return;

    if (!list || list.length === 0) {
        const inputElem = document.getElementById('nationalSearchInput');
        const currentQ = (inputElem ? inputElem.value : '').trim();
        container.innerHTML = `
            <div class="py-6 px-4 text-center text-xs text-gray-400 bg-gray-950/70 rounded-xl border border-gray-800">
                <p class="text-gray-300 font-semibold mb-1">Không tìm thấy đội tuyển nào khớp với "${escapeHtml(currentQ)}".</p>
                <p class="text-[11px] text-gray-400 mb-3">Bạn có thể tự thêm nhanh đội tuyển hoặc đội trẻ này vào hệ thống:</p>
                <button type="button" onclick="openCustomNtFormWithName('${escapeHtml(currentQ)}')"
                    class="px-3.5 py-1.5 text-xs font-bold rounded-lg bg-blue-600 hover:bg-blue-500 text-white shadow-md transition inline-flex items-center gap-1 active:scale-95 cursor-pointer">
                    <span>✨</span> Tự thêm ngay "${escapeHtml(currentQ)}"
                </button>
            </div>
        `;
        return;
    }

    container.innerHTML = list.map(item => {
        const isAdded = item.is_added;
        const tierBadge = item.tier === 'Senior' ? 'ĐTQG' : item.tier;
        return `
            <div class="flex items-center justify-between p-3 rounded-xl bg-gray-950/80 border border-gray-800 hover:border-gray-700 transition">
                <div class="flex items-center gap-2.5 min-w-0 flex-1">
                    <span class="text-xl shrink-0">${item.flag || '🌐'}</span>
                    <div class="min-w-0 flex-1">
                        <div class="flex items-center gap-1.5 flex-wrap">
                            <span class="font-bold text-xs text-white truncate">${escapeHtml(item.name)}</span>
                            <span class="text-[10px] px-1.5 py-0.5 rounded font-bold bg-amber-950/80 text-amber-300 border border-amber-800">${escapeHtml(tierBadge)}</span>
                        </div>
                        <div class="text-[11px] text-gray-400 mt-0.5 truncate">
                            <span>${escapeHtml(item.sport)}</span> • <span>${escapeHtml(item.country)}</span> ${item.nickname ? `• <span class="text-blue-400 font-semibold">${escapeHtml(item.nickname)}</span>` : ''}
                        </div>
                    </div>
                </div>
                <div class="shrink-0 ml-3">
                    ${isAdded ? `
                        <span class="px-2.5 py-1 text-xs font-semibold rounded-lg bg-emerald-950/80 text-emerald-400 border border-emerald-800/80 flex items-center gap-1">
                            <span>✓</span> Đang theo dõi
                        </span>
                    ` : `
                        <button onclick="addTeamFromCatalog('${escapeHtml(item.id_code)}', this)"
                            class="px-3 py-1.5 text-xs font-semibold rounded-lg bg-blue-600 hover:bg-blue-500 text-white shadow-sm flex items-center gap-1 transition active:scale-95 cursor-pointer">
                            <span>➕</span> Thêm
                        </button>
                    `}
                </div>
            </div>
        `;
    }).join('');
}

function toggleCustomNationalTeamForm(forceState) {
    const form = document.getElementById('customNationalTeamForm');
    const btn = document.getElementById('toggleCustomNtBtn');
    if (!form) return;
    const isHidden = form.classList.contains('hidden');
    const shouldShow = (forceState !== undefined) ? forceState : isHidden;
    if (shouldShow) {
        form.classList.remove('hidden');
        if (btn) btn.innerText = '✕ Đóng form';
        const nameInput = document.getElementById('customNtName');
        if (nameInput) nameInput.focus();
    } else {
        form.classList.add('hidden');
        if (btn) btn.innerText = '+ Nhập mới';
    }
}

function openCustomNtFormWithName(name) {
    toggleCustomNationalTeamForm(true);
    const nameInput = document.getElementById('customNtName');
    if (nameInput && name) {
        nameInput.value = name;
        const nLower = name.toLowerCase();

        // Auto-detect tier
        const tierSelect = document.getElementById('customNtTier');
        if (tierSelect) {
            for (const opt of tierSelect.options) {
                if (opt.value !== 'Senior' && nLower.includes(opt.value.toLowerCase())) {
                    tierSelect.value = opt.value;
                    break;
                }
            }
        }

        // Auto-detect country
        const countrySelect = document.getElementById('customNtCountry');
        if (countrySelect) {
            if (nLower.includes('nhật') || nLower.includes('japan')) countrySelect.value = 'Nhật Bản';
            else if (nLower.includes('hàn') || nLower.includes('korea')) countrySelect.value = 'Hàn Quốc';
            else if (nLower.includes('việt nam')) countrySelect.value = 'Việt Nam';
        }

        // Auto-detect gender
        const genderSelect = document.getElementById('customNtGender');
        if (genderSelect) {
            if (nLower.includes('nữ') || nLower.includes('women')) genderSelect.value = 'Women';
            else genderSelect.value = 'Men';
        }

        // Auto-detect sport (only prefill if recognizable; custom sport stays editable)
        const sportSelect = document.getElementById('customNtSport');
        if (sportSelect) {
            if (nLower.includes('bóng chày') || nLower.includes('baseball')) sportSelect.value = 'Bóng chày';
            else if (nLower.includes('bóng rổ') || nLower.includes('basketball')) sportSelect.value = 'Bóng rổ';
            else if (nLower.includes('bóng chuyền') || nLower.includes('volleyball')) sportSelect.value = 'Bóng chuyền';
            else if (nLower.includes('bóng bàn') || nLower.includes('table tennis')) sportSelect.value = 'Bóng bàn';
            else if (nLower.includes('cầu lông') || nLower.includes('badminton')) sportSelect.value = 'Cầu lông';
            else if (nLower.includes('quần vợt') || nLower.includes('tennis')) sportSelect.value = 'Quần vợt';
            else if (nLower.includes('bơi') || nLower.includes('swim')) sportSelect.value = 'Bơi lội';
            else if (nLower.includes('bóng đá') || nLower.includes('soccer') || nLower.includes('football')) sportSelect.value = 'Bóng đá';
        }

        nameInput.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }
}

async function submitCustomNationalTeam(event) {
    if (event) event.preventDefault();
    const nameInput = document.getElementById('customNtName');
    const sportSelect = document.getElementById('customNtSport');
    const countrySelect = document.getElementById('customNtCountry');
    const tierSelect = document.getElementById('customNtTier');
    const genderSelect = document.getElementById('customNtGender');
    const submitBtn = document.getElementById('customNtSubmitBtn');

    const name = (nameInput?.value || '').trim();
    if (!name) {
        showToast('Vui lòng nhập tên đội tuyển / đội trẻ', 'error');
        return;
    }

    const payload = {
        name: name,
        short_name: name,
        sport: sportSelect ? sportSelect.value : 'Bóng đá',
        country: countrySelect ? countrySelect.value : 'Nhật Bản',
        tier: tierSelect ? tierSelect.value : 'Senior',
        gender: genderSelect ? genderSelect.value : 'Men',
        flag: countrySelect?.value === 'Nhật Bản' ? '🇯🇵' : (countrySelect?.value === 'Hàn Quốc' ? '🇰🇷' : (countrySelect?.value === 'Việt Nam' ? '🇻🇳' : '🌐'))
    };

    if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.innerHTML = `<span class="animate-spin text-xs">🔄</span> Đang lưu...`;
    }

    try {
        const res = await fetch('/api/national-teams', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (res.ok && data.success) {
            showToast(`Đã thêm đội tuyển "${data.name}" thành công!`, 'success');
            toggleCustomNationalTeamForm(false);
            closeAddPlayerModal();
            await loadDashboard(false);
            await loadNationalCatalog();
        } else {
            showToast(data.detail || 'Lỗi khi thêm đội tuyển', 'error');
        }
    } catch (err) {
        showToast('Không thể kết nối đến máy chủ', 'error');
    } finally {
        if (submitBtn) {
            submitBtn.disabled = false;
            submitBtn.innerHTML = `<span>➕</span> Thêm Đội Này`;
        }
    }
}

function onSearchNationalCatalog(query) {
    if (!window.nationalCatalogData) return;
    const q = (query || '').trim().toLowerCase();
    if (!q) {
        renderNationalCatalog(window.nationalCatalogData);
        return;
    }
    const filtered = window.nationalCatalogData.filter(item => {
        const text = `${item.name} ${item.short_name} ${item.nickname} ${item.sport} ${item.country} ${item.tier} ${item.query_native || ''}`.toLowerCase();
        return text.includes(q);
    });
    renderNationalCatalog(filtered);
}

async function addTeamFromCatalog(idCode, btnElem) {
    if (btnElem) {
        btnElem.disabled = true;
        btnElem.innerHTML = `<span class="animate-spin text-xs">🔄</span> Đang thêm...`;
    }
    try {
        const res = await fetch('/api/national-teams/add-from-catalog', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id_code: idCode })
        });
        const data = await res.json();
        if (res.ok && data.success) {
            showToast(`Đã thêm đội tuyển "${data.name}" vào danh sách theo dõi!`, 'success');
            // Tự động đóng modal chọn để người dùng quay về màn hình chính ngay
            closeAddPlayerModal();
            await loadDashboard(false);
            await loadNationalCatalog();
        } else {
            showToast(data.detail || 'Lỗi khi thêm đội tuyển', 'error');
            if (btnElem) {
                btnElem.disabled = false;
                btnElem.innerHTML = `<span>➕</span> Thêm`;
            }
        }
    } catch (err) {
        showToast('Không thể kết nối đến máy chủ', 'error');
        if (btnElem) {
            btnElem.disabled = false;
            btnElem.innerHTML = `<span>➕</span> Thêm`;
        }
    }
}

// ==========================================
// TAB TIN TỨC 24H: XEM TOÀN BỘ BÁO CỦA CẦU THỦ BẤT KỲ (HỖ TRỢ CHỌN NHIỀU & LỌC TRÙNG)
// ==========================================
let currentNews24hPlayerId = null;
let selectedNews24hPlayerIds = new Set();
let isMultiNews24hMode = false;
let selectedNews24hCategories = new Set();

function toggleMultiNews24hMode() {
    isMultiNews24hMode = !isMultiNews24hMode;
    const btn = document.getElementById('btnToggleMultiNews24h');
    const label = document.getElementById('multiNews24hLabel');
    const clearBtn = document.getElementById('btnClearMultiNews24h');

    if (isMultiNews24hMode) {
        if (currentNews24hPlayerId) {
            selectedNews24hPlayerIds.add(String(currentNews24hPlayerId));
        }
        if (btn) {
            btn.className = "px-2.5 py-1.5 rounded-xl border text-xs font-bold transition cursor-pointer flex items-center gap-1.5 bg-blue-600 text-white border-blue-400 shadow-md ring-2 ring-blue-500/40";
        }
        if (label) label.innerText = "Đang chọn nhiều";
        if (clearBtn) clearBtn.classList.remove('hidden');
    } else {
        // Thoát chế độ chọn nhiều: nếu đang chọn nhiều hơn 1 người, giữ lại người đầu tiên
        if (selectedNews24hPlayerIds.size > 1) {
            const firstId = currentNews24hPlayerId || Array.from(selectedNews24hPlayerIds)[0];
            selectedNews24hPlayerIds.clear();
            if (firstId) {
                selectedNews24hPlayerIds.add(String(firstId));
                currentNews24hPlayerId = String(firstId);
            }
        }
        if (btn) {
            btn.className = "px-2.5 py-1.5 rounded-xl border text-xs font-semibold transition cursor-pointer flex items-center gap-1.5 bg-gray-900 border-gray-700 text-gray-300 hover:border-blue-500 hover:text-white";
        }
        if (label) label.innerText = "Chọn nhiều";
        if (clearBtn) clearBtn.classList.add('hidden');
    }
    renderNews24hTab();
}

function clearNews24hSelectedPlayers() {
    selectedNews24hPlayerIds.clear();
    currentNews24hPlayerId = null;
    renderNews24hTab();
}

function removeNews24hPlayer(id) {
    selectedNews24hPlayerIds.delete(String(id));
    if (String(currentNews24hPlayerId) === String(id)) {
        currentNews24hPlayerId = selectedNews24hPlayerIds.size > 0 ? Array.from(selectedNews24hPlayerIds)[0] : null;
    }
    renderNews24hTab();
}

function selectNews24hPlayer(id, event) {
    const strId = String(id);
    const isMultiClick = (event && (event.ctrlKey || event.metaKey || event.shiftKey)) || isMultiNews24hMode;

    if (isMultiClick) {
        if (!isMultiNews24hMode) {
            // Tự động kích hoạt multi-mode nếu người dùng giữ phím Ctrl/Cmd/Shift khi click
            isMultiNews24hMode = true;
            const btn = document.getElementById('btnToggleMultiNews24h');
            const label = document.getElementById('multiNews24hLabel');
            const clearBtn = document.getElementById('btnClearMultiNews24h');
            if (btn) btn.className = "px-2.5 py-1.5 rounded-xl border text-xs font-bold transition cursor-pointer flex items-center gap-1.5 bg-blue-600 text-white border-blue-400 shadow-md ring-2 ring-blue-500/40";
            if (label) label.innerText = "Đang chọn nhiều";
            if (clearBtn) clearBtn.classList.remove('hidden');
            if (currentNews24hPlayerId) selectedNews24hPlayerIds.add(String(currentNews24hPlayerId));
        }

        if (selectedNews24hPlayerIds.has(strId)) {
            selectedNews24hPlayerIds.delete(strId);
            if (String(currentNews24hPlayerId) === strId) {
                currentNews24hPlayerId = selectedNews24hPlayerIds.size > 0 ? Array.from(selectedNews24hPlayerIds)[0] : null;
            }
        } else {
            selectedNews24hPlayerIds.add(strId);
            currentNews24hPlayerId = strId;
        }
    } else {
        selectedNews24hPlayerIds.clear();
        selectedNews24hPlayerIds.add(strId);
        currentNews24hPlayerId = strId;
    }

    renderNews24hTab();
}

function filterNews24hPlayers() {
    renderNews24hTab();
}

function toggleNews24hCategory(catId) {
    if (catId === 'all') {
        selectedNews24hCategories.clear();
    } else {
        if (selectedNews24hCategories.has(catId)) {
            selectedNews24hCategories.delete(catId);
        } else {
            selectedNews24hCategories.add(catId);
        }
        if (selectedNews24hCategories.size === 5) {
            selectedNews24hCategories.clear();
        }
    }
    renderNews24hDetail();
}

function renderNews24hTab() {
    const rawEntities = Object.values(window.activePlayersMap || {});
    const uniqueEntitiesMap = {};
    rawEntities.forEach(e => {
        if (!uniqueEntitiesMap[e.id]) uniqueEntitiesMap[e.id] = e;
    });
    let entities = Object.values(uniqueEntitiesMap);

    // Tính toán số lượng bài 24h cho từng đối tượng
    entities.forEach(e => {
        if (e.news_24h_count === undefined) {
            e.news_24h_count = (e.details && e.details.news_24h) ? e.details.news_24h.length : 0;
        }
    });

    // Sắp xếp: Ưu tiên đối tượng có nhiều tin 24h nhất lên đầu, tiếp đến là tên A-Z
    entities.sort((a, b) => {
        const countA = a.news_24h_count || 0;
        const countB = b.news_24h_count || 0;
        if (countB !== countA) return countB - countA;
        return (a.name || '').localeCompare(b.name || '');
    });

    // Tìm kiếm nhanh (đồng bộ chuẩn hóa bỏ dấu & tra cứu tên, CLB, môn, quốc gia)
    const searchInput = document.getElementById('news24hSearchInput');
    const query = searchInput ? searchInput.value.trim() : '';
    let filteredEntities = entities;
    if (query) {
        filteredEntities = entities.filter(e => entityMatchesQuery(e, query));
    }

    // Tự động chọn đối tượng đầu tiên nếu chưa chọn ai
    if (selectedNews24hPlayerIds.size === 0 && !currentNews24hPlayerId) {
        if (filteredEntities.length > 0) {
            currentNews24hPlayerId = filteredEntities[0].id;
            selectedNews24hPlayerIds.add(String(currentNews24hPlayerId));
        } else if (entities.length > 0) {
            currentNews24hPlayerId = entities[0].id;
            selectedNews24hPlayerIds.add(String(currentNews24hPlayerId));
        }
    }

    // Render danh sách Pills chọn cầu thủ
    const selectorContainer = document.getElementById('news24hPlayerSelector');
    if (selectorContainer) {
        if (filteredEntities.length === 0) {
            selectorContainer.innerHTML = `<span class="text-xs text-gray-500 italic p-1">Không tìm thấy vận động viên nào phù hợp.</span>`;
        } else {
            selectorContainer.innerHTML = filteredEntities.map(e => {
                const isSelected = selectedNews24hPlayerIds.has(String(e.id)) || (String(e.id) === String(currentNews24hPlayerId));
                const flag = e.country_flag || '🌐';
                const count = e.news_24h_count || 0;
                const activeClass = isSelected
                    ? 'bg-gradient-to-r from-blue-600 to-indigo-600 text-white font-black border-2 border-white shadow-xl shadow-blue-500/50 ring-4 ring-blue-400/50 scale-105 z-10'
                    : 'bg-gray-950/80 hover:bg-gray-800 text-gray-400 hover:text-gray-200 border-gray-800 opacity-75 hover:opacity-100';
                const checkIcon = isSelected 
                    ? '<span class="text-xs text-amber-300 font-black shrink-0">✓</span>' 
                    : (isMultiNews24hMode ? '<span class="text-[10px] text-gray-500 font-bold shrink-0">+</span>' : '');
                const nameClass = isSelected ? 'font-black text-white text-[13px] tracking-wide' : 'font-medium';
                const countBadgeClass = isSelected
                    ? 'bg-amber-400 text-gray-950 font-black shadow-sm ring-1 ring-white/50'
                    : (count > 0 ? 'bg-blue-950 text-blue-300 border border-blue-800 font-semibold' : 'bg-gray-900 text-gray-500');

                return `
                    <button type="button" onclick="selectNews24hPlayer('${e.id}', event)"
                        class="px-3.5 py-2 text-xs rounded-xl border transition-all duration-150 flex items-center gap-2 cursor-pointer active:scale-95 ${activeClass}">
                        ${checkIcon}
                        <span class="text-base shrink-0">${flag}</span>
                        <span class="truncate max-w-[150px] sm:max-w-[200px] ${nameClass}">${escapeHtml(e.name)}</span>
                        <span class="text-[11px] px-2 py-0.5 rounded-full font-mono ${countBadgeClass}">${count}</span>
                    </button>
                `;
            }).join('');
        }
    }

    renderNews24hDetail();
}

function renderNews24hDetail() {
    const headerElem = document.getElementById('news24hSelectedHeader');
    const contentElem = document.getElementById('news24hContentContainer');
    if (!contentElem) return;

    // Lấy danh sách tất cả các cầu thủ đang được chọn
    const activeMap = window.activePlayersMap || {};
    let selectedPlayers = Array.from(selectedNews24hPlayerIds).map(id => {
        return activeMap[id] || Object.values(activeMap).find(x => String(x.id) === String(id));
    }).filter(Boolean);

    // Nếu rỗng nhưng có currentNews24hPlayerId
    if (selectedPlayers.length === 0 && currentNews24hPlayerId) {
        const singleP = activeMap[currentNews24hPlayerId] || Object.values(activeMap).find(x => String(x.id) === String(currentNews24hPlayerId));
        if (singleP) {
            selectedPlayers = [singleP];
            selectedNews24hPlayerIds.add(String(singleP.id));
        }
    }

    if (selectedPlayers.length === 0) {
        if (headerElem) headerElem.classList.add('hidden');
        contentElem.innerHTML = `
            <div class="p-8 rounded-2xl bg-gray-900/40 border border-gray-800 text-center text-gray-500 text-xs italic">
                Vui lòng chọn ít nhất một vận động viên ở danh sách trên để xem toàn bộ tin tức 24h qua.
            </div>`;
        return;
    }

    if (headerElem) headerElem.classList.remove('hidden');

    const flagElem = document.getElementById('news24hPlayerFlag');
    const nameElem = document.getElementById('news24hPlayerName');
    const metaElem = document.getElementById('news24hPlayerMeta');
    const countBadge = document.getElementById('news24hPlayerCountBadge');
    const dedupBadge = document.getElementById('news24hDedupBadge');
    const chipsElem = document.getElementById('news24hSelectedChips');

    // Cập nhật Header tùy theo đang chọn 1 hay nhiều cầu thủ
    if (selectedPlayers.length === 1) {
        const p = selectedPlayers[0];
        if (flagElem) flagElem.innerText = p.country_flag || '🌐';
        if (nameElem) nameElem.innerText = p.name;
        if (metaElem) metaElem.innerText = `${p.sport} • ${p.team || 'Tự do'} • Quốc tịch: ${p.country || 'Quốc tế'}`;
        if (chipsElem) {
            chipsElem.innerHTML = '';
            chipsElem.classList.add('hidden');
        }
    } else {
        // Nhiều cầu thủ
        const flags = Array.from(new Set(selectedPlayers.map(p => p.country_flag || '🌐'))).slice(0, 4).join(' ');
        if (flagElem) flagElem.innerText = flags || '👥';
        if (nameElem) {
            nameElem.innerText = `Đã chọn ${selectedPlayers.length} vận động viên`;
        }
        if (metaElem) {
            metaElem.innerText = `Gộp tin tức 24h của: ${selectedPlayers.map(p => p.name).join(', ')}`;
        }

        // Render chips cho từng cầu thủ được chọn để người dùng dễ dàng theo dõi và click gỡ bỏ
        if (chipsElem) {
            chipsElem.innerHTML = selectedPlayers.map(p => `
                <span class="inline-flex items-center gap-1.5 px-2.5 py-1 bg-gray-950/80 border border-gray-700/80 rounded-lg text-xs text-gray-200">
                    <span>${p.country_flag || '🌐'}</span>
                    <span class="font-semibold">${escapeHtml(p.name)}</span>
                    <button type="button" onclick="removeNews24hPlayer('${p.id}')" 
                        class="text-gray-400 hover:text-red-400 font-bold ml-1 cursor-pointer" title="Bỏ chọn ${escapeHtml(p.name)}">✕</button>
                </span>
            `).join('');
            chipsElem.classList.remove('hidden');
        }
    }

    // ==========================================
    // LOGIC GỘP VÀ LOẠI BỎ TIN TỨC TRÙNG LẶP (DEDUPLICATION)
    // ==========================================
    const combinedNews = [];
    let duplicatesCount = 0;

    selectedPlayers.forEach(p => {
        const rawNews = (p.details && p.details.news_24h) ? p.details.news_24h : [];
        rawNews.forEach(item => {
            const urlKey = item.url ? item.url.trim().toLowerCase() : '';
            const titleNorm = normalizeNewsTitle(item.title);

            // Kiểm tra xem bài báo này đã xuất hiện trong danh sách chưa (qua URL hoặc tiêu đề chuẩn hóa)
            const existing = combinedNews.find(ex => {
                const exUrlKey = ex.url ? ex.url.trim().toLowerCase() : '';
                const exTitleNorm = normalizeNewsTitle(ex.title);
                return (urlKey && exUrlKey && urlKey === exUrlKey) || (titleNorm && exTitleNorm && titleNorm === exTitleNorm);
            });

            if (existing) {
                duplicatesCount++;
                if (!existing.matchedEntities) {
                    existing.matchedEntities = [];
                }
                if (!existing.matchedEntities.some(m => String(m.id) === String(p.id))) {
                    existing.matchedEntities.push({
                        id: p.id,
                        name: p.name,
                        flag: p.country_flag || '🌐'
                    });
                }
            } else {
                combinedNews.push({
                    ...item,
                    matchedEntities: [{
                        id: p.id,
                        name: p.name,
                        flag: p.country_flag || '🌐'
                    }]
                });
            }
        });
    });

    // Sắp xếp bài mới nhất lên đầu
    combinedNews.sort((a, b) => {
        const timeA = new Date(a.published_at || 0).getTime();
        const timeB = new Date(b.published_at || 0).getTime();
        return timeB - timeA;
    });

    // Cập nhật số lượng bài và badge loại bỏ trùng lặp
    if (countBadge) {
        countBadge.innerText = `${combinedNews.length} bài báo độc nhất (24h)`;
    }

    if (dedupBadge) {
        if (duplicatesCount > 0) {
            dedupBadge.innerText = `⚡ Đã tự động lọc bỏ ${duplicatesCount} bài trùng lặp`;
            dedupBadge.classList.remove('hidden');
        } else if (selectedPlayers.length > 1) {
            dedupBadge.innerText = `✓ Không có bài trùng lặp`;
            dedupBadge.classList.remove('hidden');
        } else {
            dedupBadge.classList.add('hidden');
        }
    }

    // Tự động giải mã trước URL trong nền
    triggerNewsUrlsPredecode(combinedNews);

    // Chuẩn hóa phân loại tin
    const normalizedNews = combinedNews.map(n => {
        let t = n.news_type;
        if (t === 'transfer_rumor') t = 'transfer';
        if (!NEWS_CATEGORIES[t]) t = 'side_news';
        return { ...n, type: t };
    });

    const counts = { all: normalizedNews.length, match: 0, transfer: 0, statement: 0, analysis: 0, side_news: 0 };
    normalizedNews.forEach(n => {
        if (counts[n.type] !== undefined) counts[n.type]++;
        else counts.side_news++;
    });

    const isAll = selectedNews24hCategories.size === 0;

    // Render bộ lọc chuyên mục tin 24h
    const filterTabsElem = document.getElementById('news24hFilterTabs');
    if (filterTabsElem) {
        const catOrder = [
            { id: 'all', label: 'Tất cả', icon: '📑' },
            { id: 'match', label: 'Thi đấu', icon: '⚽' },
            { id: 'transfer', label: 'Chuyển nhượng', icon: '🔄' },
            { id: 'statement', label: 'Phát biểu', icon: '🎙️' },
            { id: 'analysis', label: 'Chuyên môn', icon: '📊' },
            { id: 'side_news', label: 'Bên lề', icon: '📰' }
        ];

        filterTabsElem.innerHTML = catOrder.map(c => {
            const count = counts[c.id] || 0;
            const isSelected = (c.id === 'all') ? isAll : selectedNews24hCategories.has(c.id);
            const activeClass = isSelected 
                ? 'bg-blue-600 text-white border-blue-400 font-semibold shadow-md ring-2 ring-blue-500/30'
                : 'bg-gray-950/80 hover:bg-gray-800 text-gray-400 hover:text-gray-200 border-gray-800';
            const checkIcon = (!isAll && isSelected) ? '<span class="text-[10px] text-emerald-300 font-bold">✓</span> ' : '';

            return `
                <button type="button" onclick="toggleNews24hCategory('${c.id}')"
                    class="px-3 py-1.5 text-xs rounded-lg border transition duration-150 flex items-center gap-1.5 cursor-pointer active:scale-95 ${activeClass}">
                    <span>${c.icon}</span>
                    <span>${checkIcon}${c.label}</span>
                    <span class="text-[10px] px-1.5 py-0.2 rounded-full font-mono ${isSelected ? 'bg-blue-800 text-white' : 'bg-gray-800 text-gray-400'}">${count}</span>
                </button>
            `;
        }).join('');
    }

    const filteredNews = isAll
        ? normalizedNews
        : normalizedNews.filter(n => selectedNews24hCategories.has(n.type));

    window.currentRenderedNews24h = filteredNews;

    // Cập nhật nhãn nút copy cho trực quan
    const copyBtnLabel = document.getElementById('copyBtnLabel24h');
    if (copyBtnLabel) {
        copyBtnLabel.innerText = selectedPlayers.length > 1 
            ? `Copy link báo (${filteredNews.length}) đã lọc trùng cho NotebookLM`
            : `Copy link báo 24h cho NotebookLM`;
    }

    if (filteredNews.length > 0) {
        contentElem.innerHTML = filteredNews.map(n => {
            const regionInfo = REGION_FLAGS[n.region] || { flag: '🌐', label: 'Báo Quốc Tế' };
            const catInfo = NEWS_CATEGORIES[n.type] || NEWS_CATEGORIES.side_news;
            const typeBadge = `<span class="${catInfo.color} border text-[10px] px-2 py-0.5 rounded font-semibold inline-flex items-center gap-1">${catInfo.icon} ${catInfo.label}</span>`;

            // Huy hiệu hiển thị các VĐV liên quan tới bài viết này
            let entitiesBadge = '';
            if (n.matchedEntities && n.matchedEntities.length > 1) {
                // Bài báo nhắc đến cả 2 hoặc nhiều VĐV được chọn (ví dụ trận cầu đỉnh cao Kim Min-jae vs Lee Kang-in)
                const tags = n.matchedEntities.map(m => `<span class="bg-indigo-950/90 text-indigo-200 border border-indigo-700/80 px-1.5 py-0.5 rounded font-semibold text-[10px] inline-flex items-center gap-1">${m.flag} ${escapeHtml(m.name)}</span>`).join(' ');
                entitiesBadge = `<div class="inline-flex items-center gap-1.5 bg-indigo-900/40 border border-indigo-800/60 px-2 py-0.5 rounded-md"><span class="text-[11px] text-amber-300 font-bold">⚡ Tin chung đối đầu:</span> ${tags}</div>`;
            } else if (selectedPlayers.length > 1 && n.matchedEntities && n.matchedEntities.length === 1) {
                const m = n.matchedEntities[0];
                entitiesBadge = `<span class="bg-gray-800/90 text-gray-300 border border-gray-700 px-1.5 py-0.5 rounded text-[10px] font-medium inline-flex items-center gap-1">${m.flag} ${escapeHtml(m.name)}</span>`;
            }

            const currentUrl = (window.decodedUrlCache && window.decodedUrlCache[n.url] && !window.decodedUrlCache[n.url].includes('news.google.com')) 
                ? window.decodedUrlCache[n.url] 
                : n.url;

            return `
                <a href="${escapeHtml(currentUrl)}" target="_blank" rel="noopener noreferrer" 
                    class="group block p-4 rounded-xl bg-gray-900/80 hover:bg-gray-900 border border-gray-800 hover:border-blue-500/60 transition duration-150 shadow-sm">
                    <div class="flex items-start gap-3">
                        <span class="text-2xl select-none" title="${regionInfo.label}">${regionInfo.flag}</span>
                        <div class="flex-1 min-w-0">
                            <span class="text-sm font-semibold text-blue-400 group-hover:text-blue-300 group-hover:underline line-clamp-2 leading-relaxed">
                                ${escapeHtml(n.title)}
                            </span>
                            <div class="flex items-center gap-2 mt-2 flex-wrap">
                                <span class="text-[11px] text-gray-400">${regionInfo.label}</span>
                                ${typeBadge}
                                ${entitiesBadge}
                                <span class="text-[10px] text-gray-500 ml-auto font-mono">24h qua</span>
                            </div>
                        </div>
                        <div class="flex items-center gap-1 shrink-0 mt-1">
                            <button type="button" class="p-1 rounded-md text-gray-400 hover:text-white hover:bg-gray-800 transition text-xs" title="Sao chép liên kết bài báo này" onclick="event.preventDefault(); event.stopPropagation(); copySingleNewsLink('${escapeHtml(n.url)}', this);">📋</button>
                            <span class="text-gray-500 group-hover:text-blue-400 text-xs" title="Mở bài báo">↗</span>
                        </div>
                    </div>
                </a>`;
        }).join('');
    } else {
        const names = selectedPlayers.map(p => escapeHtml(p.name)).join(', ');
        contentElem.innerHTML = `
            <div class="p-8 rounded-2xl bg-gray-900/40 border border-gray-800 text-center text-gray-500 text-xs italic">
                Không có bài báo nào trong 24 giờ qua thuộc danh mục đã chọn cho ${names}.
            </div>`;
    }
}

async function copyCurrentNews24hLinks() {
    const list = window.currentRenderedNews24h || [];
    const validUrls = Array.from(new Set(list.map(n => n.url).filter(Boolean)));
    const count = validUrls.length;
    await copyLinksToNotebookLM(
        validUrls,
        'btnCopyNews24hLinks',
        'copyBtnLabel24h',
        'copyIcon24h',
        'Copy link báo 24h cho NotebookLM',
        `Đã sao chép thành công ${count} liên kết bài báo (24h) không trùng lặp cho NotebookLM!`
    );
}

