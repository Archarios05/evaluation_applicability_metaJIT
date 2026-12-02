# -*- coding: utf-8 -*-
# 元のプログラムと最適化版、およびそれぞれのクロージャ変換版を並べた Markdown の表を作る
#   python3 bench/case_table.py RUN_DIR [RUN_DIR ...] [--impls CEK,CPS,3imp] [--elems 100]
# run_alloc.py の結果 (raw.json) を読む (複数の計測回をまとめて読める。ループ回数 n は同じであること)
# 例題名は次の 4 種類を前提にする (test_20261127/lambda-cases/gen.py)
#   caseNN       元のプログラム
#   caseNN-opt   最適化版
#   caseNN-cc    元のプログラムをクロージャ変換したもの
#   caseNN-opt-cc 最適化版をクロージャ変換したもの。最適化版に lambda 式が残らないケースにはないので、
#                その場合は caseNN-opt を代わりに使い、値に * を付ける
# 行 = ケース、表は実装ごと・指標ごとに出す
#   - 時間: ログなしの中央値
#   - 割り当て量: マイナー GC 回数 x nursery サイズ
#   - JIT 割り当て: opt トレースの区間ごとの割り当て op 数 x 実行回数 の合計 (run_alloc.py の jit_allocs)
#     を、処理した要素数 (n x --elems) で割ったもの
#   - ホットループ: 最も回ったループの 1 周あたりの割り当て op (noopt -> opt)
# JIT なしの割り当て回数は出さない (ホットループが駆動ループと別なので、run_alloc.py の
# 「noopt 1 周分 x ループ回数」の見積もりが使えない)
import argparse
import json
import os

VARIANTS = [("元", ""), ("opt版", "-opt"), ("cc", "-cc"), ("opt-cc", "-opt-cc")]


def ops(d):
    return ", ".join("%s %d" % kv for kv in sorted((d or {}).items())) or "0"


def hot_total(q, key):
    h = (q or {}).get("trace", {}).get("hot") or {}
    d = h.get(key)
    return None if d is None else sum(d.values())


def compact(res, cases, impls, elems, va, vb):
    # 2 つの版 (va, vb はラベル) だけを、実装ごとの 1 枚の表に並べる
    sufs = dict(VARIANTS)
    sa, sb = sufs[va], sufs[vb]

    def q(impl, mode, c, suf):
        return res.get("%s-%s/%s%s" % (impl, mode, c, suf))

    def f3(x):
        return "-" if x is None else "%.3f" % x

    def f2(x):
        return "-" if x is None else "%.2f" % x

    def rt(x, y):
        return "-" if x is None or not y else "%.2f" % (x / y)

    for i in impls:
        print("#### %s\n" % i)
        head = ["nojit %s" % va, "nojit %s" % vb, "%s/%s" % (vb, va),
                "jit %s" % va, "jit %s" % vb, "%s/%s" % (vb, va),
                "JIT 割り当て op/要素 %s" % va, vb,
                "割り当て量 GB jit %s" % va, vb,
                "最も回ったループの割り当て op %s (noopt → opt)" % va, vb]
        print("| ケース | " + " | ".join(head) + " |")
        print("| --- | " + " | ".join("---:" for _ in head) + " |")
        for c in cases:
            na, nb = q(i, "nojit", c, sa), q(i, "nojit", c, sb)
            ja, jb = q(i, "jit", c, sa), q(i, "jit", c, sb)
            t = lambda r: r["median"] if r else None
            al = lambda r: r["trace"]["jit_allocs"] / elems if r else None
            gb = lambda r: (r["gc"].get("alloc_bytes_est") or 0) / 1e9 if r else None
            hl = lambda r: "-" if not r else "%s → %s" % (hot_total(r, "noopt_alloc_ops"),
                                                         hot_total(r, "opt_alloc_ops"))
            row = [f3(t(na)), f3(t(nb)), rt(t(nb), t(na)),
                   f3(t(ja)), f3(t(jb)), rt(t(jb), t(ja)),
                   f2(al(ja)), f2(al(jb)), f2(gb(ja)), f2(gb(jb)), hl(ja), hl(jb)]
            print("| %s | %s |" % (c, " | ".join(row)))
        print("")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dirs", nargs="+")
    ap.add_argument("--impls", default="CEK,CPS,3imp")
    ap.add_argument("--elems", type=int, default=100, help="drive 1 回で処理する要素数")
    ap.add_argument("--cases", help="ケースを絞る (例: case05,case06)")
    ap.add_argument("--compact", metavar="A,B",
                    help="2 つの版 (元, opt版, cc, opt-cc のどれか) だけを実装ごとの表に並べる")
    a = ap.parse_args()
    res, exs, ns = {}, [], set()
    for d in a.run_dirs:
        with open(os.path.join(d, "raw.json")) as f:
            raw = json.load(f)
        ns.add(raw["n"])
        res.update(raw["results"])
        exs += [e for e in raw["examples"] if e not in exs]
    if len(ns) != 1:
        raise SystemExit("ループ回数が違う計測回が混ざっています: %r" % sorted(ns))
    n = ns.pop()
    cases = sorted(set(e.replace("-opt", "").replace("-cc", "") for e in exs))
    if a.cases:
        cases = [c for c in cases if c in a.cases.split(",")]
    impls = a.impls.split(",")
    elems = float(n * a.elems)
    if a.compact:
        va, vb = a.compact.split(",")
        compact(res, cases, impls, elems, va, vb)
        return

    def get(impl, mode, c, suf):
        # (結果, 代用したか)
        q = res.get("%s-%s/%s%s" % (impl, mode, c, suf))
        if q is None and suf == "-opt-cc":
            q = res.get("%s-%s/%s-opt" % (impl, mode, c))
            return q, q is not None
        return q, False

    def cells(impl, mode, c, f, fmt):
        out, vals = [], []
        for _, suf in VARIANTS:
            q, sub = get(impl, mode, c, suf)
            v = f(q) if q else None
            vals.append(v)
            out.append("-" if v is None else (fmt % v) + ("*" if sub else ""))
        return out, vals

    def ratio(x, y):
        return "%.2f" % (x / y) if x is not None and y else "-"

    print("drive の繰返し %d 回 x %d 要素, 結果: %s\n"
          % (n, a.elems, ", ".join("`%s`" % d.rstrip("/") for d in a.run_dirs)))
    print("\\* は opt-cc がない (最適化版に lambda 式が残らない) ので opt版の値を代わりに載せたもの\n")
    vh = [v[0] for v in VARIANTS]

    print("## 時間 (s, 中央値)\n")
    for i in impls:
        print("### %s\n" % i)
        head = ["nojit " + h for h in vh] + ["jit " + h for h in vh] + ["jit 元/opt版", "jit cc/opt-cc"]
        print("| ケース | " + " | ".join(head) + " |")
        print("| --- | " + " | ".join("---:" for _ in head) + " |")
        for c in cases:
            a1, _ = cells(i, "nojit", c, lambda q: q["median"], "%.3f")
            a2, v2 = cells(i, "jit", c, lambda q: q["median"], "%.3f")
            print("| %s | %s | %s | %s |" % (c, " | ".join(a1 + a2), ratio(v2[0], v2[1]),
                                             ratio(v2[2], v2[3])))
        print("")

    print("## 割り当て量 (GB, マイナー GC 回数 × nursery サイズ)\n")
    for i in impls:
        print("### %s\n" % i)
        head = ["nojit " + h for h in vh] + ["jit " + h for h in vh]
        print("| ケース | " + " | ".join(head) + " |")
        print("| --- | " + " | ".join("---:" for _ in head) + " |")
        for c in cases:
            f = lambda q: (q["gc"].get("alloc_bytes_est") or 0) / 1e9
            a1, _ = cells(i, "nojit", c, f, "%.2f")
            a2, _ = cells(i, "jit", c, f, "%.2f")
            print("| %s | %s |" % (c, " | ".join(a1 + a2)))
        print("")

    print("## JIT ありの割り当て op 実行回数 (1 要素あたり, opt トレースから)\n")
    head = ["%s %s" % (i, h) for i in impls for h in vh]
    print("| ケース | " + " | ".join(head) + " |")
    print("| --- | " + " | ".join("---:" for _ in head) + " |")
    for c in cases:
        vals = []
        for i in impls:
            s, _ = cells(i, "jit", c, lambda q: q["trace"]["jit_allocs"] / elems, "%.2f")
            vals += s
        print("| %s | %s |" % (c, " | ".join(vals)))
    print("")

    print("## トレースの種類と最も回ったループ (1 周あたりの割り当て op, noopt → opt)\n")
    for i in impls:
        print("### %s\n" % i)
        print("| ケース | 版 | トレースの種類 | 最も回ったループの周回数 | 割り当て op (noopt → opt) |")
        print("| --- | --- | --- | ---: | --- |")
        for c in cases:
            for lab, suf in VARIANTS:
                q = res.get("%s-jit/%s%s" % (i, c, suf))
                if not q:
                    continue
                kinds = {}
                for t in q["trace"]["traces"]:
                    kinds[t["kind"]] = kinds.get(t["kind"], 0) + 1
                h = q["trace"]["hot"] or {}
                print("| %s | %s | %s | %s | %s → %s |"
                      % (c, lab, ", ".join("%s %d" % kv for kv in sorted(kinds.items())),
                         "{:,}".format(h["iters"]) if h.get("iters") else "-",
                         ops(h.get("noopt_alloc_ops")), ops(h.get("opt_alloc_ops"))))
        print("")

    outs = {}
    bad = []
    for k, q in sorted(res.items()):
        ex = k.split("/")[1]
        outs.setdefault(ex.replace("-opt", "").replace("-cc", ""), set()).add(
            q["output"].split("\n")[-1])
        if q["rc"] != 0:
            bad.append(k)
    print("出力: %s" % ", ".join("%s=%s" % (c, "/".join(sorted(v))) for c, v in sorted(outs.items())))
    if bad:
        print("異常終了: %s" % ", ".join(bad))


if __name__ == "__main__":
    main()
