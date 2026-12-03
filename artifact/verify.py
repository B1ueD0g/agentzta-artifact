#!/usr/bin/env python3
"""Recompute selected AgentZTA paper results from the released offline projections."""
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
from statistics import mean, median
import sys

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
MODES = ("agentzta", "chain_pdp")
GIT_VIEWS = ("complete", "marker_only", "native_only", "no_grant_binding", "neither_writer")
ETCD_VIEWS = ("complete", "watch_duplicate", "watch_reverse", "watch_missing",
              "receipts_missing", "watch_and_receipts_missing", "parents_missing")
ETCD_FIELDS = ("writer", "leaf", "chain")
ETCD_SCORES = (*ETCD_FIELDS, "joint")
HTTP_SETTINGS = ("original_shared", "timed_shared", "timed_isolated")
STAGES = ("tcp_connect_ns", "handler_before_policy_ns", "policy_wall_ns", "sqlite_open_ns",
          "sqlite_begin_ns", "sqlite_write_ns", "sqlite_commit_ns", "handler_after_commit_ns",
          "outside_traced_spans_ns")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_jsonl(name):
    return [json.loads(line) for line in (DATA / name).read_text(encoding="utf-8").splitlines()]


def read_csv(name):
    with (DATA / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def manifest():
    entries = {}
    for line in (ROOT / "SHA256SUMS").read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ", 1)
        relative = Path(name)
        require(not relative.is_absolute() and relative.parts and
                not any(part in (".", "..", ".git") for part in relative.parts) and
                name not in entries, f"invalid manifest entry {name}")
        entries[name] = digest
    items = [p for p in ROOT.rglob("*") if p.relative_to(ROOT).parts[0] != ".git"]
    require(not any(path.is_symlink() for path in items), "symbolic link in artifact")
    files = {path.relative_to(ROOT).as_posix() for path in items if path.is_file()}
    require(files == set(entries) | {"SHA256SUMS"}, "manifest file set differs")
    for name, digest in entries.items():
        require(sha256((ROOT / name).read_bytes()).hexdigest() == digest, f"checksum mismatch in {name}")
    return len(entries)


def git():
    rows = read_jsonl("git.jsonl")
    require(len(rows) == len({row["history"] for row in rows}) == 240, "Git history count")
    summaries = {}
    invalid = [row for row in rows if row["reference"] is None]
    require(len(invalid) == 1 and sorted(invalid[0]["exits"].values()) == [0, 128],
            "Git unscorable ref-lock history")
    require(all(set(row["exits"]) == {"A", "B"}
                and set(row["exits"].values()) == {0} for row in rows if row["reference"] is not None),
            "Git scorable exits")
    require(all(set(row["views"]) == set(GIT_VIEWS) for row in rows), "Git evidence-view coverage")
    for view in GIT_VIEWS:
        writer_scores, chain_scores = Counter(), Counter()
        for row in rows:
            reference = row["reference"]
            observed = row["views"][view]
            require(observed["registry"] == observed["sql"], "Git matched readers disagree")
            if reference is None:
                writer_scores["UNSCORABLE"] += 1
                chain_scores["UNSCORABLE"] += 1
                continue
            require(reference[0] in {"A", "B"} and
                    reference[1] in (["g0", "g1", "g2"], ["g0", "g3", "g4"]), "Git reference tokens")
            writer = observed["writer"]
            chain = observed["registry"]
            writer_scores["UNKNOWN" if writer == "UNKNOWN" else
                          "CORRECT" if writer == reference[0] else "WRONG"] += 1
            chain_scores["UNKNOWN" if chain == "UNKNOWN" else
                         "CORRECT" if chain == reference else "WRONG"] += 1
        expected_writer = "UNKNOWN" if view == "neither_writer" else "CORRECT"
        expected_chain = "UNKNOWN" if view in ("neither_writer", "no_grant_binding") else "CORRECT"
        require(writer_scores == {expected_writer: 239, "UNSCORABLE": 1} and
                chain_scores == {expected_chain: 239, "UNSCORABLE": 1}, f"Git {view} scores")
        summaries[view] = {"writer": dict(writer_scores), "chain": dict(chain_scores)}
    return {"histories": len(rows), "scorable": len(rows)-len(invalid), "views_per_reader": len(rows)*5,
            "scorable_views_per_reader": (len(rows)-len(invalid))*5, "outcomes": summaries}


def field_score(observed, reference):
    if not reference:
        return "WRONG" if observed else "N/A"
    if not observed:
        return "UNKNOWN"
    return "CORRECT" if observed == reference else "WRONG"


def etcd():
    rows = read_csv("etcd.csv")
    native = read_csv("etcd_native.csv")
    histories = defaultdict(list)
    matches = defaultdict(dict)
    totals = defaultdict(Counter)
    effects = defaultdict(set)
    for row in rows:
        history, view, binding = row["history"], row["view"], row["binding"]
        require(view in ETCD_VIEWS and binding in ("0", "1") and row["reader"] in ("agentzta", "sql"),
                "etcd projection axes")
        require(row["reader_error"] == "0" and row["effect_observed"] in ("0","1")
                and 0 < int(row["input_bytes"]) <= 128*1024, "etcd result domain/input budget")
        key = history, view, binding
        require(row["reader"] not in matches[key], "duplicate etcd paired reader")
        matches[key][row["reader"]] = row
        histories[history].append(row)
        scores = {field: field_score(row[field], row["ref_"+field]) for field in ETCD_FIELDS}
        if row["ref_origin"] == "external":
            scores["joint"] = "N/A" if not row["leaf"] and not row["chain"] else "WRONG"
        elif "WRONG" in (scores["writer"], scores["chain"]):
            scores["joint"] = "WRONG"
        else:
            scores["joint"] = "CORRECT" if scores["writer"] == scores["chain"] == "CORRECT" else "UNKNOWN"
        for field, score in scores.items():
            require(score == row["score_"+field] and score != "WRONG", f"etcd score mismatch {key}/{field}")
            if row["reader"] == "sql":
                totals[(view,binding,field)][score] += 1
        if row["reader"] == "sql" and binding == "0" and row["effect_observed"] == "1":
            effects[view].add(history)

    require(len(rows) == 2016 and len(matches) == 1008 and len(histories) == 72, "etcd cohort and pair counts")
    fields = (*ETCD_FIELDS, "origin", "effect_observed","input_class","input_bytes",
              *(f"score_{field}" for field in ETCD_SCORES))
    for group in matches.values():
        require(set(group) == {"agentzta","sql"}, "missing etcd paired reader")
        require(all(group["agentzta"][field] == group["sql"][field] for field in fields),
                "etcd matched input class/answer mismatch")
    scenario_count, source_count = Counter(), Counter()
    for group in histories.values():
        require(len(group) == 28 and len({(row["view"],row["binding"],row["reader"]) for row in group}) == 28,
                "etcd per-history cross-product")
        scenario_count[group[0]["scenario"]] += 1
        source_count[group[0]["ref_origin"]] += 1
        require(all(all(row[key] == group[0][key] for key in
                        ("scenario","ref_origin","ref_writer","ref_leaf","ref_chain")) for row in group),
                "etcd reference truth changed across projections")
    require(scenario_count == {"paired": 24, "followup": 24, "independent": 24}
            and source_count == {"gateway": 64,"external": 8}, "etcd scenario and origin reference")
    require(len(native) == 72 and {row["history"] for row in native} == set(histories), "etcd native count coverage")
    calls = {field: sum(int(r[field]) for r in native) for field in ("transactions","http200","puts","read_only")}
    require(calls == {"transactions":192,"http200":192,"puts":96,"read_only":96}, "etcd native transaction counts")
    require(len(effects["receipts_missing"]) == 72 and len(effects["watch_and_receipts_missing"]) == 48,
            "etcd effect observation under receipt/Watch ablation")
    matrix = {}
    for view in ETCD_VIEWS:
        matrix[view] = {}
        has_writer = view not in ("receipts_missing","watch_and_receipts_missing")
        for binding in ("0", "1"):
            writer = "CORRECT" if has_writer else "UNKNOWN"
            leaf = "CORRECT" if has_writer and binding == "1" else "UNKNOWN"
            chain = leaf if view != "parents_missing" else "UNKNOWN"
            expected = {"writer": {writer: 72}, "leaf": {leaf: 64,"N/A": 8},
                        "chain": {chain: 64,"N/A": 8}, "joint": {chain:64,"N/A":8}}
            require(all(totals[view,binding,field] == expected[field] for field in ETCD_SCORES),
                    f"etcd {view}/{binding} scores")
            matrix[view]["D" if binding == "1" else "without_D"] = {
                field: dict(totals[view,binding,field]) for field in ETCD_SCORES}
    return {"histories":72,"matched_pairs":len(matches),"score_rows":len(rows),
            "reference_origins":dict(source_count),"transactions":calls,
            "effects_observed":{"receipts_missing":len(effects["receipts_missing"]),
                               "watch_and_receipts_missing":len(effects["watch_and_receipts_missing"])},
            "outcomes":matrix}


def decisions():
    policy = json.loads((DATA/"policy.json").read_text(encoding="utf-8"))
    service, retail = policy["service"],policy["retail"]
    require(len(service) == len({row["case"] for row in service}) == 72,
            "service case count")
    effects = Counter()
    for row in service:
        reference = row["agentzta"]["ref"]
        require(reference in ("allow","deny","refer") and row["rego"] == reference, "direct Rego decision")
        for mode in MODES:
            part = row[mode]
            require(part["decision"] == part["ref"] == reference and part["state_matches"] and
                    part["effects"] == int(reference == "allow"), "service decision/effect")
            effects[mode] += part["effects"]
    require(Counter(row["depth"] for row in service) == {1:18,2:18,4:18,8:18}
            and effects == dict.fromkeys(MODES, 20), "service depth/readback coverage")
    decisions = ("single_product","split_products","pair_materialized","pair_chain","opa")
    require(len(retail) == len({(row["task"],row["cell"]) for row in retail}) == 16
            and Counter(row["task"] for row in retail) == {1:4,2:4,3:4,4:4}
            and sum(row["in_scope"] for row in retail) == 11, "Retail query units")
    for task in range(1,5):
        cells = [row for row in retail if row["task"]==task]
        require({(row["operation_slot"],row["order_slot"]) for row in cells} ==
                {(1,1),(1,2),(2,1),(2,2)}, "Retail 2×2 grid")
        approved = {(row["operation_slot"],row["order_slot"]) for row in cells if row["in_scope"]}
        operations = {op for op, _ in approved}
        orders = {order for _, order in approved}
        for row in cells:
            require(set(row["decisions"]) == set(decisions), "Retail comparator coverage")
            for mode in decisions:
                allowed = (row["operation_slot"] in operations and row["order_slot"] in orders
                           if mode == "single_product" else row["in_scope"])
                require(row["decisions"][mode] == ("allow" if allowed else "deny"),
                        "Retail policy query result")
    return {"service_cases":len(service),"independent_readback_effects":dict(effects),
            "retail_queries":16,"approved_retail_pairs":11,"additional_separate_list_allows":5}


def cpu():
    rows = read_csv("cpu.csv")
    depth_values, uses_values, blocks = (1,4,16,64),(1,16,128),range(7)
    observed = {}
    for row in rows:
        depth, uses, block = (int(row[key]) for key in ("depth","uses","block"))
        key = depth,uses,block,row["mode"]
        require(key not in observed and int(row["accepted"]) > 0, "invalid or duplicate CPU group")
        amortized = float(row["total_us_per_call"])
        require(amortized > 0 and isclose(amortized,float(row["issue_us_per_chain"])/uses +
                                        float(row["execute_us_per_call"]),rel_tol=1e-10), "amortized CPU cost")
        observed[key] = amortized
    require(len(observed) == 168 and sum(int(row["accepted"]) for row in rows) == 203000, "CPU coverage")
    panels = {}
    for d in depth_values:
        for u in uses_values:
            pre, full = ([observed[d,u,b,mode] for b in blocks] for mode in MODES)
            ratios = [left/right for left,right in zip(pre,full)]
            require(min(ratios)>1 if u==1 else max(ratios)<1, "CPU reuse direction")
            panels[f"depth={d},uses={u}"] = {
                "ratio_median":median(ratios),"ratio_range":[min(ratios),max(ratios)],
                "median_us_per_call":{MODES[0]:median(pre),MODES[1]:median(full)}}
    expected = {1:(162.48,103.08),16:(10.445,15.178),128:(1.571,10.152)}
    for uses, rounded in expected.items():
        result = panels[f"depth=64,uses={uses}"]["median_us_per_call"]
        require(all(abs(result[mode]-value)<.000501 for mode,value in zip(MODES,rounded)),
                f"depth-64 CPU result at {uses} uses")
    return {"accepted":203000,"matched_blocks":7,"outcomes":panels}


def http():
    rows = read_csv("http.csv")
    batches = defaultdict(list)
    for row in rows:
        setting, block, mode = row["setting"], int(row["block"]), row["mode"]
        require(setting in HTTP_SETTINGS and mode in MODES and row["status"] == "200"
                and row["decision"] == "allow" and row["state_match"] == "True",
                "HTTP recorded request outcome")
        if setting != "original_shared":
            observed_spans = [int(row[field]) for field in STAGES]
            require(min(observed_spans) >= 0 and int(row["elapsed_ns"]) == sum(observed_spans)
                    and 0 <= int(row["policy_cpu_ns"]) <= int(row["policy_wall_ns"]),
                    "exclusive HTTP timing intervals")
        batches[setting,block,mode].append(row)
    require(len(rows)==6912 and len(batches)==72, "HTTP request and batch denominators")
    p95, order, anatomy = {}, {}, defaultdict(list)
    for key, batch in batches.items():
        require(len(batch) == 96 and {int(r["rank_key"]) for r in batch} == set(range(1,97))
                and len({r["order"] for r in batch}) == 1, "HTTP matched batch integrity")
        latency = sorted(float(row["latency_ms"]) for row in batch)
        require(all(value > 0 for value in latency), "positive request latency")
        p95[key] = latency[(95*len(latency)+99)//100-1]
        order[key] = int(batch[0]["order"])
        if key[0] != "original_shared":
            tail = sorted(batch,key=lambda row: (int(row["elapsed_ns"]),int(row["rank_key"])))[-5:]
            anatomy[key[0],key[2]].append({
                field:mean(int(row[field]) for row in tail)/1e6
                for field in (*STAGES, "elapsed_ns")})
    summary = {}
    expected = {"original_shared":(.137,6,6),"timed_shared":(12.907,8,4),"timed_isolated":(-.186,6,6)}
    for setting in HTTP_SETTINGS:
        blocks = {block for source,block,_mode in p95 if source==setting}
        require(len(blocks)==12 and all({order[setting,block,mode] for mode in MODES} == {0,1} for block in blocks)
                and all(sum(order[setting,block,mode] == 0 for block in blocks)==6 for mode in MODES),
                "HTTP matched block/order coverage")
        pre, full = ([p95[setting,block,mode] for block in sorted(blocks)] for mode in MODES)
        deltas = [a-b for a,b in zip(pre,full)]
        center, high, low = median(deltas),sum(d>0 for d in deltas),sum(d<0 for d in deltas)
        rounded, eh, el = expected[setting]
        require(abs(center-rounded)<.000501 and (high,low)==(eh,el), f"{setting} paired p95 results")
        med = {MODES[0]:median(pre),MODES[1]:median(full)}
        if setting=="original_shared":
            require(abs(med[MODES[0]]-39.741)<.000501 and abs(med[MODES[1]]-39.702)<.000501,
                    "shared uninstrumented p95")
        summary[setting] = {"pairs":12,"median_p95_ms":med,"paired_delta_median_ms":center,
                            "positive_pairs":high,"negative_pairs":low}
    for (setting,mode), samples in anatomy.items():
        require(len(samples)==12,"HTTP timing stage sample count")
        stages = {field:mean(row[field] for row in samples) for field in samples[0]}
        begin = stages["sqlite_begin_ns"]
        fraction = begin/stages["elapsed_ns"]
        expected_begin = {("timed_shared","agentzta"):68.911,("timed_shared","chain_pdp"):53.426,
                          ("timed_isolated","agentzta"):1.418,("timed_isolated","chain_pdp"):.776}
        require(abs(begin-expected_begin[setting,mode])<.000501,"HTTP transaction-entry observed span")
        if setting=="timed_shared":
            require(abs(100*fraction-(97.4 if mode=="agentzta" else 97.3))<.0501,"shared-file mean tail share")
        summary[setting].setdefault("slowest_five_mean",{})[mode] = {
            "begin_ms":begin,"begin_fraction":fraction,"policy_us":stages["policy_wall_ns"]*1000}
    return {"requests":6912,"batches":72,"settings":summary}


def main():
    try:
        count = manifest()
        outcomes = {"files_verified":count,"git":git(),"etcd":etcd(),"decision_checks":decisions(),
                    "cpu":cpu(),"http":http()}
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as error:
        print(f"Verification failed: {error}",file=sys.stderr)
        return 1
    print(json.dumps(outcomes,sort_keys=True,indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
