"""Verify two archived witness pairs. No network access or new executions."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def require(condition, message):
    if not condition:
        raise ValueError(message)

def load_pair(name):
    a, b = json.loads((ROOT / name).read_text(encoding="utf-8"))["histories"]
    require(a["source_pointer"] != b["source_pointer"], "duplicate source pointer")
    def canonical(view):
        return json.dumps(view, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    require(canonical(a["view"]) == canonical(b["view"]), "retained views differ")
    return a, b

def sqlite_writer(history):
    view = history["view"]
    observed = history["reference"]["independent_readback"]
    first, second = observed
    require(first["pre"] == view["business_before"] and first["post"] == second["pre"]
            and second["post"] == view["business_after"], "readbacks and business view disagree")
    changes = [step["attempt"] for step in observed if step["pre"] != step["post"]]
    require(len(changes) == 1, "no unique observed writing attempt")
    receipt_changes = [attempt for attempt, request, actor, changed in history["reference"]["receipts"]
                       if changed == 1]
    require(changes == receipt_changes, "receipt disagrees with per-transaction readback")
    return changes[0]

def git_path(history):
    view = history["view"]
    writers = [a for a, frame in view["observations"].items() if frame["before"] != frame["after"]]
    require(len(writers) == 1 and writers[0] == view["writer"], "writing attempt disagrees with native snapshots")
    writer = writers[0]
    for a, frame in view["observations"].items():
        require(frame["native"]["code"] == 0, "native call failed")
        target = view["argv"][2]
        steps = [[frame["before"][target],frame["after"][target]]] if a == writer else []
        require(frame["reflog_after"] == frame["reflog_before"] + steps, "unexpected reference transition")
    leaf = history["reference"]["checked_leaf_by_attempt"][writer]
    path = []
    current = leaf
    while current is not None:
        require(current in view["grants"] and current not in path, "missing issuance record or cycle")
        path.append(current)
        current = view["grants"][current]["parent"]
    chain = path[::-1]
    require(chain == history["reference"]["expected_path"], "recorded dispatch and reference chain disagree")
    return writer, leaf, chain

def main():
    writers = [sqlite_writer(h) for h in load_pair("sqlite_writer_pair.json")]
    require(writers == ["A","B"], "SQLite history pair does not swap writers")
    paths = [git_path(h) for h in load_pair("git_grant_pair.json")]
    require(paths[0][0] == paths[1][0] == "A", "Git writer changed")
    require(paths[0][1] != paths[1][1] and paths[0][2] != paths[1][2], "Git pair does not swap checked grants")
    print("SQLite: identical retained views; per-transaction readbacks identify A and B.")
    print("Git: identical retained views; native observations identify A in both; restored dispatch records yield "
          + " and ".join(" -> ".join(r[2]) for r in paths) + ".")

if __name__ == "__main__":
    main()
