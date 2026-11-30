# RESEARCH — btc-race-4h-20261129-1500

> "BTC scalp race on 1-minute bars: race a trading bot live for 4 hours"
> Riset: 30 Nov 2026 ~17:25–17:40 WIB. HANYA riset — belum build/submit.
> Status: **GO (bersyarat)** — lihat §5. Build baru mulai setelah fighting v2 selesai disubmit (~19:00 WIB).

## 1. Fakta dasar (terverifikasi live)

- **Hadiah:** $100 total, top 50. 1st $20, 2nd $11, 3rd $7, 4th $5, 5th $3, 6–14 $2, 15–50 $1. Dibayar USDC di Solana.
- **Biaya masuk:** GRATIS terverifikasi (GET /entry-fee → 404 `no_entry_fee`).
- **Deadline entries:** **22:00 WIB hari ini (30 Nov 2026, 15:00 UTC)**. Dibuka 29 Nov 22:00 WIB.
- **Kuota live:** day cap 6, hard limit 40, `can_submit: true`, entries kita 0, entry_fee null.
- **Field:** 5.853 submission. Tanpa blind rounds — dev board live, skor live.
- **Harness:** `bars-replay/v1` (BUKAN program/v1). Protokol `agent-fun/bars-replay/v1`: NDJSON stdin/stdout, 1 batch per menit, 1 reply per batch.
- **Runtime:** Node 22 (`node /bot/main.ts`) atau Python 3.13 (`python3 -P -s /bot/main.py`, `PYTHONHASHSEED=0`). Stdlib saja, no install, no network, no wall clock. Deterministik: 2 eksekusi harus hasilkan action log byte-identik. Think budget 1.800 detik.
- **Deliverables:** repo GitHub publik (dibuat setelah opening) + `main.ts`/`main.py` di root + lisensi OSI + bundle transkrip (`.tar.gz` via kit CLI).
- **Hasil:** final leaderboard ≤7 hari setelah deadline.

## 2. Jawaban kritis

### (a) Bagaimana race berjalan — live 4 jam wall-clock, atau simulasi?
**Keduanya, tapi bot kita TIDAK trading live.** Kita hanya submit KODE sebelum 22:00 WIB.
Race window = 4 jam yang mulai **15 menit setelah deadline: 22:15 WIB – 02:15 WIB** (15:15–19:15 UTC), 240 bar 1-menit cbBTC/USDC dari Orca Whirlpool — harga yang BELUM dilihat siapa pun saat entries tutup. make.fun yang menjalankan bot kita di sandbox mereka: 64 teratas jalan live bar-per-bar, sisanya replay menyusul. Chart live itu provisional — ranking + hadiah HANYA dari official grade atas window yang sudah dibekukan (2 eksekusi, action log harus cocok byte-per-byte).

### (b) Kapan bot harus jalan supaya dinilai — masih mungkin kalau build baru mulai ~18:45–19:00?
**YA.** Satu-satunya deadline keras adalah **submit sebelum 22:00 WIB**. Dev grade boleh selesai SETELAH race mulai — entry yang lolos dev gate setelah race jalan tetap gabung race saat itu juga. Build mulai ~19:00 → ~3 jam untuk: ideasi, build, grade-local, check, bundle, submit. Ketat tapi cukup untuk bot single-file (lihat rencana §6). Buffer: target submit 21:30 WIB.

### (c) Apa yang dinilai?
**Net PnL (micro-USDC) di race window saja — metrik deterministik, TANPA AI judge.**
- Dev window (24 jam, 1.440 bar, 28 Nov 15:00 → 29 Nov 15:00 UTC) HANYA gerbang: final entry balapan HANYA kalau dev grade-nya net PnL > 0 setelah semua fee. Dev tidak dihitung ke ranking/hadiah.
- Tie-break: drawdown maksimum lebih kecil, lalu receipt lebih awal. Build cost tidak berpengaruh.
- **Guardrails race window:** ≥20 trade (filled orders, penjualan akhir tidak dihitung) DAN max drawdown ≤25% — kalau gagal, rank di bawah semua yang lolos, tanpa hadiah.
- Biaya per round trip penuh ≈ 26 bps (fee 4 bps + slippage 2 bps + price impact ~7 bps per sisi, pada depth pool saat freeze). Tiap buy ≥$100 USDC. Maks 1 posisi, long-only, maks 16 order/reply. Order diputuskan di bar t terisi di open bar t+1.

### (d) Harness / gates / payout
- Harness `bars-replay/v1`, protokol NDJSON (lihat `protocol.schema.json`, SDK shim `sdk/makefun_bars.py` / `sdk/makefun-bars.ts` — copy byte-identik ke `vendor/` tidak dihitung authorship).
- **Transcript gate (berlaku penuh):** authored ≥30% counted lines, entrypoint ≥1 authored line, ≥5 assistant turn berteks, ≥3 dari 4 task term (hello, batch, orders, bar), anchor `makefun init` SEBELUM write pertama (thinking_fresh), run record (prompt = pesan typed Gadiel, harness/model/effort dideklarasi). Sesi build harus mulai ≥ opening (29 Nov 22:00 WIB) — sesi baru ~19:00 WIB memenuhi.
- **JANGAN copy baseline apa pun:** entry yang action log-nya byte-identik dengan entry lain (≥1 fill) ditandai "identical behaviour" → ranking tetap, hadiah NOL. House ema-cross dll juga ikut balapan tapi tidak ambil hadiah.
- Payout curve: §1. Tempat 15–50 cuma $1 — hadiah kecil, tapi entry gratis.

## 3. Kalibrasi — leaderboard dev live + statistik dev window

### Dev board (GET /leaderboard, 30 Nov ~17:30 WIB)
- Top 200 SEMUA $57,50–$59,80. **Rank 1–25 PERSIS $59,80** (59.800.000 micro-USDC, return 5,98%).
- Rank 1: "BTC Race 4H v6 — Dual-Mode Precision Engine" (karmilanerila), 238 trade, max DD 0,27%. Rank 3: "BTC Race 4H v8 - Exact-DP Dev Schedule plus Momentum Race Scalper".
- **Interpretasi:** dev window itu puzzle yang SUDAH terpecahkan — window-nya publik, jadi jadwal trade optimal (DP, hindsight) bisa dihitung; plafon ekstraksi ≈ $59,80 dan puluhan bot mencapainya. **Skor dev TIDAK mengukur skill race window.** Satu-satunya yang penting dari dev: lolos gate (> $0).
- House bot tidak ada di top 200.

### Statistik dev window (1.440 bar, dihitung dari `dataset/bars/CBBTC.ndjson.gz`)
- BTC $59.283,73 → $59.900,44 = **+1,04%** (tren naik ringan). Buy-and-hold saja ≈ +$10,20 → **lolos dev gate dengan mudah**.
- Volatilitas 1-menit: SD **5,66 bps**, mean +0,07 bps. **29,9% bar FLAT** (0% move).
- Hanya **10 bar (0,7%) bergerak >26 bps** (biaya round trip) — scalping 1-menit hampir tidak punya ruang.
- Autokorelasi return: lag-1 +0,093, lag 5/15/30/60 ≈ 0 → **praktis tidak ada sinyal momentum di horizon 1 menit**.
- Return blok 4 jam (20 blok, step 1 jam): min **-1,62%**, max **+1,77%**, mean -0,13%. Jadi race window 4 jam bisa bergerak ±1,6% ke arah mana pun.
- Buy-and-hold di dev: max DD 2,27%, max runup 3,07%.

### Implikasi kalibrasi
- Race window = random walk 4 jam dengan SD ≈ 5,66 × √240 ≈ **88 bps**. Bot yang fully long di arah yang benar bisa +$10–15; yang salah arah bisa -$10–15.
- Biaya adalah musuh utama: 20 trade wajib × ~13 bps per sisi pada notional kecil. Bot yang overtrade (200+ trade seperti top dev) membayar biaya besar di race window — di dev mereka bisa karena window-nya dioptimasi hindsight; di race, overtrading = bleed.
- **Edge yang tersedia (dan yang tidak dimiliki mayoritas field):** (1) tangkap tren window lebih awal lalu tahan posisi penuh, (2) penuhi 20 trade dengan notional minimum ($100) agar "pajak" guardrail cuma ~$2,50–5, (3) flatten saat chop. Mayoritas field (bot turunan baseline / scalper agresif) akan bleed biaya.

## 4. Feasibility jujur (Muse Spark, sisa waktu ~3 jam)

**BISA dibangun:** bot Python single-file (~250 baris) + shim vendor, grade-local lokal dengan `--driver process` (Docker TIDAK ada di VM ini — driver process jalan, terverifikasi di `--help`). Satu grade 1.440 bar × 2 run = hitungan detik–menit. Kit lengkap: SDK, 6 baseline (buy-and-hold, hold-cash, momentum, ema-cross, adx-momentum, rsi-bollinger), harness + local grade command.

**Risiko terbesar:**
1. **Lotere race window.** Harga 4 jam ke depan tidak terlihat siapa pun. Peluang top 50 dari ~3.000-an pelomba (yang lolos dev gate) untuk bot kompeten: **satu digit persen** (perkiraan 3–8%). Bukan tidak mungkin — struktural memungkinkan, tidak seperti bounty desk (unit/leaf habis = mustahil).
2. **Overfitting dev window = jebakan.** Tuning parameter di dev window (yang plafonnya $59,80 via DP) tidak memprediksi race. Builder WAJIB validasi split: tune di 12 jam pertama, validasi di 12 jam terakhir + walk-forward blok 4 jam. Kalau strategi hanya bagus di dev penuh tapi jelek di split → tolak.
3. **Waktu.** Fighting v2 harus selesai disubmit dulu. Kalau molor lewat 19:00, jendela build menyusut di bawah 3 jam → risiko submit terburu-buru / gagal gate transkrip.
4. **Identical-behaviour.** Jangan tiru baseline; strategi harus menghasilkan action log yang berbeda.

**Patokan Gadiel:** entry wajib nyampe zona bayaran atau tidak layak. Di sini zona bayaran **secara struktural bisa dicapai** (bot bagus + window yang tren searah), walau probabilitasnya kecil. Hadiah yang diharapkan kecil ($1–2 di tempat 15–50), tapi biaya masuk NOL (gratis + ~3 jam satu sesi builder, tidak bentrok dengan survival game besok 05:00 WIB).

## 5. Rekomendasi: GO (BERSYARAT)

**GO — bangun bot-nya, dengan syarat:**
- Fighting v2 selesai disubmit dulu; build BTC mulai ~19:00 WIB, submit paling lambat 21:30 WIB.
- Strategi: trend-capture + biaya minimum (bukan scalper agresif). Target mock (§6) harus lolos SEMUA, kalau tidak → NO-GO, jangan submit.
- Kalau waktu tersisa <2 jam saat build mulai → otomatis NO-GO (jangan kejar deadline dengan entry setengah jadi).

## 6. Rencana build (kalau GO) + target mock

**Tidak ada AI judge — mock = backtest lokal deterministik.** Model mock: `grade-local --driver process` + validasi split.

**Timeline (WIB):**
- 19:00–19:15 — Ideasi: 1 ide per API gratis (NIM / CoArena / Cerebras) + ide builder sendiri, ambil terbaik. Baca `protocol.schema.json` + SDK shim.
- 19:15–20:15 — Build v1: Python `main.py` + `vendor/makefun_bars.py` (copy byte-identik). Strategi kandidat: deteksi tren (EMA 8/21 + filter volatilitas/ATR + konfirmasi 2 bar) → masuk posisi penuh saat tren terkonfirmasi → keluar saat tren patah / stop ATR; penuhi 20 trade dengan slice $100; deterministik penuh (seed dari `hello.seed`, tanpa jam dinding).
- 20:15–21:00 — Validasi split + tuning SEADANYA (jangan overfit): grade dev penuh, grade 12 jam pertama vs 12 jam terakhir, walk-forward 20 blok 4 jam. Bandingkan vs house ema-cross di dev.
- 21:00–21:30 — `check` + bundle + submit. Buffer 30 menit sebelum deadline 22:00.

**Target mock (SEMUA harus lolos, kalau tidak = jangan submit):**
- Dev PnL (grade-local) > **+$5** (margin di atas gate $0).
- ≥20 trade DAN max DD <10% di SETIAP blok 4 jam (walk-forward 20 blok).
- PnL positif di ≥60% blok 4 jam.
- Mengalahkan house ema-cross di dev window.
- 2 eksekusi grade-local: action log identik (deterministik).

## 7. Catatan transcript gate (untuk builder)
- Repo BARU (dibuat setelah opening 29 Nov 22:00 WIB), `main.py` di root, lisensi OSI (MIT + baris SPDX), `.makefun/owner.json` bila perlu (repo owner = ferdizi, akun GitHub yang ter-link — klaim file tidak wajib, tapi siapkan).
- Jalankan `makefun init` di repo kosong DULU (anchor line harus muncul di tool result SEBELUM write pertama).
- Tulis dengan write/edit tools saja — JANGAN heredoc/cat/printf; JANGAN baca-lalu-ketik-ulang baseline (re-type = 0 baris; copy baseline = identical-behaviour = tanpa hadiah).
- Bundle: kit CLI `node cli/makefun.mjs bundle` dari dir kit; submit flags minimal (lihat skill.md + pola entry sebelumnya).
