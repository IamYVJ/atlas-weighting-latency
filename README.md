# Whose Latency? Probe-, Network- and User-Weighted Country Estimates on RIPE Atlas

Code and processed data for the paper of the same title by Varidhi Jain and Yashvardhan Jain.

The study asks how much a country's median round-trip time (RTT) from RIPE Atlas changes when every represented autonomous system (AS) gets equal weight instead of every probe, holding probes, destinations and time windows fixed. It uses one week (1–7 December 2025 UTC) of archived Atlas built-in pings to K-root and F-root from up to 60 probes in each of India, Brazil, South Africa, Germany and the United States.

## Results in brief

- **Prespecified decision: NO-GO.** All five countries pass the coverage rules; only Germany shows a material and robust median shift (−5.0 ms, −46%). India, Brazil and South Africa are too imprecise to detect or exclude a 10% change.
- **Pitfall:** most probes reach K-root and F-root through very different catchments, so a per-probe median pooled over both services describes neither.
- **Exploratory, user weighting:** weighting ASes by APNIC user estimates gives higher German and US medians than probe weighting, while equal AS weighting gives lower ones. For F-root the intervals exclude zero in both countries; for K-root in the US the result is inconclusive. User-weighted figures for India, Brazil and South Africa rest on too few networks to use.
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
| `ROBUSTNESS_PLAN.md` | What those checks are, written before they were run, with a dated addendum for checks added afterwards. |
| `data/` | Inputs for `robustness.py`: APNIC per-AS user estimates dated 1 December 2025, the probe frame (probe ID, country, ASN), source-address change counts, and which cohort probes appear on the [misreported-location lists](https://github.com/kizhikevich/violating_ripe_probes) (Izhikevich et al., IMC 2026). |
| `figures.py` | Paper figures. |
| `test_pipeline.py`, `test_robustness.py` | Offline synthetic regression tests (11 and 6). |
| `work/2025-12-01/{root,anchor}/dataset.json` | Processed, validated per-cell RTTs: country, probe ID, ASN, measurement ID, window start, cell RTT (ms), plus cohort, frame sizes and audit counters. |
| `output/` | All tables, figures and decisions produced from those datasets. |

The raw download cache (`work/cache/`) is **not** included: it contains probe source IP addresses. Everything else can be regenerated from public RIPE NCC and APNIC data.

## Reproduce

Python 3.12, with the pinned dependencies in `requirements.txt`:

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt        # Windows: .venv\Scripts\pip
python -m unittest -v                            # 17 tests, offline
```

Re-run the analyses from the included datasets (no network access needed):

```
python analyze.py work/2025-12-01/root/dataset.json output/root
python secondary_per_target.py work/2025-12-01/root/dataset.json output/root/per_target
python analyze.py work/2025-12-01/anchor/dataset.json output/anchor
python robustness.py work/2025-12-01/root/dataset.json output/root/robustness
python figures.py
```

Re-acquire from scratch (several hours; needs HTTPS access to atlas.ripe.net, ftp.ripe.net and stat.ripe.net):

```
python acquire.py --start 2025-12-01 --panel root
python acquire.py --start 2025-12-01 --panel anchor --discover
python acquire.py --start 2025-12-01 --panel anchor
python secondary_sites.py work/2025-12-01/root/dataset.json output/root/sites
python robustness.py work/2025-12-01/root/dataset.json output/root/robustness --prepare
```

`secondary_sites.py` and `robustness.py --prepare` download into the same cache, so they need network access; `--prepare` also needs stats.labs.apnic.net.

The AS-balanced intervals in `output/root/robustness/shifts.csv` use a separate bootstrap draw stream and differ slightly from `output/root/per_target/`. The paper's Table 1 uses `per_target/`.

## Data sources

RIPE Atlas built-in measurements 1001 and 1004 (IPv4 ping to K-root and F-root) and 10301 and 10304 (CHAOS `hostname.bind`), the RIPE Atlas daily probe archive, and RIPEstat BGP state. All are public RIPE NCC data. Per-AS user estimates for 1 December 2025 come from [APNIC Labs](https://stats.labs.apnic.net/aspop) and are used with attribution.

## Licence

Code: MIT (see `LICENSE`). Processed data and outputs: CC BY 4.0. The files `data/apnic_*.json` are (C) APNIC Pty/Ltd, re-use with attribution permitted.

## Citation

See `CITATION.cff`.
