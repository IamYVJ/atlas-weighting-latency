# Whose Latency? Probe-, Network- and User-Weighted Country Estimates on RIPE Atlas

Code and processed data for the paper of the same title by Varidhi Jain and Yashvardhan Jain.

The study asks how much a country's median round-trip time (RTT) from RIPE Atlas changes when every represented autonomous system (AS) gets equal weight instead of every probe, holding probes, destinations and time windows fixed. It uses one week (1–7 December 2025 UTC) of archived Atlas built-in pings to K-root and F-root from up to 60 probes in each of India, Brazil, South Africa, Germany and the United States.

## Results in brief

- **Prespecified decision: NO-GO.** All five countries pass the coverage rules; only Germany shows a material and robust median shift (−5.0 ms, −46%). India, Brazil and South Africa are too imprecise to detect or exclude a 10% change.
- **Pitfall:** most probes reach K-root and F-root through very different catchments, so a per-probe median pooled over both services describes neither.
- **Exploratory, user weighting:** weighting ASes by APNIC user estimates gives higher German and US medians than probe weighting, while equal AS weighting gives lower ones. For F-root the intervals exclude zero in both countries; for K-root in the US the result is inconclusive. User-weighted figures for India, Brazil and South Africa rest on too few networks to use.
- **Exploratory, twelve root letters:** on the same probes, the user-weighted median exceeds the AS-balanced one for all twelve root letters in Germany (8 intervals exclude zero) and 11 of 12 in the US (2 exclude zero). In Germany AS balancing lowers the median for every letter; in the US only for four. The letters share probes and weights, so this is one panel seen through twelve catchments, not twelve replications.
- **Exploratory:** per-service shifts and site identification (CHAOS `hostname.bind`) separate catchment from access-network effects.
- **Anchor panel:** Atlas anchoring measurements barely overlap an ordinary-probe cohort (3 of 300 probes), so it fails coverage.

Full numbers: [`output/root/RESULTS_MEMO.md`](output/root/RESULTS_MEMO.md).

## Repository layout

| Path | Contents |
|---|---|
| `acquire.py` | Historical acquisition: probe archive, deterministic cohort, ping results, dated BGP origin validation, checksummed cache with retries. Public GET requests only. |
| `analyze.py` | Prespecified analysis: common-support panel, probe-weighted and AS-balanced quantiles, paired two-stage cluster bootstrap, leave-one-out checks, decision rules. |
| `secondary_per_target.py` | Exploratory (post hoc) per-service analysis with the same estimators, seeds and thresholds. |
| `secondary_sites.py` | Exploratory (post hoc) anycast site identification from Atlas built-in measurements 10301 and 10304. |
| `robustness.py` | Exploratory (post hoc) user weighting, network type, alternative estimators, interval coverage and sample-cap checks. |
| `secondary_roots.py` | Acquisition for the other ten root letters (A–E, H–J, L, M) with the same cohort, windows and BGP validation (`acquire.py` unchanged). |
| `secondary_letters.py` | Per-letter probe, AS-balanced and user-weighted p50 with paired intervals and a Holm family (robustness plan item 17). |
| `secondary_users.py` | Sensitivity of the user weights: log-normal noise, other APNIC dates, PeeringDB network type (item 18). |
| `secondary_power.py` | Power simulation for a confirmation week (item 19 and addendum 4). |
| `secondary_attribution.py` | Agreement between RIPEstat origin checks and CAIDA RouteViews prefix2as (item 20). Needs the raw cache and the CAIDA files, neither of which is included. |
| `ROBUSTNESS_PLAN.md` | What those checks are, written before they were run, with dated addenda for checks added afterwards. |
| `secondary_size.py` | False-positive rate of the confirmation test under a simulated null (item 21). |
| `CONFIRMATION_PLAN.md` | Analysis plan for a confirmation week, 11–17 January 2027. Frozen on 28 December 2026 (tag `confirmation-plan-v1`). |
| `confirm.py` | Implements that plan: `users`, `acquire`, `analyze`, and a `trial` that prints counts only. |
| `data/` | Offline inputs for the exploratory scripts: APNIC per-AS user estimates dated 1 November 2025, 1 December 2025 and 1 January 2026, the probe frame (probe ID, country, ASN), source-address change counts, and which cohort probes appear on the [misreported-location lists](https://github.com/kizhikevich/violating_ripe_probes) (Izhikevich et al., IMC 2026). |
| `figures.py` | Paper figures. |
| `test_pipeline.py`, `test_robustness.py`, `test_confirm.py` | Offline regression tests (11, 8 and 11). |
| `work/2025-12-01/{root,anchor,roots12}/dataset.json` | Processed, validated per-cell RTTs: country, probe ID, ASN, measurement ID, window start, cell RTT (ms), plus cohort, frame sizes and audit counters. |
| `output/` | All tables, figures and decisions produced from those datasets. |

The raw download cache (`work/cache/`) is **not** included: it contains probe source IP addresses. Some probes here are marked non-public by their hosts. For all probes we include only the ID, country, ASN, RTTs and results derived from them; the IDs, countries and ASNs are in the public RIPE Atlas probe archive. Everything else can be regenerated from public RIPE NCC and APNIC data.

## Reproduce

Python 3.12, with the pinned dependencies in `requirements.txt`:

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
python -m unittest -v                            # 30 tests, offline
```

Re-run the analyses from the included datasets (no network access needed):

```
python analyze.py work/2025-12-01/root/dataset.json output/root
python secondary_per_target.py work/2025-12-01/root/dataset.json output/root/per_target
python analyze.py work/2025-12-01/anchor/dataset.json output/anchor
python robustness.py work/2025-12-01/root/dataset.json output/root/robustness
python secondary_letters.py output/root/letters
python secondary_users.py work/2025-12-01/root/dataset.json output/root/users
python secondary_power.py work/2025-12-01/root/dataset.json output/root/power
python secondary_size.py work/2025-12-01/root/dataset.json output/root/power
python figures.py
```

Re-acquire from scratch (several hours; needs HTTPS access to atlas.ripe.net, ftp.ripe.net and stat.ripe.net):

```
python acquire.py --start 2025-12-01 --panel root
python acquire.py --start 2025-12-01 --panel anchor --discover
python acquire.py --start 2025-12-01 --panel anchor
python secondary_sites.py work/2025-12-01/root/dataset.json output/root/sites
python robustness.py work/2025-12-01/root/dataset.json output/root/robustness --prepare
python secondary_roots.py --start 2025-12-01
python secondary_users.py work/2025-12-01/root/dataset.json output/root/users --prepare
python secondary_attribution.py work/2025-12-01/root/dataset.json output/root/attribution.json
```

`secondary_sites.py`, `secondary_roots.py` and the `--prepare` steps download into the same cache, so they need network access; `--prepare` also needs stats.labs.apnic.net, and `secondary_users.py --prepare` needs www.peeringdb.com. The PeeringDB network types are not included; `--prepare` downloads the current ones to `data/peeringdb_types.json`. Without that file, `secondary_users.py` skips the PeeringDB check and leaves its table unchanged. Our results use a copy downloaded on 18 December 2026, so a later download may differ. `secondary_attribution.py` reads the raw cache and the CAIDA RouteViews prefix2as files for 1–7 December 2025 in `work/pfx2as/`, which you must download yourself under CAIDA's terms.

The AS-balanced intervals in `output/root/robustness/shifts.csv` use a separate bootstrap draw stream and differ slightly from `output/root/per_target/`. The paper's Table 1 uses `per_target/`.

## Data sources

RIPE Atlas built-in measurements 1001 and 1004 (IPv4 ping to K-root and F-root), 1005, 1006, 1008–1013, 1015 and 1016 (IPv4 ping to the other ten root letters) and 10301 and 10304 (CHAOS `hostname.bind`), the RIPE Atlas daily probe archive, and RIPEstat BGP state. All are public RIPE NCC data. Per-AS user estimates dated 1 November 2025, 1 December 2025 and 1 January 2026 come from [APNIC Labs](https://stats.labs.apnic.net/aspop) and are used with attribution. Network types come from the [PeeringDB](https://www.peeringdb.com/) public API and are not redistributed here. The attribution check uses [CAIDA RouteViews prefix2as](https://www.caida.org/catalog/datasets/routeviews-prefix2as/) files, which are not redistributed here.

## Licence

Code: MIT (see `LICENSE`). Our processed data and outputs: CC BY 4.0, as far as our own rights go. The underlying measurements stay subject to the [RIPE Atlas terms](https://www.ripe.net/about-us/legal/ripe-atlas-service-terms-and-conditions/), under which commercial use needs prior permission from the RIPE NCC. The files `data/apnic_*.json` are (C) APNIC Pty/Ltd, re-use with attribution permitted.

## Citation

See `CITATION.cff`.
