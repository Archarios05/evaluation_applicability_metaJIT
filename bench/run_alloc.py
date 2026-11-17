# -*- coding: utf-8 -*-
# 時間・GC 回数・メモリ割り当てを計測する (WSL 上の python3 でリポジトリのルートから実行)
#   python3 bench/run_alloc.py --bin-dir ~/metajit_build_XXXX [--n 100000000] [--runs 3]
#                              [--examples clos-naive,clos-letrec] [--ex-dir DIR] [--tag TAG] [--note "メモ"]
# --bin-dir はリポジトリと同じ並び (RPythonCEK/target-c など) で翻訳済みバイナリを置いたディレクトリ。
# 例題は <--ex-dir>/<例題>.scm (既定は RPythonCEK/examples) のループ回数 10000000 を --n に置き換えて使う。
# 実装・モードごとに次の 3 種類の実行をする (ログ出力の重さが時間に入らないよう分ける)
#   1. ログなしで --runs 回: 時間
#   2. PYPYLOG=gc-*: GC 回数 (マイナー / メジャー)・GC 時間・nursery サイズ -> 割り当てバイト数の見積もり
#   3. (JIT ありのみ) PYPYLOG=jit-log-noopt,jit-log-opt,jit-backend-counts: トレース中の割り当て op の数
# incminimark には割り当て回数のカウンタがないので、回数はトレースから出す
#   - noopt トレース = インタプリタが 1 周で行う割り当て (= JIT なしで 1 周あたりに行う割り当て)
#   - opt トレース   = エスケープ解析で消えずに残った割り当て。区間ごとの実行回数を掛けて合計する
# 結果は bench/results/runs/<日時>[-TAG]/ (raw.json, meta.json, logs/)
import argparse
import json
import os
import platform
import re
import shutil
import statistics
import subprocess
import time

import logtool

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORK = os.path.expanduser("~/metajit_alloc")
CPU = "2"
BASE_N = "10000000"

IMPLS = [
    ("CEK", "RPythonCEK", "target-c-nojit", "target-c"),
    ("CPS", "continuation_passing_interpreter", "target-c-nojit", "target-c"),
    ("3imp", "RPython_3imp", "3imp-c-nojit", "3imp-c"),
    ("3imp_vable", "RPython_3imp_vable", "3imp-c-nojit", "3imp-c"),
]
GC_LOG = "gc-hardware,gc-set-nursery-size,gc-minor,gc-collect-step,gc-collect-done"
TRACE_LOG = "jit-tracing,jit-log-noopt,jit-log-opt,jit-summary,jit-backend-counts"
ALLOC_OPS = ("new", "new_with_vtable", "new_array", "new_array_clear", "newstr", "newunicode")


def prepare(bin_dir, examples, n, ex_dir):
    if os.path.isdir(WORK):
        shutil.rmtree(WORK)
    os.makedirs(os.path.join(WORK, "examples"))
    os.makedirs(os.path.join(WORK, "logs"))
    for name, d, nojit, jit in IMPLS:
        for b, mode in ((nojit, "nojit"), (jit, "jit")):
            dst = os.path.join(WORK, "%s-%s" % (name, mode))
            shutil.copy(os.path.join(bin_dir, d, b), dst)
            os.chmod(dst, 0o755)
    for ex in examples:
        with open(os.path.join(ex_dir, ex + ".scm")) as f:
            src = f.read()
        if src.count(BASE_N) != 1:
            raise SystemExit("%s.scm にループ回数 %s がちょうど 1 つありません" % (ex, BASE_N))
        with open(os.path.join(WORK, "examples", ex + ".scm"), "w") as f:
            f.write(src.replace(BASE_N, str(n)))


def run(binary, ex, env=None):
    e = dict(os.environ)
    e.pop("PYPYLOG", None)
    if env:
        e.update(env)
    cmd = ["taskset", "-c", CPU, os.path.join(WORK, binary),
           os.path.join(WORK, "examples", ex + ".scm")]
    t0 = time.perf_counter()
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=e)
    t = time.perf_counter() - t0
    return t, p.stdout.decode("utf-8", "replace").strip(), p.returncode


def gc_stats(path):
    # マイナー GC・メジャー GC (1 周 = gc-collect-done)・インクリメンタルな段の数と時間
    st = {"minor": 0, "major": 0, "steps": 0, "minor_time": 0.0, "step_time": 0.0,
          "nursery": None, "survived_bytes": 0}
    for n in logtool.parse_sections(path):
        if n.name == "gc-set-nursery-size":
            for l in n.lines:
                m = re.match(r"nursery size: (\d+)", l)
                if m:
                    st["nursery"] = int(m.group(1))
        elif n.name == "gc-minor":
            st["minor"] += 1
            for l in n.lines:
                m = re.match(r"time taken: ([0-9.e+-]+)", l)
                if m:
                    st["minor_time"] += float(m.group(1))
                m = re.match(r"total size of surviving objects: (\d+)", l)
                if m:
                    st["survived_bytes"] += int(m.group(1))
        elif n.name == "gc-collect-step":
            st["steps"] += 1
            for l in n.lines:
                m = re.match(r"time taken:\s+([0-9.e+-]+)", l)
                if m:
                    st["step_time"] += float(m.group(1))
            st["major"] += sum(1 for c in n.walk() if c.name == "gc-collect-done")
    if st["nursery"]:
        # nursery が埋まるたびにマイナー GC が起きるので、割り当てバイト数 ~= 回数 x nursery サイズ
        st["alloc_bytes_est"] = st["minor"] * st["nursery"]
    return st


def alloc_count(hist):
    return sum(k for op, k in hist.items() if op in ALLOC_OPS)


def alloc_hist(hist):
    return dict((op, k) for op, k in sorted(hist.items()) if op in ALLOC_OPS)


def trace_stats(path):
    log = logtool.parse_log(path)
    out = {"hot": None, "jit_allocs": 0, "traces": []}
    for t in log["traces"]:
        row = {"n": t["n"], "kind": t["kind"], "name": t["name"], "entries": t["entries"],
               "iters": t["iters"], "segs": []}
        if t["opt"]:
            # 区間ごとに (割り当て op の数) x (実行回数) を足す
            #   label より前 (ループの preamble / entry bridge) は entries 回、
            #   label の後は TargetToken の回数、ブリッジは bridge の回数
            for s in t["segs"]:
                cnt = s["iters"]
                if cnt is None:
                    cnt = t["entries"] if t["kind"] != "bridge" else t["iters"]
                a = alloc_count(s["hist"])
                row["segs"].append({"token": s["token"], "count": cnt, "allocs": a,
                                    "alloc_ops": alloc_hist(s["hist"]), "ops": s["ops"]})
                out["jit_allocs"] += a * (cnt or 0)
        if t["noopt"]:
            tot, _ = logtool.op_stats(t["noopt"])
            row["noopt_allocs"] = alloc_count(tot["hist"])
            row["noopt_alloc_ops"] = alloc_hist(tot["hist"])
            row["noopt_ops"] = tot["ops"]
        out["traces"].append(row)
    if log["hot"]:
        tn, j = log["hot"]
        t = log["traces"][tn - 1]
        s = t["segs"][j]
        h = {"trace": tn, "iters": s["iters"], "opt_allocs": alloc_count(s["hist"]),
             "opt_alloc_ops": alloc_hist(s["hist"]), "opt_ops": s["ops"]}
        if t["noopt"]:
            tot, _ = logtool.op_stats(t["noopt"])
            h["noopt_allocs"] = alloc_count(tot["hist"])
            h["noopt_alloc_ops"] = alloc_hist(tot["hist"])
            h["noopt_ops"] = tot["ops"]
        out["hot"] = h
    return out


def cpu_model():
    try:
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except IOError:
        pass
    return platform.processor()


def main():
    global IMPLS
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin-dir", required=True)
    ap.add_argument("--n", type=int, default=100000000, help="ループ回数")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--examples", default="clos-naive,clos-letrec")
    ap.add_argument("--ex-dir", default="RPythonCEK/examples",
                    help="例題のディレクトリ (リポジトリのルートからの相対パス)")
    ap.add_argument("--impls", default=",".join(i[0] for i in IMPLS))
    ap.add_argument("--tag", default="alloc")
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    IMPLS = [i for i in IMPLS if i[0] in a.impls.split(",")]
    examples = a.examples.split(",")
    bin_dir = os.path.expanduser(a.bin_dir)
    rid = logtool.new_run_id(a.tag)
    out = logtool.run_dir(rid)
    if os.path.exists(out):
        raise SystemExit("既にあります: %s" % out)
    prepare(bin_dir, examples, a.n, os.path.join(ROOT, a.ex_dir))
    res = {}
    for name, _, _, _ in IMPLS:
        for mode in ("nojit", "jit"):
            b = "%s-%s" % (name, mode)
            for ex in examples:
                key = "%s/%s" % (b, ex)
                ts = []
                o = rc = None
                for _ in range(a.runs):
                    t, o, rc = run(b, ex)
                    ts.append(t)
                r = {"times": ts, "median": statistics.median(ts), "output": o, "rc": rc}
                gl = os.path.join(WORK, "logs", "%s-%s.gc%s.log" % (name, ex, mode))
                r["gc_wall"], _, _ = run(b, ex, {"PYPYLOG": GC_LOG + ":" + gl})
                r["gc"] = gc_stats(gl)
                if mode == "jit":
                    tl = os.path.join(WORK, "logs", "%s-%s.noopt.log" % (name, ex))
                    run(b, ex, {"PYPYLOG": TRACE_LOG + ":" + tl})
                    r["trace"] = trace_stats(tl)
                res[key] = r
                g = r["gc"]
                print("%-17s %-12s med=%8.3fs minor=%7d major=%4d alloc~%6.2fGB out=%s rc=%s"
                      % (b, ex, r["median"], g["minor"], g["major"],
                         (g.get("alloc_bytes_est") or 0) / 1e9, o[-12:].replace("\n", "|"), rc))
                if mode == "jit" and r["trace"]["hot"]:
                    h = r["trace"]["hot"]
                    print("    hot loop: iters=%s noopt allocs/iter=%s opt allocs/iter=%s jit allocs total=%d"
                          % (h["iters"], h.get("noopt_allocs"), h["opt_allocs"],
                             r["trace"]["jit_allocs"]))
    os.makedirs(out)
    shutil.copytree(os.path.join(WORK, "logs"), os.path.join(out, "logs"))
    with open(os.path.join(out, "raw.json"), "w") as f:
        json.dump({"date": time.strftime("%Y-%m-%d %H:%M"), "n": a.n, "runs": a.runs,
                   "examples": examples, "results": res}, f, indent=1)
    head = None
    hp = os.path.join(bin_dir, "HEAD")
    if os.path.isfile(hp):
        with open(hp) as f:
            head = f.read().strip()
    bins = dict((f, logtool.sha256(os.path.join(WORK, f))) for f in sorted(os.listdir(WORK))
                if os.path.isfile(os.path.join(WORK, f)))
    exs = dict((f, logtool.sha256(os.path.join(WORK, "examples", f)))
               for f in sorted(os.listdir(os.path.join(WORK, "examples"))))
    logtool.save_meta(out, {
        "id": rid, "date": time.strftime("%Y-%m-%d %H:%M"), "note": a.note, "n": a.n,
        "runs": a.runs, "impls": [i[0] for i in IMPLS], "examples": examples, "ex_dir": a.ex_dir,
        "log_kinds": ["gcnojit", "gcjit", "noopt"],
        "pypylog": {"gc": GC_LOG, "noopt": TRACE_LOG},
        "cpu": "%s (taskset -c %s)" % (cpu_model(), CPU), "host": " ".join(platform.uname()),
        "bin_dir": bin_dir, "source_commit": head, "binaries": bins, "examples_sha256": exs})
    print("-> %s" % out)


if __name__ == "__main__":
    main()
