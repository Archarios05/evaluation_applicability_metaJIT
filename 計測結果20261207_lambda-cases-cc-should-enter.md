# CEK の should_enter の前後で、lambda-cases (cc 版) のクロージャの割り当てと適用の処理を比べる (2026-12-07)

`f47d4e6` で、CEK の `run_machine` が lambda の本体へ進むときだけ `can_enter_jit` を呼ぶようにした (should_enter)。その前 (before) と後 (after) で lambda-cases の cc 版 14 本を計測し、JIT のトレースログで次の 2 つが after で消えたかを比べた。

1. クロージャの割り当て: `make-closure` の `PairVal`、`make-env` の `VectorVal` とその items 配列
2. 適用の処理: apply-closure での PairVal の検査と car/cdr による分解、code (`ClosureVal`) のクラスの検査と引数の個数の検査、env-ref での `VectorVal` の検査

**結論: should_enter で消えたものはない。** 両方の計測にある 70 組のトレースは、opt の本文が should_enter の検査を除いて同じだった。割り当ても適用の処理も、before と同じ所に同じ数だけ残っている。before との違いは次の 3 つで、どれも最適化器の働きによるものではなく、トレースの切り方が変わったことによる。

- case01/02: ラウンドの終わりの「100 段の cons の巻き戻し」が JIT コードで動くようになった (before はインタプリタ)。abort が 4736/4757 回から 498 回に減り、JIT ありの時間が 6.6/6.0 s から 1.7 s になった
- case03: 最後の要素のクロージャの割り当て (1 ラウンドに 1 個) が opt トレースから消えた
- after のトレースには、`should_enter` の読み出しと検査の組 (getfield + guard) が増えた。適用の処理が要素ごとに残る例題では 1 要素あたり 2〜5 組

## プログラム

例題は `test_20261127/lambda-cases/caseNN-cc.scm`。入力は 100 要素のリスト (case04/09/10 は 10 要素 × 10 本)。drive が n = 10^5 回まわるので、要素は全部で 10^7 個。

### クロージャを作る場所

| 例題 | 場所 | 意味論上の回数 | 総数 |
|---|---|---|---:|
| case01 | c2 (case01 の本体。map に渡す) | ラウンドごと 1 | 10^5 |
| | c1 (c2 の本体。apply-twice に渡す) | 要素ごと 1 | 10^7 |
| case02 | c1 (make-adder。10 と 20 の 2 回) | ラウンドごと 2 | 2×10^5 |
| | c2 (map に渡す。env = (f g)) | ラウンドごと 1 | 10^5 |
| case03 | c1 (loop の本体。env = (n)) | 要素ごと 1 | 10^7 |
| case04 | c1 (loop の本体。外側の要素ごと) | ラウンドごと 10 | 10^6 |
| case05 | c1 (flag = #t の側)、c3 (map に渡す) | ラウンドごと 各 1 | 各 10^5 |
| case06 | c1 (make-operation の mode = #t の側)、c3 | ラウンドごと 各 1 | 各 10^5 |
| case07 | c1, c2, c3 | ラウンドごと 各 1 | 各 10^5 |
| case08 | c2, c3, c4 (f, g, h)、c1 (compose。fg と fgh の 2 回) | ラウンドごと 3 + 2 | 5×10^5 |
| case09 | c2 (外側の map に渡す) | ラウンドごと 1 | 10^5 |
| | c1 (c2 の本体。内側の map に渡す) | ラウンドごと 10 | 10^6 |
| case10 | c1 (outer の本体。外側の要素ごと。env = (k i)) | ラウンドごと 10 | 10^6 |
| case11 | c1 (map-acc に渡す) | ラウンドごと 1 | 10^5 |
| case12 | c1 (case12-walk に渡す) | ラウンドごと 1 | 10^5 |
| case13 | c1, c2, c3 | ラウンドごと 各 1 | 各 10^5 |
| case14 | c1, c2, c3 (make-pipeline)、c4 (apply-pipeline) | ラウンドごと 各 1 | 各 10^5 |

case05 と case06 の c2 は、引数が `#t` なので実行されない。

CEK での割り当て: `(make-closure code env)` は `PairVal` (car = GlobalCell から読んだ code の `ClosureVal`、cdr = env)、`(make-env e …)` は `VectorVal` と `ArrayP[k]` (k は自由変数の数)。

### 適用の処理

| 処理 | ソース (`RPythonCEK/`) | トレースでの形 |
|---|---|---|
| apply-closure の分解 | `cont.py` の `ApplyClosureKont.apply_kont`。`isinstance(val, PairVal)` を検査し、`[val.car, val.cdr]` を `apply_closure_args` に渡す | `guard_nonnull_class(…, PairVal)`、`PairVal.inst_car` / `inst_cdr` の getfield |
| code の適用 | `apply_closure_args` → `vals[0].apply_procedure(vals[1:], …)`。`proc.py` の `ClosureVal.apply_procedure` が `len(args) != self.lam.nparams` を検査し、`EvalState(self.lam.body, Frame(args, self.env), kont)` を作る | `guard_class(…, ClosureVal)`、`ClosureVal.inst_lam` / `inst_env`、`LambdaExp.inst_nparams` / `inst_body` の getfield |
| env-ref | `EnvRefKont` が `VectorVal` かを検査し、範囲を検査して `items[index]` を読む | `guard_class(…, VectorVal)`、`VectorVal.inst_items` の getfield |
| code の読み出し | `global(cN)` が GlobalCell の値を読む | `GlobalCell.inst_value` の getfield |

## 条件

- before: `bench/results/runs/20261207-0119-alloc-lambda-cases-cc-cek-before/`。バイナリは WSL の `~/metajit_should_enter/before` (CEK-jit の sha256 `c1c69012…`)
- after: `bench/results/runs/20261207-1128-alloc-lambda-cases-cc-cek-after/`。`~/metajit_should_enter/after` (`8d996efd…`)
- ソースの違いは、`RPythonCEK/machine.py` の `run_machine` の最後の 2 行だけ (2 つのビルドディレクトリを `diff -r` で比べた)。after は HEAD の `RPythonCEK/` と同じ。DirectAppExp はどちらにも入っている

```python
            if exp.should_enter:                                        # after だけ
                jitdriver.can_enter_jit(exp=exp, env=env, kont=kont)    # after だけ
```

- before には `can_enter_jit` がないので、RPython が `jit_merge_point` の直前に `can_enter_jit` を入れる (`pypy/rpython/jit/metainterp/warmspot.py:799-810`)。CEK では Eval 遷移のたびに、インタプリタがカウンタを進め、コンパイル済みのコードがあればそこに入る。after でこれが起きるのは lambda の本体 (`should_enter` が真の式) だけ
- 例題の sha256 は meta.json と一致する (10000000 を 100000 に置き換えたもの)。n = 10^5、runs = 3、`taskset -c 2`
- JIT の引数は既定値 (threshold 1039、trace_eagerness 200、trace_limit 6000、retrace_limit 0)
- ログは各 run の `logs/CEK-caseNN-cc.noopt.log`。**以下の行番号は after のログのもの**。before のものは「before L…」と書く
- 比べ方: コンパイルされたトレースを、種類 (loop / bridge / entry bridge) と経路 (merge point の位置名の列) が同じもの同士で対応づけ、opt の本文を比べた。変数名・アドレス・ガードの番号はそろえ、after の should_enter の getfield と、その値を使う guard の組は除いた。1 要素あたりの回数は、各部分の入口の回数から、それより前のガードで出ていくブリッジの回数を引いて見積もった

## トレース

### 実行の木 (CEK、after)

番号は logtool の通し番号、括弧内はログ中の名前。before と違う所は木の下に書く。

#### case01

```
drive の 1 ラウンド
 ├ (sum (case01 xs) 0)
 │   ├ case01 → (map c2 xs)                          ★c2 のクロージャ
 │   │   ├ 要素ごとに c2 → apply-twice → c1 を 2 回    ★c1 のクロージャ  … #1 Loop 2 と #2 bridge (切れ目は c1 の本体。2 回目の呼出しは #2)
 │   │   ├ 末尾: map の本体で xs = '()                                    … #1 のガードで出る → インタプリタ → #4 Loop 5 (entry bridge) に入り 9 行目で出る
 │   │   └ 100 段の cons を巻き戻す                                        … #7 bridge (#4 の 9 行目から) → #3 に jump
 │   └ sum が 100 要素を足す                                               … #3 Loop 4
 └ sum が終わる → remainder → 次の drive → case01 → map の 1 要素目         … #6 bridge (#3 の 38 行目から) → #1 に入る
```

before: 「末尾」と「巻き戻す」の 2 行は**インタプリタ**で動く。約 21 ラウンドに 1 回 `direct-app(map)/2` からトレースを試み、ABORT_TOO_LONG になる (4736 回)。#4 と #7 はない。

#### case02

```
drive の 1 ラウンド
 ├ (sum (case02 xs) 0)
 │   ├ case02 → (make-adder 10), (make-adder 20)   ★c1 のクロージャ (2 個) … #9 bridge (#3 の 38 行目から) → #6 Loop 6 (make-closure) の preamble と本体を 1 回ずつ
 │   ├ (map c2 xs)                                 ★c2 のクロージャ        … #10 bridge (#6 の 62 行目から) → #1 に入る
 │   │   ├ 要素ごとに c2 → transform → c1 を 2 回 (g, f)                     … #1 Loop 2 と #2 bridge (切れ目は c1 の本体。2 回目の呼出しは #2)
 │   │   ├ 末尾: map の本体で xs = '()                                       … #1 のガードで出る → インタプリタ → #4 Loop 5 (entry bridge) に入り 9 行目で出る
 │   │   └ 100 段の cons を巻き戻す                                           … #7 bridge (#4 の 9 行目から) → #3 に jump
 │   └ sum が 100 要素を足す                                                  … #3 Loop 4
 └ sum が終わる → 次の drive → case02                                         … #9 bridge
```

before: case01 と同じく「末尾」と「巻き戻す」はインタプリタ (abort 4757 回)。after の #6 Loop 6、#9、#10 は before の #6 Loop 5、#19、#20。

#### case03

```
drive の 1 ラウンド
 ├ (sum (case03 xs) 0)
 │   ├ case03 → letrec → (loop xs 0)                                           … #3 bridge (#2 の 38 行目から) → #1 の preamble に jump
 │   ├ loop: 要素ごとに f = (make-closure c1 (make-env n)) を作って適用  ★c1 のクロージャ … #1 Loop 1 (1 要素目は preamble、2〜100 要素目は本体。切れ目は loop の本体の if)
 │   └ xs = '() → 100 段の cons を巻き戻す                                     … #4 bridge (#1 の 84 行目から。5393 ops) → #2 に jump
 └ sum が 100 要素を足す → 次の drive                                           … #2 Loop 2 → #3 bridge
```

before: 巻き戻しは #6 bridge (#1 の 80 行目から。33 ops、before L14698) → #5 Loop 3 (`const(())`。セグメントに分けられたトレース、5424 ops、before L9214) → #7 bridge (#5 の 5424 行目から、before L14777) → #2。

#### case04 / case10

```
drive の 1 ラウンド
 ├ (sum2 (case04 xss) 0)
 │   ├ loop: 外側の要素ごとに f を作り (map f (car xss))  ★c1 のクロージャ … 1 本目は #6 bridge (#4 の 33 行目から)、2〜10 本目は #3 bridge (#1 の 64 行目から)。どちらも #1 の preamble に jump
 │   │   ├ map: 内側の 10 要素に f を適用                                 … #1 Loop 1 (1 要素目は preamble、2〜10 要素目は本体。切れ目は要素の間、map の if)
 │   │   └ 内側の末尾 → 10 段の cons を巻き戻す → loop の次の要素            … #3 bridge
 │   └ 外側の末尾 → 10 段の cons を巻き戻す → sum2                          … #5 bridge (#3 の 553 行目から) → #2 に jump
 └ sum2 と sum が 100 要素を足す → 次の drive → case04                       … #2 Loop 2 と #4 bridge (#2 の 38 行目から) → #6 bridge
```

case10 も同じ形 (#3 は #1 の 75 行目から。f は `(make-closure case10-c1 (make-env k i))`)。before も同じ。

#### case05 (case06, 07, 12, 13, 14 も同じ形)

```
drive の 1 ラウンド
 ├ (sum (case05 xs #t) 0)
 │   ├ case05 → (if flag (make-closure c1 …) …)    ★c1 のクロージャ … #3 bridge (#2 の 38 行目から)
 │   ├ (map (make-closure c3 (make-env f)) xs)      ★c3 のクロージャ … #3 bridge → #1 の preamble に jump
 │   │   └ 要素ごとに c3 → c1                                       … #1 Loop 1 (1 要素目は preamble、2〜100 要素目は本体。切れ目は要素の間、map の if)
 │   └ xs = '() → 100 段の cons を巻き戻す                           … #4 bridge (#1 の 78 行目から。5389 ops) → #2 に jump
 └ sum が 100 要素を足す → 次の drive → case05                        … #2 Loop 2 → #3 bridge
```

| 例題 | #3 bridge で作るクロージャ | #1 で要素ごとに適用するもの | #4 bridge の親 |
|---|---|---|---|
| case06 | c1 (make-operation)、c3 | c3 → c1 | #1 の 92 行目 |
| case07 | c1, c2, c3 | c3 → c2 (mul-k) → c1 (add-k) | #1 の 127 行目 |
| case12 | c1 | c1 (case12-walk の中) | #1 の 64 行目 |
| case13 | c1, c2, c3 | c3 → c2 → c1 | #1 の 129 行目 |
| case14 | c1, c2, c3, c4 | c4 → c3 → c2 → c1 | #1 の 135 行目 |

before も同じ。

#### case11

```
drive の 1 ラウンド
 ├ (sum (case11 xs 3) 0)
 │   ├ case11 → (map-acc (make-closure c1 (make-env k)) xs '())  ★c1 のクロージャ … #6 bridge (#3 の 38 行目から) → #1 の preamble に jump
 │   ├ map-acc: 要素ごとに f を適用して acc に cons (末尾呼出し)                 … #1 Loop 1 (1 要素目は preamble、2〜100 要素目は本体)
 │   └ xs = '() → reverse → reverse-onto                                        … #4 bridge (#1 の 66 行目から) → #2 Loop 2 → #5 bridge (#2 の 32 行目から) → #3 に jump
 └ sum が 100 要素を足す → 次の drive                                            … #3 Loop 3 → #6 bridge
```

before も同じ。

#### case08

```
drive の 1 ラウンド
 ├ (sum (case08 xs) 0)
 │   ├ case08 → f, g, h を作る                  ★c2, c3, c4 のクロージャ … #20 bridge (#3 の 38 行目から) → #7 に jump
 │   ├ (compose f g), (compose fg h)            ★c1 のクロージャ (2 個)  … #7 Loop 6 (make-closure) を 2 周 → 49 行目のガードで出る
 │   ├ (map fgh xs) の 1 要素目                                         … #21 bridge (#7 の 49 行目から) → #1 の preamble → #6 bridge (#1 の 37 行目から) → #1 の preamble
 │   ├ 要素ごとに fgh の c1 → h (c4) → fg の c1 → g (c3) → f (c2)        … #1 Loop 1 の本体と #2 bridge (切れ目は c1 の本体。1 要素で label を 2 回通り、fgh の側は #2)
 │   └ 末尾: xs = '() → 100 段の cons を巻き戻す                         … #1 のガードで出る → インタプリタ (約 23 ラウンドに 1 回、c3 の本体 (* x 2) からトレースを試みて ABORT_TOO_LONG。4403 回)
 └ sum が 100 要素を足す → 次の drive                                     … #3 Loop 3 → #20 bridge
```

before: 末尾のトレースの試みは `var(x)` から (4710 回)。また before にだけ #2 Loop 2 (entry bridge、`apply-closure/1`、before L1662) があり、1 ラウンドに 1 回入られている (99,999 回)。経路は after の #6 と同じ (fgh の c1 → h → fg の c1)。どこから入っているかは確かめていない。どちらの計測にも、`apply-closure/1` から始まる abort が別に 400 回ある (中身は確かめていない)。

#### case09

```
drive の 1 ラウンド
 ├ (sum2 (case09 xss 3) 0)
 │   ├ case09 → (map (make-closure c2 (make-env k)) xss)        ★c2 のクロージャ … #7 bridge (#4 の 33 行目から) → #1 の L0 に jump
 │   ├ 外側の map: 要素ごとに c2 → (map (make-closure c1 …) xs)  ★c1 のクロージャ … 1 本目は #3 → #8 bridge (#3 の 27 行目から)、2〜10 本目は #5 bridge (#1 の 590 行目から)。どちらも #1 の L0 に jump
 │   │   ├ 内側の map: 要素ごとに c1 を適用                                     … #1 の L0 → 10 行目のガード (null? xs) で出る → #3 bridge → #1 の L0 に jump
 │   │   └ 内側の末尾 → 10 段の cons を巻き戻す → 外側の (map f (cdr xss))      … #1 Loop 1 (L0 から L1 まで)
 │   └ 外側の末尾 → 10 段の cons を巻き戻す → sum2                               … #1 の L1 → 1123 行目のガードで出る → #6 bridge → #2 に jump
 └ sum2 と sum が 100 要素を足す → 次の drive                                     … #2 Loop 2 と #4 bridge (#2 の 38 行目から) → #7 bridge
```

before も同じ形 (after の #3/#5/#6/#7/#8 = before の #3/#8/#9/#11/#10)。このほか before には、数百回しか動かないトレースが 3 本ある (#2 entry bridge 486 回、#5 entry bridge 120 回、#6 bridge 200 回)。

### 周回数の確かめ (after)

| 例題 | トレース | 回数 | 期待値 |
|---|---|---:|---|
| case01, 02 | #1 Loop 2 の label | 19,998,757 | 2×10^7 (c1 の本体を 1 要素で 2 回通る) |
| | #2 bridge | 9,999,277 | 10^7 |
| | #3 Loop 4 (sum) の本体 | 9,998,948 | 10^7 |
| | case01 の #6 / #4 (entry) / #7 | 99,782 / 99,343 / 99,114 | 10^5 |
| | case02 の #6 (preamble / 本体) / #9 / #10 / #4 / #7 | 99,781 / 99,780 / 99,582 / 99,580 / 99,544 / 99,114 | 10^5 |
| case03 | #1 Loop 1 の preamble / 本体 | 99,990 / 9,998,968 | 10^5 / 10^7 |
| | #3 / #4 | 99,790 / 99,789 | 10^5 |
| case04, 10 | #1 Loop 1 の preamble / 本体 | 999,906 / 9,999,051 | 10^6 / 10^7 |
| | #3 / #4 / #5 / #6 | 999,705 / 999,702 / 99,771 / 99,771 | 10^6 / 10^6 / 10^5 / 10^5 |
| case05–07, 12–14 | #1 Loop 1 の preamble / 本体 | 99,990 / 9,998,968 | 10^5 / 10^7 |
| | #3 / #4 | 99,790 / 99,789 | 10^5 |
| case08 | #1 Loop 1 の preamble / 本体 | 200,190 / 19,798,766 | 2×10^5 / 2×10^7 |
| | #2 / #7 Loop 6 | 9,899,283 / 199,561 | 10^7 − 10^5 (1 要素目は #6) / 2×10^5 |
| | #6 / #20 / #21 | 99,782 / 99,537 / 99,523 | 10^5 |
| case09 | #1 の L0 / L1 | 11,099,041 / 999,914 | 1 ラウンドに約 111 / 10 |
| | #3 / #5 / #8 / #6 / #7 | 10,098,921 / 899,721 / 99,753 / 99,791 / 99,771 | 1.01×10^7 / 9×10^5 / 10^5 / 10^5 / 10^5 |
| case11 | #1 の preamble / 本体、#2 / #3 の本体、#4 / #5 / #6 | 99,990 / 9,998,968、9,998,928 / 9,998,890、99,789 ×3 | 10^5 / 10^7、10^7、10^5 |

どれも期待値と合う (10^5 に少し足りないのは、コンパイルされる前の数百ラウンドの分)。

### before と after のトレースの対応

| 例題 | コンパイルされたトレース (before → after) | 対応した組 | before だけ | after だけ |
|---|---|---:|---|---|
| case01 | 4 → 6 | 4 | なし | #4 Loop 5 (entry bridge, L2155)、#7 bridge (5442 ops, L9689) |
| case02 | 6 → 8 | 6 | なし | #4 Loop 5 (entry bridge, L2331)、#7 bridge (5442 ops, L8662) |
| case03 | 6 → 4 | 3 | #5 Loop 3 (セグメント)、#6、#7 bridge | #4 bridge (5393 ops, L8132) |
| case04, 10 | 6 → 6 | 6 | なし | なし |
| case05–07, 12–14 | 4 → 4 | 4 | なし | なし |
| case08 | 8 → 7 | 7 | #2 Loop 2 (entry bridge) | なし |
| case09 | 11 → 8 | 8 | #2, #5 (entry bridge)、#6 bridge (計 806 回) | なし |
| case11 | 6 → 6 | 6 | なし | なし |

**対応した 70 組はすべて、opt の本文が should_enter の組を除いて同じだった。** 文字の上で違うのは次の 3 組だけで、どれも中身は同じ。

- case01 #2、case02 #2: ガードが失敗したときに渡す値の並び順だけ (`[p8, p10, p11]` と `[p8, p11, p10]`)
- case08 の before #3 と after #2: `guard_subclass` のクラス定数 (バイナリごとのアドレス) だけ

## 割り当て

### クロージャを作る場所ごと (opt に残った数 / noopt の数)

| 例題 | 場所 | どこで (after) | PairVal / VectorVal / items | after の行 (PairVal) | before |
|---|---|---|---|---|---|
| case01 | c2 | #6 bridge | 1/1, 1/1, 1/1 | L3633 | 同じ (before L4738) |
| | c1 | #1 Loop 2 | 1/1, 1/1, 1/1 | L1271 | 同じ (before L2041) |
| | | #6 bridge (1 要素目) | 1/1, 1/1, 1/1 | L3644 | 同じ |
| case02 | c1 ×2 | #6 Loop 6 の preamble と本体 | 1/1, 1/1, 1/1 ずつ | L2622, L2655 | 同じ (before L3225, L3256) |
| | c2 | #10 bridge | 1/1, 1/1, 1/1 | L15761 | 同じ (before L5699) |
| case03 | c1 | #1 Loop 1 の本体 | 1/1, 1/1, 1/1 | L810 | 同じ (before L1292) |
| | | #1 の preamble (1 要素目) | 0/1 (virtual のまま本体に渡り、本体で割り当てられる) | | 同じ |
| | | #4 bridge (最後の要素) | **0/1, 0/1, 0/1** (noopt L2187–2193) | | **#6 bridge で 1/1 (before L14712–14718)** |
| case04 | c1 | #3 bridge、#6 bridge | 1/1, 1/1, 1/1 | L2593, L6178 | 同じ |
| case05 | c1, c3 | #3 bridge | 1/1 ずつ | L2073, L2069 | 同じ |
| case06 | c1, c3 | #3 bridge | 1/1 ずつ | L2299, L2303 | 同じ |
| case07 | c1, c2, c3 | #3 bridge | 1/1 ずつ | L2559, L2547, L2551 | 同じ |
| case08 | c2, c3, c4 | #20 bridge | 1/1 ずつ | L3933, L3940, L3966 | 同じ (#29) |
| | c1 ×2 | #7 Loop 6 (2 周) | 1/1 | L2397 | 同じ (#16, before L4100) |
| case09 | c2 | #7 bridge | 1/1 | L5012 | 同じ (#11) |
| | c1 | #5 bridge、#8 bridge | 1/1 | L3476, L5393 | 同じ (#8, #10) |
| case10 | c1 | #3 bridge、#6 bridge | 1/1 | L2790, L6469 | 同じ |
| case11 | c1 | #6 bridge | 1/1 | L2622 | 同じ |
| case12 | c1 | #3 bridge | 1/1 | L1869 | 同じ |
| case13 | c1, c2, c3 | #3 bridge | 1/1 ずつ | L2805, L2796, L2791 | 同じ |
| case14 | c1, c2, c3, c4 | #3 bridge | 1/1 ずつ | L2659, L2675, L2663, L2667 | 同じ |

items 配列は、隣り合う場所の間でどちらの分かを分けにくい (たとえば case05 #3 では L2072 と L2076 の 2 個)。トレースごとの合計は noopt と同じ数が残っている。

#### 残る理由

opt に残った割り当てが最初に使われる所 (`logtool allocs --list`) と、割り当てが置かれた区間から、3 通りに分かれる。

1. **ループの label への jump のときに実体化される**: ラウンドごと・外側の要素ごとのクロージャは、上の表の bridge の中では virtual のまま進み、**最後の区間 (jump の直前)** で割り当てられる。たとえば case05 #3 では、c3 の PairVal (L2069) は map の Frame の値の配列 (L2068 の p985) に入り、その Frame (p983) が `jump` の第 0 引数になる (L2119)。c1 の PairVal (L2073) は c3 の env の items (L2072) に入る。case01 #6, case04, 05, 06, 07, 08 #20, 09, 10, 11, 12, 13, 14 はどれも、クロージャの割り当てが jump の直前の区間にある
2. **値の配列を伸ばす呼出しに渡る** (case02 の c1、case08 の c1): `((lambda (f g) …) (make-adder 10) (make-adder 20))` の継続 `AppKont` が、評価済みの値の配列を 1 つ伸ばすとき、クロージャを入れた 1 要素の配列が `call_n(ll_arraycopy, …)` に渡る (case02: L2622 → L2629 → L2630。case08: L2397 → L2405 → L2406)。伸ばす先の配列は、ループの外から来た `AppKont` の配列の長さ + 1 で作られていて (L2619)、長さが定数でない。そのために呼出しが残る、と考えられる (確かめていない)
3. **ループの境界をまたぐ継続が環境ごと持つ** (要素ごとのクロージャ)
   - case01 の c1: PairVal (L1271) は apply-twice の Frame の値の配列に入り (L1274, L1276)、その Frame を、外側の `(apply-closure f [·])` の継続 `ApplyClosureArgsKont` が `env` として持つ (L1301)。この継続が `jump(p70, p78)` の第 1 引数になる (L1304)。ループの切れ目が apply-twice の 2 回の呼出しの間にあるので、2 回目の呼出しを待つ継続が jump を越える
   - case03 の c1: 本体で割り当てる PairVal (L810) の car は label の引数 p8、env の中身は p12 である (L811, L814)。jump (L830) では、この 2 つの位置にその周の code (p45) と n (p83) が渡っている。つまり、ある周で作ったクロージャはフィールドだけの形 (virtual) で次の周に渡り、**次の周で**実体化される。実体化したクロージャは `(lambda (f) …)` の Frame (p86) の値に入り (L817–818)、その Frame を `(cons [·] (loop …))` の継続 `AppKont` (p85) が `env` として持つ (L827)。p85 は jump の第 6 引数になる (L830)。継続の連鎖は要素ごとに伸びるので、1 周前の継続をこの周で実体化することになる
   - case03 の最後の要素のクロージャは、`xs = '()` のガード (#1 の 84 行目) の時点ではまだ virtual である。after の #4 bridge は、ガードの復元データから noopt で作り直したクロージャ (noopt L2187–2193) を、巻き戻しの間に使わずに捨てる (opt に残らない)。before の #6 bridge は、セグメントのループ #5 の label に jump する (before L14732) ので、そこで実体化していた (before L14712–14718)

### 1 要素あたりの回数 (after。before と違うものだけ括弧に書く)

| 例題 | PairVal の割り当て | 意味論上 | apply-closure の PairVal 検査 | car/cdr | ClosureVal の検査 | env-ref の VectorVal 検査 | GlobalCell の読み出し | should_enter の組 (after だけ) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| case01 | 1.02 | 1.01 | 1.00 | 2.00 | 3.02 | 0 | 1.02 | 4.07 |
| case02 | 0.03 | 0.03 | 2.01 | 4.02 | 3.03 | 4.00 | 0.02 | 4.09 |
| case03 | **0.99 (1.00)** | 1.00 | 0 | 0 | 2.00 | 0 | 0.01 | 2.05 |
| case04 | 0.10 | 0.10 | 0.10 | 0.20 | 0.21 | 0.10 | 0.10 | 0.48 |
| case05 | 0.02 | 0.02 | 0.02 | 0.04 | 0.02 | 0.01 | 0.02 | 0.07 |
| case06 | 0.02 | 0.02 | 0.02 | 0.04 | 0.02 | 0.02 | 0.02 | 0.07 |
| case07 | 0.03 | 0.03 | 0.03 | 0.06 | 0.03 | 0.03 | 0.03 | 0.08 |
| case08 | 0.05 | 0.05 | 6.02 (6.03) | 14.02 (14.04) | 5.05 (5.07) | 3.01 (3.02) | 0.05 | 5.09 |
| case09 | 0.11 | 0.11 | 1.11 | 2.22 | 1.11 | 1.10 | 0.11 | 1.37 |
| case10 | 0.10 | 0.10 | 0.10 | 0.20 | 0.21 | 0.10 | 0.10 | 0.48 |
| case11 | 0.01 | 0.01 | 0.01 | 0.02 | 0.01 | 0.01 | 0.01 | 0.07 |
| case12 | 0.01 | 0.01 | 0.01 | 0.02 | 0.01 | 0.01 | 0.01 | 0.06 |
| case13 | 0.03 | 0.03 | 0.03 | 0.06 | 0.03 | 0.03 | 0.03 | 0.08 |
| case14 | 0.04 | 0.04 | 0.04 | 0.08 | 0.04 | 0.03 | 0.04 | 0.09 |

- VectorVal と items 配列の割り当ても、14 例題とも PairVal と同じ数
- ClosureVal の検査と同じ数だけ、`inst_lam`、`inst_nparams` (引数の個数の検査)、`inst_body`、`inst_env` の読み出しがある
- 誤差は ±0.01 程度。リストの末尾で、ブリッジのないガードから出ていく周 (1 ラウンドに 1 回) を引いていないため。case01 の 1.02 は、実際には 0.99 (#1) + 0.02 (#6) = 1.01
- case08 の括弧の差は、before にだけある #2 entry bridge (1 ラウンドに 1 回) の分

**PairVal の割り当ては、14 例題とも意味論上の回数と同じだけ opt トレースに残っている。** 違うのは case03 の after だけで、最後の要素の 1 個が消えた分 (0.01) 少ない。

## 適用の処理

### ループの本体から消えている例題 (case04–07, 10–14)

この 9 例題では、#1 Loop 1 の label が 2 個あり、適用の処理 (PairVal の検査と分解、ClosureVal の検査と `inst_lam` などの読み出し、VectorVal の検査、GlobalCell の読み出し) は preamble にしかない。1 要素あたりの回数は、1 ラウンドに数回 (case04/10 は内側のリストごとに数回) の分だけになる。これは before と同じで、should_enter とは関係しない。

### 要素ごとに残っている例題 (case01, 02, 03, 08, 09)

**case01** (#1 Loop 2、L1162–1306、と #2 bridge): 1 要素ごとに次が残る。

| 処理 | 行 |
|---|---|
| map の f (c2 のクロージャ) の PairVal の検査と分解 | L1218 (`guard_nonnull_class(p36, PairVal)`)、L1219–1220 (car, cdr) |
| c2 の code の ClosureVal の検査と読み出し | L1226 (`guard_class(p44)`)、L1227–1232 |
| c1 の code の GlobalCell からの読み出し | L1239 |
| c1 (1 回目の呼出し) の ClosureVal の検査と読み出し | L1249–1255 |
| c1 (2 回目の呼出し) の ClosureVal の検査と読み出し | #2 bridge |

c1 の 1 回目の呼出しでは、クロージャがその周で作った virtual なので、PairVal の検査と分解は消えている。残る理由: #1 は label が 1 個だけで (L1164)、preamble がない。c2 のクロージャはラウンドの間ずっと同じだが、毎周 map の Frame から f として読み直し、検査し直している。ループの label は c1 の本体にあり、1 要素で 2 回通る (2 回目は継続のクラスの検査 L1175 で出て #2 を通る)。preamble ができなかった理由は確かめていない。

**case02** (#1 Loop 2 と #2 bridge): case01 と同じ形で、label は c1 の本体にある (label は 1 個)。1 要素あたり PairVal の検査 2、car/cdr 4、ClosureVal の検査 3、env-ref の VectorVal の検査 4 が残る。

**case03** (#1 Loop 1 の本体、L732–830): クロージャはその周で作った virtual なので、PairVal の検査と分解はない。残るのは次の 3 つ。

| 処理 | 行 |
|---|---|
| c1 の code が UNDEFINED でないかの検査 (GlobalCell の読み出し自体は preamble に出ていて、label の引数 p45 として渡る) | L743 |
| c1 の code (p45) の ClosureVal の検査と読み出し | L756–762 |
| letrec の `loop` のクロージャの ClosureVal の検査と読み出し | L789–795 |

p45 は label の引数なのに、本体でクラスを検査し直している。理由は確かめていない。

**case08** (#1 Loop 1 の本体と #2 bridge): 1 要素あたり PairVal の検査 6、car/cdr 14、ClosureVal の検査 5、VectorVal の検査 3。label は c1 の本体にあり、1 要素で 2 回通る。1 回は fgh の環境 (fg h)、もう 1 回は fg の環境 (f g) で、片方 (fgh の側) は 158 行目のガードで出て #2 を通る。label は 2 個あるが、周ごとに c1 の環境が違うので、環境から読むクロージャはループ不変にならない、と考えられる (確かめていない)。

**case09** (#3 bridge、L2697): 内側の要素ごとに、#1 の 10 行目のガードから #3 に出て、#3 は #1 の **preamble の label (L0)** に jump する。そのため、preamble に出したはずの c1 の適用の処理 (PairVal の検査 1、car/cdr 2、ClosureVal の検査 1、VectorVal の検査 1) を、要素ごとに #3 の中でやり直している。

## should_enter の検査 (after で増えたもの)

after のトレースでは、次に評価する式 `exp` が定数でない所で、`guard_value(exp, …)` の直前に、`getfield_gc_i(exp, descr=<FieldU exp.Exp.inst_should_enter 8 pure>)` とその値の `guard_true` / `guard_false` が入る (例: case01 #1 の L1195、L1233、L1256)。`run_machine` が `exp.should_enter` を読むのは、次の `jit_merge_point` で `exp` が定数になる (promote される) 前だからである。フィールドは pure (変わらない) なので、`exp` を先に定数にしてから読めば、この読み出しは畳み込まれるはず (確かめていない)。

1 要素あたりの組数は上の表の最後の列のとおり。適用の処理が要素ごとに残る例題では 1.4〜5.1 組、preamble に出ている例題では 0.06〜0.09 組 (case04/10 は 0.48 組)。

## 時間と abort

| 例題 | JIT before (s) | JIT after (s) | after / before | Tracing の回数 | Tracing の秒数 | abort | 割り当て量 (GB, JIT) |
|---|---:|---:|---:|---|---|---|---|
| case01 | 6.643 | 1.678 | **0.25** | 4740 → 504 | 5.06 → 0.60 | 4736 → 498 | 13.80 → 8.17 |
| case02 | 6.023 | 1.716 | **0.28** | 4763 → 506 | 4.84 → 0.59 | 4757 → 498 | 13.48 → 7.74 |
| case03 | 0.511 | 0.547 | 1.07 | 7 → 4 | 0.02 → 0.02 | 2 → 0 | 4.05 → 4.01 |
| case04 | 0.384 | 0.419 | 1.09 | 6 → 6 | 0.01 → 0.01 | 0 → 0 | 3.25 → 3.25 |
| case05 | 0.444 | 0.463 | 1.04 | 4 → 4 | 0.02 → 0.02 | 0 → 0 | 2.75 → 2.74 |
| case06 | 0.463 | 0.460 | 0.99 | 4 → 4 | 0.02 → 0.03 | 0 → 0 | 2.75 → 2.75 |
| case07 | 0.431 | 0.495 | 1.15 | 4 → 4 | 0.02 → 0.02 | 0 → 0 | 2.76 → 2.76 |
| case08 | 6.029 | 6.241 | 1.04 | 5118 → 4810 | 5.36 → 5.54 | 5110 → 4803 | 10.50 → 9.63 |
| case09 | 0.427 | 0.476 | 1.12 | 11 → 8 | 0.01 → 0.01 | 0 → 0 | 3.41 → 3.41 |
| case10 | 0.378 | 0.458 | 1.21 | 6 → 6 | 0.01 → 0.01 | 0 → 0 | 3.28 → 3.28 |
| case11 | 0.073 | 0.084 | 1.15 | 6 → 6 | 0.01 → 0.00 | 0 → 0 | 0.77 → 0.77 |
| case12 | 0.439 | 0.476 | 1.08 | 4 → 4 | 0.02 → 0.02 | 0 → 0 | 2.74 → 2.74 |
| case13 | 0.425 | 0.460 | 1.08 | 4 → 4 | 0.02 → 0.02 | 0 → 0 | 2.76 → 2.76 |
| case14 | 0.428 | 0.527 | 1.23 | 4 → 4 | 0.02 → 0.02 | 0 → 0 | 2.76 → 2.76 |

時間は 3 回の中央値。Tracing と abort は jit-summary (case01: before L66352–66364、after L21598–21610)。case03 の before の 2 回は、trace too long 1 回と segmenting trace 1 回 (before L14815, L14820)。

**時間の比較には注意がいる。** JIT なしの時間が 2 つの計測で大きく違う (case01: 23.24 → 9.96 s、case08: 12.10 → 14.26 s)。JIT なしのコードの違いは should_enter の読み出しだけなので、これはマシンの状態の揺れである。case01/02 の 4 倍の差は、下の仕組みと Tracing の秒数 (5.06 → 0.60 s) で説明できる大きさがある。ほかの例題の 0.99〜1.23 倍は揺れと区別できない (should_enter の検査が増えた分の影響かどうかは確かめていない)。

### case01/02 で abort が減った仕組み

- before: #1 で `xs = '()` のガードが失敗すると、インタプリタは `(map f (cdr xs))` (`direct-app(map)/2`) から再開する。そのガードは、前のガードと再開位置を共有している (after L1197 から L1258 のガードは、失敗時に渡す値がどれも `[i27, i11, p1, p26, p14]`)。そこから sum の本体 (#3 Loop 4) に入るまでインタプリタで動く。約 21 ラウンドに 1 回、`direct-app(map)/2` からトレースを試み、巻き戻しの途中で ABORT_TOO_LONG になる (4736 回。abort したトレースは全部 `direct-app(map)/2` から `const(())` までの 10 個の merge point を通る)。abort のあとの `prepare_trace_segmenting` (`pyjitpl.py:2853`) が `trace_next_iteration` でカウンタを 0.98 にする (`warmstate.py:612-619`) ので、1039 × 0.02 ≈ 21 回 (= 21 ラウンド) でまた試みる。10^5 / 21 ≈ 4760 で、回数と合う。巻き戻しは Cont 遷移だけで merge point がないので、セグメントにも分けられない
- after: 同じ所から再開したインタプリタは、map の本体 (lambda の本体なので can_enter_jit がある) で #4 Loop 5 (entry bridge、L2155) に入る。#4 の 9 行目のガード (`xs = '()`) から #7 bridge (L9689、5442 ops) に出て、巻き戻しを JIT コードで行い、#3 の label に jump する
- after の 498 回の abort も、全部 `direct-app(map)/2` から始まる。after では `direct-app(map)/2` は lambda の本体ではないので、そこからループのトレースは始まらない。#1 のガードからのブリッジの試みで、ガードの失敗 200 回ごと (`compile.py:783`、trace_eagerness) に起きていると考えられる。10^5 / 200 = 500 で回数と合う (確かめていない)
- case08 では after でもこの形にならない。#1 のガードで再開したインタプリタが最初に出会う lambda の本体が c3 の本体 `(* x 2)` で、そこにはコンパイル済みのコードがない。そこから始めたトレースは巻き戻しの途中で長すぎになる (4403 回)

## 所見

| 場所 | before | after | 理由 |
|---|---|---|---|
| case01 c1 (要素ごと) | 残った (1/1) | 残った (1/1) | 2 回目の呼出しを待つ継続が apply-twice の Frame (f を持つ) を env として持ち、jump を越える (L1301, L1304) |
| case01 c2 (ラウンドごと) | 残った | 残った | #6 から #1 の label への jump で実体化 |
| case02 c1 ×2 (ラウンドごと) | 残った | 残った | AppKont の値の配列を伸ばす `ll_arraycopy` の呼出しに渡る (L2630) |
| case02 c2 (ラウンドごと) | 残った | 残った | #10 から #1 の label への jump で実体化 |
| case03 c1 (要素ごと、1〜99 要素目) | 残った | 残った | cons の継続が env として Frame (f を持つ) を持ち、継続の連鎖が jump を越える。次の周で実体化 |
| case03 c1 (最後の要素) | 残った (#6, before L14712) | **消えた** (#4 bridge) | before はセグメントのループの label への jump で実体化。after の #4 は巻き戻しの間に使わない |
| case04, 10 c1 (外側の要素ごと) | 残った | 残った | #3 / #6 から #1 の preamble の label への jump で実体化 |
| case05, 06, 07, 12, 13, 14 (ラウンドごと) | 残った | 残った | #3 から #1 の preamble の label への jump で実体化 |
| case08 c2, c3, c4 (ラウンドごと) | 残った | 残った | #20 から #7 の label への jump で実体化 |
| case08 c1 ×2 (ラウンドごと) | 残った | 残った | AppKont の値の配列を伸ばす `ll_arraycopy` の呼出しに渡る (L2406) |
| case09 c2 (ラウンドごと)、c1 (外側の要素ごと) | 残った | 残った | #7 / #5 / #8 から #1 の label への jump で実体化 |
| case11 c1 (ラウンドごと) | 残った | 残った | #6 から #1 の preamble の label への jump で実体化 |

1. **should_enter は、最適化器が消すものを変えなかった。** 両方の計測にある 70 組のトレースは、opt の本文が should_enter の組を除いて同じ。クロージャの割り当ても適用の処理も、before と同じ所に同じ数だけ残っている
2. **クロージャの割り当ては、JIT コードで作られる所ではすべて opt トレースに残っている** (意味論上の回数と同じ)。after で消えたのは case03 の最後の要素の 1 個 (1 ラウンドに 1 個) だけで、これは巻き戻しのトレースが「セグメントのループ + bridge 2 本」から「bridge 1 本」に変わったことによる。最適化器の働きは変わっていない
3. **適用の処理は、9 例題 (case04–07, 10–14) でループの本体から消えて preamble にある。** これは before と同じ。要素ごとに残る 5 例題の理由は、(a) ループの label が 1 要素で 2 回呼ばれる c1 の本体にあり、case01/02 は preamble もない (case01, 02, 08)、(b) クロージャは virtual だが code と letrec のクロージャの検査が残る (case03)、(c) 要素ごとの bridge が preamble の label に jump する (case09)
4. **after で増えたもの**: should_enter の読み出しと検査の組。1 要素あたり、case01/02/08 で 4〜5 組、case03/09 で 1.4〜2 組。`exp` を promote してから `should_enter` を読むようにすれば消えるはず (確かめていない)
5. **速くなったのは case01/02 だけで、理由は abort が減ったことと、巻き戻しがコンパイルされたこと。** 最適化器が割り当てや適用の処理を消したからではない。case08 はラウンドの終わりがインタプリタのままで、abort も減っていない
6. ほかに分かったこと
   - case01 の c1 の PairVal が jump に渡る経路は、`ApplyClosureArgsKont` の `env` (L1301) だけである。最後のオペランドを待つ継続が env を持たないようにすれば (12/04 の ① と同じ考え方)、PairVal の割り当ては消えるかもしれない。VectorVal は c1 の Frame (L1298) と継続の `vals` (L1297, L1303) にも入るので残る (確かめていない)
   - raw.json の `jit_allocs` は、label の直後のガードですぐ出ていく周を引いていないので多めに出る。1 要素あたり case09 で 58.0 (補正すると 11.7)、case01 の after で 43.5 (補正すると 26.4)
