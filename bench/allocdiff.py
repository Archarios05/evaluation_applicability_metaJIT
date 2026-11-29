# -*- coding: utf-8 -*-
# 1 本のトレースについて、最適化前 (noopt) と最適化後 (opt) の割り当て op を突き合わせる
#   python3 bench/logtool.py allocs LOG N [--list] [--md]
#
# 変数名 (p2, p73 など) はログを書くたびに振り直されるので、noopt と opt で同じ名前でも別の値になる。
# そこで debug_merge_point (インタプリタの位置) を共通の座標にする:
#   - noopt の debug_merge_point の並びは、opt の各 label 以降 (ループなら preamble と
#     ループ本体、ブリッジなら全体) の並びと一致する
#   - k 番目の debug_merge_point から k+1 番目までを「区間 k」と呼ぶ
# 割り当ての「型」は op の descr からは分からない (new_with_vtable は SizeDescr しか出ない) ので、
# その値に対する setfield_gc の descr (cont.IfCont.inst_conseq など) のクラス名で付ける。
#
# opt に残った割り当てを noopt のどれに対応させるかは推定である (match_part):
#   類似度 = 型の一致 + 中身と使われ方の一致 (何を格納しているか、何に格納されているか、
#   ll_arraycopy で誰とつながっているか) - 区間の違い + 近傍 (格納先・中身) の類似度
#   1. 可変長の配列は virtual にならず元の位置に残るので、順序を保つ整列で先に決めて錨にする
#   2. 残りは類似度の最も高い組を 1 つずつ確定し、そのたびに近傍の類似度を計算し直す
#   noopt 側では、トレース内で割り当てたオブジェクトへの書き込み→読み出しを転送しておく
#   (virtual を経由した受け渡しが opt では直接の受け渡しになるのに揃える)。
#   virtual が force されると escape する地点でまとめて作られるので、opt では元の区間より
#   後ろの区間に、元とは違う順序で出てくることがある。
# guard 失敗時にだけ作り直される virtual は resume data にあり、ログには出ない。
import re

OPLINE = re.compile(r"^(?:\+(\d+): )?(?:([a-z]\d+) = )?([a-z_][a-z_0-9]*)\((.*)\)(?: \[(.*)\])?$")
DMP = re.compile(r"^debug_merge_point\((\d+), (\d+), '(.*)'\)$")
FIELD = re.compile(r"^descr=<Field[A-Z]* ([\w.$]+) ")
ARRAY = re.compile(r"^descr=<Array([A-Z]*) ")
CONSTCLASS = re.compile(r"^ConstClass\((\w+)\)$")
ALLOC_OPS = ("new", "new_with_vtable", "new_array", "new_array_clear", "newstr", "newunicode")
INIT_OPS = ("setfield_gc", "setarrayitem_gc", "setinteriorfield_gc", "zero_array")


def split_args(s):
    out, depth, cur, q = [], 0, [], False
    for c in s:
        if c == "'":
            q = not q
        elif not q and c in "(<[":
            depth += 1
        elif not q and c in ")>]":
            depth -= 1
        elif not q and c == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
            continue
        cur.append(c)
    if cur:
        out.append("".join(cur).strip())
    return out


class Op:
    __slots__ = ("idx", "res", "name", "args", "failargs", "line", "seg", "part")

    def __init__(self, idx, res, name, args, failargs, line):
        self.idx, self.res, self.name, self.args = idx, res, name, args
        self.failargs, self.line = failargs, line
        self.seg = self.part = None


def parse_ops(lines):
    # lines[0] は "# ..." の見出し、lines[1] は入力引数。op 以外の行は飛ばす
    ops = []
    for i, l in enumerate(lines):
        m = OPLINE.match(l)
        if not m:
            continue
        fa = split_args(m.group(5)) if m.group(5) else []
        ops.append(Op(i, m.group(2), m.group(3), split_args(m.group(4)), fa, l))
    return ops


def assign_segments(ops):
    # part = label で区切った番号 (label 前が 0)、seg = part 内の debug_merge_point の番号 (最初の前は -1)
    # 戻り値: part ごとの debug_merge_point の名前の並び
    parts = [[]]
    for op in ops:
        if op.name == "label":
            parts.append([])
        elif op.name == "debug_merge_point":
            m = DMP.match(op.line)
            name = m.group(3) if m else "?"
            if m and m.group(2) != "0":
                name += " @%s" % m.group(2)
            parts[-1].append(name)
        op.part, op.seg = len(parts) - 1, len(parts[-1]) - 1
    return parts


def type_label(op, ops):
    a0 = op.res
    if op.name in ("new_array", "new_array_clear"):
        m = ARRAY.match(op.args[-1]) if op.args else None
        n = op.args[0] if op.args else "?"
        return "Array%s[%s]" % (m.group(1) if m else "", n if n.lstrip("-").isdigit() else "?")
    if op.name in ("newstr", "newunicode"):
        return op.name[3:]
    # new / new_with_vtable: その値への setfield_gc の descr からクラスを決める
    fields, tags = {}, []
    for o in ops:
        if o.name != "setfield_gc" or not o.args or o.args[0] != a0:
            continue
        m = FIELD.match(o.args[-1])
        if not m:
            continue
        cls, _, fld = m.group(1).rpartition(".")
        fields.setdefault(cls, set()).add(fld)
        c = CONSTCLASS.match(o.args[1]) if len(o.args) > 2 else None
        if c:
            tags.append("%s=%s" % (fld[5:] if fld.startswith("inst_") else fld, c.group(1)))
    if not fields:
        sz = re.search(r"SizeDescr (\d+)", op.line)
        return "obj(%s)" % (sz.group(1) if sz else "?")
    # 基底クラスのフィールド (cont.Cont.inst_fn) より、自分のクラスのフィールドのほうが多いとみなす
    cls = max(sorted(fields), key=lambda c: len(fields[c]))
    label = cls.rpartition(".")[2]
    if tags:
        label += "{%s}" % ",".join(sorted(set(tags)))
    return label


def loose(label):
    # 配列長が定数かどうかは最適化で変わり得るので、緩い比較では長さを捨てる
    return re.sub(r"\[.*\]$", "[]", label)


def is_varlen(a):
    return a.op.name in ("new_array", "new_array_clear", "newstr", "newunicode") and \
        bool(a.op.args) and not is_const(a.op.args[0])


def first_use(op, ops):
    # 割り当てた値が最初に使われる op (自分自身の初期化は除く)。force された virtual では escape の原因
    v = op.res
    for o in ops[ops.index(op) + 1:]:
        if v in o.args:
            k = o.args.index(v)
            if o.name in INIT_OPS and k == 0:
                continue
            what = o.name
            if o.name.startswith(("call", "cond_call")) and o.args:
                c = CONSTCLASS.match(o.args[0])
                what += " " + (c.group(1) if c else o.args[0])
            elif o.name.startswith("set") and o.args:
                m = FIELD.match(o.args[-1])
                what += " → %s.%s" % (o.args[0], m.group(1).rpartition(".")[2] if m else "[]")
            return o, "%s (引数 %d)" % (what, k)
        if v in o.failargs:
            return o, "%s の fail args" % o.name
    return None, "(使われていない)"


class Alloc:
    __slots__ = ("op", "label", "match", "use", "use_op", "sig", "kids", "parents", "ncand", "score")

    def __init__(self, op, label):
        self.op, self.label, self.match = op, label, None
        self.use = self.use_op = None
        self.sig = {}        # {(関係, スロット, 相手の種類): 数}
        self.kids = []       # [(スロット, Alloc)]  自分に格納された / コピー元の割り当て
        self.parents = []    # [(スロット, Alloc)]  自分を格納した / コピー先の割り当て
        self.ncand = self.score = None


def is_const(v):
    return v.startswith("Const") or v.lstrip("-").isdigit() or v in ("None", "NULL")


def slot_of(o):
    # setfield/getfield のフィールド名、または定数添字の配列要素 "[k]"
    if o.name.startswith(("setfield", "getfield")):
        m = FIELD.match(o.args[-1])
        return m.group(1).rpartition(".")[2] if m else "?"
    if o.name.startswith(("setarrayitem", "getarrayitem")) and len(o.args) >= 2:
        return "[%s]" % (o.args[1] if is_const(o.args[1]) else "i")
    return None


def forward_loads(ops, allocated):
    # トレース内で割り当てたオブジェクトに書いた値を、後で読み出した結果と同一視する ({読んだ値: 書いた値})。
    # オプティマイザが virtual に対して行う書き込み→読み出しの転送の真似で、noopt の関係
    # (virtual を経由した受け渡し) を opt と揃えるために使う
    alias, heap = {}, {}
    R = lambda v: alias.get(v, v)
    for o in ops:
        if not o.args:
            continue
        sl = slot_of(o)
        obj = R(o.args[0])
        if sl is None or sl.endswith("[i]") or obj not in allocated:
            continue
        if o.name in ("setfield_gc", "setarrayitem_gc"):
            heap[(obj, sl)] = R(o.args[-2])
        elif o.res and (obj, sl) in heap:
            alias[o.res] = heap[(obj, sl)]
    return alias


def allocs_of(ops):
    out = [Alloc(o, type_label(o, ops)) for o in ops if o.name in ALLOC_OPS]
    by = dict((a.op.res, a) for a in out)
    alias = forward_loads(ops, by)
    R = lambda v: alias.get(v, v)

    def kind(v):
        return ("A:" + loose(by[v].label)) if v in by else ("C" if is_const(v) else "V")

    def add(x, key):
        x.sig[key] = x.sig.get(key, 0) + 1

    def link(parent, slot, child):
        if parent in by:
            add(by[parent], ("has", slot, kind(child)))
            if child in by:
                by[parent].kids.append((slot, by[child]))
                by[child].parents.append((slot, by[parent]))
        if child in by:
            add(by[child], ("in", slot, kind(parent)))

    for o in ops:
        if o.res in alias:
            continue     # 転送で消える読み出し
        args = [R(v) for v in o.args]
        if o.name in ("setfield_gc", "setarrayitem_gc") and len(args) >= 3:
            link(args[0], slot_of(o), args[-2])
        elif o.name.startswith("call") and args and "arraycopy" in args[0] and len(args) >= 3:
            link(args[2], "copy", args[1])
        else:
            # その他の使用 (call の引数、jump、読み出しなど) は相手の種類なしで数える
            for v in args:
                if v in by:
                    add(by[v], ("use", o.name.split("_")[0], ""))
    return out


def sigsim(a, b):
    # 中身・使われ方の一致度 (0..1)。最適化で V (変数) が C (定数) になるのは半分の一致とみなす
    ka, kb = a.sig, b.sig
    tot = max(sum(ka.values()), sum(kb.values()), 1)
    exact = sum(min(n, kb.get(k, 0)) for k, n in ka.items())
    ra, rb = {}, {}
    for (r, sl, c), n in ka.items():
        k = (r, sl, "V" if c in ("C", "V") else c)
        ra[k] = ra.get(k, 0) + n
    for (r, sl, c), n in kb.items():
        k = (r, sl, "V" if c in ("C", "V") else c)
        rb[k] = rb.get(k, 0) + n
    loose_n = sum(min(n, rb.get(k, 0)) for k, n in ra.items())
    return (exact + loose_n) / 2.0 / tot


def match_part(n_allocs, o_allocs, rounds=4):
    # o_allocs (opt の 1 つの part) を n_allocs に対応させる。戻り値 {id(noopt Alloc): opt Alloc}
    # 類似度 = 型の一致 + 中身・使われ方の一致 + 近傍 (格納先・中身) の類似度。近傍の項は rounds 回更新する
    cand = {}
    for a in o_allocs:
        cs = [b for b in n_allocs if loose(b.label) == loose(a.label)]
        before = [b for b in cs if b.op.seg <= a.op.seg]
        cand[id(a)] = before or cs           # force は元の位置より後ろで起きるので、まず前の区間から探す
    base = {}
    for a in o_allocs:
        for b in cand[id(a)]:
            # 区間が違う候補は減点する (virtual でない割り当ては元の区間に残り、force されたものだけが動く)
            d = abs(a.op.seg - b.op.seg)
            base[(id(a), id(b))] = (1.0 + (0.5 if a.label == b.label else 0.0) + 2.0 * sigsim(a, b)
                                    - (1.5 + 0.1 * d if d else 0.0))
    def propagate(fixed):
        # fixed = {id(opt Alloc): noopt Alloc} は対応を確定させたもの (その組だけ高い値、他の候補は 0)
        S = dict(base)
        for _ in range(rounds):
            T = {}
            for a in o_allocs:
                for b in cand[id(a)]:
                    if id(a) in fixed:
                        T[(id(a), id(b))] = 10.0 if fixed[id(a)] is b else 0.0
                        continue
                    nb, cnt = 0.0, 0
                    for rel_a, rel_b in ((a.kids, b.kids), (a.parents, b.parents)):
                        for sl, a2 in rel_a:
                            cnt += 1
                            if id(a2) in fixed:
                                # 確定した相手と同じ関係にあれば加点、なければ減点 (平均で薄めない)
                                ok = any(sl2 == sl and b2 is fixed[id(a2)] for sl2, b2 in rel_b)
                                nb += 5.0 if ok else -5.0
                                continue
                            nb += max([min(S.get((id(a2), id(b2)), 0.0), 5.0)
                                       for sl2, b2 in rel_b if sl2 == sl] or [0.0])
                    T[(id(a), id(b))] = base[(id(a), id(b))] + (nb / cnt if cnt else 0.0)
            S = T
        return S

    S = propagate({})
    # 1. 可変長の配列は virtual にならない (make_varray は長さが定数のときだけ) ので、元の位置に残り
    #    順序も保たれる。これを錨として、順序を保つ整列 (重み付き LCS) で先に決める
    used, fixed = {}, {}
    anc = [a for a in o_allocs if is_varlen(a)]
    if anc:
        nb_ = [b for b in n_allocs if is_varlen(b)]
        W = lambda a, b: (100.0 + S[(id(a), id(b))]) if (id(a), id(b)) in S else None
        m, n = len(anc), len(nb_)
        dp = [[0.0] * (n + 1) for _ in range(m + 1)]
        for i in range(1, m + 1):
            for j in range(1, n + 1):
                w = W(anc[i - 1], nb_[j - 1])
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1],
                               dp[i - 1][j - 1] + w if w is not None else float("-inf"))
        i, j = m, n
        while i and j:
            w = W(anc[i - 1], nb_[j - 1])
            if w is not None and dp[i][j] == dp[i - 1][j - 1] + w:
                a, b = anc[i - 1], nb_[j - 1]
                a.match, a.score, fixed[id(a)], used[id(b)] = b, S[(id(a), id(b))], b, a
                i, j = i - 1, j - 1
            elif dp[i][j] == dp[i - 1][j]:
                i -= 1
            else:
                j -= 1
        S = propagate(fixed)
    # 2. 残りは類似度の最も高い組を 1 つずつ確定し、そのたびに伝播し直す。
    #    ほぼ同点 (小数 2 桁で丸めて同じ) なら区間が近いもの、次に先に出てくるもの同士
    while True:
        best = None
        for a in o_allocs:
            if a.match is not None:
                continue
            for b in cand[id(a)]:
                if id(b) in used:
                    continue
                k = (-round(S[(id(a), id(b))], 2), abs(a.op.seg - b.op.seg), b.op.idx, a.op.idx)
                if best is None or k < best[0]:
                    best = (k, a, b)
        if best is None:
            break
        _, a, b = best
        a.match, a.score, fixed[id(a)], used[id(b)] = b, S[(id(a), id(b))], b, a
        a.ncand = sum(1 for b2 in cand[id(a)] if id(b2) not in used and S[(id(a), id(b2))] >= a.score - 0.01) + 1
        S = propagate(fixed)
    # ncand = 確定した時点で最高点と同点 (差 0.01 未満) だった候補の数 (錨は整列で決めたので None)
    return used


def analyze(t, counts=None):
    nops, oops = parse_ops(t["noopt"]), parse_ops(t["opt"])
    nparts, oparts = assign_segments(nops), assign_segments(oops)
    if len(nparts) != 1:
        raise SystemExit("noopt に label があります (想定外)")
    seq = nparts[0]
    nall = allocs_of(nops)
    oall = allocs_of(oops)
    for a in oall:
        a.use_op, a.use = first_use(a.op, oops)
    # opt の part のうち debug_merge_point を含むもの (label 前の入力部分は除く)
    labels = [o for o in oops if o.name == "label"]
    pids = [p for p in range(len(oparts)) if oparts[p] or any(a.op.part == p for a in oall)]
    kind = t["kind"]
    parts = []
    for j, p in enumerate(pids):
        if kind == "loop" and len(pids) == 2:
            name = ("preamble", "loop")[j]
        elif kind == "loop":
            name = "loop" if j == len(pids) - 1 else "label%d" % p
        else:
            name = {"bridge": "bridge", "entry bridge": "entry"}.get(kind, kind)
        iters = None
        if p >= 1 and counts is not None:
            tok = re.search(r"TargetToken\((\d+)\)", labels[p - 1].line)
            iters = counts["token"].get(tok.group(1)) if tok else None
        mine = [a for a in oall if a.op.part == p]
        parts.append({"id": p, "name": name, "iters": iters, "allocs": mine,
                      "aligned": oparts[p] == seq, "matched": match_part(nall, mine)})
    return {"seq": seq, "noopt": nall, "parts": parts}


# ---------------------------------------------------------------- 表示

def table(header, rows, md, right=()):
    import logtool
    if md:
        print("| " + " | ".join(header) + " |")
        print("|" + "|".join("---:" if i in right else "---" for i in range(len(header))) + "|")
        for r in rows:
            print("| " + " | ".join(str(c).replace("|", "\\|") for c in r) + " |")
    else:
        logtool.ptable(header, rows, right=right)


def hist(allocs):
    h = {}
    for a in allocs:
        h[a.label] = h.get(a.label, 0) + 1
    return h


def show(log, t, a):
    r = analyze(t, log["counts"])
    md = a.md
    N0, O0 = t["noopt_at"], t["opt_at"]
    nl = lambda op: "L%d" % (N0 + op.idx) if N0 else "#%d" % op.idx
    ol = lambda op: "L%d" % (O0 + op.idx) if O0 else "#%d" % op.idx
    seq = r["seq"]
    segname = lambda k: "%d %s" % (k, seq[k] if 0 <= k < len(seq) else "(先頭)")
    h = "#" if md else ""
    print("%s## %s  #%d %s  %s" % (h, log["name"], t["n"], t["kind"], t["name"]))
    print("%s  noopt は L%s〜、opt は L%s〜" % (log["path"], N0, O0))
    print()
    ps = r["parts"]
    for p in ps:
        if not p["aligned"]:
            print("注意: opt の %s の debug_merge_point の並びが noopt と一致しません。区間の対応は番号順です"
                  % p["name"])
    pcol = ["%s%s" % (p["name"], " (%s 周)" % p["iters"] if p["iters"] is not None else "") for p in ps]

    # 1. 型ごと
    print("%s### 型ごとの割り当て数 (opt の各セルは 残/noopt)" % h if md else "[型ごとの割り当て数]  opt の各セルは 残/noopt")
    print()
    nh = hist(r["noopt"])
    phs = [hist(p["allocs"]) for p in ps]
    labs = sorted(set(nh) | set(k for ph in phs for k in ph), key=lambda k: (-nh.get(k, 0), k))
    rows = [[k, nh.get(k, 0)] + ["%d/%d" % (ph.get(k, 0), nh.get(k, 0)) for ph in phs] for k in labs]
    rows.append(["計", len(r["noopt"])] + ["%d/%d" % (len(p["allocs"]), len(r["noopt"])) for p in ps])
    table(["型", "noopt"] + pcol, rows, md, right=tuple(range(1, 2 + len(ps))))
    print()

    # 2. 区間ごと (割り当てのある区間だけ)
    print("%s### 区間ごと (区間 k = k 番目の debug_merge_point から次まで)" % h if md
          else "[区間ごと]  区間 k = k 番目の debug_merge_point から次まで")
    print()
    segs = sorted(set([x.op.seg for x in r["noopt"]] + [x.op.seg for p in ps for x in p["allocs"]]))

    def cell(allocs, k):
        hh = hist([x for x in allocs if x.op.seg == k])
        return ", ".join("%s×%d" % (l, c) if c > 1 else l for l, c in sorted(hh.items())) or "-"
    rows = [[segname(k), cell(r["noopt"], k)] + [cell(p["allocs"], k) for p in ps] for k in segs]
    table(["区間", "noopt"] + pcol, rows, md)
    print()

    # 3. opt に残った割り当て
    print("%s### opt に残った割り当て" % h if md else "[opt に残った割り当て]")
    print()
    rows = []
    for p in ps:
        for x in p["allocs"]:
            m = x.match
            if m is None:
                src = "(対応なし)"
            else:
                src = "%s %s 区間 %s%s%s" % (nl(m.op), m.op.res, segname(m.op.seg),
                                           "" if m.op.seg == x.op.seg else " ※区間が違う",
                                           " (同点 %d)" % x.ncand if x.ncand and x.ncand > 1 else "")
            rows.append([p["name"], "%s %s" % (ol(x.op), x.op.res), x.label, segname(x.op.seg), src,
                         ("%s " % ol(x.use_op) if x.use_op else "") + x.use])
    if rows:
        table(["part", "opt", "型", "区間", "対応する noopt (推定)", "最初の使用 (escape 先)"], rows, md)
    else:
        print("(なし: すべて消えた)")
    print()

    # 4. noopt の割り当てそれぞれの行方
    if a.list:
        print("%s### noopt の割り当ての行方" % h if md else "[noopt の割り当ての行方]")
        print()
        rows = []
        for x in r["noopt"]:
            fates = []
            for p in ps:
                o = p["matched"].get(id(x))
                fates.append("残 %s %s" % (ol(o.op), o.op.res) if o else "消")
            rows.append(["%s %s" % (nl(x.op), x.op.res), x.label, segname(x.op.seg)] + fates)
        table(["noopt", "型", "区間"] + [p["name"] for p in ps], rows, md)
        print()
    print("注: 型は setfield_gc の descr のクラス名 ({fn=..} は ConstClass を入れたフィールド)。"
          "noopt との対応は型・中身・格納関係・区間からの推定 (可変長配列は順序を保って対応させる)。"
          "「同点 n」は確定時に同点の候補が n 個あったもの。guard 失敗時にだけ作られる virtual はログに出ない")
