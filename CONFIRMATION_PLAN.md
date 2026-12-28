# Confirmation week: analysis plan

**Status: FROZEN on 28 December 2026** by the tagged commit `confirmation-plan-v1`, which also holds the code that implements it, `confirm.py`. Measurements for the week (from 2027-01-11 00:00 UTC) did not exist when it was frozen. Any later change is listed under "Deviations" with its date and reason.

## Purpose

The pilot (1-7 December 2025) found one result that survived correction for 30 exploratory tests: for F-root in the US, the user-weighted median RTT exceeded the AS-balanced median by 10.3 ms. That analysis was chosen after seeing the data. This plan tests it, and the German counterpart, on a new week chosen in advance.

## Data

| Item | Rule |
|---|---|
| Week | 11-17 January 2027 UTC; windows of 15 minutes starting at 00:00, 06:00, 12:00 and 18:00 each day (28 per destination) |
| Countries | DE and US (hypotheses); IN, BR and ZA are reported descriptively with 60 probes, as in the pilot |
| Frame | RIPE Atlas probe archive of 11 January 2027: connected, non-anchor, with country code and IPv4 ASN |
| Sample | Up to 200 probes per country for DE and US, ordered by SHA-256 of `atlas-confirm-2027/<probe id>`; 60 for IN, BR and ZA. This is a fresh ordering, so the sample overlaps the pilot's probes only by chance. Many of the same networks will appear again |
| Destinations | Built-in IPv4 pings to F-root (1004) for the hypotheses; K-root (1001) and A, B, C, D, E, H, I, J, L, M (1009, 1010, 1011, 1012, 1013, 1015, 1005, 1016, 1008, 1006) as secondary. The addresses are fixed in `confirm.py`; results to any other address are excluded and counted |
| Download | From 19 January 2027 00:00 UTC, so that late results are included |
| Cleaning and attribution | Identical to the pilot (`acquire.py`), including the per-cell RIPEstat BGP check. The cheaper prefix2as method agreed on 98.5% of pilot cells, below the 99% bar set in advance, so it is not used |
| Completeness | Per destination: a probe needs all 28 cells for that destination |
| User weights | APNIC per-AS user estimates dated 01/01/2027, country rows only, fetched and committed before the week starts. If APNIC does not serve that date by 8 January, we use the latest date it serves before 11 January and list this as a deviation. An AS's weight is split equally among its complete probes; ASes without an estimate get zero weight |

## Hypotheses

- **H1 (US)** and **H2 (DE):** the user-weighted F-root p50 (weighted inverse empirical CDF of per-probe medians) is greater than the AS-balanced F-root p50.

**Test.** We use the paired two-stage cluster bootstrap from the pilot: resample ASes, then probes within ASes. It uses 2,000 draws with seed 2027 for every country and destination, and draws in which no user weight is resampled are dropped. The one-sided p-value is the share of kept draws with a difference of 0 or less. Holm's procedure runs over H1 and H2 at a one-sided family-wise level of 0.025, which matches the two-sided 95% intervals reported elsewhere. The hypothesis with the smaller p-value is tested first, at 0.0125. If it is rejected, the other is tested at 0.025. A hypothesis is confirmed if it is rejected in this procedure.

**Coverage.** A country needs at least 20 complete F-root probes and at least 10 represented ASes. Otherwise its hypothesis is "not tested" and counts as not confirmed. The other hypothesis is then still tested at 0.0125.

**Expected power.** This comes from the pilot simulation (`secondary_power.py`). With 200 probes, power at a one-sided level of 0.0125 is 39-97% for H1 and 10-82% for H2. The lower figure in each range assumes latency depends only on network type; the higher assumes the pilot's networks keep their measured latency.

**False positives.** In 1,000 simulated datasets per country with latency unrelated to user share (`secondary_size.py`), the test rejected at 0.0125 in 1.5% of cases for DE and 0.5% for US, and at 0.025 in 3.1% and 0.8%. The limit set beforehand was twice the nominal level.

## Secondary, descriptive

All of these are reported, and none is claimed as confirmatory:

- the probe-weighted, AS-balanced and user-weighted p50 for every country and destination;
- U-P and A-P;
- the number of destinations with U-A > 0 per country;
- the share of users covered and the effective number of ASes;
- for F-root in DE and US, U-A without the probes that were in the pilot's cohort, without each AS in turn, and without probes flagged as misreporting their location. The flags are the lists dated 15 January and 1 February 2027 in github.com/kizhikevich/violating_ripe_probes, if published. Flagged probes stay in the main test, and no probe is removed for suspected DNS interception.

Note, 18 December 2026: the pilot's twelve-letter check (robustness plan item 17) finished after the first draft of this plan was written. It does not change the hypotheses: F-root stays primary, and E-root, which also looked strong in the US, is not promoted. In the pilot, Holm over 120 secondary tests with 1,500 draws could pass only p = 0, so the secondary letters here get no multiplicity correction and are reported descriptively.

## Code check before freezing

On the pilot's data, `confirm.py` reproduces the point estimates for all 60 country-letter pairs in `output/root/letters/letters.csv`. A live trial on 15 December 2026 used one window and 15 probes outside the sample this rule would draw on that day. It returned all 180 possible cells. Only counts were printed, not latencies.

Before freezing, the family-wise level was tightened from 0.05 to 0.025, one-sided (26 December 2026). `confirm.py` was also changed to fetch the destination addresses afresh before the download instead of reusing answers saved by the trial (28 December 2026).

## Reporting

All outcomes are reported in the paper, whether H1 and H2 are confirmed, not confirmed, or not tested. If neither is confirmed, the paper will say that the pilot's user-weighting result did not replicate.

## Deviations

None yet.
