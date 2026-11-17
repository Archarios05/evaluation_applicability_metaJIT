# -*- coding: utf-8 -*-
# run_alloc.py の結果 (raw.json) から GC 回数・割り当て回数などの Markdown の表を作る
#   python3 bench/alloc_table.py bench/results/runs/<ID> [--impls CEK,CPS,3imp]
# 行 = 実装とモード、列 = 例題。指標ごとに表を 1 つ出す
# 割り当て回数の取り方は run_alloc.py と同じ
#   - JIT なし: JIT ありの実行で採った最も回ったループの noopt トレースの割り当て op 数 (1 周あたり) x ループ回数
#   - JIT あり: opt トレースの区間ごとの割り当て op 数 x 実行回数 の合計 (jit_allocs)
import argparse
import json
import os


def fmt_count(x):
    if x is None:
        return "-"
    if x >= 1e7:
        e = len("%d" % int(x)) - 1
        return "%.2f × 10^%d" % (x / 10.0 ** e, e)
    return "{:,}".format(int(round(x)))


def fmt_per(x):
    if x is None:
        return "-"
    if abs(x - round(x)) < 0.05:
        return "%d" % round(x)
    return "%.1f" % x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--impls", default="CEK,CPS,3imp")
    a = ap.parse_args()
    with open(os.path.join(a.run_dir, "raw.json")) as f:
        raw = json.load(f)
    n = raw["n"]
    exs = raw["examples"]
    res = raw["results"]
    rows = []
    for impl in a.impls.split(","):
        for mode in ("nojit", "jit"):
            rows.append((impl, mode))

    def cell(impl, mode, ex):
        r = res.get("%s-%s/%s" % (impl, mode, ex))
        if r is None:
            return None
        g = r["gc"]
        jr = res.get("%s-jit/%s" % (impl, ex)) or {}
        hot = (jr.get("trace") or {}).get("hot") or {}
        if mode == "nojit":
            per = hot.get("noopt_allocs")
            total = per * n if per is not None else None
        else:
            total = r["trace"]["jit_allocs"]
            per = float(total) / n
        gct = g["minor_time"] + g["step_time"]
        return {"time": r["median"], "minor": g["minor"], "major": g["major"],
                "gct": gct, "gcp": 100.0 * gct / r["gc_wall"] if r["gc_wall"] else 0.0,
                "bytes": (g.get("alloc_bytes_est") or 0) / 1e9,
                "total": total, "per": per, "out": r["output"].split("\n")[-1], "rc": r["rc"],
                "hot": hot}

    cells = dict(((i, m, e), cell(i, m, e)) for i, m in rows for e in exs)
    tables = [
        ("時間 (s)", lambda c: "%.2f" % c["time"]),
        ("マイナー GC 回数", lambda c: "{:,}".format(c["minor"])),
        ("メジャー GC 回数", lambda c: "{:,}".format(c["major"])),
        ("GC 時間 (s)", lambda c: "%.3f (%.1f%%)" % (c["gct"], c["gcp"])),
        ("割り当て量 (GB, マイナー GC 回数 × nursery サイズ)", lambda c: "%.2f" % c["bytes"]),
        ("割り当て回数 (合計)", lambda c: fmt_count(c["total"])),
        ("割り当て回数 (1 周あたり)", lambda c: fmt_per(c["per"])),
    ]
    print("ループ回数 %s, 結果: `%s`\n" % (fmt_count(n), a.run_dir.rstrip("/")))
    for title, f in tables:
        print("### %s\n" % title)
        print("| 実装 | " + " | ".join("`%s`" % e for e in exs) + " |")
        print("| --- | " + " | ".join("---:" for _ in exs) + " |")
        for i, m in rows:
            vals = [f(cells[(i, m, e)]) if cells[(i, m, e)] else "-" for e in exs]
            print("| %s %s | %s |" % (i, m, " | ".join(vals)))
        print("")
    # 最も回ったループの割り当て op の内訳 (noopt = インタプリタの 1 周分, opt = JIT 後に残った分)
    print("### 最も回ったループの 1 周あたりの割り当て op (noopt → opt)\n")
    print("| 実装 | " + " | ".join("`%s`" % e for e in exs) + " |")
    print("| --- | " + " | ".join("---" for _ in exs) + " |")
    for i in a.impls.split(","):
        vals = []
        for e in exs:
            c = cells.get((i, "jit", e))
            h = c["hot"] if c else {}
            if not h:
                vals.append("-")
                continue
            no = ", ".join("%s %d" % kv for kv in sorted((h.get("noopt_alloc_ops") or {}).items()))
            op = ", ".join("%s %d" % kv for kv in sorted((h.get("opt_alloc_ops") or {}).items()))
            vals.append("%s → %s" % (no or "0", op or "0"))
        print("| %s | %s |" % (i, " | ".join(vals)))
    print("")
    # 出力の確認 (最後の行と終了コード)
    bad = [(k, c["out"], c["rc"]) for k, c in sorted(cells.items()) if c and (c["rc"] != 0)]
    outs = sorted(set(c["out"] for c in cells.values() if c))
    print("出力: %s%s" % (", ".join(outs), "" if not bad else " / 異常終了: %r" % bad))


if __name__ == "__main__":
    main()
