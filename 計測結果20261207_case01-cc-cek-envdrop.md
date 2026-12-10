# CEK の case01-cc に「最後のオペランドを待つ継続は env を持たない」(①) を入れた計測 (2026-12-07)

[計測結果20261207_lambda-cases-cc-should-enter.md](計測結果20261207_lambda-cases-cc-should-enter.md) の所見 6 で、case01 の c1 の PairVal が jump に届く経路は、外側の `(apply-closure f [·])` の継続 `ApplyClosureArgsKont` の `env` (apply-twice の Frame) だけだと分かった。
その継続は値を受け取ると適用に進むだけで `env` を読まない。そこで 12/04 の ① と同じ変更を入れて、case01-cc を計測した。

**結論: c1 の PairVal の割り当ては opt トレースから消えた** (#1 Loop 2 と #6 bridge の両方)。
一緒に消えたのは、apply-twice の Frame とその値の配列。ループ #1 の本体に残る割り当ては、17 個から 14 個に減った。
c1 の VectorVal (env) と c2 の PairVal は残った。時間の差は揺れの範囲だった。

## 変更

`RPythonCEK/cont.py`, `RPythonCEK/exp.py` (未コミット。差分は `bench/results/runs/20261207-1447-alloc-case01-cc-cek-envdrop/cont.diff`)。

```python
def kont_env(env, i, exps):
    # exps[i] が最後の部分式なら、その値を待つ継続は環境を読まないので持たせない
    if i + 1 == len(exps):
        return None
    return env
```

継続を作る所で、`env` の代わりに `kont_env(env, i, …)` を渡す。部分式の評価には、これまでどおり `env` を渡す。

| 継続 | 作る所 |
|---|---|
| `AppKont` | `AppExp.eval_step` (演算子を待つ。引数 0 個のときだけ None)、`AppKont.apply_kont` |
| `DirectAppKont` | `DirectAppExp.eval_step`、`DirectAppKont.apply_kont` |
| `MakeEnvKont` | `MakeEnvExp.eval_step`、`MakeEnvKont.apply_kont` |
| `ApplyClosureKont` | `ApplyClosureExp.eval_step` (引数 0 個のときだけ None) |
| `ApplyClosureArgsKont` | `apply_closure_args` |

12/04 の ① は `AppKont`、`MakeEnvKont`、`ApplyClosureArgsKont` の `apply_kont` 側 3 か所だった。今回は次も同じ規則にそろえた。

- その後に入った `DirectAppKont`
- 継続を最初に作る `*Exp.eval_step` (引数 1 個なら、最初の継続が最後のオペランドを待つことになるため)

case01 で効くのは `apply_closure_args` と、cons の 2 番目のオペランドを待つ `AppKont` の 2 か所である (下の「ループ #1 の本体」)。CPS 版には入れていない。

- `python smoke_test.py`: all smoke tests passed
- CPython で case01-cc, case02-cc, case08-cc (n = 50) を実行: 変更前と同じ出力

## 条件

- envdrop: `bench/results/runs/20261207-1447-alloc-case01-cc-cek-envdrop/`。バイナリは WSL の `~/metajit_build_20261207_cek-envdrop2` (HEAD 46bcf9d + 上の差分。46bcf9d は fb805c4 に計測ログを足したコミットで、ソースは同じ)
- base: `bench/results/runs/20261207-1447-alloc-case01-cc-cek-base/`。`~/metajit_should_enter/after` (20261207-1128 と同じバイナリ。ソースは HEAD の `RPythonCEK/` と同じであることを確かめた) を、同じ時間帯に測り直した
- 例題 `test_20261127/lambda-cases/case01-cc.scm`、`n = 100000`、100 要素 → 計 10^7 要素。`taskset -c 2`
- ログ: 各 run の `logs/CEK-case01-cc.noopt.log` (envdrop 21,633 行、base 21,637 行)

## 結果

### 割り当て

| | base | envdrop |
|---|---:|---:|
| #1 Loop 2 本体の割り当て (残/noopt) | 17/136 | **14/136** |
| #6 bridge (残/noopt) | 41/220 | **38/220** |
| #4 entry bridge (残/noopt) | 11/88 | 8/88 |
| #2 bridge、#7 bridge (残/noopt) | 5/7、405/513 | 5/7、405/513 (同じ) |
| 割り当て量 (GC からの見積もり, JIT あり) | 8.17 GB | **7.37 GB** |
| マイナー GC (JIT あり) | 1947 | 1757 |

- noopt の割り当て数は変わらない (136)。変わったのは継続の `env` フィールドの中身だけである
- #1 の本体を最後まで通る回数は、label の通過 19,998,757 回から #2 の 9,999,277 回を引いた 9,999,480 回 (= 10^7 要素)。#1 の割り当ては全部 jump の直前にあるので、この回数だけ起きる
- 減った量 0.80 GB / 10^7 要素 = 1 要素あたり約 80 B。消えた 3 個 (Frame 24 B、2 要素の配列 32 B、PairVal 24 B) の合計と合う
- #4 は 99,343 回入るが、ほぼ全部 9 行目のガードで #7 に出る (#7 が 99,114 回)。そのため、#4 で減った分は合計にほとんど効かない

### 時間 (JIT あり)

run_alloc.py の 3 回 (中央値): base 1.908 s、envdrop 1.804 s。
測る順番の影響を避けるため、2 つのバイナリを交互に 5 回ずつ実行し直した。

| 回 | 1 | 2 | 3 | 4 | 5 | 中央値 |
|---|---:|---:|---:|---:|---:|---:|
| base | 2.155 | 2.064 | 1.882 | 1.764 | 1.671 | 1.882 |
| envdrop | 1.843 | 1.851 | 1.893 | 1.668 | 1.661 | 1.843 |

**差 (約 2%) は揺れ (base の中で 1.67〜2.16 s) の範囲で、どちらが速いかは言えない。** JIT なしは base 11.52 s、envdrop 11.94 s で、これも揺れの範囲である。

## トレース

トレースの本数・種類・周回数は base と同じ (L/B/E/A = 2/3/1/0、abort は trace too long 498 回)。実行の木も [計測結果20261207_lambda-cases-cc-should-enter.md](計測結果20261207_lambda-cases-cc-should-enter.md) の after の case01 と同じである。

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

| トレース | 周回数 | 期待値 |
|---|---:|---|
| #1 Loop 2 の label | 19,998,757 | 2×10^7 (c1 の本体を 1 要素で 2 回通る) |
| #2 bridge | 9,999,277 | 10^7 |
| #6 bridge | 99,782 | 10^5 |
| #7 bridge | 99,114 | 10^5 |

### ループ #1 の本体 (envdrop、L1168–1303)

#1 は、c1 の 2 回目の呼出しの本体 `(+ y 1)` から始まり、次の要素の c1 の 1 回目の呼出しの本体で jump する。
base と、命令を正規化して比べた差は次の 3 つだけである。

1. **消えた**: apply-twice の Frame (`new_with_vtable` 24 B)、その値の配列 (`new_array_clear(2)`)、c1 の PairVal、これらへの setfield / setarrayitem
2. `inst_env` が null になった継続が 2 つ
   - jump の第 1 引数の `ApplyClosureArgsKont` (L1300)。base ではここに apply-twice の Frame が入っていた (base L1301)
   - 前の要素の cons の、2 番目のオペランド `(map f (cdr xs))` を待つ `AppKont` (L1287)。base ではループの外から来た map の Frame `p30` が入っていた (base L1288)。もともと割り当てではないので、割り当ての数は変わらない
3. **増えた**: `i31 = int_eq(i13, i27)` と `guard_true(i31)` の 1 組 (L1200–1201)。`kont_env` の `i + 1 == len(rands)` の検査である。cons の `AppKont` はループの外 (`p1`) から来るので、その `app` が定数にならず、検査が畳み込まれない

jump 時の継続 `p79` (`ApplyClosureArgsKont`) は、`vals` = `[c1 の code p59, c1 の env p74]` を持つ (L1295–1296)。PairVal は分解された後の 2 つのフィールドとしてだけ使われるので、virtual のまま消えた。

```
envdrop の #1 に残る 14 個
  p14 ArrayP[?], p19 ArrayP[1], p20 IntVal         … cons の AppKont の vals を伸ばす ll_arraycopy に渡る (base と同じ)
  p71 Frame (c1 の Frame) + p73 ArrayP[2]           … jump の第 0 引数
  p74 VectorVal (c1 の env) + p76 ArrayP[0]         … c1 の Frame の vals[0] と、p79 の vals[1] に入る
  p79 ApplyClosureArgsKont + p95 ArrayP[2]           … jump の第 1 引数
  p80 AppKont (新しい cons) + p82 Frame (map) + p85 ArrayP[2] + p91 ArrayP[1]   … p79 の kont
  p88 AppKont (前の cons, env = null)                … p80 の kont
```

### クロージャを作る bridge #6 (envdrop、L3600–3691)

logtool `allocs 6 --list` は、残った PairVal を「区間 40 (c1 の make-env/0)」と対応づけていた。しかし本文を読むと逆である。

- 残った PairVal `p1237` の car は `p1193` = `global(case01-c2)` の値 (L3568, L3636)。これは map の Frame `p1233` の値に入り、その Frame を cons の `AppKont` `p1231` が `env` として持つ (L3644)。**c2 のクロージャ**である
- c1 の code `p1210` (`global(case01-c1)`, L3601) と env `p1225` は、直接 `ApplyClosureArgsKont` `p1230` の vals に入る (L3683–3684)。その `inst_env` は null である (L3688)。**c1 の PairVal は消えた**

base の #6 では、PairVal は 2 個とも残っていた。

## 所見

| 場所 | base | envdrop | 理由 |
|---|---|---|---|
| case01 c1 (要素ごと、#1) | 残った (1/1) | **消えた (0/1)** | 2 回目の呼出しを待つ `ApplyClosureArgsKont` が apply-twice の Frame を持たなくなり、PairVal が jump から辿れなくなった。code と env はフィールドとして vals に入る |
| case01 c1 (ラウンドの 1 要素目、#6) | 残った | **消えた** | 同上 (L3688) |
| case01 c1 の VectorVal (env) | 残った | 残った | c1 の Frame の vals[0] (jump の第 0 引数) と、継続の vals[1] (jump の第 1 引数) に入る |
| case01 c2 (ラウンドごと、#6) | 残った | 残った | map の Frame の f に入り、その Frame を cons の `AppKont` が env として持つ。cons の 2 番目のオペランド `(map f (cdr xs))` の評価に env が要るので、①の対象にならない |

1. **12/07 の所見 6 の予想どおり、c1 の PairVal の割り当ては opt トレースから消えた。** 一緒に apply-twice の Frame とその配列も消え、1 要素あたりの割り当ては 3 個 (約 80 B) 減った。VectorVal が残ることも予想どおりだった
2. **消えたのは、JIT 最適化器が新しく何かをしたからではない。** 処理系側で、継続が使わない環境への参照を手で切ったからである (「継続には生きている変数だけを持たせる」という safe-for-space の考え方)。参照が切れた後で PairVal を virtual のまま扱ったのは、既存のエスケープ解析の働きである。研究の問い (知識を与えずに JIT がやってくれるか) に対しては、「エスケープ解析は、jump の引数から辿れるオブジェクトを消せない。辿れるかどうかは処理系の継続の作りで決まる」という材料になる
3. 代わりに、要素ごとに `kont_env` の検査が 1 組増えた (L1200–1201)。継続がループの外から来るので、オペランドの個数が定数にならないため
4. 時間の差は揺れの範囲だった (交互 5 回の中央値 1.882 s → 1.843 s)。割り当て量は GC の見積もりで 10% 減った (8.17 → 7.37 GB)
5. ほかに分かったこと: logtool の `allocs --list` の noopt との対応づけは推定なので、同じ形の割り当て (make-env/0 の PairVal が 2 つ) を取り違えることがある。#6 では c1 と c2 が逆になっていた。判定には opt 本文の car の出どころを確かめる必要がある
