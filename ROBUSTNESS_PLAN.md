# Robustness plan (post hoc, written 14 December 2026)

Written after the prespecified, per-service and site results were known, and before any analysis below was computed. Everything here is exploratory. `analyze.py`, its thresholds and the NO-GO decision do not change. All results are reported, whatever their direction.

Data: the existing root panel, per service (K-root 1001, F-root 1004). Probe summary: median of the probe's cells for that service. Bootstrap: the same two-stage scheme, 1,500 draws, seed 4729 + country index, percentile 95% intervals, paired differences.

1. **User weighting.** APNIC per-AS user estimates for each country, dated 01/12/2025. An AS gets weight proportional to its estimated users in that country, split equally among its complete probes. ASes absent from APNIC get weight zero. Report the p50 shift against probe weighting, the probes dropped, and the share of the country's estimated users in the represented ASes.
2. **Network type.** An AS is "access" if APNIC attributes at least 0.1% of the country's estimated users to it, otherwise "other". Sensitivity threshold: 0.01%. Report the weight each scheme gives each class, the median RTT by class, and the AS-balanced minus probe-weighted p50 shift recomputed within access ASes only. Repeat the Frankfurt same-site comparison by class.
3. **Interval-based materiality.** Count the p50 shifts whose 95% interval excludes zero.
4. **Discreteness.** Recompute the shift with (a) a midpoint-interpolated weighted median and (b) a weighted geometric mean.
5. **Bootstrap coverage.** Treat the observed complete probes as the population with known shift. Draw 1,000 pseudo-samples by resampling whole ASes, build a 1,000-draw two-stage percentile interval in each, and report how often the nominal 95% interval contains the known shift.
6. **Complete-case rule.** Replace 28 of 28 cells per service with at least 26 of 28.
7. **Interception.** Drop the two South African probes whose DNS answers came from a local cache (62590, 61480).
8. **Sample cap.** Compare AS concentration (HHI, top-AS share, share of probes in single-probe ASes) and the total-variation distance between probe and AS-balanced weights in the full frame, the 60 selected probes and the complete probes.
9. **Source stability.** Count how often a cohort probe's public source address changes within a day, to judge whether a larger run could validate each address once per day.

## Addendum, 14 December 2026, after seeing the results of items 1-9

User weighting moved the German and US medians up while AS balancing moved them down. These checks were added because of that result:

10. Bootstrap coverage (as item 5) for the user-weighted shift.
11. User-weighted shift after leaving out each AS in turn, to see whether one large ISP drives it.
12. User-weighted minus AS-balanced p50, with paired intervals.
13. Interpolated-median version of the user-weighted shift.

The Frankfurt table in item 2 was empty on the first run because of a comparison bug in `robustness.py` (a NumPy boolean tested with `is`). It was fixed and rerun.

## Addendum 2, 18 December 2026, written before computing items 14-16

Added in response to reviewer-style questions about uncorrected comparisons and host-declared locations.

14. **Intervals for same-site comparisons.** These are the comparisons in the paper: US K-root at Miami (`us-mia`), German K-root at Frankfurt (`de-fra`), German F-root at Cloudflare Frankfurt (`fra/cf`) and South African K-root at Johannesburg (`za-jnb`). For each, the difference in median per-service probe RTT between probes in multi-probe ASes and probes in single-probe ASes, with groups as in `secondary_sites.py`. We also compare the share of US K-root probes whose modal site is outside the US, multi-probe minus single-probe. The interval resamples each group separately in two stages (ASes, then probes within each drawn AS), with 1,500 draws, seed 4729 and percentile 95% intervals. We report the number of ASes in each group.
15. **Multiple testing.** Family A has 30 tests: AS-balanced minus probe, user minus probe, and user minus AS-balanced, each p50, for 5 countries and 2 services. It uses the draws behind `shifts.csv`. Family B has the 5 tests in item 14. The two-sided bootstrap p-value is min(1, 2 × min(share of draws ≤ 0, share ≥ 0)). We apply Holm's procedure at a family-wise level of 0.05 to each family separately and report which tests survive.
16. **Misreported locations.** The source is the lists in github.com/kizhikevich/violating_ripe_probes at commit abd1930. Each list names the probes flagged since the previous list. Primary: the list dated 2025-12-15, which covers 1-7 December 2025. Sensitivity: the union of the lists dated 2025-12-01, 2025-12-15 and 2026-01-01. Any flagged complete probe is reported. If there is one, we recompute the per-service AS-balanced and user-weighted shifts without the flagged probes. The prespecified decision does not change.

## Addendum 3, 18 December 2026, written before computing items 17-20

All four items are exploratory. Item 19 also sizes the planned confirmation week, and item 20 tests a cheaper attribution method for it.

17. **Other root letters.** Atlas built-in IPv4 pings to A (1009), B (1010), C (1011), D (1012), E (1013), H (1015), I (1005), J (1016), L (1008) and M (1006). The expected destination is the measurement's `target_ip`, and results to any other address are excluded and counted. Same cohort, windows, cleaning and dated BGP attribution as the primary panel (`acquire.acquire` with the target list substituted; `acquire.py` itself is not changed). Per letter, a probe is complete with all 28 cells for that letter. For each letter and country we compute the probe-weighted, AS-balanced and user-weighted p50 and the paired intervals for U-P, A-P and U-A, with the same bootstrap and seeds. Summary: per country, the number of letters with U-A > 0 and with A-P < 0. Family C for Holm: U-A and U-P for every letter and country that passes the coverage rule (at least 20 complete probes and 10 ASes).
18. **Sensitivity of the user weights.** (a) Multiply each AS's user share by an independent log-normal factor with sigma = ln 1.2, matching APNIC's statement of about 20% overall uncertainty in users per ISP. Take 1,000 draws for K and F in every country, and report the share of draws that keep the sign of the U-P and U-A point estimates, and their 2.5-97.5% range. (b) Repeat the user-weighted estimates with APNIC estimates dated 01/11/2025 and 01/01/2026. (c) PeeringDB network type: an AS is access if its `info_types` includes "Cable/DSL/ISP". Report agreement with the APNIC 0.1% rule, and the AS-balanced minus probe shift within PeeringDB access ASes. ASes missing from PeeringDB are reported as unknown.
19. **Power for a confirmation week.** Estimand: U-A F-root p50 in DE and US. Simulated population: every probe in the 1 December 2025 frame with its ASN and APNIC user share. Each frame AS gets a donor AS drawn at random from complete cohort ASes of the same class (APNIC access rule, 0.1%), and the frame AS's probes take F-root summaries drawn with replacement from the donor's probes. 80% of probes are kept at random, matching cohort retention. Designs: a 60-probe cap (SHA order as now), a 200-probe cap, and the full frame. Each design gets 200 simulated datasets, each with a 1,000-draw two-stage bootstrap. Power is the share whose 97.5% interval (Holm over two countries, worst case) lies above zero. Assumption to state: latency depends on network class and donor only.
20. **Bulk attribution.** For every cohort cell in the existing root dataset's cache with a single public source, compare the RIPEstat origin decision (valid / not valid) with a decision from the CAIDA RouteViews prefix2as file for the same UTC day (longest match, single origin equal to the archive ASN). Report agreement. If agreement on "valid" is at least 99%, the confirmation design may use prefix2as and report this as a change from the pilot.

## Addendum 4, 18 December 2026, after seeing item 19

The class-donor model in item 19 replaces every AS, including the large ISPs that carry most of the user weight, with a random donor of the same class. That removes AS-specific latency, which is what the pilot's user-weighted shift rests on. We therefore add a second model, chosen after seeing the first result: an AS observed in the pilot keeps its own probes' F-root summaries, and only unobserved ASes get a class donor. Everything else is as in item 19. Both models are reported.

## Addendum 5, 26 December 2026, written before computing item 21

21. **False-positive rate of the confirmation test.** The user weights rest on a few large ISPs, so the cluster bootstrap could reject too often. We simulate the 200-probe design of item 19 for DE and US under a null in which latency is unrelated to user share: every frame AS draws a donor AS at random from all complete pilot ASes, whatever its class or size, and its probes draw F-root summaries from that donor. The user-weighted and AS-balanced medians then have no systematic difference. 1,000 simulated datasets per country, 1,000 bootstrap draws each, 80% of probes kept. We report the share of datasets whose one-sided p-value (share of draws with U-A at or below 0) is at most 0.0125 and at most 0.025. If either share exceeds twice its nominal level, the test is changed before the plan is frozen, and the change is recorded in the plan.
