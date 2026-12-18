# Confirmation week: analysis plan

**Status: DRAFT, not yet frozen.** It is frozen by a tagged commit and a public timestamp before 2027-01-11 00:00 UTC. Measurements for the week do not exist when it is frozen. After that, any change is listed under "Deviations" with its date and reason.

## Purpose

The pilot (1-7 December 2025) found one result that survived correction for 30 exploratory tests: for F-root in the US, the user-weighted median RTT exceeded the AS-balanced median by 10.3 ms. That analysis was chosen after seeing the data. This plan tests it, and the German counterpart, on a new week chosen in advance.

## Data

| Item | Rule |
|---|---|
| Week | 11-17 January 2027 UTC; windows of 15 minutes starting at 00:00, 06:00, 12:00 and 18:00 each day (28 per destination) |
| Countries | DE and US (hypotheses); IN, BR and ZA are reported descriptively with 60 probes, as in the pilot |
| Frame | RIPE Atlas probe archive of 11 January 2027: connected, non-anchor, with country code and IPv4 ASN |
| Sample | Up to 200 probes per country for DE and US, ordered by SHA-256 of `atlas-confirm-2027/<probe id>`; 60 for IN, BR and ZA. This is a fresh ordering, so the sample overlaps the pilot's only by chance |
| Destinations | Built-in IPv4 pings to F-root (1004) for the hypotheses; K-root (1001) and A, B, C, D, E, H, I, J, L, M (1009, 1010, 1011, 1012, 1013, 1015, 1005, 1016, 1008, 1006) as secondary |
| Cleaning and attribution | Identical to the pilot (`acquire.py`), including the per-cell RIPEstat BGP check. The cheaper prefix2as method agreed on 98.5% of pilot cells, below the 99% bar set in advance, so it is not used |
| Completeness | Per destination: a probe needs all 28 cells for that destination |
| User weights | APNIC per-AS user estimates dated 01/01/2027, country rows only, fetched and committed before the week starts. An AS's weight is split equally among its complete probes; ASes without an estimate get zero weight |

## Hypotheses

- **H1 (US)** and **H2 (DE):** the user-weighted F-root p50 (weighted inverse empirical CDF of per-probe medians) is greater than the AS-balanced F-root p50.

**Test.** We use the paired two-stage cluster bootstrap from the pilot: resample ASes, then probes within ASes. It uses 2,000 draws with seed 2027, and draws in which no user weight is resampled are dropped. Holm's procedure runs over H1 and H2. The hypothesis with the smaller one-sided bootstrap p-value is tested first, at a one-sided level of 0.025. If it is rejected, the other is tested at 0.05. A hypothesis is confirmed if its one-sided p-value, the share of draws with a difference of 0 or less, is at or below its Holm level.

**Coverage.** A country needs at least 20 complete F-root probes and at least 10 represented ASes. Otherwise its hypothesis is "not tested" and counts as not confirmed.

**Expected power.** This comes from the pilot simulation (`secondary_power.py`). With 200 probes, power is 39-97% for H1 and 10-82% for H2. The lower figure in each range assumes latency depends only on network type; the higher assumes the pilot's networks keep their measured latency.

## Secondary, descriptive

All of these are reported, and none is claimed as confirmatory:

- the probe-weighted, AS-balanced and user-weighted p50 for every country and destination;
- U-P and A-P;
- the number of destinations with U-A > 0 per country;
- the share of users covered and the effective number of ASes.

Note, 18 December 2026: the pilot's twelve-letter check (robustness plan item 17) finished after this draft was written. It does not change the hypotheses: F-root stays primary, and E-root, which also looked strong in the US, is not promoted. In the pilot, Holm over 120 secondary tests with 1,500 draws could pass only p = 0, so the secondary letters here get no multiplicity correction and are reported descriptively.

## Reporting

All outcomes are reported in the paper, whether H1 and H2 are confirmed, not confirmed, or not tested. If neither is confirmed, the paper will say that the pilot's user-weighting result did not replicate.

## Deviations

None yet.
