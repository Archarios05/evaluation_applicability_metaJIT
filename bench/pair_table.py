# -*- coding: utf-8 -*-
# run_alloc.py の結果 (raw.json) を、最適化前と後の組 (<例>-orig / <例>-opt) ごとに並べた
# Markdown の表にする
#   python3 bench/pair_table.py bench/results/runs/<ID> [--impls CEK,CPS,3imp]
# 行 = 例、列 = 実装とモード。各セルは "orig → opt (opt/orig)"
# 「1 周」は計測用のループ (bench) の 1 周 = caseNN を 1 回呼ぶこと
#   - 割り当て量: マイナー GC 回数 x nursery サイズ (nursery 単位でしか分からない)
#   - JIT ありの割り当て回数: opt トレースの区間ごとの割り当て op 数 x 実行回数 の合計 (run_alloc.py の jit_allocs)
#   - トレース数: 最適化してコンパイルしたループ / entry bridge / ブリッジの数
import argparse
import json
import os


def ratio(a, b):
    if not a:
        return ""
    return " (%.2f)" % (float(b) / a)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--impls", default="CEK,CPS,3imp")
    a = ap.parse_args()
    with open(os.path.join(a.run_dir, "raw.json")) as f:
        raw = json.load(f)
    n = raw["n"]
    res = raw["results"]
    cases = []
    for e in raw["examples"]:
        c = e.rsplit("-", 1)[0]
        if c not in cases:
            cases.append(c)
    cols = [(i, m) for i in a.impls.split(",") for m in ("nojit", "jit")]

    def get(i, m, c, k):
        return res.get("%s-%s/%s-%s" % (i, m, c, k))

    def ntraces(r):
        ts = (r.get("trace") or {}).get("traces") or []
        lo = sum(1 for t in ts if t["kind"] == "loop")
        eb = sum(1 for t in ts if t["kind"] == "entry bridge")
        br = sum(1 for t in ts if t["kind"] == "bridge")
        return "%d/%d/%d" % (lo, eb, br)

    metrics = [
        ("時間 (s, %d 回の中央値)" % raw["runs"], None,
         lambda r: r["median"], "%.2f", True),
        ("マイナー GC 回数", None, lambda r: r["gc"]["minor"], "{:,}", True),
        ("メジャー GC 回数", None, lambda r: r["gc"]["major"], "{:,}", False),
        ("GC 時間 (s)", None,
         lambda r: r["gc"]["minor_time"] + r["gc"]["step_time"], "%.3f", False),
        ("割り当て量 (バイト / 1 周, マイナー GC 回数 × nursery サイズ ÷ ループ回数)", None,
         lambda r: float(r["gc"].get("alloc_bytes_est") or 0) / n, "%.0f", True),
        ("JIT ありの割り当て回数 (回 / 1 周, opt トレースの割り当て op × 実行回数 ÷ ループ回数)",
         "jit", lambda r: float(r["trace"]["jit_allocs"]) / n, "%.1f", True),
        ("トレース数 (ループ / entry bridge / ブリッジ)", "jit", ntraces, None, False),
    ]

    def fmt(f, v):
        return f.format(v) if "{" in f else f % v

    print("ループ回数 {:,}, 結果: `{}`\n".format(n, a.run_dir.rstrip("/")))
    for title, only, fn, f, rat in metrics:
        cs = [c for c in cols if only is None or c[1] == only]
        print("### %s\n" % title)
        print("| 例 | " + " | ".join("%s %s" % c for c in cs) + " |")
        print("| --- | " + " | ".join("---:" for _ in cs) + " |")
        for c in cases:
            vals = []
            for i, m in cs:
                ro, rp = get(i, m, c, "orig"), get(i, m, c, "opt")
                if not ro or not rp:
                    vals.append("-")
                    continue
                vo, vp = fn(ro), fn(rp)
                if f is None:
                    vals.append("%s → %s" % (vo, vp))
                else:
                    vals.append("%s → %s%s" % (fmt(f, vo), fmt(f, vp),
                                               ratio(vo, vp) if rat else ""))
            print("| %s | %s |" % (c, " | ".join(vals)))
        print("")
    # 出力の確認: orig と opt、実装・モードの間で同じか
    print("### 出力\n")
    print("| 例 | 出力 | 全実装・モードで orig = opt |")
    print("| --- | ---: | --- |")
    bad = []
    for c in cases:
        outs = set()
        for i, m in cols:
            for k in ("orig", "opt"):
                r = get(i, m, c, k)
                if r:
                    outs.add(r["output"].split("\n")[-1])
                    if r["rc"] != 0:
                        bad.append("%s-%s/%s-%s rc=%s" % (i, m, c, k, r["rc"]))
        print("| %s | %s | %s |" % (c, ", ".join(sorted(outs)), "はい" if len(outs) == 1 else "**いいえ**"))
    print("")
    if bad:
        print("異常終了: " + ", ".join(bad))


if __name__ == "__main__":
    main()
