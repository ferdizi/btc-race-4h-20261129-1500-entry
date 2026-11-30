# BUILD-LOG — btc-race-4h-20261129-1500

Bot: trend-capture, long-only, tranche ladder, guardrail tax minimum.
Target report ke main chat: paling lambat 21:00 WIB 30 Nov 2026. Submit kode: 22:00 WIB.
Race: 22:15–02:15 WIB, 240 bar cbBTC 1-menit, ranking murni net PnL, tanpa AI judge.

## 17:42 — Start. Riset dibaca penuh
- RESEARCH.md (173 baris) dibaca + skill.md v1.5.323 + RULES.txt + competition.yaml + /requirements.
- Fakta kunci: harness bars-replay/v1, NDJSON stdin/stdout, 1 batch/menit, 1 reply/batch.
  Start $1.000 USDC, long-only, maks 1 posisi, buy ≥$100, maks 16 order/reply.
  Fill di open bar berikut: fee 4 bps + slippage 2 bps + impact constant-product vs o_depth.
  Round trip penuh ~26 bps; round trip $100 ~13,4 bps. Dev gate: net PnL dev > $0.
  Guardrail race: ≥20 trade + max DD ≤25%. Tie-break: DD lebih kecil, lalu receipt lebih awal.
  House bots: buy-and-hold, hold-cash, momentum, ema-cross (tidak ambil hadiah).
- Dev window terpecahkan (plafon ~$59,80, rank 1–25 persis $59,80) — skor dev TIDAK mengukur
  skill race. JANGAN overfit dev. Vol 1-menit SD 5,66 bps, 29,9% bar FLAT, autokorelasi ≈ 0.
- Strategi (dari riset): trend-capture — tangkap tren lebih awal lalu tahan posisi penuh;
  penuhi 20 trade wajib dengan notional minimum $100 (pajak guardrail ~$2,50–5); flatten saat chop.
  BUKAN scalper agresif (mayoritas field bleed biaya karena overtrading).

## 17:50 — Fill engine dibaca dari harness asli
- Dibaca: sim/bars/engine.ts (BarsPool, barsBuyFill, barsSellFill, decide, resolve, flatten),
  sdk/makefun_bars.py (389 baris), baselines/ema-cross/main.ts, protocol.schema.json.
- Fill math (integer, truncating): buy spend = notional*(10000-4)/10000;
  price = open*(10000+2)*M/10000; sell price = max(1, open*(10000-2)/(10000*M));
  M dari BarsPool (constant-product, pool bergerak per fill dalam satu open, urutan reply).
  max_slippage: buy ditolak bila fill.price*10000 > close*(10000+maxSlip); sell sebaliknya.
  Flatten akhir: jual semua di close terakhir vs c_depth, tanpa max_slippage/min-notional.
- Keputusan: SKIP `makefun init` — init hanya untuk source-bundle entry (RULES: thinking_fresh
  hanya berlaku untuk source bundle, dan itupun hanya note bukan rejection). GitHub entry
  atas nama ferdizi (login GitHub ter-link) tidak butuh init maupun .makefun/owner.json —
  preseden: fighting-game v2 (SCORED 26 pass) tanpa keduanya. Repo GitHub baru:
  ferdizi/btc-race-4h-20261129-1500-entry (dibuat saat finalisasi, setelah validasi lolos).
- Data dev: 1.440 bar, tanpa gap, 1 hop depth, close pertama $59.283,73, terakhir $59.900,44.

## 18:00 — Replay eksak + bug churn (diperbaiki)
- validation/replay.py: reimplementasi BarsPool + fill math harness (integer, truncating),
  drive main.py ASLI lewat shim vendor. Cross-check vs grade-local menyusul.
- BUG DITEMUKAN: tranche dihitung dari VALUE posisi — buy $100 bernilai ~$99,87 di close
  (fee/slip/impact) sehingga tranche terbaca 0 dan sell churn deadlock. FIX: hitung
  tranche dari COST basis (state.positions.cost, naik persis $100 per buy).
  Bukti: blok 120 (quiet) sebelum fix 1 trade, sesudah fix 20 trade, PnL -$1,51.
- v1 (12/48, ±8, confirm 3): full dev -$3,22, walk 2/20 positif — GAGAL. Penyebab: exit
  terlalu sensitif; pullback -0,6% di blok 1200 memicu jual 6 tranche lalu beli lagi
  lebih mahal (sell low, buy high). Gap EMA merespons SLOPE, bukan total move:
  pullback -0,6%/30 bar memberi gap -19 bps, sementara grind down -1,6%/240 bar
  cuma -12 bps — exit berbasis gap tidak bisa membedakan keduanya.

## 18:20 — Tuning (hanya di 12 jam PERTAMA), validasi 12 jam terakhir + walk-forward
- Grid: (12/48 vs 8/21) x up {8,10,12,14,16} x confirm {2,3,4,5} x dn {-8,-20,-25}
  x confirm_out {3,5,8} x step_in {1,3} x seed {first,mean} — dipilih di first12h.
- HASIL: plateau lebar up 14–16, confirm 2–5, dn -20: full dev +$13,0–13,6.
  FINAL: fast 12, slow 48, up +14, dn -20, confirm 2, confirm_out 5, mom None,
  seed first, step_in 1, churn_start 180.
- Angka final (replay eksak): FULL dev **+$13,56**, 30 trade, fee $1,61, maxDD 0,76%,
  0 rejected. First12h -$1,47, last12h +$12,60. Mengalahkan buy-and-hold full
  (+$10,40 gross, ~+$9,10 net) — bot menghindari penurunan -1,6% di tengah hari
  dan menangkap kenaikan +2,2% di akhir.
- Walk-forward 20 blok 4 jam: positif 4/20 (20%), mean -$0,08, min -$2,00, max +$11,79.
  SEMUA blok ≥20 trade (20–25) dan maxDD <1% — guardrail lolos di semua blok.
- JUJUR soal target mock "positif di ≥60% blok": TIDAK TERCAPAI dan secara struktural
  TIDAK MUNGKIN untuk bot long-only di data ini — hanya 9/20 blok yang drift-nya
  positif, dan hanya ~4–5 yang drift-nya cukup besar (>+0,3%) untuk menutup pajak
  guardrail $1,34 + lag entry. Maksimum realistis ~25–30%. Bot ini mencapai 20%.
  Target dev PnL >+$5 TERCAPAI (+$13,56). Target kalahkan house ema-cross: dicek
  via grade-local (menyusul).

