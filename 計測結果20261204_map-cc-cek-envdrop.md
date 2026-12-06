# CEK に「最後のオペランドを待つ継続は環境を持たない」を入れた計測 (2026-12-04)

[計測結果20261203_map-cc.md](計測結果20261203_map-cc.md) で、CEK の map のループと bridge にクロージャの割り当てが残る理由を 2 つ見つけた。

1. ループの中: cons の継続 `AppKont` が map の Frame (`f`, `xs`) を `env` として持ち続ける
2. bridge からループへの入口: bridge が preamble の label `label(p0, p1)` (reds の `env`, `kont`) に jump するので、Frame とその中の `f` が実体化される

このうち 1 を直す変更 (①) を CEK に入れて、同じ条件で計測した。

## 変更

`RPythonCEK/cont.py` (未コミット)。最後のオペランドを評価する間の継続には `env` を持たせない。

```python
# AppKont.apply_kont
if i < len(rands):
    env = self.env
    if i + 1 == len(rands):   # rands[i] が最後のオペランド
        env = None
    return EvalState(rands[i], self.env, AppKont(self.app, vals, env, self.kont))
```

同じ形の `MakeEnvKont.apply_kont` と `apply_closure_args` (`ApplyClosureArgsKont` を作る所) にも入れた。
最後のオペランドの値を受け取った継続は `apply_procedure(vals[1:], self.kont)` に進むだけで `env` を読まないので、意味は変わらない。末尾呼出しの扱い (呼出しに外側の `κ` をそのまま渡す) も変わらない。

- `python smoke_test.py`: all smoke tests passed
- CPython で `map.scm` (n = 100) を実行: 出力 1

## 条件

- ①版: `bench/results/runs/20261204-1521-alloc-map-cc-cek-envdrop/`。バイナリは WSL の `~/metajit_build_20261204_cek-envdrop` (HEAD e07cbc6 + 作業ツリーの `RPythonCEK/` と `s-reader/` から翻訳。差分は `cont.diff` に保存)
- 元の版: `bench/results/runs/20261204-1522-alloc-map-cc-cek-base/`。`~/metajit_build_20261127` (前回と同じバイナリ) を同じ時間帯に測り直したもの
  - ビルドに使った元の `cont.py` と今の作業ツリーの違いは、①とコメントだけであることを確かめた
- 例題 `計測案20261203/map.scm`、`n = 100000`、100 要素 → 計 10^7 要素。`taskset -c 2`
- ログ: 各 run の `logs/CEK-map.noopt.log` (①版 13,446 行、元 13,388 行)

## 結果

### 割り当て

| | 元 | ①版 |
|---|---:|---:|
| ループ #1 本体の割り当て (残/noopt) | 5/102 | **3/102** |
| JIT コードの割り当て数の合計 (トレースからの見積もり) | 92,301,586 | **72,303,646** |
| 割り当て量 (GC からの見積もり, JIT あり) | 2.72 GB | **2.16 GB** |
| マイナー GC (JIT あり) | 648 | 516 |
| クロージャを作る bridge #5 (残/noopt) | 14/109 | 14/109 |
| クロージャ (PairVal + VectorVal + ArrayP[0]) | 3/3 | **3/3 (残った)** |

減った 2 千万 = 2 個 × 10^7 要素で、ループ #1 の本体から消えた Frame とその `vals` 配列の分と合う。

### 時間 (JIT あり)

この時間帯はマシン全体が遅く、元の版でも JIT なしが前回 4.73 s → 10.65 s だった。
run_alloc.py で順に測った値 (①版 1.060 s、元 0.916 s) は測る順番の影響を受けていたので、2 つのバイナリを交互に 5 回ずつ実行し直した。

| 回 | 1 | 2 | 3 | 4 | 5 | 中央値 |
|---|---:|---:|---:|---:|---:|---:|
| 元 | 1.116 | 0.927 | 0.976 | 1.357 | 0.991 | 0.991 |
| ①版 | 1.008 | 0.977 | 1.027 | 1.062 | 0.991 | 1.008 |

**時間の差は揺れの範囲で、どちらが速いかは言えない。** 測り直すなら、マシンが落ち着いた状態で回数を増やす必要がある。

## トレース

トレースの本数・種類・周回数は元と同じ (backend-counts, 13438-13446 行)。実行の木も [計測結果20261203_map-cc.md](計測結果20261203_map-cc.md) の CEK と同じである。

```
drive の 1 ラウンド
 ├ drive の if → (= r 0) → (- r 1)                              … #5 bridge (#3 の guard_always_fails から)
 ├ (car (minimum-map xs))
 │   ├ minimum-map → (map (make-closure …) xs)  ★クロージャ    … #5 bridge → #1 Loop 1 の preamble に jump
 │   ├ map: 1 要素目                                            … #1 Loop 1 (preamble)
 │   ├ map: 2〜100 要素目 (切れ目は要素の間, map の if)         … #1 Loop 1 (本体)
 │   ├ map: xs = '() → '()                                      … #4 bridge (#1 の guard_false から) → #3
 │   ├ 100 段の cons の継続を巻き戻す → car                      … #3 Loop 1 (const(())) (セグメント)
 └ 引数 xs → drive を呼ぶ                                        … #3 → 末尾の guard_always_fails で #5 へ
```

### ループ #1 の本体 (①版, 869-911 行)

```
label(p37, p8, p30, p1, i25, p10, p15, p27, p32, p39)       ← 元は p0 (map の Frame) も入っていた
  xs (p30) の null? → car → int_add_ovf(…, 1) → cdr
  p49 = AppKont { app = cons の式, env = null, kont = p1, vals = p51 }   ← 継続は env を持たない (+889)
  p51 = [cons の手続き, p54]、p54 = IntVal
jump(p39, p8, p48, p49, i47, p10, p15, p27, p32, p39)
```

- map の Frame (元は本体で `new_with_vtable` + `new_array_clear(2)`) が消え、`f` (p8) と `xs` (p30 → p48) がそのまま label の引数になった。Frame が virtual のままループの境界を越えている
- `f` は本体で一度も読まれず、jump で次の周に渡るだけ (元と同じ)
- 残る 3 個は cons の継続 `AppKont`、その `vals` 配列、`(+ y 1)` の `IntVal`。継続は 1 周ごとに積み上がるので、消えないのは当然である

### クロージャを作る bridge #5

クロージャの割り当ては残った (`allocs 5 --list`):

```
jump(p803, p812)                                    13404 行 → #1 の preamble の label (811 行 label(p0, p1))
 └ 引数 0: p803 Frame (map の呼出しの環境)            13372 行
      └ inst_vals p805 = [p806, xs]
           └ p806 PairVal (クロージャ)               13374 行
                └ cdr p807 VectorVal → items p809 (ArrayP[0])   13376-13377 行
```

preamble の label の引数は reds (`env`, `kont`) そのもので、virtual にできない。bridge で作った Frame は jump の直前に実体化され、その中のクロージャも実体化される。これは①では変わらない理由 2 である。

## 所見

| 場所 | 元 | ①版 | 理由 |
|---|---|---|---|
| minimum-map-01 のクロージャ (ラウンドごと) | 残った (3/3) | **残った (3/3)** | bridge #5 から #1 の preamble の label に jump するとき、map の Frame ごと実体化される |
| map の Frame (要素ごと) | 残った | **消えた** | cons の継続が Frame を指さなくなり、Frame が virtual のまま次の周に渡る |

1. ①で、ループの中の理由 1 はなくなった。map の Frame とその `vals` 配列の割り当て (1 要素あたり 2 個、計 2×10^7 個) が消えた
2. クロージャの割り当て (1 ラウンドあたり 3 個) は変わらない。理由 2 (preamble の label の引数は virtual にできない) が残っているため。これを消すには、bridge が virtual なクロージャを持ったまま入れるループの版を作らせる必要がある (`retrace_limit`, 既定 0, `pypy/rpython/rlib/jit.py:595`)。(確かめていない)
3. 時間の差は今回の測り方では揺れに埋もれた
4. CPS 版には同じ変更を入れていない (`RPythonCEK/CLAUDE.md` は「CPS 版にも同じ変更を入れる。片方だけ変えない」としている)。README の遷移規則も更新していない
