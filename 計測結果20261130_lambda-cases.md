# lambda 最適化の 15 ケースの計測結果 (2026-11-30)

`test_20261127/lambda-optimization-cases.scm` の 15 ケースを計測した結果。
目的は小宮先生 11/27 のメールにある次の点を見ること:
クロージャ変換を採用したことで処理系は関数型言語の (よく知られた) 最適化の機会を手放している。
その手放した最適化と同等のことを、JIT 最適化器が (何の知識も与えていないのに) やってくれるか。

そこで、各ケースについて次の 4 版を比べる。主に見るのは **cc と opt-cc の差** (JIT ありで縮むかどうか)。

| 版 | ファイル | 内容 |
| --- | --- | --- |
| 元 | `caseNN.scm` | 元のプログラム (対象言語に書き直しただけ) |
| opt版 | `caseNN-opt.scm` | `.scm` のコメントにある最適化後の形 (手放した最適化を手でしたもの) |
| cc | `caseNN-cc.scm` | 元をクロージャ変換したもの |
| opt-cc | `caseNN-opt-cc.scm` | opt版をクロージャ変換したもの。opt版に lambda 式が残らないケース (03, 04, 09, 10, 11, 12) では作らず、opt版をそのまま比べる相手にする (表では値に `*`) |

## 条件

- 例題: `test_20261127/lambda-cases/` (すべて `gen.py` で生成)
  - 対象言語への書き直し: `let` → `((lambda (v ...) b) e ...)`、名前付き `let` → `((letrec ((loop (lambda ...))) loop) e ...)`、`let*` → 入れ子の lambda、`begin` → `seq`、`(+ a b c)` → `(+ (+ a b) c)`、`(list f g)` → `(cons f (cons g '()))`、`cadr` → `(car (cdr ...))`。`map`・`reverse` は標準手続きにないのでトップ・レベルに定義した (`map` は左から右に適用する)
  - クロージャ変換 (仕様書 4.8 節の演算子): 本題部分と差し支えるところだけに適用した
    - 値として渡す・返す・格納する lambda 式 → トップ・レベルのコード `caseNN-cK (env ...)` に出し、その場で `(make-closure caseNN-cK (make-env 自由変数 ...))` を作る。自由変数は `env-ref` で読む
    - それを受け取って呼ぶ側 (`map`, `apply-twice`, `transform`, `compose`, `walk`, `map-acc` など) → 呼出しを `apply-closure` にする
    - 変換しないもの: 名前で直接呼ぶトップ・レベルの手続き、`let` 由来の `((lambda ...) e)`、名前付き `let` 由来の `letrec` ループ
    - case15 は `set!` される自由変数 `n` を持ち、box のない本言語では変換できない (4.8 節) ので cc 版はない
  - 入力: 平たいリスト `(iota 0 100)` (0〜99)、リストのリスト (04, 09, 10) は 10 本 × 10 要素。`flag = #t`, `mode = #t`, `k = 3`
  - 駆動部: `(drive R 0 入力)` が caseNN を R = 10^5 回呼び、結果の総和を mod 1000003 で足し込んで出力する (1 回の実行で 10^7 要素を処理)
  - 出力: 4 版とも、3 実装 × JIT あり/なしのすべてで一致し、手計算の値 (1 回の総和 × 10^5 mod 1000003) とも一致した。異常終了なし
- 実装: CEK, CPS, 3imp
- バイナリ: WSL の `~/metajit_build_20261127` (9881a1f + 未コミットの変更から翻訳)。中のソースが HEAD (88069f8) のものと同じことを確認した
- 環境: WSL2 Ubuntu, AMD Ryzen 7 7730U, `taskset -c 2`
- スクリプト: `bench/run_alloc.py --bin-dir ~/metajit_build_20261127 --ex-dir test_20261127/lambda-cases --n 100000 --impls CEK,CPS,3imp` で計測、`bench/case_table.py` で表を作成
- 結果 (2 回に分けて計測。バイナリと条件は同じ):
  - `bench/results/runs/20261130-1347-alloc-lambda-cases/`: 元, opt版
  - `bench/results/runs/20261130-1436-alloc-lambda-cases-cc/`: cc, opt-cc
  - どちらも `logs/*.gcnojit.log`, `logs/*.gcjit.log` が GC ログ、`logs/*.noopt.log` が JIT ログ (`jit-tracing`, `jit-log-noopt`, `jit-log-opt`, `jit-summary`, `jit-backend-counts`)。最適化前と最適化後のトレースをすべて含む

各列の取り方:

- 時間: ログなしで 3 回走らせた中央値
- 割り当て量: `PYPYLOG=gc-*` を付けた別の実行での マイナー GC 回数 × nursery サイズ
- JIT ありの割り当て op 実行回数: opt トレースの区間ごとの割り当て op の数 × 実行回数 の合計を、処理した要素数 10^7 で割ったもの
- JIT なしの割り当て回数は出していない。最も回ったループが駆動ループではなく `map` などの内側にあるので、これまでの「noopt 1 周分 × ループ回数」の見積もりが使えないため
- 結果のリストの cons (1 要素に 1 個) と、非末尾再帰の `map` の継続は、どの版にも同じだけある
- 「トレースの種類」の `?` は、コンパイルされずに終わったトレース (ほとんどが `abort: trace too long`) を `logtool.py` が分類できなかったもの

## 所見

以下で「クロージャを作る」と言うのは、意味論どおり (一切の最適化なし) ならば作られるもののこと。

1. **クロージャを作るのが caseNN の呼出しごとに 1 回で、要素ごとにはそれを呼ぶだけのケース (05, 06, 07, 13, 14)**
   - CEK と CPS では、JIT ありで cc と opt-cc がほぼ同じになった。時間比 cc/opt-cc は 0.97〜1.04、割り当て op は 1 要素あたりの差が 0.1 以下。`apply-closure` を通した呼出し (間接呼出しと `env-ref`) は JIT が消している
   - 3imp では cc/opt-cc の時間比が 1.05〜1.38 で残る。case13 では割り当て op も 1 要素あたり 17.41 対 14.25 と差が残る
2. **要素ごとにクロージャを作るケース (01, 03)**: CEK と CPS でも、クロージャの割り当ては消えなかった
   - case03 (CEK, CPS): 最も回ったループの opt トレースに、cc のクロージャ (`PairVal` + `VectorVal`) が残る
     - `logtool.py allocs` で見ると、これは `let` 由来の `(lambda (f) ...)` のフレーム (`Frame`) に入っている。そのフレームは、非末尾呼出し `(loop (cdr xs) (+ n 1))` の継続 (`AppKont`) の `inst_env` に格納され、jump でループの外へ出る
     - つまり `f` はもう使われないのに、継続が環境ごと保持しているので escape する
     - 元版でも同じ理由で `ClosureVal` が 1 個残る。cc 特有の問題ではない
   - case01 (CPS): ループの切れ目が 1 要素の処理の途中 (`apply-twice` の 2 回の `apply-closure` の間) にある。周回数が 2 × 10^7 で、要素数の 2 倍になっている
     - ループの切れ目を越えて生きるクロージャ `(make-closure case01-c1 (make-env))` が jump の引数に入るので、消えずに残る
     - JIT ありの cc/opt-cc は時間 2.17 倍、割り当て op は 1 要素あたり 43.5 対 9.3
3. **トレースが長すぎて捨てられ続けるケース (CEK の 01, 02, 08 と CPS の 08。元版・cc 版の両方)**
   - `abort: trace too long` が 4700〜5150 回起き、トレースを取っては捨てる時間 (`jit-summary` の `Tracing`) が 4.4〜5.1 秒ある。実行時間 (約 5.5 秒) のほとんどがこれ
   - JIT ありの時間は opt版・opt-cc の 14〜16 倍。opt版・opt-cc では、このトレースの abort は 1 回だけ
   - 高階手続きを何段も通す形 (`apply-twice`、`transform`、`compose` の 2 段) で起きている。クロージャ変換とは関係なく、元版でも起きる
4. **case09 (CEK, CPS)**: JIT ありの割り当て op が、元・cc とも 1 要素あたり 58.1 (opt版は 11.8)。時間比は 1.07〜1.13
   - 最も回ったトレースの preamble に `ArrayP[?]` 21 個と `PairVal` 10 個が残っている
   - 内側の `map` (10 要素) のどこで escape しているかは、まだ調べていない
5. **3imp**: JIT ありでも最も回ったループの `W_Frame` は消えない (これまでの計測と同じ)
   - 要素ごとにクロージャを作るケースでは、cc の `W_Pair` + `W_Vector` もそのまま残る (case01-cc, case03-cc)
   - 割り当て量は JIT のあり・なしでほとんど変わらない
6. **JIT なし**
   - cc は元より 0〜10% 遅い (case09, 10 のように速いものもある)
   - opt版は元より 0〜25% 速い。最適化を手でした分の効果は、JIT なしでもこの程度
7. **case15**: 元版の方が opt版より速い (CEK 0.41 秒 対 0.53 秒、CPS 0.40 対 0.56)。割り当て op も元版が少ない (10.4 対 15.4)
   - opt版は `set!` を `seq` の中で行うので、その分の評価が増えているためと思われる。まだ調べていない

## 別枠: case05, 06, 07, 13, 14 の 元 と cc

所見 1 のケース (クロージャを作るのは caseNN の呼出しごとに 1 回で、要素ごとにはそれを呼ぶだけ) について、元 と cc だけを並べたもの (opt版・opt-cc は除いた)。

- 比 (cc/元) は 1 より小さければ cc の方が速い
- 「最も回ったループの割り当て op」は、最も回ったループの 1 周あたりの割り当て op の合計 (noopt → opt)
- 作り方: `python3 bench/case_table.py bench/results/runs/20261130-1347-alloc-lambda-cases bench/results/runs/20261130-1436-alloc-lambda-cases-cc --cases case05,case06,case07,case13,case14 --compact 元,cc`

#### CEK

| ケース | nojit 元 | nojit cc | cc/元 | jit 元 | jit cc | cc/元 | JIT 割り当て op/要素 元 | cc | 割り当て量 GB jit 元 | cc | 最も回ったループの割り当て op 元 (noopt → opt) | cc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case05 | 7.573 | 7.878 | 1.04 | 0.394 | 0.378 | 0.96 | 9.44 | 9.44 | 2.79 | 2.78 | 118 → 5 | 117 → 5 |
| case06 | 8.868 | 8.728 | 0.98 | 0.406 | 0.375 | 0.92 | 9.39 | 9.44 | 2.77 | 2.79 | 136 → 5 | 138 → 5 |
| case07 | 10.079 | 11.034 | 1.09 | 0.425 | 0.376 | 0.88 | 9.38 | 9.47 | 2.77 | 2.79 | 188 → 5 | 194 → 5 |
| case13 | 10.826 | 10.922 | 1.01 | 0.466 | 0.393 | 0.84 | 9.44 | 9.49 | 2.78 | 2.80 | 186 → 5 | 192 → 5 |
| case14 | 10.266 | 9.898 | 0.96 | 0.460 | 0.385 | 0.84 | 9.41 | 9.50 | 2.78 | 2.80 | 164 → 5 | 168 → 5 |

#### CPS

| ケース | nojit 元 | nojit cc | cc/元 | jit 元 | jit cc | cc/元 | JIT 割り当て op/要素 元 | cc | 割り当て量 GB jit 元 | cc | 最も回ったループの割り当て op 元 (noopt → opt) | cc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case05 | 6.658 | 6.845 | 1.03 | 0.401 | 0.386 | 0.96 | 9.37 | 9.37 | 2.84 | 2.84 | 78 → 5 | 77 → 5 |
| case06 | 7.825 | 7.598 | 0.97 | 0.415 | 0.384 | 0.93 | 9.38 | 9.37 | 2.85 | 2.84 | 90 → 5 | 90 → 5 |
| case07 | 8.936 | 9.372 | 1.05 | 0.447 | 0.401 | 0.90 | 9.37 | 9.40 | 2.84 | 2.85 | 126 → 5 | 127 → 5 |
| case13 | 9.015 | 9.355 | 1.04 | 0.488 | 0.398 | 0.81 | 9.43 | 9.42 | 2.86 | 2.85 | 124 → 5 | 125 → 5 |
| case14 | 8.070 | 8.600 | 1.07 | 0.459 | 0.391 | 0.85 | 9.40 | 9.43 | 2.85 | 2.86 | 110 → 5 | 110 → 5 |

#### 3imp

| ケース | nojit 元 | nojit cc | cc/元 | jit 元 | jit cc | cc/元 | JIT 割り当て op/要素 元 | cc | 割り当て量 GB jit 元 | cc | 最も回ったループの割り当て op 元 (noopt → opt) | cc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case05 | 3.086 | 3.181 | 1.03 | 0.529 | 0.540 | 1.02 | 12.25 | 12.27 | 3.52 | 3.52 | 6 → 6 | 6 → 6 |
| case06 | 3.356 | 3.529 | 1.05 | 0.622 | 0.576 | 0.93 | 14.28 | 14.30 | 4.01 | 4.01 | 8 → 8 | 8 → 8 |
| case07 | 4.044 | 4.317 | 1.07 | 0.747 | 0.701 | 0.94 | 14.29 | 14.32 | 4.01 | 4.01 | 8 → 8 | 8 → 8 |
| case13 | 4.308 | 4.366 | 1.01 | 0.738 | 0.755 | 1.02 | 17.38 | 17.41 | 5.00 | 5.00 | 11 → 11 | 11 → 11 |
| case14 | 3.837 | 4.113 | 1.07 | 0.633 | 0.678 | 1.07 | 14.32 | 14.36 | 4.02 | 4.02 | 8 → 8 | 8 → 8 |

- CEK, CPS: 最も回ったループの割り当て op は、元・cc とも noopt の 77〜194 個が opt では 5 個になる。JIT ありの割り当て op (1 要素あたり) は元と cc で 0.1 以内の差。JIT ありの時間は cc の方が 4〜19% 短い
- 3imp: 最も回ったループの割り当て op は、元・cc とも noopt と opt で同じ (消えていない)。JIT ありの割り当て op は元と cc で 0.05 以内の差。時間比は 0.93〜1.07
- JIT なしでは cc/元 が 0.96〜1.09

## 表

drive の繰返し 100000 回 x 100 要素, 結果: `bench/results/runs/20261130-1347-alloc-lambda-cases`, `bench/results/runs/20261130-1436-alloc-lambda-cases-cc`

\* は opt-cc がない (最適化版に lambda 式が残らない) ので opt版の値を代わりに載せたもの

### 時間 (s, 中央値)

#### CEK

| ケース | nojit 元 | nojit opt版 | nojit cc | nojit opt-cc | jit 元 | jit opt版 | jit cc | jit opt-cc | jit 元/opt版 | jit cc/opt-cc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case01 | 10.565 | 9.622 | 10.044 | 10.330 | 6.004 | 0.404 | 5.361 | 0.373 | 14.88 | 14.37 |
| case02 | 11.243 | 9.275 | 10.497 | 8.124 | 5.960 | 0.379 | 5.289 | 0.376 | 15.74 | 14.07 |
| case03 | 8.630 | 7.894 | 9.136 | 7.894* | 0.401 | 0.375 | 0.434 | 0.375* | 1.07 | 1.16 |
| case04 | 8.595 | 7.411 | 8.440 | 7.411* | 0.368 | 0.362 | 0.364 | 0.362* | 1.02 | 1.01 |
| case05 | 7.573 | 7.199 | 7.878 | 7.390 | 0.394 | 0.367 | 0.378 | 0.367 | 1.07 | 1.03 |
| case06 | 8.868 | 7.737 | 8.728 | 8.006 | 0.406 | 0.385 | 0.375 | 0.370 | 1.05 | 1.01 |
| case07 | 10.079 | 7.677 | 11.034 | 8.213 | 0.425 | 0.379 | 0.376 | 0.376 | 1.12 | 1.00 |
| case08 | 10.385 | 8.361 | 11.146 | 8.569 | 5.344 | 0.370 | 5.623 | 0.396 | 14.45 | 14.18 |
| case09 | 8.079 | 7.234 | 8.399 | 7.234* | 0.416 | 0.390 | 0.425 | 0.390* | 1.07 | 1.09 |
| case10 | 10.183 | 10.508 | 9.513 | 10.508* | 0.384 | 0.363 | 0.369 | 0.363* | 1.06 | 1.02 |
| case11 | 11.418 | 10.258 | 10.829 | 10.258* | 0.081 | 0.087 | 0.074 | 0.087* | 0.93 | 0.85 |
| case12 | 7.288 | 6.372 | 7.314 | 6.372* | 0.383 | 0.388 | 0.377 | 0.388* | 0.99 | 0.97 |
| case13 | 10.826 | 8.803 | 10.922 | 8.154 | 0.466 | 0.395 | 0.393 | 0.383 | 1.18 | 1.03 |
| case14 | 10.266 | 8.390 | 9.898 | 7.954 | 0.460 | 0.393 | 0.385 | 0.380 | 1.17 | 1.01 |
| case15 | 9.230 | 8.456 | - | 8.456* | 0.410 | 0.525 | - | 0.525* | 0.78 | - |

#### CPS

| ケース | nojit 元 | nojit opt版 | nojit cc | nojit opt-cc | jit 元 | jit opt版 | jit cc | jit opt-cc | jit 元/opt版 | jit cc/opt-cc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case01 | 8.332 | 7.714 | 8.682 | 7.343 | 0.783 | 0.389 | 0.848 | 0.390 | 2.01 | 2.17 |
| case02 | 8.912 | 7.652 | 9.016 | 7.250 | 0.806 | 0.379 | 0.892 | 0.386 | 2.13 | 2.31 |
| case03 | 7.657 | 7.424 | 8.028 | 7.424* | 0.415 | 0.397 | 0.448 | 0.397* | 1.05 | 1.13 |
| case04 | 7.240 | 7.097 | 7.545 | 7.097* | 0.388 | 0.407 | 0.391 | 0.407* | 0.95 | 0.96 |
| case05 | 6.658 | 6.307 | 6.845 | 6.355 | 0.401 | 0.383 | 0.386 | 0.387 | 1.05 | 1.00 |
| case06 | 7.825 | 7.177 | 7.598 | 7.320 | 0.415 | 0.402 | 0.384 | 0.396 | 1.03 | 0.97 |
| case07 | 8.936 | 8.653 | 9.372 | 7.459 | 0.447 | 0.399 | 0.401 | 0.385 | 1.12 | 1.04 |
| case08 | 9.893 | 8.806 | 9.509 | 8.229 | 5.417 | 0.389 | 5.554 | 0.396 | 13.91 | 14.04 |
| case09 | 7.689 | 7.447 | 7.333 | 7.447* | 0.429 | 0.378 | 0.428 | 0.378* | 1.13 | 1.13 |
| case10 | 8.210 | 9.013 | 8.535 | 9.013* | 0.410 | 0.385 | 0.388 | 0.385* | 1.07 | 1.01 |
| case11 | 9.755 | 9.435 | 9.917 | 9.435* | 0.072 | 0.085 | 0.075 | 0.085* | 0.85 | 0.88 |
| case12 | 6.248 | 6.109 | 6.437 | 6.109* | 0.399 | 0.405 | 0.389 | 0.405* | 0.99 | 0.96 |
| case13 | 9.015 | 7.140 | 9.355 | 7.427 | 0.488 | 0.402 | 0.398 | 0.390 | 1.21 | 1.02 |
| case14 | 8.070 | 7.150 | 8.600 | 7.286 | 0.459 | 0.406 | 0.391 | 0.397 | 1.13 | 0.99 |
| case15 | 7.740 | 8.167 | - | 8.167* | 0.396 | 0.559 | - | 0.559* | 0.71 | - |

#### 3imp

| ケース | nojit 元 | nojit opt版 | nojit cc | nojit opt-cc | jit 元 | jit opt版 | jit cc | jit opt-cc | jit 元/opt版 | jit cc/opt-cc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case01 | 3.855 | 3.182 | 4.069 | 3.216 | 0.698 | 0.594 | 0.693 | 0.531 | 1.18 | 1.31 |
| case02 | 3.857 | 3.270 | 4.090 | 3.234 | 0.723 | 0.548 | 0.755 | 0.535 | 1.32 | 1.41 |
| case03 | 3.550 | 3.014 | 3.644 | 3.014* | 0.617 | 0.538 | 0.637 | 0.538* | 1.15 | 1.18 |
| case04 | 3.307 | 3.091 | 3.401 | 3.091* | 0.604 | 0.561 | 0.592 | 0.561* | 1.08 | 1.06 |
| case05 | 3.086 | 2.900 | 3.181 | 2.976 | 0.529 | 0.505 | 0.540 | 0.494 | 1.05 | 1.09 |
| case06 | 3.356 | 3.214 | 3.529 | 3.225 | 0.622 | 0.627 | 0.576 | 0.547 | 0.99 | 1.05 |
| case07 | 4.044 | 3.172 | 4.317 | 3.383 | 0.747 | 0.561 | 0.701 | 0.535 | 1.33 | 1.31 |
| case08 | 4.248 | 3.424 | 4.623 | 3.495 | 0.873 | 0.628 | 0.966 | 0.603 | 1.39 | 1.60 |
| case09 | 3.337 | 3.135 | 3.393 | 3.135* | 0.697 | 0.576 | 0.611 | 0.576* | 1.21 | 1.06 |
| case10 | 3.915 | 3.905 | 3.759 | 3.905* | 0.689 | 0.726 | 0.680 | 0.726* | 0.95 | 0.94 |
| case11 | 4.215 | 4.112 | 4.190 | 4.112* | 0.694 | 0.648 | 0.681 | 0.648* | 1.07 | 1.05 |
| case12 | 2.939 | 2.755 | 2.964 | 2.755* | 0.498 | 0.439 | 0.486 | 0.439* | 1.13 | 1.11 |
| case13 | 4.308 | 3.293 | 4.366 | 3.244 | 0.738 | 0.556 | 0.755 | 0.548 | 1.33 | 1.38 |
| case14 | 3.837 | 3.176 | 4.113 | 3.225 | 0.633 | 0.572 | 0.678 | 0.538 | 1.11 | 1.26 |
| case15 | 3.584 | 3.520 | - | 3.520* | 0.612 | 0.613 | - | 0.613* | 1.00 | - |

### 割り当て量 (GB, マイナー GC 回数 × nursery サイズ)

#### CEK

| ケース | nojit 元 | nojit opt版 | nojit cc | nojit opt-cc | jit 元 | jit opt版 | jit cc | jit opt-cc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case01 | 72.94 | 59.26 | 74.24 | 59.04 | 13.74 | 2.78 | 13.85 | 2.78 |
| case02 | 74.60 | 59.26 | 77.20 | 59.04 | 13.11 | 2.78 | 13.46 | 2.78 |
| case03 | 63.67 | 55.35 | 67.67 | 55.35* | 3.66 | 2.94 | 4.06 | 2.94* |
| case04 | 61.00 | 54.90 | 61.90 | 54.90* | 3.28 | 3.20 | 3.32 | 3.20* |
| case05 | 58.05 | 54.09 | 58.43 | 53.87 | 2.79 | 2.78 | 2.78 | 2.78 |
| case06 | 63.33 | 59.31 | 64.52 | 59.90 | 2.77 | 2.78 | 2.79 | 2.78 |
| case07 | 78.38 | 59.28 | 80.98 | 60.67 | 2.77 | 2.78 | 2.79 | 2.78 |
| case08 | 80.47 | 64.46 | 82.63 | 64.24 | 9.90 | 2.78 | 10.64 | 2.78 |
| case09 | 60.46 | 54.21 | 61.46 | 54.21* | 3.48 | 3.18 | 3.47 | 3.18* |
| case10 | 66.72 | 65.29 | 68.57 | 65.29* | 3.30 | 3.20 | 3.34 | 3.20* |
| case11 | 78.24 | 72.55 | 78.83 | 72.55* | 0.78 | 0.78 | 0.79 | 0.78* |
| case12 | 54.08 | 48.47 | 54.67 | 48.47* | 2.78 | 2.70 | 2.78 | 2.70* |
| case13 | 77.44 | 59.28 | 80.02 | 60.67 | 2.78 | 2.78 | 2.80 | 2.78 |
| case14 | 71.20 | 59.28 | 73.58 | 59.87 | 2.78 | 2.78 | 2.80 | 2.78 |
| case15 | 65.91 | 60.26 | - | 60.26* | 2.94 | 4.50 | - | 4.50* |

#### CPS

| ケース | nojit 元 | nojit opt版 | nojit cc | nojit opt-cc | jit 元 | jit opt版 | jit cc | jit opt-cc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case01 | 52.46 | 42.14 | 53.52 | 42.15 | 7.49 | 2.84 | 7.65 | 2.83 |
| case02 | 53.61 | 42.14 | 54.96 | 42.15 | 6.89 | 2.84 | 7.22 | 2.83 |
| case03 | 45.59 | 39.19 | 47.91 | 39.19* | 3.71 | 2.99 | 4.11 | 2.99* |
| case04 | 43.27 | 38.72 | 43.79 | 38.72* | 3.37 | 3.29 | 3.41 | 3.29* |
| case05 | 41.39 | 38.40 | 41.75 | 38.41 | 2.84 | 2.84 | 2.84 | 2.83 |
| case06 | 45.21 | 42.17 | 45.89 | 42.51 | 2.85 | 2.84 | 2.84 | 2.84 |
| case07 | 56.44 | 42.16 | 57.79 | 42.82 | 2.84 | 2.84 | 2.85 | 2.84 |
| case08 | 57.99 | 45.90 | 59.37 | 45.92 | 9.82 | 2.84 | 9.79 | 2.83 |
| case09 | 42.87 | 38.22 | 43.45 | 38.22* | 3.59 | 3.27 | 3.58 | 3.27* |
| case10 | 47.40 | 46.24 | 48.35 | 46.24* | 3.39 | 3.29 | 3.44 | 3.29* |
| case11 | 55.47 | 51.22 | 55.81 | 51.22* | 0.78 | 0.78 | 0.79 | 0.78* |
| case12 | 38.39 | 34.23 | 38.73 | 34.23* | 2.84 | 2.76 | 2.83 | 2.76* |
| case13 | 55.45 | 42.16 | 56.79 | 42.82 | 2.86 | 2.84 | 2.85 | 2.84 |
| case14 | 51.16 | 42.16 | 52.52 | 42.50 | 2.85 | 2.84 | 2.86 | 2.84 |
| case15 | 46.85 | 42.65 | - | 42.65* | 3.00 | 4.66 | - | 4.66* |

#### 3imp

| ケース | nojit 元 | nojit opt版 | nojit cc | nojit opt-cc | jit 元 | jit opt版 | jit cc | jit opt-cc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case01 | 4.44 | 3.96 | 4.52 | 3.96 | 4.48 | 3.99 | 4.56 | 3.99 |
| case02 | 3.98 | 3.96 | 3.98 | 3.96 | 4.01 | 3.99 | 4.01 | 3.99 |
| case03 | 4.84 | 3.97 | 4.93 | 3.97* | 4.89 | 4.00 | 4.97 | 4.00* |
| case04 | 4.00 | 4.06 | 4.01 | 4.06* | 4.29 | 4.35 | 4.30 | 4.35* |
| case05 | 3.49 | 3.48 | 3.49 | 3.48 | 3.52 | 3.51 | 3.52 | 3.51 |
| case06 | 3.97 | 3.96 | 3.97 | 3.96 | 4.01 | 3.99 | 4.01 | 4.00 |
| case07 | 3.97 | 3.96 | 3.98 | 3.96 | 4.01 | 3.99 | 4.01 | 4.00 |
| case08 | 4.48 | 4.44 | 4.49 | 4.44 | 6.59 | 4.48 | 6.60 | 4.48 |
| case09 | 3.91 | 4.01 | 3.92 | 4.01* | 4.12 | 4.30 | 4.13 | 4.30* |
| case10 | 4.53 | 5.01 | 4.54 | 5.01* | 4.88 | 5.41 | 4.89 | 5.41* |
| case11 | 5.00 | 5.01 | 5.00 | 5.01* | 5.05 | 5.06 | 5.05 | 5.06* |
| case12 | 3.48 | 3.49 | 3.48 | 3.49* | 3.51 | 3.52 | 3.51 | 3.52* |
| case13 | 4.95 | 3.96 | 4.95 | 3.96 | 5.00 | 3.99 | 5.00 | 4.00 |
| case14 | 3.98 | 3.96 | 3.98 | 3.96 | 4.02 | 3.99 | 4.02 | 4.00 |
| case15 | 4.29 | 4.29 | - | 4.29* | 4.33 | 4.33 | - | 4.33* |

### JIT ありの割り当て op 実行回数 (1 要素あたり, opt トレースから)

| ケース | CEK 元 | CEK opt版 | CEK cc | CEK opt-cc | CPS 元 | CPS opt版 | CPS cc | CPS opt-cc | 3imp 元 | 3imp opt版 | 3imp cc | 3imp opt-cc |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| case01 | 36.42 | 9.41 | 39.42 | 9.41 | 40.47 | 9.34 | 43.47 | 9.34 | 16.26 | 14.24 | 17.28 | 14.25 |
| case02 | 30.54 | 9.41 | 33.57 | 9.41 | 34.59 | 9.34 | 37.62 | 9.34 | 21.30 | 14.24 | 21.34 | 14.25 |
| case03 | 13.47 | 10.44 | 15.49 | 10.44* | 13.36 | 10.36 | 15.36 | 10.36* | 17.30 | 14.27 | 18.31 | 14.27* |
| case04 | 11.89 | 11.89 | 12.11 | 11.89* | 11.89 | 11.89 | 12.11 | 11.89* | 14.84 | 15.06 | 14.95 | 15.06* |
| case05 | 9.44 | 9.41 | 9.44 | 9.41 | 9.37 | 9.34 | 9.37 | 9.34 | 12.25 | 12.22 | 12.27 | 12.23 |
| case06 | 9.39 | 9.41 | 9.44 | 9.41 | 9.38 | 9.34 | 9.37 | 9.34 | 14.28 | 14.24 | 14.30 | 14.25 |
| case07 | 9.38 | 9.41 | 9.47 | 9.41 | 9.37 | 9.34 | 9.40 | 9.34 | 14.29 | 14.24 | 14.32 | 14.25 |
| case08 | 11.66 | 9.41 | 11.81 | 9.41 | 11.66 | 9.34 | 11.76 | 9.34 | 23.39 | 16.26 | 23.45 | 16.27 |
| case09 | 58.11 | 11.79 | 58.11 | 11.79* | 58.11 | 11.79 | 58.11 | 11.79* | 14.20 | 14.86 | 14.32 | 14.86* |
| case10 | 12.00 | 11.89 | 12.22 | 11.89* | 12.00 | 11.89 | 12.22 | 11.89* | 17.26 | 19.46 | 17.37 | 19.46* |
| case11 | 3.47 | 3.44 | 3.49 | 3.44* | 3.47 | 3.44 | 3.49 | 3.44* | 17.29 | 17.31 | 17.30 | 17.31* |
| case12 | 9.41 | 9.43 | 9.41 | 9.43* | 9.34 | 9.36 | 9.34 | 9.36* | 12.22 | 12.25 | 12.23 | 12.25* |
| case13 | 9.44 | 9.41 | 9.49 | 9.41 | 9.43 | 9.34 | 9.42 | 9.34 | 17.38 | 14.24 | 17.41 | 14.25 |
| case14 | 9.41 | 9.41 | 9.50 | 9.41 | 9.40 | 9.34 | 9.43 | 9.34 | 14.32 | 14.24 | 14.36 | 14.25 |
| case15 | 10.44 | 15.44 | - | 15.44* | 10.37 | 15.44 | - | 15.44* | 15.28 | 15.31 | - | 15.31* |

### トレースの種類と最も回ったループ (1 周あたりの割り当て op, noopt → opt)

#### CEK

| ケース | 版 | トレースの種類 | 最も回ったループの周回数 | 割り当て op (noopt → opt) |
| --- | --- | --- | ---: | --- |
| case01 | 元 | ? 4707, bridge 2, loop 2 | 19,998,960 | new_array_clear 62, new_with_vtable 84 → new_array_clear 8, new_with_vtable 9 |
| case01 | opt版 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 53, new_with_vtable 69 → new_array_clear 2, new_with_vtable 3 |
| case01 | cc | ? 4725, bridge 2, loop 2 | 19,998,960 | new_array_clear 57, new_with_vtable 91 → new_array_clear 8, new_with_vtable 9 |
| case01 | opt-cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 51, new_with_vtable 69 → new_array_clear 2, new_with_vtable 3 |
| case02 | 元 | ? 4720, bridge 3, loop 3 | 19,998,960 | new_array_clear 64, new_with_vtable 86 → new_array_clear 7, new_with_vtable 7 |
| case02 | opt版 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 53, new_with_vtable 69 → new_array_clear 2, new_with_vtable 3 |
| case02 | cc | ? 4742, bridge 3, loop 3 | 19,998,960 | new_array_clear 58, new_with_vtable 95 → new_array_clear 7, new_with_vtable 7 |
| case02 | opt-cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 51, new_with_vtable 69 → new_array_clear 2, new_with_vtable 3 |
| case03 | 元 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 59, new_with_vtable 79 → new_array_clear 3, new_with_vtable 6 |
| case03 | opt版 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 47, new_with_vtable 61 → new_array_clear 2, new_with_vtable 4 |
| case03 | cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 60, new_with_vtable 92 → new_array_clear 4, new_with_vtable 7 |
| case04 | 元 | bridge 4, loop 2 | 9,999,054 | new_array_clear 45, new_with_vtable 59 → new_array_clear 2, new_with_vtable 3 |
| case04 | opt版 | bridge 4, loop 2 | 9,999,054 | new_array_clear 37, new_with_vtable 48 → new_array_clear 2, new_with_vtable 3 |
| case04 | cc | bridge 4, loop 2 | 9,999,054 | new_array_clear 43, new_with_vtable 62 → new_array_clear 2, new_with_vtable 3 |
| case05 | 元 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 51, new_with_vtable 67 → new_array_clear 2, new_with_vtable 3 |
| case05 | opt版 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 45, new_with_vtable 59 → new_array_clear 2, new_with_vtable 3 |
| case05 | cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 47, new_with_vtable 70 → new_array_clear 2, new_with_vtable 3 |
| case05 | opt-cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 43, new_with_vtable 59 → new_array_clear 2, new_with_vtable 3 |
| case06 | 元 | bridge 3, loop 2 | 9,998,970 | new_array_clear 59, new_with_vtable 77 → new_array_clear 2, new_with_vtable 3 |
| case06 | opt版 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 53, new_with_vtable 69 → new_array_clear 2, new_with_vtable 3 |
| case06 | cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 55, new_with_vtable 83 → new_array_clear 2, new_with_vtable 3 |
| case06 | opt-cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 51, new_with_vtable 72 → new_array_clear 2, new_with_vtable 3 |
| case07 | 元 | bridge 3, loop 2 | 9,998,970 | new_array_clear 81, new_with_vtable 107 → new_array_clear 2, new_with_vtable 3 |
| case07 | opt版 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 53, new_with_vtable 69 → new_array_clear 2, new_with_vtable 3 |
| case07 | cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 75, new_with_vtable 119 → new_array_clear 2, new_with_vtable 3 |
| case07 | opt-cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 51, new_with_vtable 75 → new_array_clear 2, new_with_vtable 3 |
| case08 | 元 | ? 4729, bridge 4, loop 3 | 19,798,770 | new_array_clear 65, new_with_vtable 85 → new_array_clear 2, new_with_vtable 3 |
| case08 | opt版 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 61, new_with_vtable 79 → new_array_clear 2, new_with_vtable 3 |
| case08 | cc | ? 5150, bridge 4, entry bridge 1, loop 3 | 19,798,650 | new_array_clear 59, new_with_vtable 91 → new_array_clear 2, new_with_vtable 3 |
| case08 | opt-cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 59, new_with_vtable 79 → new_array_clear 2, new_with_vtable 3 |
| case09 | 元 | bridge 7, entry bridge 1, loop 2 | 11,099,046 | new_array_clear 52, new_with_vtable 50 → new_array_clear 32, new_with_vtable 10 |
| case09 | opt版 | bridge 4, loop 2 | 9,999,054 | new_array_clear 37, new_with_vtable 48 → new_array_clear 2, new_with_vtable 3 |
| case09 | cc | bridge 7, entry bridge 2, loop 2 | 11,099,046 | new_array_clear 52, new_with_vtable 50 → new_array_clear 32, new_with_vtable 10 |
| case10 | 元 | bridge 4, loop 2 | 9,999,054 | new_array_clear 53, new_with_vtable 69 → new_array_clear 2, new_with_vtable 3 |
| case10 | opt版 | bridge 4, loop 2 | 9,999,054 | new_array_clear 53, new_with_vtable 68 → new_array_clear 2, new_with_vtable 3 |
| case10 | cc | bridge 4, loop 2 | 9,999,054 | new_array_clear 51, new_with_vtable 75 → new_array_clear 2, new_with_vtable 3 |
| case11 | 元 | bridge 3, loop 3 | 9,998,970 | new_array_clear 50, new_with_vtable 64 → new_with_vtable 2 |
| case11 | opt版 | bridge 3, loop 3 | 9,998,970 | new_array_clear 42, new_with_vtable 53 → new_with_vtable 2 |
| case11 | cc | bridge 3, loop 3 | 9,998,970 | new_array_clear 48, new_with_vtable 67 → new_with_vtable 2 |
| case12 | 元 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 45, new_with_vtable 59 → new_array_clear 2, new_with_vtable 3 |
| case12 | opt版 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 37, new_with_vtable 48 → new_array_clear 2, new_with_vtable 3 |
| case12 | cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 43, new_with_vtable 62 → new_array_clear 2, new_with_vtable 3 |
| case13 | 元 | bridge 3, loop 2 | 9,998,970 | new_array_clear 83, new_with_vtable 103 → new_array_clear 2, new_with_vtable 3 |
| case13 | opt版 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 53, new_with_vtable 69 → new_array_clear 2, new_with_vtable 3 |
| case13 | cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 77, new_with_vtable 115 → new_array_clear 2, new_with_vtable 3 |
| case13 | opt-cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 51, new_with_vtable 75 → new_array_clear 2, new_with_vtable 3 |
| case14 | 元 | bridge 3, loop 2 | 9,998,970 | new_array_clear 71, new_with_vtable 93 → new_array_clear 2, new_with_vtable 3 |
| case14 | opt版 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 53, new_with_vtable 69 → new_array_clear 2, new_with_vtable 3 |
| case14 | cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 63, new_with_vtable 105 → new_array_clear 2, new_with_vtable 3 |
| case14 | opt-cc | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 51, new_with_vtable 72 → new_array_clear 2, new_with_vtable 3 |
| case15 | 元 | ? 1, bridge 3, loop 3 | 9,998,970 | new_array_clear 61, new_with_vtable 83 → new_array_clear 2, new_with_vtable 4 |
| case15 | opt版 | bridge 3, loop 3 | 9,998,970 | new_array_clear 50, new_with_vtable 69 → new_array_clear 3, new_with_vtable 5 |

#### CPS

| ケース | 版 | トレースの種類 | 最も回ったループの周回数 | 割り当て op (noopt → opt) |
| --- | --- | --- | ---: | --- |
| case01 | 元 | bridge 3, loop 2 | 19,998,960 | new_array_clear 62, new_with_vtable 35 → new_array_clear 8, new_with_vtable 9 |
| case01 | opt版 | bridge 2, loop 2 | 9,998,970 | new_array_clear 53, new_with_vtable 27 → new_array_clear 2, new_with_vtable 3 |
| case01 | cc | bridge 3, loop 2 | 19,998,960 | new_array_clear 60, new_with_vtable 38 → new_array_clear 8, new_with_vtable 9 |
| case01 | opt-cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 52, new_with_vtable 27 → new_array_clear 2, new_with_vtable 3 |
| case02 | 元 | bridge 4, entry bridge 1, loop 3 | 19,998,960 | new_array_clear 64, new_with_vtable 35 → new_array_clear 7, new_with_vtable 7 |
| case02 | opt版 | bridge 2, loop 2 | 9,998,970 | new_array_clear 53, new_with_vtable 27 → new_array_clear 2, new_with_vtable 3 |
| case02 | cc | bridge 4, entry bridge 1, loop 3 | 19,998,960 | new_array_clear 61, new_with_vtable 38 → new_array_clear 7, new_with_vtable 7 |
| case02 | opt-cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 52, new_with_vtable 27 → new_array_clear 2, new_with_vtable 3 |
| case03 | 元 | bridge 2, loop 2 | 9,998,970 | new_array_clear 59, new_with_vtable 33 → new_array_clear 3, new_with_vtable 6 |
| case03 | opt版 | bridge 2, loop 2 | 9,998,970 | new_array_clear 47, new_with_vtable 23 → new_array_clear 2, new_with_vtable 4 |
| case03 | cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 61, new_with_vtable 38 → new_array_clear 4, new_with_vtable 7 |
| case04 | 元 | bridge 4, loop 2 | 9,999,054 | new_array_clear 45, new_with_vtable 23 → new_array_clear 2, new_with_vtable 3 |
| case04 | opt版 | bridge 4, loop 2 | 9,999,054 | new_array_clear 37, new_with_vtable 18 → new_array_clear 2, new_with_vtable 3 |
| case04 | cc | bridge 4, loop 2 | 9,999,054 | new_array_clear 44, new_with_vtable 24 → new_array_clear 2, new_with_vtable 3 |
| case05 | 元 | bridge 2, loop 2 | 9,998,970 | new_array_clear 51, new_with_vtable 27 → new_array_clear 2, new_with_vtable 3 |
| case05 | opt版 | bridge 2, loop 2 | 9,998,970 | new_array_clear 45, new_with_vtable 23 → new_array_clear 2, new_with_vtable 3 |
| case05 | cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 49, new_with_vtable 28 → new_array_clear 2, new_with_vtable 3 |
| case05 | opt-cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 44, new_with_vtable 23 → new_array_clear 2, new_with_vtable 3 |
| case06 | 元 | bridge 3, loop 2 | 9,998,970 | new_array_clear 59, new_with_vtable 31 → new_array_clear 2, new_with_vtable 3 |
| case06 | opt版 | bridge 2, loop 2 | 9,998,970 | new_array_clear 53, new_with_vtable 27 → new_array_clear 2, new_with_vtable 3 |
| case06 | cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 57, new_with_vtable 33 → new_array_clear 2, new_with_vtable 3 |
| case06 | opt-cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 52, new_with_vtable 28 → new_array_clear 2, new_with_vtable 3 |
| case07 | 元 | bridge 3, loop 2 | 9,998,970 | new_array_clear 81, new_with_vtable 45 → new_array_clear 2, new_with_vtable 3 |
| case07 | opt版 | bridge 2, loop 2 | 9,998,970 | new_array_clear 53, new_with_vtable 27 → new_array_clear 2, new_with_vtable 3 |
| case07 | cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 78, new_with_vtable 49 → new_array_clear 2, new_with_vtable 3 |
| case07 | opt-cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 52, new_with_vtable 29 → new_array_clear 2, new_with_vtable 3 |
| case08 | 元 | ? 4814, bridge 4, loop 3 | 19,798,770 | new_array_clear 65, new_with_vtable 35 → new_array_clear 2, new_with_vtable 3 |
| case08 | opt版 | bridge 2, loop 2 | 9,998,970 | new_array_clear 61, new_with_vtable 31 → new_array_clear 2, new_with_vtable 3 |
| case08 | cc | ? 4764, bridge 4, loop 3 | 19,798,770 | new_array_clear 62, new_with_vtable 37 → new_array_clear 2, new_with_vtable 3 |
| case08 | opt-cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 60, new_with_vtable 31 → new_array_clear 2, new_with_vtable 3 |
| case09 | 元 | bridge 6, loop 2 | 11,099,046 | new_array_clear 52, new_with_vtable 21 → new_array_clear 32, new_with_vtable 10 |
| case09 | opt版 | bridge 4, loop 2 | 9,999,054 | new_array_clear 37, new_with_vtable 18 → new_array_clear 2, new_with_vtable 3 |
| case09 | cc | bridge 6, loop 2 | 11,099,046 | new_array_clear 52, new_with_vtable 21 → new_array_clear 32, new_with_vtable 10 |
| case10 | 元 | bridge 4, loop 2 | 9,999,054 | new_array_clear 53, new_with_vtable 27 → new_array_clear 2, new_with_vtable 3 |
| case10 | opt版 | bridge 4, loop 2 | 9,999,054 | new_array_clear 53, new_with_vtable 26 → new_array_clear 2, new_with_vtable 3 |
| case10 | cc | bridge 4, loop 2 | 9,999,054 | new_array_clear 52, new_with_vtable 29 → new_array_clear 2, new_with_vtable 3 |
| case11 | 元 | bridge 3, loop 3 | 9,998,970 | new_array_clear 50, new_with_vtable 25 → new_with_vtable 2 |
| case11 | opt版 | bridge 3, loop 3 | 9,998,970 | new_array_clear 42, new_with_vtable 20 → new_with_vtable 2 |
| case11 | cc | bridge 3, loop 3 | 9,998,970 | new_array_clear 49, new_with_vtable 26 → new_with_vtable 2 |
| case12 | 元 | bridge 2, loop 2 | 9,998,970 | new_array_clear 45, new_with_vtable 23 → new_array_clear 2, new_with_vtable 3 |
| case12 | opt版 | bridge 2, loop 2 | 9,998,970 | new_array_clear 37, new_with_vtable 18 → new_array_clear 2, new_with_vtable 3 |
| case12 | cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 44, new_with_vtable 24 → new_array_clear 2, new_with_vtable 3 |
| case13 | 元 | bridge 3, loop 2 | 9,998,970 | new_array_clear 83, new_with_vtable 41 → new_array_clear 2, new_with_vtable 3 |
| case13 | opt版 | bridge 2, loop 2 | 9,998,970 | new_array_clear 53, new_with_vtable 27 → new_array_clear 2, new_with_vtable 3 |
| case13 | cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 80, new_with_vtable 45 → new_array_clear 2, new_with_vtable 3 |
| case13 | opt-cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 52, new_with_vtable 29 → new_array_clear 2, new_with_vtable 3 |
| case14 | 元 | bridge 3, loop 2 | 9,998,970 | new_array_clear 71, new_with_vtable 39 → new_array_clear 2, new_with_vtable 3 |
| case14 | opt版 | bridge 2, loop 2 | 9,998,970 | new_array_clear 53, new_with_vtable 27 → new_array_clear 2, new_with_vtable 3 |
| case14 | cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 67, new_with_vtable 43 → new_array_clear 2, new_with_vtable 3 |
| case14 | opt-cc | bridge 2, loop 2 | 9,998,970 | new_array_clear 52, new_with_vtable 28 → new_array_clear 2, new_with_vtable 3 |
| case15 | 元 | bridge 2, loop 2 | 9,998,970 | new_array_clear 61, new_with_vtable 33 → new_array_clear 2, new_with_vtable 4 |
| case15 | opt版 | bridge 3, loop 3 | 9,998,970 | new_array_clear 50, new_with_vtable 26 → new_array_clear 3, new_with_vtable 5 |

#### 3imp

| ケース | 版 | トレースの種類 | 最も回ったループの周回数 | 割り当て op (noopt → opt) |
| --- | --- | --- | ---: | --- |
| case01 | 元 | bridge 3, loop 3 | 10,098,756 | new_array_clear 1, new_with_vtable 9 → new_array_clear 1, new_with_vtable 9 |
| case01 | opt版 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case01 | cc | bridge 3, loop 3 | 10,098,756 | new_array_clear 1, new_with_vtable 10 → new_array_clear 1, new_with_vtable 10 |
| case01 | opt-cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case02 | 元 | bridge 6, loop 4 | 19,998,101 | new_with_vtable 7 → new_with_vtable 7 |
| case02 | opt版 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case02 | cc | bridge 6, loop 4 | 19,998,117 | new_with_vtable 7 → new_with_vtable 7 |
| case02 | opt-cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case03 | 元 | bridge 3, loop 3 | 10,098,756 | new_array_clear 1, new_with_vtable 10 → new_array_clear 1, new_with_vtable 10 |
| case03 | opt版 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case03 | cc | bridge 3, loop 3 | 10,098,756 | new_array_clear 1, new_with_vtable 11 → new_array_clear 1, new_with_vtable 11 |
| case04 | 元 | bridge 6, loop 4 | 10,998,526 | new_with_vtable 6 → new_with_vtable 6 |
| case04 | opt版 | bridge 6, loop 4 | 10,998,526 | new_with_vtable 6 → new_with_vtable 6 |
| case04 | cc | bridge 6, loop 4 | 10,998,526 | new_with_vtable 6 → new_with_vtable 6 |
| case05 | 元 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 6 → new_with_vtable 6 |
| case05 | opt版 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 6 → new_with_vtable 6 |
| case05 | cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 6 → new_with_vtable 6 |
| case05 | opt-cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 6 → new_with_vtable 6 |
| case06 | 元 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case06 | opt版 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case06 | cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case06 | opt-cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case07 | 元 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case07 | opt版 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case07 | cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case07 | opt-cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case08 | 元 | bridge 6, loop 4 | 19,998,148 | new_with_vtable 8 → new_with_vtable 8 |
| case08 | opt版 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 10 → new_with_vtable 10 |
| case08 | cc | bridge 6, loop 4 | 19,998,109 | new_with_vtable 8 → new_with_vtable 8 |
| case08 | opt-cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 10 → new_with_vtable 10 |
| case09 | 元 | bridge 8, entry bridge 1, loop 4 | 10,998,499 | new_with_vtable 5 → new_with_vtable 5 |
| case09 | opt版 | bridge 6, loop 4 | 10,998,526 | new_with_vtable 6 → new_with_vtable 6 |
| case09 | cc | bridge 8, entry bridge 1, loop 4 | 10,998,499 | new_with_vtable 5 → new_with_vtable 5 |
| case10 | 元 | bridge 6, loop 4 | 10,998,526 | new_with_vtable 8 → new_with_vtable 8 |
| case10 | opt版 | bridge 6, loop 4 | 10,998,526 | new_with_vtable 10 → new_with_vtable 10 |
| case10 | cc | bridge 6, loop 4 | 10,998,526 | new_with_vtable 8 → new_with_vtable 8 |
| case11 | 元 | bridge 3, loop 3 | 10,098,679 | new_with_vtable 5 → new_with_vtable 5 |
| case11 | opt版 | bridge 3, loop 3 | 10,098,679 | new_with_vtable 5 → new_with_vtable 5 |
| case11 | cc | bridge 3, loop 3 | 10,098,679 | new_with_vtable 5 → new_with_vtable 5 |
| case12 | 元 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 6 → new_with_vtable 6 |
| case12 | opt版 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 6 → new_with_vtable 6 |
| case12 | cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 6 → new_with_vtable 6 |
| case13 | 元 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 11 → new_with_vtable 11 |
| case13 | opt版 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case13 | cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 11 → new_with_vtable 11 |
| case13 | opt-cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case14 | 元 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case14 | opt版 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case14 | cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case14 | opt-cc | bridge 3, loop 3 | 10,098,756 | new_with_vtable 8 → new_with_vtable 8 |
| case15 | 元 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 9 → new_with_vtable 9 |
| case15 | opt版 | bridge 3, loop 3 | 10,098,756 | new_with_vtable 9 → new_with_vtable 9 |

出力: case01=998458, case02=997618, case03=997033, case04=998383, case05=998488, case06=998398, case07=995458, case08=997183, case09=998428, case10=997948, case11=998428, case12=998428, case13=995458, case14=996943, case15=997003
