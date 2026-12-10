# -*- coding: utf-8 -*-
# CEK機械の K レジスタ = 継続フレームの定義。
# フレームの種類は CPS版 (continuation_passing_interpreter/cont.py) と同じ。
#
# CPS版との違い:
#   CPS版 apply_cont は次の計算を自分で呼び出す
#       return self.conseq.eval_cps(self.env, self.cont)
#   CEK版 apply_kont は次の状態を返すだけ
#       return EvalState(self.conseq, self.env, self.kont)
# これによりホストの呼び出しスタックが伸びず、machine.py のループだけが回る。
#
# 継続は構築時に確定している情報だけを持ち、apply_kont は値 val だけを受け取る。
from value import SchemeError, FALSE, UNSPECIFIED, UNDEFINED, PairVal, VectorVal
from env import Frame, assign
from state import EvalState, ContState, HaltState


class Kont(object):
    def apply_kont(self, val):
        # <val, self>_cont から次の状態への遷移規則
        raise NotImplementedError

    def to_string(self):
        return "kont"


class EndKont(Kont):
    # 初期継続 κ0。主式の値は出力しない
    def apply_kont(self, val):
        return HaltState(val)

    def to_string(self):
        return "end"


class IfKont(Kont):
    # <v, (if conseq alt ρ κ)>_cont -> <conseq, ρ, κ> (v が #f 以外) / <alt, ρ, κ>
    _immutable_fields_ = ["conseq", "alt", "env", "kont"]

    def __init__(self, conseq, alt, env, kont):
        self.conseq = conseq
        self.alt = alt
        self.env = env
        self.kont = kont

    def apply_kont(self, val):
        if val is not FALSE:
            return EvalState(self.conseq, self.env, self.kont)
        return EvalState(self.alt, self.env, self.kont)

    def to_string(self):
        return "if"


def kont_env(env, i, exps):
    # exps[i] が最後の部分式なら、その評価の間 K に置く継続は値を受け取って適用するだけで環境を読まないので持たせない
    if i + 1 == len(exps):
        return None
    return env


class AppKont(Kont):
    # 手続き呼出しの演算子・オペランドを左から右へ評価する途中。
    # vals はここまでに求めた値 
    # vals[0] が演算子
    #   <v, (app e* vals ρ κ)>_cont -> <e_i, ρ, (app e* vals§⟨v⟩ ρ κ)>  (残りがある)
    #                                -> vals§⟨v⟩ を適用                (残りがない)
    _immutable_fields_ = ["app", "vals[*]", "env", "kont"]

    def __init__(self, app, vals, env, kont):
        self.app = app
        self.vals = vals
        self.env = env
        self.kont = kont

    def apply_kont(self, val):
        # 継続は何度でも呼ばれうるので vals は書き換えずに作り直す
        vals = self.vals + [val]
        rands = self.app.rands
        i = len(vals) - 1
        if i < len(rands):#評価していないオペランドがまだ残っていれば、
            return EvalState(rands[i], self.env, AppKont(self.app, vals, kont_env(self.env, i, rands), self.kont))#次のオペランドの評価
                                                #AppKont(self.app, vals, kont_env(self.env, i, rands)←残りの引数の評価をするための継続
                                                        
        return vals[0].apply_procedure(vals[1:], self.kont)

    def to_string(self):
        return "app"


class DirectAppKont(Kont):
    # 直接呼出しのオペランドを左から右へ評価する途中
    #   <v, (direct-app e* vals ρ κ)>_cont -> <e_i, ρ, (direct-app e* vals§⟨v⟩ ρ κ)>  (残りがある)
    #                                       -> <body, [vals§⟨v⟩], κ>                  (残りがない)
    _immutable_fields_ = ["app", "vals[*]", "env", "kont"]

    def __init__(self, app, vals, env, kont):
        self.app = app
        self.vals = vals
        self.env = env
        self.kont = kont

    def apply_kont(self, val):
        vals = self.vals + [val]
        rands = self.app.rands
        i = len(vals)
        if i < len(rands):
            return EvalState(rands[i], self.env, DirectAppKont(self.app, vals, kont_env(self.env, i, rands), self.kont))
        return EvalState(self.app.lam.body, Frame(vals, None), self.kont)

    def to_string(self):
        return "direct-app"


class SetLocalKont(Kont):
    # <v, (set! (depth index) ρ κ)>_cont -> <unspecified, κ>  (場所に v を格納)
    _immutable_fields_ = ["depth", "index", "env", "kont"]

    def __init__(self, depth, index, env, kont):
        self.depth = depth
        self.index = index
        self.env = env
        self.kont = kont

    def apply_kont(self, val):
        assign(self.env, self.depth, self.index, val)
        return ContState(UNSPECIFIED, self.kont)

    def to_string(self):
        return "set!"


class SetGlobalKont(Kont):
    # define の変数への set!。値が格納される前ならエラー
    _immutable_fields_ = ["cell", "kont"]

    def __init__(self, cell, kont):
        self.cell = cell
        self.kont = kont

    def apply_kont(self, val):
        if self.cell.value is UNDEFINED:
            raise SchemeError()
        self.cell.value = val
        return ContState(UNSPECIFIED, self.kont)

    def to_string(self):
        return "set!"


class DefineKont(Kont):
    # 値を格納してから残りの定義と主式 rest に進む
    #   <v, (define cell rest κ)>_cont -> <rest, ρ, κ>
    _immutable_fields_ = ["cell", "rest", "kont"]

    def __init__(self, cell, rest, kont):
        self.cell = cell
        self.rest = rest
        self.kont = kont

    def apply_kont(self, val):
        self.cell.value = val
        return EvalState(self.rest, None, self.kont)

    def to_string(self):
        return "define"


# ---- クロージャ変換用の演算子 (仕様書 4.8 節) ----
# 演算子なので、手続き呼出し (AppKont) を経由せずに直接値を作る / 取り出す

class MakeClosureKont(Kont):
    # <v, (make-closure1 env_exp ρ κ)>_cont -> <env_exp, ρ, (make-closure2 v κ)>
    _immutable_fields_ = ["env_exp", "env", "kont"]

    def __init__(self, env_exp, env, kont):
        self.env_exp = env_exp
        self.env = env
        self.kont = kont

    def apply_kont(self, val):
        return EvalState(self.env_exp, self.env, MakeClosure2Kont(val, self.kont))

    def to_string(self):
        return "make-closure1"


class MakeClosure2Kont(Kont):
    # <v, (make-closure2 code κ)>_cont -> <(code . v), κ>。クロージャはペアで表す
    _immutable_fields_ = ["code", "kont"]

    def __init__(self, code, kont):
        self.code = code
        self.kont = kont

    def apply_kont(self, val):
        return ContState(PairVal(self.code, val), self.kont)

    def to_string(self):
        return "make-closure2"


class MakeEnvKont(Kont):
    # 部分式を左から右へ評価する途中。vals はここまでに求めた値
    #   <v, (make-env e* vals ρ κ)>_cont -> <e_i, ρ, (make-env e* vals§⟨v⟩ ρ κ)>  (残りがある)
    #                                     -> <#(vals§⟨v⟩), κ>                    (残りがない)
    _immutable_fields_ = ["mexp", "vals[*]", "env", "kont"]

    def __init__(self, mexp, vals, env, kont):
        self.mexp = mexp
        self.vals = vals
        self.env = env
        self.kont = kont

    def apply_kont(self, val):
        # 継続は何度でも呼ばれうるので vals は書き換えずに作り直す
        vals = self.vals + [val]
        exps = self.mexp.exps
        i = len(vals)
        if i < len(exps):
            return EvalState(exps[i], self.env, MakeEnvKont(self.mexp, vals, kont_env(self.env, i, exps), self.kont))
        return ContState(VectorVal(vals), self.kont)

    def to_string(self):
        return "make-env"


class EnvRefKont(Kont):
    # <v, (env-ref n κ)>_cont -> <v[n], κ>
    _immutable_fields_ = ["index", "kont"]

    def __init__(self, index, kont):
        self.index = index
        self.kont = kont

    def apply_kont(self, val):
        if not isinstance(val, VectorVal):
            raise SchemeError()
        if self.index >= len(val.items):
            raise SchemeError()
        return ContState(val.items[self.index], self.kont)

    def to_string(self):
        return "env-ref"


def apply_closure_args(aexp, vals, env, kont):
    # vals = ⟨コード, 環境, 引数...⟩。残りがなければ vals[0] を vals[1:] に適用する
    i = len(vals) - 2
    rands = aexp.rands
    if i < len(rands):
        return EvalState(rands[i], env, ApplyClosureArgsKont(aexp, vals, kont_env(env, i, rands), kont))
    return vals[0].apply_procedure(vals[1:], kont)


class ApplyClosureKont(Kont):
    # <c, (apply-closure e* ρ κ)>_cont : c をすぐにコード部分と環境に分ける
    #   -> <e_0, ρ, (apply-closure-args e* ⟨car c, cdr c⟩ ρ κ)>
    _immutable_fields_ = ["aexp", "env", "kont"]

    def __init__(self, aexp, env, kont):
        self.aexp = aexp
        self.env = env
        self.kont = kont

    def apply_kont(self, val):
        if not isinstance(val, PairVal):
            raise SchemeError()
        return apply_closure_args(self.aexp, [val.car, val.cdr], self.env, self.kont)

    def to_string(self):
        return "apply-closure"


class ApplyClosureArgsKont(Kont):
    # 引数を左から右へ評価する途中
    _immutable_fields_ = ["aexp", "vals[*]", "env", "kont"]

    def __init__(self, aexp, vals, env, kont):
        self.aexp = aexp
        self.vals = vals
        self.env = env
        self.kont = kont

    def apply_kont(self, val):
        # 継続は何度でも呼ばれうるので vals は書き換えずに作り直す
        return apply_closure_args(self.aexp, self.vals + [val], self.env, self.kont)

    def to_string(self):
        return "apply-closure-args"
