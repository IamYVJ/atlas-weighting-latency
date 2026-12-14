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
