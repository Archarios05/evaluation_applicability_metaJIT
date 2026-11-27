# 自由変数 1 個のクロージャ変換の計測結果 (2026-11-17, `fv1-nested` と `fv1-llcc`)

[計測結果20261117_fv1.md](計測結果20261117_fv1.md) から `fv1-ll` の結果を除いたもの。

## 条件

- 例題 (`計測案20261117/`。ループ回数 10^7 を 10^8 に置き換えて使用)。どちらも出力は同じ (3867。Python で出した値と一致)
  - `fv1-nested`: lambda lifting する前。小宮先生メールの例その1 をもとにしたもの。関数位置の `(lambda (m acc) ...)` がループ 1 周ごとに生成される。自由変数は `n` の 1 個 (`loop` はトップ・レベル)
  - `fv1-llcc`: `fv1-nested` に lambda lifting とクロージャ変換を適用したもの (メールの方式)。内側の lambda をトップ・レベルの `c1 (env m acc)` に出し、1 周ごとにクロージャ `(cons c1 (cons n '()))` を作って `call2` で呼ぶ (cons 2 個)
  - 例その1 の `(if (= m 10) (begin (display n) (newline)))` は、対象言語に `begin` と代替部なしの `if` がないので、`acc` に足し込む形 (`acc <- (acc + m) mod 1000003`) に置き換えた
- 実装: CEK, CPS, 3imp (3imp_vable は計測していない)
- バイナリ: f0091a5 から翻訳したもの (WSL の `~/metajit_build_20261115`)。f0091a5 から HEAD (09b1bda) までの間にインタプリタのソースは変わっていない
- 環境: WSL2 Ubuntu, AMD Ryzen 7 7730U, `taskset -c 2`
- スクリプト: `bench/run_alloc.py --ex-dir 計測案20261117 --impls CEK,CPS,3imp` で計測、`bench/alloc_table.py` で表を作成
- 結果: `bench/results/runs/20261117-1935-alloc-fv1/`
  - `logs/*.gcnojit.log`, `logs/*.gcjit.log` が GC ログ (`gc-minor`, `gc-collect-step`, `gc-collect-done` など)、`logs/*.noopt.log` が JIT ログ (`jit-tracing`, `jit-log-noopt`, `jit-log-opt`, `jit-summary`, `jit-backend-counts`)。最適化前と最適化後のトレースをすべて含む

各列の取り方は [計測結果20261116_closure.md](計測結果20261116_closure.md) と同じ。

- 時間: ログなしで 3 回走らせた中央値
- GC 回数: `PYPYLOG=gc-*` を付けた別の実行で、`gc-minor` と `gc-collect-done` のセクション数
- 割り当て量: マイナー GC 回数 × nursery サイズ (4 MiB)
- 割り当て回数: JIT なしは、最も回ったループの noopt トレースにある割り当て op の数 (1 周あたり) × 10^8。JIT ありは、opt トレースの区間ごとの割り当て op の数 × 実行回数 の合計

## 時間 (s)

| 実装 | `fv1-nested` | `fv1-llcc` |
| --- | ---: | ---: |
| CEK nojit | 79.43 | 121.93 |
| CEK jit | 0.36 | 0.40 |
| CPS nojit | 83.10 | 124.35 |
| CPS jit | 0.39 | 0.40 |
| 3imp nojit | 31.89 | 48.52 |
| 3imp jit | 6.69 | 9.59 |

## GC 回数

### マイナー GC

| 実装 | `fv1-nested` | `fv1-llcc` |
| --- | ---: | ---: |
| CEK nojit | 141,526 | 211,908 |
| CEK jit | 4 | 5 |
| CPS nojit | 101,853 | 152,780 |
| CPS jit | 2 | 3 |
| 3imp nojit | 10,682 | 14,878 |
| 3imp jit | 10,684 | 14,880 |

### メジャー GC

| 実装 | `fv1-nested` | `fv1-llcc` |
| --- | ---: | ---: |
| CEK nojit | 1 | 1 |
| CEK jit | 0 | 0 |
| CPS nojit | 0 | 1 |
| CPS jit | 0 | 0 |
| 3imp nojit | 0 | 0 |
| 3imp jit | 0 | 0 |

### GC 時間 (s, 括弧内は GC ログを取った実行の時間に対する割合)

| 実装 | `fv1-nested` | `fv1-llcc` |
| --- | ---: | ---: |
| CEK nojit | 1.032 (1.3%) | 1.621 (1.3%) |
| CEK jit | 0.000 (0.1%) | 0.000 (0.1%) |
| CPS nojit | 0.866 (1.0%) | 1.311 (1.1%) |
| CPS jit | 0.000 (0.0%) | 0.000 (0.0%) |
| 3imp nojit | 0.154 (0.5%) | 0.231 (0.5%) |
| 3imp jit | 0.083 (1.2%) | 0.112 (1.2%) |

## メモリ割り当て

### 割り当て量 (GB)

| 実装 | `fv1-nested` | `fv1-llcc` |
| --- | ---: | ---: |
| CEK nojit | 593.60 | 888.81 |
| CEK jit | 0.02 | 0.02 |
| CPS nojit | 427.20 | 640.81 |
| CPS jit | 0.01 | 0.01 |
| 3imp nojit | 44.80 | 62.40 |
| 3imp jit | 44.81 | 62.41 |

### 割り当て回数 (合計)

| 実装 | `fv1-nested` | `fv1-llcc` |
| --- | ---: | ---: |
| CEK nojit | 2.04 × 10^10 | 3.04 × 10^10 |
| CEK jit | 4,753 | 2,932 |
| CPS nojit | 1.35 × 10^10 | 2.01 × 10^10 |
| CPS jit | 0 | 240 |
| 3imp nojit | 1.80 × 10^9 | 2.40 × 10^9 |
| 3imp jit | 1.91 × 10^9 | 2.86 × 10^9 |

### 割り当て回数 (1 周あたり)

| 実装 | `fv1-nested` | `fv1-llcc` |
| --- | ---: | ---: |
| CEK nojit | 204 | 304 |
| CEK jit | 0 | 0 |
| CPS nojit | 135 | 201 |
| CPS jit | 0 | 0 |
| 3imp nojit | 18 | 24 |
| 3imp jit | 19.1 | 28.6 |

### 最も回ったループの割り当て op の内訳 (1 周あたり, noopt → opt)

| 実装 | `fv1-nested` | `fv1-llcc` |
| --- | --- | --- |
| CEK | new_array_clear 88, new_with_vtable 116 → 0 | new_array_clear 134, new_with_vtable 170 → 0 |
| CPS | new_array_clear 88, new_with_vtable 47 → 0 | new_array_clear 134, new_with_vtable 67 → 0 |
| 3imp | new_with_vtable 18 → 18 | new_with_vtable 24 → 24 |

3imp の opt トレース (ホットループ, label の後) で残る `new_with_vtable` のクラス (直後の `setfield_gc` のフィールド名から判定):

| | `fv1-nested` | `fv1-llcc` |
| --- | --- | --- |
| `W_Frame` | 9 | 14 |
| `W_Int` | 8 | 8 |
| `W_Functional` (関数位置の lambda) | 1 | - |
| `W_Pair` (クロージャと環境) | - | 2 |

## 気づいたこと

- **lambda lifting + クロージャ変換 (`fv1-llcc`) は、JIT なしではどの実装でも時間と割り当てが約 1.5 倍になる** (CEK 79s → 122s、1 周の割り当て 204 → 304)。`cons`・`car`・`cdr` と `call2` の呼出しを解釈するため
- JIT ありの CEK・CPS では、どちらもホットループの割り当てがすべて消え、時間もほぼ同じ (0.36〜0.40s)。`fv1-llcc` で作るペア (クロージャ `(c1 . (n))` と環境 `(n)`) もエスケープ解析で消えている
  - 計測案20261116 の `env-cc` (自由変数 6 個) では CEK jit だけトレースが 2 本に分かれて 1 周 12 個の割り当てが残ったが、自由変数 1 個の今回はループのトレースが 1 本だけで、割り当ては残っていない
- 3imp は JIT ありでも割り当てが残る。`fv1-llcc` では 1 周 24 個に増え (6.7s → 9.6s)、増えたのは `W_Frame` (+5。`cons`・`car`・`cdr` などの非末尾呼出しが増えた分と思われるが、1 個ずつの対応は未確認) とペア 2 個
- メジャー GC はどれも 0〜1 回で、GC 時間は実行時間の 1.3% 以下
