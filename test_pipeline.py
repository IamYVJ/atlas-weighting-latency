import csv
import json
import io
from http.client import RemoteDisconnected, IncompleteRead
from unittest.mock import patch
import tempfile
import unittest
from datetime import date
from pathlib import Path

import numpy as np
from acquire import (ARCHIVE, BGP, COUNTRIES, ROOTS, Cache, acquire, anchor_candidates,
                     dated_routes, dates, midnight, origin_status, ping_cell)
from analyze import analyze, statistics_for


START = "2025-12-01"


class Fixture:
    """In-memory API responses with intentionally artificial RTTs and topology."""
    def get(self, url, **params):
        if url.startswith(ARCHIVE):
            return {"objects": [{"id": i*100+p, "country_code": c, "status": 1,
                                 "is_anchor": False, "asn_v4": 64512+(0 if p<11 else p-10)}
                                for i,c in enumerate(COUNTRIES) for p in range(21)]}
        if "anchor-measurements/" in url:
            return {"next":None, "results":[dict(is_mesh=mesh,
                measurement=dict(type="ping",af=4,start_time=0,stop_time=None,id=mid,target_ip=ip),
                target=dict(id=mid,ip_v4=ip,country="DE")) for mesh,mid,ip in
                [(False,101,"192.0.2.1"),(False,102,"192.0.2.2"),(True,103,"192.0.2.3")]]}
        if url == BGP:
            last = int(params["resource"].split(".")[-1])-1
            return {"status":"ok","data":{"timestamp":params["timestamp"],"bgp_state":[{
                "target_prefix":params["resource"]+"/32","path":[64512+(0 if last<11 else last-10)]}]}}
        if "results/" in url:
            ids = [int(i) for i in params["probe_ids"].split(",")]
            mid = int(url.rstrip("/").split("/")[-2])
            return [dict(prb_id=p,msm_id=mid,timestamp=params["start"],type="ping",af=4,
                         dst_addr={**ROOTS,101:"192.0.2.1",102:"192.0.2.2"}[mid],
                         **{"from":f"8.8.8.{p%100+1}"},result=[{"rtt":10 if p%100<11 else 80}])
                    for p in ids]
        mid = int(url.rstrip("/").split("/")[-1])
        return {"type":"ping","af":4,"id":mid}


def synthetic(panel="root"):
    with tempfile.TemporaryDirectory() as tmp:
        data = acquire(Fixture(),Path(tmp),START,panel,1)
    data["source"] = "synthetic"
    return data


class PipelineTests(unittest.TestCase):
    def test_dropped_request_then_cache_replay(self):
        for failure in (RemoteDisconnected("peer closed"), IncompleteRead(b"[", 10)):
            with self.subTest(error=type(failure).__name__), tempfile.TemporaryDirectory() as tmp:
                cache = Cache(Path(tmp))
                with patch("acquire.urlopen", side_effect=[failure, io.BytesIO(b"[1]")]) as fetch, patch("acquire.time.sleep"):
                    self.assertEqual(cache.get("https://example.org/results/"), [1])
                    self.assertEqual(cache.get("https://example.org/results/"), [1])
                    self.assertEqual(fetch.call_count, 2)

    def test_repeated_disconnect_leaves_no_cache(self):
        with tempfile.TemporaryDirectory() as tmp, patch("acquire.time.sleep"), patch(
                "acquire.urlopen", side_effect=RemoteDisconnected("closed")) as fetch:
            with self.assertRaises(RemoteDisconnected):
                Cache(Path(tmp)).get("https://example.org/results/")
            self.assertEqual(fetch.call_count, 6)
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_historical_response_variants(self):
        for field in ("query_time", "timestamp", "query_starttime"):
            response = {"status":"ok","data":{field:"1970-01-01T00:01:00Z","bgp_state":[]}}
            self.assertEqual(dated_routes(response,60), ([], "bgp_snapshot_time"))
        echo = {"status":"ok","data":{"bgp_state":[]},"query_parameters":{"timestamp":["60"]}}
        self.assertEqual(dated_routes(echo,60), ([], "bgp_request_echo_only"))

    def test_unverified_or_conflicting_time(self):
        for body, params in [({},{}), ({"timestamp":59},{}),
                             ({"timestamp":60},{"timestamp":"61"}),
                             ({"query_starttime":60,"query_endtime":61},{})]:
            response = {"status":"ok","data":{"bgp_state":[],**body},"query_parameters":params}
            with self.assertRaises(ValueError):
                dated_routes(response,60)

    def test_uneven_clusters(self):
        point, draws = statistics_for([10]*11+[80]*10,[0]*11+list(range(1,11)),100,1)
        self.assertEqual(list(point[:,0]),[10,80])
        self.assertTrue(np.array_equal(draws,statistics_for([10]*11+[80]*10,[0]*11+list(range(1,11)),100,1)[1]))

    def test_equal_groups_pairing(self):
        _, draws = statistics_for([2,4,6,8],[1,1,2,2],100,2)
        self.assertTrue(np.array_equal(draws[:,0],draws[:,1]))

    def test_longest_matching_route(self):
        rows = [{"target_prefix":"8.0.0.0/8","path":[20]}, {"target_prefix":"8.8.0.0/16","path":[21]}]
        self.assertEqual(origin_status("8.8.8.8",21,rows),"valid")
        self.assertEqual(origin_status("8.8.8.8",20,rows),"asn_mismatch")
        self.assertEqual(origin_status("9.9.9.9",21,rows),"no_route")
        self.assertEqual(origin_status("8.8.8.8",21,rows+[dict(rows[1],path=[23])]),"ambiguous_origin")

    def test_packet_quality_and_bounds(self):
        row = dict(msm_id=1,prb_id=3,type="ping",af=4,timestamp=10,dst_addr="x",
                   result=[{"rtt":10},{"rtt":20},{"x":"*"},{"rtt":-1},{"rtt":float("nan")}])
        groups,audit = ping_cell([row,row,dict(row,timestamp=910),dict(row,dst_addr="y"),
                                 dict(row,timestamp=11,result=[{"x":"*"}])],{3},1,"x",10)
        self.assertEqual(groups[3],[(None,15)])
        self.assertEqual(sum(audit.values()),4)
        conflicting = dict(row,result=[{"rtt":99}])
        self.assertFalse(ping_cell([row,conflicting,row],{3},1,"x",10)[0])

    def test_anchor_screen(self):
        self.assertEqual(len(anchor_candidates(Fixture(),date.fromisoformat(START),1)),3)
        self.assertEqual(set(synthetic("anchor")["targets"]),{101,102})

    def test_end_to_end_and_attrition(self):
        data = synthetic()
        # Two incomplete Indian probes fail the 20-probe gate.
        data["cells"] = [r for r in data["cells"] if not (r[0]=="IN" and r[1] in (0,1)
                         and r[3]==1001 and r[4]==midnight(dates(START)[0]))]
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cov, rows = analyze(data,folder,50,42)
            self.assertEqual(cov[0]["complete"],19)
            self.assertFalse(cov[0]["eligible"])
            self.assertEqual({r["country"] for r in rows},set(COUNTRIES)-{"IN"})
            self.assertTrue(all(r["delta"]==70 for r in rows if r["percentile"]==50))
            self.assertEqual(json.loads((folder/"decision.json").read_text())["status"],"TEST ONLY")
            self.assertEqual(len((folder/"support.csv").read_text().splitlines()),281)
            self.assertTrue((folder/"coverage.png").stat().st_size>1000)

    def test_duplicate_cell_fails(self):
        data = synthetic()
        data["cells"].append(data["cells"][0])
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            analyze(data,Path(tmp),10)


if __name__ == "__main__":
    unittest.main()
