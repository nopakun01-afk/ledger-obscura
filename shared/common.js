// Ledger Obscura — shared code for every page (ARCHITECTURE.md section 5).
// Changing this file changes ALL pages: run `python -m pytest -v tests` and open every page before commit.
// Rules: no scan formula here (tags/confirmed come from data.json, made by pipeline/signals.py)
//        Tailwind needs full class names in source (no "text-" + color).

// Admin mode lives at /admin/ (protected by Cloudflare Access). ?admin=1 is no longer accepted.
const IS_ADMIN = /\/admin\/?$/.test(location.pathname);
const BASE = location.pathname.replace(/admin\/?$/, "").replace(/[^/]*$/, "");
if (IS_ADMIN && document.body) document.body.classList.add("is-admin");   // load this file at the end of <body>

const BUCKETS = [
    { key: "rebound", icon: "rocket", title: "Short Covering Rebound", color: "sky", hex: "#38bdf8" },
    { key: "accum", icon: "gem", title: "Smart Money Accum", color: "emerald", hex: "#34d399" },
    { key: "flow", icon: "trending-up", title: "Multi-day Flow", color: "violet", hex: "#a78bfa" },
    { key: "fade", icon: "trending-down", title: "Short ลดต่อเนื่อง", color: "amber", hex: "#fbbf24" },
    { key: "danger", icon: "alert-octagon", title: "Heavy Distribution", color: "rose", hex: "#fb7185" }
];
// Tailwind needs full class names present in source:
const C = {
    sky: { text: "text-sky-400", bg: "bg-sky-600", soft: "bg-sky-500/15 text-sky-300", border: "border-sky-500/20" },
    emerald: { text: "text-emerald-400", bg: "bg-emerald-600", soft: "bg-emerald-500/15 text-emerald-300", border: "border-emerald-500/20" },
    violet: { text: "text-violet-400", bg: "bg-violet-600", soft: "bg-violet-500/15 text-violet-300", border: "border-violet-500/20" },
    amber: { text: "text-amber-400", bg: "bg-amber-600", soft: "bg-amber-500/15 text-amber-300", border: "border-amber-500/20" },
    rose: { text: "text-rose-400", bg: "bg-rose-600", soft: "bg-rose-500/15 text-rose-300", border: "border-rose-500/20" },
    yellow: { text: "text-yellow-400", bg: "bg-yellow-600", soft: "bg-yellow-500/15 text-yellow-300", border: "border-yellow-500/20" }
};

// Menu: add a page here once and every page gets it (ARCHITECTURE.md section 5 step 4).
const NAV = [
    { href: "", label: "ภาพรวมสแกน", icon: "activity" }
];

// ---- formatting (fields may be missing/null on some days: always show "-") ----
const fmtInt = n => Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 });
const fmtM = v => v == null ? "-" : (v > 0 ? "+" : "") + Number(v).toLocaleString("en-US", { maximumFractionDigits: Math.abs(v) >= 10 ? 0 : 1 });
const pct = v => v == null ? "-" : `<span class="${v > 0 ? "text-emerald-400" : v < 0 ? "text-rose-400" : ""}">${v > 0 ? "+" : ""}${v.toFixed(2)}%</span>`;
const dtc = s => s.daysToCover == null ? "-" : s.daysToCover.toFixed(1) + "d";

function tagBadges(tags) {
    return (tags || []).map(k => {
        const b = BUCKETS.find(x => x.key === k);
        return b ? `<span class="mr-1 inline-block rounded px-1.5 py-0.5 text-[11px] font-medium ${C[b.color].soft}">${b.title.split(" ")[0]}</span>` : "";
    }).join("");
}

// ---- data loading (read only the files in ARCHITECTURE.md section 4) ----
async function getJSON(url) {
    try { const r = await fetch(url + "?t=" + Date.now()); return r.ok ? await r.json() : null; } catch (e) { return null; }
}
async function getWatchlist() {
    try {
        const r = await fetch(BASE + "watchlist.txt?t=" + Date.now());
        if (r.ok) return (await r.text()).split(/\r?\n/).map(l => l.split("#")[0]).join(" ")
            .split(/[\s,]+/).map(x => x.trim().toUpperCase()).filter(Boolean);
    } catch (e) {}
    const j = await getJSON(BASE + "watchlist.json");
    return j && Array.isArray(j.symbols) ? j.symbols.map(x => String(x).toUpperCase()) : [];
}

// ---- ★ Watchlist ของฉัน (TradingView-style star, kept in this browser only) ----
const MY_KEY = "lo_my_watch";
function loadMy() { try { return JSON.parse(localStorage.getItem(MY_KEY) || "[]").map(x => String(x).toUpperCase()); } catch (e) { return []; } }
function saveMy(set) { try { localStorage.setItem(MY_KEY, JSON.stringify([...set])); } catch (e) {} }
const starBtn = (sym, on) => `<button type="button" data-star="${sym}" title="${on ? "เอาออกจาก" : "เพิ่มเข้า"} Watchlist ของฉัน" class="mr-1 align-middle text-base leading-none transition ${on ? "text-yellow-400" : "text-slate-600 hover:text-yellow-300"}">${on ? "★" : "☆"}</button>`;

// ---- toast (uses #toast / #toastMsg if the page has them, creates them otherwise) ----
function showToast(msg) {
    let toast = document.getElementById("toast");
    if (!toast) {
        toast = document.createElement("div");
        toast.id = "toast";
        toast.className = "fixed bottom-5 right-5 z-50 hidden items-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-4 py-3 text-sm font-medium shadow-xl";
        toast.innerHTML = '<span id="toastMsg"></span>';
        document.body.appendChild(toast);
    }
    document.getElementById("toastMsg").textContent = msg;
    toast.classList.replace("hidden", "flex");
    clearTimeout(window.__t);
    window.__t = setTimeout(() => toast.classList.replace("flex", "hidden"), 2600);
}

// ---- footer + disclaimer (required on every customer page, AGENTS.md) ----
const FOOTER_HTML = `<footer class="mt-8 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-[11px] leading-relaxed text-slate-400">
    <p class="mb-1 font-semibold text-slate-300">⚠️ ข้อจำกัดความรับผิดชอบ</p>
    <p>ข้อมูลและผลสแกนในหน้านี้จัดทำเพื่อการศึกษาและเป็นข้อมูลประกอบเท่านั้น ไม่ใช่คำแนะนำหรือการชักชวนให้ซื้อหรือขายหลักทรัพย์ใด ๆ
       ข้อมูลอาจคลาดเคลื่อนหรือล่าช้า การลงทุนมีความเสี่ยง ผู้ลงทุนควรศึกษาข้อมูลและตัดสินใจด้วยตนเอง
       ผู้จัดทำอาจมีสถานะในหลักทรัพย์ที่กล่าวถึง</p>
    <p class="mt-2 text-slate-500">✅ = ราคาปิดบวก และวอลุ่มสูงกว่าค่าเฉลี่ย 5 วัน · 🆕 = เพิ่งเข้าเงื่อนไขวันนี้ · มูลค่า NVDR (บาท) ประมาณจาก NVDR สุทธิ (หุ้น) × ราคาปิด<br>% Short = มูลค่าขายชอร์ตเทียบมูลค่าซื้อขายวันนั้น · SI = Short คงค้าง (ยังไม่ซื้อคืน) % ของหุ้นชำระแล้ว · Days to Cover = Short คงค้าง ÷ วอลุ่มเฉลี่ย 20 วัน</p>
</footer>`;

function navHTML(current) {
    return NAV.map(n => `<a href="${BASE}${n.href}" class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${n.href === current ? "bg-sky-600 text-white" : "border border-slate-700 bg-slate-800 text-slate-300 hover:bg-slate-700"}"><i data-lucide="${n.icon}" class="h-3.5 w-3.5"></i>${n.label}</a>`).join("");
}

// Fill #siteFooter / #siteNav placeholders on any page that has them.
document.addEventListener("DOMContentLoaded", () => {
    if (IS_ADMIN) document.body.classList.add("is-admin");
    const f = document.getElementById("siteFooter");
    if (f) f.outerHTML = FOOTER_HTML;
    const nav = document.getElementById("siteNav");
    if (nav) nav.innerHTML = navHTML(nav.dataset.current || "");
});
