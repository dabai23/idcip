/* IDC-IP 前端逻辑：时间、统计、查询、列表浏览 */

const DB_URL = 'ipdb.json';
const CFG_URL = 'update-config';

let IPDB = null;
let V4IDX = null;

document.addEventListener('DOMContentLoaded', () => {
    initTheme();
    loadTime();
    loadBlock();
    loadDb().then(() => {
        const q = new URLSearchParams(location.search).get('ip');
        if (q) {
            const input = document.getElementById('ip-input');
            if (input) input.value = q;
            lookupIp();
        }
    });
    const input = document.getElementById('ip-input');
    if (input) {
        input.addEventListener('keydown', e => {
            if (e.key === 'Enter') lookupIp();
        });
    }
});

/* ---------------- 主题切换 ---------------- */

const THEME_KEY = 'idcip-theme';

function initTheme() {
    const btn = document.getElementById('theme-toggle');
    if (!btn) return;
    btn.addEventListener('click', () => {
        const cur = document.documentElement.getAttribute('data-theme');
        const next = cur === 'dark' ? 'light' : 'dark';
        document.documentElement.setAttribute('data-theme', next);
        try { localStorage.setItem(THEME_KEY, next); } catch (e) { }
    });
}

/* ---------------- 时间 ---------------- */

function pad(n) { return String(n).padStart(2, '0'); }

function formatTime(iso) {
    if (!iso) return '未知';
    const d = new Date(iso);
    if (isNaN(d.getTime())) return '未知';
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

async function loadTime() {
    const el = document.getElementById('updated-time');
    if (!el) return;
    try {
        const r = await fetch(CFG_URL, { cache: 'no-store' });
        if (!r.ok) throw new Error('config ' + r.status);
        const text = await r.text();
        const cfg = {};
        text.split('\n').forEach(line => {
            const i = line.indexOf('=');
            if (i > 0) cfg[line.slice(0, i).trim()] = line.slice(i + 1).trim();
        });
        const t = cfg.LAST_CHECK_TIME || cfg.LAST_CHECKED_AT;
        el.textContent = formatTime(t);
    } catch (e) {
        el.textContent = '未知';
    }
}

/* ---------------- 黑名单下载 ---------------- */

async function loadBlock() {
    const box = document.getElementById('block-levels');
    if (!box) return;
    try {
        const r = await fetch('block/stats.json', { cache: 'no-store' });
        if (!r.ok) throw new Error(r.status);
        const s = await r.json();
        box.innerHTML = (s.levels || []).map(l => `
            <div class="block-card${l.minPrefix >= 24 ? ' is-rec' : ''}">
                <div class="block-card-head">
                    <span class="block-title">${l.title}</span>
                    ${l.minPrefix >= 24 ? '<span class="rec-tag">推荐</span>' : ''}
                </div>
                <p class="block-desc">${l.desc}</p>
                <p class="block-meta">${l.rules.toLocaleString()} 条规则 · 覆盖 ${l.addrs.toLocaleString()} 个地址</p>
                <a href="block/${l.file}" download class="btn btn-outline">下载</a>
            </div>`).join('');
    } catch (e) {
        box.innerHTML = '<p class="muted small">黑名单文件暂未生成。</p>';
    }
}

/* ---------------- 索引与统计 ---------------- */

function humanNum(n) {
    if (n >= 1e8) return (n / 1e8).toFixed(2) + ' 亿';
    if (n >= 1e4) return (n / 1e4).toFixed(1) + ' 万';
    return String(n);
}

async function loadDb() {
    try {
        const r = await fetch(DB_URL, { cache: 'no-store' });
        if (!r.ok) throw new Error('db ' + r.status);
        IPDB = await r.json();
        renderStats();
        fillCounts();
    } catch (e) {
        console.warn('ipdb.json 加载失败：', e);
    }
}

function renderStats() {
    const v4 = IPDB.v4 || [];
    const v6 = IPDB.v6 || [];
    const set = (id, val) => {
        const el = document.getElementById(id);
        if (el) el.textContent = val;
    };
    countUp('stat-v4', v4.length);
    countUp('stat-v6', v6.length);
    countUp('stat-prov', (IPDB.providers || []).length);
    let total = 0;
    for (const item of v4) {
        const len = parseInt(item[0].split('/')[1], 10);
        if (!isNaN(len)) total += Math.pow(2, 32 - len);
    }
    set('stat-addr', humanNum(total));
}

/* 数字滚动，尊重系统的减少动效设置 */
function countUp(id, target) {
    const el = document.getElementById(id);
    if (!el) return;
    const reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (reduce) {
        el.textContent = target.toLocaleString();
        return;
    }
    const dur = 900;
    const t0 = performance.now();
    // 兜底：若动画帧没跑起来，1.4 秒后强制写成真实值
    setTimeout(() => { el.textContent = target.toLocaleString(); }, 1400);
    const tick = now => {
        const p = Math.min(1, (now - t0) / dur);
        const e = 1 - Math.pow(1 - p, 3);
        el.textContent = Math.round(target * e).toLocaleString();
        if (p < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
}

const TIER_DESC = {
    official: '厂商官方公布完整 IP 清单，直接采用，最准确',
    inferred: '根据 ASN 路由公告与注册归属推断，可能含厂商自营业务',
    special: '官方公布，但性质是 CDN 边缘节点，不是可租用的云主机'
};

function fillCounts() {
    const map = {};
    (IPDB.providers || []).forEach(p => { map[p.key] = p; });
    document.querySelectorAll('button.btn-link[data-key]').forEach(btn => {
        const p = map[btn.dataset.key];
        if (!p) return;
        const n = btn.dataset.fam === 'v4' ? p.v4 : p.v6;
        const label = btn.dataset.fam === 'v4' ? 'IPv4' : 'IPv6';
        if (n) btn.textContent = `${label} · ${n}`;

        // 厂商名后面挂可信度徽章，每行只挂一次
        const td = btn.closest('tr') && btn.closest('tr').querySelector('.td-name');
        if (td && !td.querySelector('.badge') && p.tier) {
            const span = document.createElement('span');
            span.className = 'badge badge-' + p.tier;
            span.textContent = p.tierLabel || p.tier;
            span.title = TIER_DESC[p.tier] || '';
            td.appendChild(span);
        }
    });
}

/* ---------------- IP 查询 ---------------- */

function ipToInt(ip) {
    const parts = String(ip).trim().split('.');
    if (parts.length !== 4) return null;
    let n = 0;
    for (const s of parts) {
        if (!/^\d{1,3}$/.test(s)) return null;
        const v = parseInt(s, 10);
        if (v > 255) return null;
        n = n * 256 + v;
    }
    return n >>> 0;
}

function buildIndex() {
    if (V4IDX) return V4IDX;
    if (!IPDB || !IPDB.v4) return [];
    const out = [];
    for (const item of IPDB.v4) {
        const cidr = item[0];
        const idx = item[1];
        const slash = cidr.indexOf('/');
        if (slash < 0) continue;
        const net = ipToInt(cidr.slice(0, slash));
        const len = parseInt(cidr.slice(slash + 1), 10);
        if (net === null || isNaN(len)) continue;
        const mask = len === 0 ? 0 : (0xFFFFFFFF << (32 - len)) >>> 0;
        out.push({ start: (net & mask) >>> 0, mask: mask >>> 0, len: len, idx: idx, cidr: cidr });
    }
    V4IDX = out;
    return V4IDX;
}

function lookupIp() {
    let box = document.getElementById('ip-result');
    const input = document.getElementById('ip-input');
    if (!box || !input) return;

    const ip = input.value.trim();
    box.classList.remove('hidden');
    const setBox = (cls, html) => { box.className = cls; box.innerHTML = html; };

    const target = ipToInt(ip);
    if (target === null) {
        setBox('res res-error',
            '这不是一个合法的 IPv4 地址，请检查格式（如 47.96.0.1）。');
        return;
    }
    if (!IPDB) {
        setBox('res res-warn',
            '索引还在加载，请稍等一下再点查询。');
        return;
    }

    const idxList = buildIndex();
    let best = null;
    for (const seg of idxList) {
        if (((target & seg.mask) >>> 0) === seg.start) {
            if (!best || seg.len > best.len) best = seg;
        }
    }

    if (!best) {
        setBox('res res-neutral',
            `<b>${ip}</b> 不在已收录的地址段内。可能是家庭宽带、移动网络或尚未收录的机房。`);
        return;
    }

    const p = (IPDB.providers || [])[best.idx] || { name: '未知厂商' };
    const size = Math.pow(2, 32 - best.len);
    setBox('res res-hit',
        `<div class="res-title">${ip} → ${p.name}</div>
         <div class="res-sub">命中网段 ${best.cidr}，共 ${size.toLocaleString()} 个地址${p.tierLabel ? ' · ' + p.tierLabel : ''}</div>`);
}

function quickLookup(ip) {
    const input = document.getElementById('ip-input');
    if (input) input.value = ip;
    lookupIp();
}

/* ---------------- 列表浏览 ---------------- */

async function showIpData(filePath, title) {
    const mainContent = document.getElementById('main-content');
    const ipDataDisplay = document.getElementById('ip-data-display');
    const displayTitle = document.getElementById('display-title');
    const ipContent = document.getElementById('ip-content');
    const loader = document.getElementById('loader');
    const copyMessage = document.getElementById('copy-message');

    mainContent.classList.add('hidden');
    ipDataDisplay.classList.remove('hidden');
    displayTitle.textContent = title;
    ipContent.textContent = '';
    copyMessage.classList.add('hidden');
    loader.classList.remove('hidden');
    window.scrollTo({ top: 0, behavior: 'smooth' });

    try {
        const response = await fetch(filePath, { cache: 'no-store' });
        if (!response.ok) throw new Error('HTTP ' + response.status);
        ipContent.textContent = await response.text();
    } catch (error) {
        ipContent.textContent = '加载失败：' + error.message + '\n文件地址：' + filePath;
    } finally {
        loader.classList.add('hidden');
    }
}

function copyIpContent() {
    const ipContent = document.getElementById('ip-content');
    const copyMessage = document.getElementById('copy-message');
    const text = ipContent.textContent || '';
    const done = () => { copyMessage.classList.remove('hidden'); };

    if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(ipContent, done));
    } else {
        fallbackCopy(ipContent, done);
    }
}

function fallbackCopy(el, done) {
    try {
        const range = document.createRange();
        range.selectNodeContents(el);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(range);
        document.execCommand('copy');
        sel.removeAllRanges();
        done();
    } catch (e) {
        const msg = document.getElementById('copy-message');
        msg.textContent = '复制失败，请手动选中复制';
        msg.classList.remove('hidden');
    }
}

function hideIpData() {
    document.getElementById('main-content').classList.remove('hidden');
    document.getElementById('ip-data-display').classList.add('hidden');
    window.scrollTo({ top: 0, behavior: 'smooth' });
}