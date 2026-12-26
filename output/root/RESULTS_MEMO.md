# Root panel — first results memo (prespecified rules)

Data: RIPE Atlas built-in pings to K-root (msm 1001) and F-root (msm 1004), 1–7 Dec 2025 UTC, four 15-min windows/day; cohort of 60 probes per country fixed on 1 Dec. Acquisition finished 10 Dec 2026 22:32 UTC, exit 0. 19 transient RIPEstat HTTP errors, all recovered on retry. Analysis: 1,500 paired two-stage bootstrap draws, seed 4729+country index.

**Decision: NO-GO** (historical data, 1,500 draws). DE passes as "material and robust", but no country in IN/BR/ZA is material-and-robust or within the precision margins.

## Audit (cells and lookups)

| Counter | Count |
|---|---|
| Validated cells | 14,694 of 16,800 possible (300 probes × 56) |
| BGP lookups with snapshot time | 7,474 (no echo-only responses) |
| no_route / ambiguous_origin / asn_mismatch | 175 / 112 / 24 |
| source_changed_in_cell / no_public_source | 24 / 2 |
| conflict_or_no_reply bursts | 601 |
| unstable_or_missing_probe_day | 18 |

## Coverage

| Country | Frame | Selected | Any valid | Complete | ASes | Retention | AS HHI | Eligible | Decision |
|---|---|---|---|---|---|---|---|---|---|
| IN | 146 | 60 | 57 | 37 | 24 | 0.62 | 0.056 | yes | inconclusive |
| BR | 87 | 60 | 53 | 45 | 31 | 0.75 | 0.050 | yes | inconclusive |
| ZA | 105 | 60 | 58 | 51 | 37 | 0.85 | 0.033 | yes | inconclusive |
| DE | 1,689 | 60 | 56 | 52 | 29 | 0.87 | 0.079 | yes | material and robust |
| US | 2,056 | 60 | 50 | 46 | 28 | 0.77 | 0.074 | yes | inconclusive |

Weakest cell per country (validated probes): IN 46, BR 49, ZA 55, DE 54, US 48 — all K-root. IN loses the most probes to completeness (57 → 37).

## p50 shift (AS-balanced minus probe-weighted)

| Country | Probe p50 (ms) | AS p50 (ms) | Δ ms [95% CI] | Δ % [95% CI] |
|---|---|---|---|---|
| IN | 14.91 | 15.67 | +0.76 [−2.04, +7.39] | +5.1 [−9.2, +51.9] |
| BR | 21.54 | 21.54 | 0.00 [−8.77, +8.22] | 0.0 [−29.6, +35.9] |
| ZA | 15.22 | 17.00 | +1.78 [−3.13, +21.11] | +11.7 [−17.6, +126.3] |
| DE | 10.87 | 5.89 | −4.97 [−8.97, 0.00] | −45.8 [−60.3, 0.0] |
| US | 40.04 | 34.35 | −5.69 [−17.97, +0.27] | −14.2 [−40.3, +0.9] |

p75/p95 are in estimates.csv. US p75/p95 and DE p75 are negative; IN p75 and ZA p75/p95 positive; IN p95 and DE p95 are exactly 0; BR is mixed. All intervals are wide.

## Robustness (leave one out, p50 Δ)

In leave_one_out.csv, `value=1001` means K-root slots were **removed** (F-root only remains).

- DE: every day omission −4.9 to −5.0 ms (≈ −46%); F-root only −2.05 ms (−28%), K-root only −5.67 ms (−45%). Passes.
- US: day omissions −4.9 to −6.1 ms (−12 to −15%); F-root only −2.18 ms (−36%); K-root only −4.64 ms (**−7%**), fails both thresholds → not robust.
- IN: F-root only +1.94 ms (+22%); all others ≤ +0.8 ms.
- ZA: ≈ +1.8 ms (+12%) for all day omissions; K-root only +2.47 ms (+12%); F-root only −0.02 ms.
- BR: Δ = 0.00 in every omission except F-root only (+4.08 ms); the quantile lands on the same probe under both weightings.

## Diagnosis: the pooled probe summary sits between two catchments

Most probes see very different RTTs to K-root and F-root, so the median of a probe's 56 cells (28 low, 28 high) is roughly the midpoint of the slowest cells to one service and the fastest cells to the other — it describes neither.

| Country | Complete probes | Median of probe K-root medians (ms) | Median of probe F-root medians (ms) | K > F + 5 ms | Pooled median strictly between, gap > 5 ms |
|---|---|---|---|---|---|
| IN | 37 | 19.7 | 8.6 | 22 | 26 |
| BR | 45 | 37.2 | 5.3 | 44 | 44 |
| ZA | 51 | 20.0 | 1.7 | 36 | 36 |
| DE | 52 | 12.9 | 7.5 | 22 | 23 |
| US | 46 | 64.5 | 6.4 | 45 | 45 |

The primary NO-GO stands as the prespecified result. The per-target analysis below is a separate, post-hoc analysis.

## Exploratory per-target analysis (post hoc; secondary_per_target.py → per_target/)

Same complete probes, estimators, seeds, 1,500 draws and thresholds; each probe summarised by its median over the 28 cells of one target; leave-one-day-out within target.

| Country | Target | Probe p50 | AS p50 | Δ ms [95% CI] | Δ % [95% CI] | Rule outcome |
|---|---|---|---|---|---|---|
| IN | K | 19.74 | 20.01 | +0.27 [−4.39, +13.34] | +1.4 [−22.2, +62.9] | inconclusive |
| IN | F | 8.65 | 10.59 | +1.94 [−2.03, +7.27] | +22.4 [−15.0, +169.6] | material & robust (CI spans 0) |
| BR | K | 37.19 | 37.19 | 0.00 [−13.48, +12.81] | 0.0 [−25.0, +33.9] | inconclusive |
| BR | F | 5.26 | 9.34 | +4.08 [−4.09, +7.80] | +77.5 [−43.0, +250.6] | material & robust (CI spans 0) |
| ZA | K | 19.96 | 22.43 | +2.47 [−5.92, +50.70] | +12.4 [−21.2, +179.4] | material & robust (CI spans 0) |
| ZA | F | 1.72 | 1.70 | −0.02 [−0.88, +0.07] | −1.3 [−33.7, +3.8] | inconclusive |
| DE | K | 12.71 | 7.04 | −5.67 [−9.55, 0.00] | −44.6 [−59.1, 0.0] | material & robust |
| DE | F | 7.38 | 5.33 | −2.05 [−7.00, 0.00] | −27.8 [−66.8, 0.0] | material & robust |
| US | K | 64.37 | 59.72 | −4.64 [−27.46, +13.76] | −7.2 [−36.4, +30.5] | inconclusive |
| US | F | 6.07 | 3.89 | −2.18 [−7.67, 0.00] | −35.9 [−65.9, 0.0] | material & robust |

Cautions: the materiality rule uses the point estimate only, so it passes with intervals that include 0. Percentages on F-root bases of 2–9 ms are large for 1–4 ms moves. Δ is discrete (intervals ending at exactly 0.00 mean ≥2.5% of draws pick the same probe under both weightings).

## AS concentration among complete probes

DE: AS3320 9 probes, AS3209 8, AS6805 5, AS8881 4; 24 of 29 ASes have one probe. US: AS7018 8, AS701 6, AS7922 5; 23 of 28 singletons. IN/BR/ZA top AS holds ≤5 probes.

## Reading

- The primary per-probe summary mixes two anycast catchments (see Diagnosis), so primary shifts mostly reflect where each AS's probes sit across that gap. Use the per-target analysis for direction.
- Per target, DE is negative for both services and US for F-root: probes in the few probe-dense access ISPs (AS3320, AS3209; AS7018, AS701) are slower to these roots than the many single-probe ASes. IN/BR/ZA point estimates lean positive, all with intervals spanning 0.
- In IN, BR, ZA the cohort is already spread thin (HHI ≤ 0.056), so the two weightings differ little in principle, and with 37–51 complete probes the intervals are too wide either to detect or rule out a 10% shift.
- Several intervals end exactly at 0 and BR's Δ is exactly 0: with ~40–50 probe summaries the weighted median often lands on the same probe, so Δ is discrete. Worth stating in the paper.
- Precision, not coverage, is the bottleneck. All five countries passed coverage.

---

# Anchor panel — prespecified result

**Decision: NO-GO — insufficient coverage in all five countries.** Acquisition finished cleanly (exit 0).

| Item | Value |
|---|---|
| Screen size | 10 registry pages × 100 links; 177 candidates passed the metadata screen, 88 non-mesh |
| Selected targets (two lowest non-mesh IDs, distinct addresses) | msm 9181148 → fi-tmp-as719 (193.65.45.86); msm 9181657 → no-osl-as39029 (registry address 87.238.48.84) |
| Participants per measurement (current metadata) | 293 and 95 probes |
| Cohort probes with any result | 3 of 300 |
| Validated cells | 28 of 16,800 (ZA: 1 probe with any valid cell; all others 0) |
| destination_other_or_missing | 224, all from 9181657, whose Dec 2025 results report 87.238.48.243 |

Coverage table (output/anchor/coverage.csv): complete probes 0 in every country; retention 0.

Two causes:
1. Anchoring measurements run from small fixed participant sets, so an ordinary-probe cohort barely overlaps them. This alone makes the panel infeasible for this design.
2. The screen checks the destination against **current** registry metadata. The Norway anchor's address in December 2025 (87.238.48.243) differs from today's registry entry (87.238.48.84), so all its results were excluded. Even with a historical address check, cause 1 would leave coverage near zero.

The per-target script produced empty tables (no eligible country), as expected.

---

# Robustness checks (post hoc, 14 December 2026)

Plan: `ROBUSTNESS_PLAN.md`. Tables: `output/root/robustness/`. The NO-GO does not change.

- **User weighting (APNIC, 1 Dec 2025).** Raises DE and US medians for both services; AS balancing lowers them. User minus probe, F-root: DE +5.33 [0.52, 10.39], US +8.12 [1.61, 14.86]. User minus AS-balanced: DE K +10.15 [1.52, 18.91], DE F +7.38 [2.00, 12.79], US F +10.30 [3.04, 15.18]. Signs hold with any one AS left out. IN, BR and ZA are unusable: weights amount to 2.4-3.9 ASes, and BR and ZA cover 29% and 35% of users.
- **Network type.** Access ASes (at least 0.1% of users) hold 60% of DE probes but 28% of DE ASes (US 67% and 46%) and are slower.
- **Interval coverage.** 88-100% for the AS-balanced shift, 78-99% for the user-weighted one (worst in ZA).
- **Sample cap.** Probe-to-AS weight distance: DE 0.61 in the full frame against 0.37 among complete probes; US 0.54 against 0.32.
- **Correction.** The earlier statement that the cap understates AS concentration in DE and US was wrong: HHI is lower in both full frames.

## Addendum 2 (18 December 2026): site intervals, multiple testing, locations

- **Holm correction, 30 per-service tests.** Only US F-root user-weighted minus AS-balanced survives (+10.30 ms, p < 0.001). The German user-weighted results do not (p = 0.011-0.025 unadjusted).
- **Site comparisons, multi minus single-probe-AS** (`robustness/same_site.csv`):

| Comparison | Difference [95% interval] |
|---|---|
| US Miami | -13.3 ms [-32.1, +13.0] |
| US K share routed abroad | 0.32 [-0.12, 0.68] |
| DE K Frankfurt | +10.2 ms [3.0, 14.3] (the only one surviving Holm; 3 ASes in the multi group) |
| DE F Cloudflare Frankfurt | +6.8 ms [-2.9, +13.8] |
| ZA Johannesburg | +15.4 ms [-11.9, +26.9] |

- **Misreported locations.** Two complete BR probes (1009309, 1011323) are on the 1 Dec, 15 Dec and 1 Jan lists. Without them BR stays inconclusive.

## Addendum 3 (18 December 2026): items 17-20 of the robustness plan

All exploratory. Plan: `ROBUSTNESS_PLAN.md`, addenda 3 and 4, committed before computing.

- **Ten more root letters** (`secondary_roots.py`, `secondary_letters.py` → `letters/`). Same cohort and windows. Audit: 73,122 valid cells; no result came from an address other than the measurement's `target_ip`. Every country-letter panel passes coverage (37-52 probes, 24-37 ASes). Completeness is per letter (28 cells), so the K and F rows differ from `per_target/` where the 56-cell rule removed probes: India F-root has 40 probes (p50 4.64 ms) here against 37 (8.65 ms) in Table 1. The other K and F rows match.

| Country | U-A > 0 | U-A interval excludes 0 | A-P < 0 | U-P > 0 |
|---|---|---|---|---|
| IN | 9 / 12 | 1 | 2 | 9 |
| BR | 9 / 12 | 4 | 5 | 9 |
| ZA | 9 / 12 | 0 | 6 | 9 |
| DE | 12 / 12 | 8 | 12 | 12 |
| US | 11 / 12 | 2 (F, E) | 4 | 11 |

  Germany: U-A from +0.9 (I-root) to +10.2 ms (K-root). US: L-root U-A is -12.5 ms. The letters share probes, ASes and weights, so this is one panel seen through twelve catchments, not twelve replications. Holm over the 120 U-P and U-A tests (family C) keeps US F U-A, US E U-P and US E U-A, but the result is set by bootstrap resolution: with 1,500 draws the smallest non-zero two-sided p is 2/1500 = 0.0013, above the first Holm threshold 0.05/120 = 0.0004, so only rows with p = 0 can survive. BR A and J (p = 0.0013) could not pass whatever the data. We did not rerun with more draws.
- **User-weight sensitivity** (`secondary_users.py` → `users/`). With each AS's user share multiplied by an independent log-normal factor (sigma = ln 1.2), every DE and US U-P and U-A sign held in all 1,000 draws. APNIC estimates dated 1 November 2025 and 1 January 2026 give the same points. PeeringDB "Cable/DSL/ISP" agrees with the APNIC 0.1% rule for 2 of 8 DE and 7 of 13 US access ASes; the rule calls Hetzner, IONOS, netcup and Amazon access, and PeeringDB calls Deutsche Telekom NSP. Within PeeringDB access ASes the AS-balanced minus probe shift is DE K -4.39, DE F -4.9 [-9.06, 0], US F -8.11 [-10, 0] (+2.9 under the APNIC rule), US K -11.5.
- **Power** (`secondary_power.py` → `power/`). U-A F-root, 200 simulated datasets per cell:

| Country | Model | 60 probes | 200 probes | Full frame |
|---|---|---|---|---|
| DE | class donor | 0.06 | 0.095 | 0.135 |
| DE | observed AS (addendum 4, post hoc) | 0.69 | 0.82 | 0.815 |
| US | class donor | 0.175 | 0.385 | 0.51 |
| US | observed AS (addendum 4, post hoc) | 0.845 | 0.965 | 0.945 |

  Interval width barely shrinks beyond 200 probes because a few ISPs carry most of the user weight. The observed-AS model reuses the pilot's own measurements and is optimistic.
- **Bulk attribution** (`secondary_attribution.py` → `attribution.json`). 15,005 cells. Agreement on "valid" 98.46%, below the 99% bar, so the confirmation design keeps per-cell RIPEstat checks. Every RIPEstat-valid cell is prefix2as-valid; the disagreements are 175 RIPEstat no-route and 56 ambiguous-origin cells that prefix2as calls valid.

## Addendum 5 (26 December 2026): item 21, false-positive rate of the confirmation test

`secondary_size.py` -> `power/size.csv`. 1,000 datasets per country in which latency is unrelated to user share, 200-probe design.

| Country | Rejected at 0.0125 | Rejected at 0.025 | Median U-A |
|---|---|---|---|
| DE | 0.015 | 0.031 | 0.0 ms |
| US | 0.005 | 0.008 | 0.0 ms |

Both are below the limit of twice the nominal level set beforehand, so the test is kept.
