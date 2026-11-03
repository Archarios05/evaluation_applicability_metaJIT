---
marp: true
theme: uec
paginate: true
---

<!-- _class: title -->
<!-- _paginate: false -->
<!-- _footer: '' -->

<style scoped>
section.title p.oneline {
  margin: 8px auto 40px;
  font-size: 30px;
  color: var(--color-text);
  font-weight: bold;
  line-height: 1.6;
}
</style>

# インタプリタ実装モデルに対する<br>メタトレーシングJIT最適化の適用性評価<br>進捗報告



2311057 加賀城大志　小宮研究室

2026年10月29日

---

<!-- _paginate: hold -->

<style scoped>
section { font-size: 26px; }
ul { margin-bottom: 10px; }
.fig { margin-top: 6px; }
</style>

# トレーシングJITコンパイラ

- **JITコンパイラ**：よく回るループを見つけて、動的にプログラムを高速化し、入れ替えて実行
  - 普段の実行はJavaVMのような仮想機械
- **トレース**：そのよく回るループの1周を，実際に進んだ分岐だけ残して一直線に記録したもの
- **トレーシングJITコンパイラ**：**トレース**を機械語にするJITコンパイラ

<div class="fig">

![w:1000](images/fig-s2-trace-5.svg)

</div>

<!--


-->



---

<!-- _paginate: hold -->

# メタトレーシングJITの例
![alt text](images/fig-s4-realpc.svg)

 **仮想機械が持つ<span style="color: green">pc</span>を見ているので、ゲストのトレースが取れる**
 <span style="background-color: #fca5a5">仮想機械上の計算</span>は、JIT最適化によって消える


---

<style scoped>
ul { margin-bottom: 26px; }
.box { margin-top: 26px; padding: 0; }
</style>

# 今回の研究対象のVM：関数型言語用

関数型では、いろいろ実装モデルが存在する
少し困ったことになる
- バイトコードインタプリタの例は、実行するコードを表す変数が pc という1つの変数
- 実行するコードの表し方は，インタプリタの方式によって違う
- 方式によってはゲストのループをうまく取り出せず，<br>メタトレーシングJITコンパイラの性能が変わりそう


<div class="box">しかし，どの方式でどれくらい変わるかは，わかっていない</div>

<!--（約30秒）
前のスライドのバイトコードインタプリタでは、位置をpcという変数1つで表せました。
ところが、位置の表し方はインタプリタの方式によって違います。
方式によってはゲストのループをうまく取り出せず、メタトレーシングJITコンパイラの性能が変わりそうです。
しかし、どの方式でどれくらい変わるかは、わかっていません。
-->

---
  
<style scoped>
section { font-size: 26px; }
ul { margin-bottom: 16px; }
ul ul { margin-bottom: 0; }
p.cite { position: absolute; right: 70px; bottom: 22px; margin: 0; }
</style>

# 本研究について

 同じゲスト言語を複数の方式で実装し，実行時間とトレースを比較する
  - ゲスト言語：小さな関数型言語（Scheme のサブセット）
  - 実行時間の要因を得られたトレースから解明する
 **差の原因をインタプリタの構造から説明し，方式選択の指針にする**



---

<style scoped>
section { font-size: 26px; }
ul { margin-bottom: 14px; }
ul ul { margin-bottom: 0; }
table { font-size: 24px; margin-top: 4px; }
table th、 table td { padding: 6px 16px; vertical-align: middle; }
.box { margin-top: 18px; padding: 0; }
</style>

# 実装モデルの特徴と現状
- 関数型では、残りの計算（継続）をスタックを使わずに、データとして管理する

- 継続を使うと， `pc` のような1変数にならず，ゲストのループが見えにくい

| インタプリタの実装モデル| 次にやることの表し方 | 進捗 |
|---|---|---|
| 一般的なバイトコードインタプリタ | `pc`（変数1つ） | これから |
| CPSインタプリタ| 継続を引数で渡していく | 基本実装 完了|　インタプリタにおける残りの計算を関数で表現する
| CEKマシン| 継続を引数で渡していく | 基本実装 完了 |　ゲストの残りの計算をデータ構造で表現する
| その他 | 方式ごとに違う | これから |
<div class="box">基本実装を準備途中、
基本実装を終えたものに関しても、改良を進める<br>
モデルは変えない範囲で、マイナー修正を重ねる
</div>

ここまでが中間発表までの進捗

---

<style scoped>
section { font-size: 26px; }
table { font-size: 22px; margin-top: 10px; }
</style>

# 計測をする前に
一旦3つのインタプリタを用意したが、何を見て測定を進めればよいかわからなくなった
3つの実装を見て、何に注目するかを考えることにした

- まずは JITのことは置いておいて、普通のインタプリタとしての作りを見る
- パーサは3つで共通


---
<style scoped>
section { font-size: 24px; }
pre { font-size: 17px; }
.cols { display: flex; gap: 30px; }
.cols > div { flex: 1; }
</style>

# 3つのインタプリタの特徴:スタック型バイトコードインタプリタ
ソースを一度バイトコードに変換して実行する。
一本の大きなスタックを持っている

<div class="cols">
<div>

- Dybvig "Three Implementation Models for Scheme" 4章のスタックモデル（3imp）
- 命令は20種類（`refer`, `close`, `frame`, `apply`, `return`, …）
- VMのレジスタ
  - `a`：直前の計算結果
  - `pc`：次の命令
  - `f`：今の呼び出しの引数の位置
  - `c`：今のクロージャ
  - `s`：スタックトップ

</div>

</div>

---


<style scoped>
section { font-size: 24px; }
pre { font-size: 17px; }
</style>

# 3つのインタプリタの特徴:CPSインタプリタ
評価の残りの仕事を継続として明示的に渡しながら、
全ての評価を末尾呼び出しでつないでいくASTインタプリタ

- 構文木の各ノードが `eval_cps(env, cont)` を持つ
- 継続は「次にやること」を表すオブジェクト（`IfCont`, `AppCont`, …）。値を受け取る `apply_cont(val)` を持つ

```python
class IfExp(Exp):                      # (if test conseq alt)
    def eval_cps(self, env, cont):     # まず test を評価。終わったら IfCont に値が渡る
        return self.test.eval_cps(env, IfCont(self.conseq, self.alt, env, cont))

class IfCont(Cont):
    def apply_cont(self, val):         # test の値で分岐して続きを評価
        if val is not FALSE:
            return self.conseq.eval_cps(self.env, self.cont)
        return self.alt.eval_cps(self.env, self.cont)
```
計算の終了を表す継続を受け取るまで評価と継続の適用を進める

---



<style scoped>
section { font-size: 24px; }
pre { font-size: 17px; }
</style>

# 3つのインタプリタの特徴:CEK機械
⟨**C**ontrol, **E**nvironment, **K**ontinuation⟩の3つ組で表す状態を1ステップずつ書き換えていく抽象機械

- C：いま評価する式（ASTの部分木）　E：その式の環境　K：残りの計算（継続）
- 継続の種類・環境の作りはCPSインタプリタと同じ

```python
# CPS : return cont.apply_cont(self.val)    呼び出して結果を返す
# CEK : return ContState(self.val, kont)    次の状態を返すだけ

def run_machine(exp, env, kont):
    while True:                              # すべての遷移がこのループに戻ってくる
        state = exp.eval_step(env, kont)     # 式を1ステップ評価
        while isinstance(state, ContState):  # 値が出たら継続に渡す
            state = state.kont.apply_kont(state.val)
        if isinstance(state, HaltState):
            return state.val
        exp, env, kont = state.exp, state.env, state.kont
```


--- 

# 計測をした結果

以下のコードを動かした
``` scheme
(define loop (lambda (n) (if (zero? n) 0 (loop (- n 1)))))
(display (loop 10000000))
```
簡単な末尾再帰

| 指標 | CEK | CPS | スタック型|
| --- | ---: | ---: | ---: |
| 通常実行時間 (s) | 1.744 | 1.378 | 0.700 |
| jitを有効化した際の時間 (s) | 0.011 | 0.010 | 0.111 |
| 速度向上比 | 165.2 | 142.0 | 6.3 |

CEK機械やCPSインタプリタでも、JIT最適化が効いていることは分かったが、、

---

# 何が原因かわからない

早くなっただけではダメ
  - 「こういう実装をしたらこういう結果になった」が欲しい

現状だと原因の切り分けが出来ず、見通しが悪い

一旦環境に注目する

---

<style scoped>
section { font-size: 24px; }
pre { font-size: 18px; }
</style>

# 環境の実装:CPS / CEK（共通）
**フレームの連結リスト**。クロージャを呼ぶたびにヒープにフレームを1枚作る

- 変数名を**字句アドレス (depth, index)** に置き換える（レキシカルアドレッシング）
  - 実行時に探索が発生しない
- クロージャオブジェクト = ⟨lambda式, 作られたときの環境へのポインタ⟩ 
- グローバル変数は名前と値のペアを保存するだけ、ポインタで参照する


```
(define add (lambda (x) (lambda (y) (+ x y))))
((make-add 1) 2)

(+ x y) を評価するときの環境:
  env ──▶ Frame[y=2] ──parent──▶ Frame[x=1] ──parent──▶ (トップレベル)
          y = var(0, 0)          x = var(1, 0)  … parent を1回たどる
```

---

<style scoped>
section { font-size: 23px; }
pre { font-size: 16px; }
ul { margin-bottom: 6px; }
</style>

# 環境の実装:スタック型バイトコードインタプリタ
変数の種類ごとに置き場所が分かれる（コンパイル時に決めて命令を変える）

- **局所変数**（今の呼び出しの引数）：スタック上 
- **自由変数**：クロージャを作るときに値を**コピー**して持たせる
- **グローバル変数**：グローバル変数用の配列の添字 → `refer-global i`

---

<style scoped>
section { font-size: 26px; }
table { font-size: 23px; }
.box { margin-top: 18px; padding: 0; }
</style>

# 環境の実装の比較

| | CPS / CEK | スタック型バイトコード |
|---|---|---|
| 引数の置き場 | 呼び出しごとにヒープにフレーム | 1本のスタック |
| 外側の変数の参照 | `parent` を depth 回たどる | クロージャにコピー |
| クロージャを作る | ポインタを1つ持つだけ | 自由変数を全部コピー |
| グローバル変数 | `GlobalCell` | 配列の添字 |

同じ「変数を1つ読む」操作でも実装ごとに処理が違う

---

# 実装が異なる
CEK,CPSと、スタック型のバイトコードインタプリタで環境の実装が異なる
→速度改善やトレースに残った命令が環境の実装に寄るものか、最適化の結果なのか区別がつかない

いくつかの方法で環境構造をシンプルにして見通しをよくする

---

# 方法1；特定のプログラム専用のevalを作る

```
(define (loop n)
  (if (= n 0)
      #t
      (loop (- n 1))))
```
内側にlambdaなどがない←クロージャ生成も自由変数もない
環境の実装の違いが出てこない

---

# 方法2;lambda-lifting と closure conversion

ソースを変換して、すべての関数はグローバル関数となるように変換していく


が、まだ内容を理解できてない

---

# まとめ
- 計測をしたが、原因の切り分けができない
- 一度環境に注目して、原因を切り分けられるようにする