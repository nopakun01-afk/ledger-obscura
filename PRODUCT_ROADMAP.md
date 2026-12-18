# Ledger Obscura — Product Roadmap & Access Architecture
อัปเดต 18 ธันวาคม 2569 · Owner discussion / ChatGPT-Codex · L0 documentation only
สถานะ: แนวทางผลิตภัณฑ์ที่ตกลงกัน; ขั้นที่ยังไม่เริ่มเป็นแผน ไม่ใช่ implementation หรือการอนุมัติใช้เงิน/เปิด production.
เอกสารนี้เป็น public-safe handoff: ไม่บรรจุสูตรลับ, weights, credentials, private Sheet ID, raw research data หรือรายละเอียดที่ช่วยย้อนคำนวณ Edge.

## 1. Unified roadmap (ใช้ชื่อ Phase นี้ในการส่งต่องานใหม่)
Roadmap เดิมใน README และ ARCHITECTURE เป็น engineering history; ไม่ลบหรือเปลี่ยนเลขย้อนหลัง ให้ใช้ตารางนี้อ้างอิง product roadmap.

| Phase | งาน | สถานะ |
|---|---|---|
| 1 | Flow Scanner: NVDR, Short, Multi-day Flow, DTC, Watchlist, Dashboard/LINE เดิม | Production ใช้งานแล้ว; เกณฑ์เดิมยังไม่ได้ backtest |
| 2A | Offline data staging / source audit | Complete, merged |
| 2B | Private research SQLite warehouse + vintage archive/as-of panel | Complete prototype, merged |
| 2C.1 | Source feasibility and data acquisition gate | ตรวจแล้ว; gate NOT PASSED |
| 2C.2 | Private forward capture/readiness | Complete source-only |
| 2C.3 | SET XLSX adapter + private Sheets bridge | Complete source-only; PR #5 |
| 2C.4 | Authorized backfill + forward collection + durable storage/readiness | **PAUSED / NOT STARTED; จุดเริ่มต่อเมื่อเจ้าของสั่ง** |
| 2C.5 | Membership/Auth, role & entitlement architecture | Planned; ก่อนเปิด Edge |
| 2C.6 | Monetization infrastructure, hidden banner/feature flags | Planned; ไม่เปิด ads/payment |
| 2D | Accumulation Lifecycle Engine | Planned |
| 2E | Flow Divergence Scanner | Planned |
| 2F | Sector Rotation Radar | Planned |
| 2G | Ledger Score prototype | Planned |
| 2H | Backtest / calibration / shadow testing | Planned; gate ≥6 months, protocol |
| 2I | Member Flow Intelligence Dashboard | Planned; release after validation/security/owner approval |
| 3 | Fundamental Intelligence: Reverse DCF, Expectation Gap, Earnings Momentum, Strategy Price | Planned |
| 4 | AI Research Desk: news, fundamentals, market signals, research synthesis | Planned |

Data acquisition and isolated engine design can run in parallel after authorization, but no live Edge claim, production formula changes, public/private data release or member service activation before gates. Existing scanner/LINE unchanged. Source-only work is not deployed functionality.

## 2. Product and access model
Positioning: Public Market Data. Private Market Intelligence.
- Free Public: current Flow Scanner / allowed NVDR, Short, DTC, multi-day flow, watchlist, basic sector flow when available; existing public features remain.
- Research Member (login / future subscription): validated Accumulation Lifecycle, Flow Divergence, Sector Rotation Radar, Ledger Score outputs/explanations, historical signal performance summaries, Fundamental Intelligence, AI Research Desk and member alerts (planned).
- Owner Private: formula source, weights/thresholds, calibration experiments, full backtest engine/detailed internal evidence, credentials, private original archives, unpublished signals. Membership must **not** reveal proprietary algorithm internals.
- Invite-only approved accounts first; future free/paid entitlements; subscription prices, payments, commercial licensing, legal compliance and external messaging require separate decisions. Do not purchase services or activate billing.
- Keep current public repo only for public-safe frontend, documentation, published outputs and existing scanner. Proposed separate **private** engine repository/service and private warehouse; authenticated API returns only permitted result fields. Do not commit proprietary source, inputs, formulas or member results to public GitHub, static JSON, frontend JS, source maps, logs or cached public assets. Current public scanner formulas are legacy/public, not secret; do not falsely claim already-hidden code.
- Server-side authentication AND authorization on every protected route/API/object; deny by default; role/entitlement checks, secure sessions, revoke access; no UI-only hiding or URL obscurity; test unauthenticated/free/member/owner and cache isolation. Cloudflare existing infrastructure may be evaluated, not a chosen new paid service. Feature flag off never replaces auth.

## 3. Flow Intelligence product modules
- Accumulation Lifecycle: track signal transitions over time (early / accumulation / expansion / exhaustion / distribution; conceptual names). Member sees validated state and context; owner retains transition model.
- Flow Divergence: compare price, volume, NVDR, short and historical behavior; member sees detected pattern, uncertainty and context; owner retains normalization, thresholds, parameters.
- Sector Rotation: sector-level flows, relative strength, breadth and momentum; basic descriptive aggregates may be public if licensed; advanced radar for members.
- Ledger Score: 0–100 planned signature output; explain drivers/limitations without exposing formula. No fixed weight or claimed investment edge before time-split backtest and shadow approval.
- Phase 3/4 outputs are member-facing with private research logic. Public knowledge previews optional; no promise of returns.

## 4. Historical data architecture and risks (2C.4 priority)
Current: production `history/YYYY-MM-DD.json`, `data/raw/YYYY-MM-DD/` and `data.json` maintained by scanner in public repo; not a certified point-in-time warehouse. Private Sheets is validation/staging, not source of truth. Prototype SQLite + checksummed originals + manifests in gitignored local `quantlab_work/`; pilot 2,137 rows/6 files, no certified 3-source complete keys; durable private storage/backup/schedule not yet established.
Risks: public repo history exposes committed data even after normal deletion; Git growth/redeploy from daily snapshots, Sheet cell/concurrency limits/edits, local disk or device failure, revision/look-ahead bias, changing ticker/corporate actions, duplicate records, data licensing/redistribution, missing price or benchmark. Existing production history is bot-managed; do not rewrite/delete or migrate it without owner approval.
Proposed layered design; validate rights, cost, retention and restore before selecting provider:
1. Raw immutable private archive (original authorized exports, checksum, report date, real observed_at timezone, source/license, capture ID, schema/version, append-only vintage); future private object storage candidate, e.g. R2 or equivalent; no public bucket or signed-link leakage.
2. Normalized research layer (SQLite prototype retained initially; partitioned Parquet/DuckDB or other warehouse as volume warrants, with parity tests, migration/versioning; not a required immediate migration). Unique identity/source/date/vintage and versioned instrument master/CA/calendar; keep missing distinct from zero.
3. Serving layer: private validated query/API and only authorized aggregates for public frontend. No member data in public repo or build artifacts. Sheets staging remains editable input only, reconcile every row to original; no direct truth overwrite.
4. Backup & disaster recovery: encrypted private backups, independent copies, retention under data terms, least privilege, documented restore procedure/test and coverage/manifest audits. Verify durable storage before automated forward schedule; monitor late/missing uploads, checksums, costs, access and version changes. Never store passwords or tokens in documents.
5. Data gate: ≥6 months point-in-time verified flow, prices, benchmark, calendar/cutoffs, universe/corporate actions; as-retrieved historical exports clearly labeled (not original vintage). Keep actual observation timestamps, no future vintage in signals; in/out-of-sample, next-open, costs, sample/benchmark and shadow as PROTOCOL. Do not certify Edge until passed.
6. Phase 2C.4 resume means investigate authorized longer NVDR, eligible full-market OHLCV/benchmark and parallel forward capture; no bulk or paid source, automatic schedule, or migration until explicitly within authorized scope and acquisition/storage rights verified.

## 5. Banner / future monetization (2C.6, hidden by default)
- Prepare optional placements top, dashboard, sidebar, in-feed, footer and mobile, member announcement separately. Global flag false + per-placement false; off means no visible space, no ad/network/tracker loaded, no impact on layout or performance.
- Future admin config: placement, creative image, text/alt text, destination, start/end with timezone, priority, audience/entitlement, preview, publish state; validated URLs, safe rendering, accessible responsive layout. Allow suspend/rollback; test all-off and mobile.
- House ads (membership promotion), sponsor, affiliate and advertising are possible categories; no live ads or external scripts now. Paid member experience planned ad-free (service announcements separate). Sponsor/affiliate labelling and disclosure, privacy-conscious consent/analytics and click/impression aggregation only when approved; no member personal data shared.
- Build flags, role management, subscription entitlements, announcement management, optional analytics integration points; avoid unnecessary full payment/ad network integrations now. No subscription purchase, prices, tracking or billing activation without owner authorization.

## 6. Handoff and release gate
Read AGENTS.md, PROTOCOL.md, ARCHITECTURE.md, QUANT_PHASE2C.md and this file before implementing. Treat 2C.3 as merged and 2C.4 as the current paused checkpoint. Do not repeat completed work. Update relevant docs and changelog, state tests/status/blockers, keep private material private. If scope involves formula or LINE follow L3/L4 approval and validation. No production changes from this documentation update.
