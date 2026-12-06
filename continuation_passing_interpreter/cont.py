# -*- coding: utf-8 -*-
# EOPL 5.1節 継続の手続き表現 (procedural representation) を RPython で書いたもの。
# cont.py (データ構造表現, 図5.3) と同じ 6 種の継続を同じ意味で持つ。
# RPython は自由変数を捕まえる関数 (内側の def / lambda) を作れない
# (pypy/rpython/flowspace/objspace.py の "RPython functions cannot create closures")。
# 捕まえない関数なら第一級の値として変数やフィールドに入れてよい
#   継続 = 関数 fn (何も捕まえないトップレベル関数) + 自由変数の値を入れたレコード
#   (apply-cont k val) = k.fn(k, val)
# レコードは Cont のサブクラスで、fn と自由変数を 1 つのオブジェクトに並べて持つ
# 使う側は cont.apply_cont(val) の代わりに apply_cont(cont, val)、
# IfCont(...) などの代わりに if_cont(...) などを呼ぶ。
# Exp 側のモジュールは import しない
from value import SchemeError, FALSE, UNSPECIFIED, UNDEFINED, PairVal, VectorVal
from env import Frame, assign
from bounce import ApplyProcBounce


class Cont(object):
    # (Cont, Value) -> Bounce 
    # 同じ呼出し地点 (apply_cont) から呼ばれる fn はすべて同じ署名にそろえる。
    # 第 1 引数の型は Cont になる
    _immutable_fields_ = ["fn"]

    def __init__(self, fn):
        self.fn = fn


def apply_cont(k, val):
    # (apply-cont cont val) = (cont val)
    return k.fn(k, val)


# ---- end-cont -------------------------------------------------------------
# (lambda (val) val)。自由変数がないのでレコードは Cont そのもの。
# 主式の値は出力しない

def end_k(k, val):
    return val


def end_cont():
    return Cont(end_k)#fnにend_k包んで渡すだけ


# ---- if-cont --------------------------------------------------------------
# (lambda (val) (if val (value-of/k conseq env cont) (value-of/k alt env cont)))

class IfCont(Cont):
    _immutable_fields_ = ["conseq", "alt", "env", "cont"]

    def __init__(self, fn, conseq, alt, env, cont):
        Cont.__init__(self, fn)
        self.conseq = conseq
        self.alt = alt
        self.env = env
        self.cont = cont


def if_k(k, val):
    assert isinstance(k, IfCont)
    if val is not FALSE:  # #f以外の値は真
        return k.conseq.eval_cps(k.env, k.cont)
    return k.alt.eval_cps(k.env, k.cont)


def if_cont(conseq, alt, env, cont):
    return IfCont(if_k, conseq, alt, env, cont)


# ---- app-cont -------------------------------------------------------------
# 手続き呼出しの演算子・オペランドを左から右へ評価する途中。
# vals はここまでに求めた値 (vals[0] が演算子)
#   残りがある: (value-of/k e_i env (app-cont e* vals§⟨val⟩ env cont))
#   残りがない: (apply-procedure/k vals[0] vals[1:] cont)

class AppCont(Cont):
    _immutable_fields_ = ["app", "vals[*]", "env", "cont"]

    def __init__(self, fn, app, vals, env, cont):
        Cont.__init__(self, fn)
        self.app = app
        self.vals = vals
        self.env = env
        self.cont = cont


def app_k(k, val):
    assert isinstance(k, AppCont)
    # 継続は何度でも呼ばれうるので vals は書き換えずに配列を作り直す
    vals = k.vals + [val]
    rands = k.app.rands
    i = len(vals) - 1
    if i < len(rands):
        return rands[i].eval_cps(k.env, app_cont(k.app, vals, k.env, k.cont))
    return vals[0].apply_procedure_k(vals[1:], k.cont)


def app_cont(app, vals, env, cont):
    return AppCont(app_k, app, vals, env, cont)


# ---- direct-app-cont --------------------------------------------------------
# 手続き定義の変数による呼出しのオペランドを左から右へ評価する途中
#   残りがある: (value-of/k e_i env (direct-app-cont e* vals§⟨val⟩ env cont))
#   残りがない: 呼び先の lambda 本体へ (クロージャ適用と同じく Bounce を返す)

class DirectAppCont(Cont):
    _immutable_fields_ = ["app", "vals[*]", "env", "cont"]

    def __init__(self, fn, app, vals, env, cont):
        Cont.__init__(self, fn)
        self.app = app
        self.vals = vals
        self.env = env
        self.cont = cont


def direct_app_k(k, val):
    assert isinstance(k, DirectAppCont)
    vals = k.vals + [val]
    rands = k.app.rands
    i = len(vals)
    if i < len(rands):
        return rands[i].eval_cps(k.env, direct_app_cont(k.app, vals, k.env, k.cont))
    return ApplyProcBounce(k.app.lam.body, Frame(vals, None), k.cont)


def direct_app_cont(app, vals, env, cont):
    return DirectAppCont(direct_app_k, app, vals, env, cont)


# ---- set-cont (lambda / letrec の変数) -------------------------------------
# (lambda (val) (begin (setref! ...) (apply-cont cont unspecified)))

class SetLocalCont(Cont):
    _immutable_fields_ = ["depth", "index", "env", "cont"]

    def __init__(self, fn, depth, index, env, cont):
        Cont.__init__(self, fn)
        self.depth = depth
        self.index = index
        self.env = env
        self.cont = cont


def set_local_k(k, val):
    assert isinstance(k, SetLocalCont)
    assign(k.env, k.depth, k.index, val)
    return apply_cont(k.cont, UNSPECIFIED)


def set_local_cont(depth, index, env, cont):
    return SetLocalCont(set_local_k, depth, index, env, cont)


# ---- set-cont (define の変数) ---------------------------------------------
# 値が格納される前ならエラー

class SetGlobalCont(Cont):
    _immutable_fields_ = ["cell", "cont"]

    def __init__(self, fn, cell, cont):
        Cont.__init__(self, fn)
        self.cell = cell
        self.cont = cont


def set_global_k(k, val):
    assert isinstance(k, SetGlobalCont)
    if k.cell.value is UNDEFINED:
        raise SchemeError()
    k.cell.value = val
    return apply_cont(k.cont, UNSPECIFIED)


def set_global_cont(cell, cont):
    return SetGlobalCont(set_global_k, cell, cont)


# ---- define-cont ----------------------------------------------------------
# 値を格納してから残りの定義と主式 rest に進む

class DefineCont(Cont):
    _immutable_fields_ = ["cell", "rest", "cont"]

    def __init__(self, fn, cell, rest, cont):
        Cont.__init__(self, fn)
        self.cell = cell
        self.rest = rest
        self.cont = cont


def define_k(k, val):
    assert isinstance(k, DefineCont)
    k.cell.value = val
    return k.rest.eval_cps(None, k.cont)


def define_cont(cell, rest, cont):
    return DefineCont(define_k, cell, rest, cont)


# ---- クロージャ変換用の演算子 (仕様書 4.8 節) ---------------------------------
# 演算子なので、手続き呼出し (app-cont) を経由せずに直接値を作る / 取り出す。

# (make-closure code env): code の値を受け取って env を評価する
#   (lambda (val) (value-of/k env_exp env (make-closure2-cont val cont)))

class MakeClosureCont(Cont):
    _immutable_fields_ = ["env_exp", "env", "cont"]

    def __init__(self, fn, env_exp, env, cont):
        Cont.__init__(self, fn)
        self.env_exp = env_exp
        self.env = env
        self.cont = cont


def make_closure_k(k, val):
    assert isinstance(k, MakeClosureCont)
    return k.env_exp.eval_cps(k.env, make_closure2_cont(val, k.cont))


def make_closure_cont(env_exp, env, cont):
    return MakeClosureCont(make_closure_k, env_exp, env, cont)


# (lambda (val) (apply-cont cont (cons code val)))。クロージャはペアで表す

class MakeClosure2Cont(Cont):
    _immutable_fields_ = ["code", "cont"]

    def __init__(self, fn, code, cont):
        Cont.__init__(self, fn)
        self.code = code
        self.cont = cont


def make_closure2_k(k, val):
    assert isinstance(k, MakeClosure2Cont)
    return apply_cont(k.cont, PairVal(k.code, val))


def make_closure2_cont(code, cont):
    return MakeClosure2Cont(make_closure2_k, code, cont)


# (make-env e*): 部分式を左から右へ評価し、値を直接ベクタにする (一時リストを作らない)
# vals はここまでに求めた値。app-cont と同じく継続は何度でも呼ばれうるので作り直す

class MakeEnvCont(Cont):
    _immutable_fields_ = ["mexp", "vals[*]", "env", "cont"]

    def __init__(self, fn, mexp, vals, env, cont):
        Cont.__init__(self, fn)
        self.mexp = mexp
        self.vals = vals
        self.env = env
        self.cont = cont


def make_env_k(k, val):
    assert isinstance(k, MakeEnvCont)
    vals = k.vals + [val]
    exps = k.mexp.exps
    i = len(vals)
    if i < len(exps):
        return exps[i].eval_cps(k.env, make_env_cont(k.mexp, vals, k.env, k.cont))
    return apply_cont(k.cont, VectorVal(vals))


def make_env_cont(mexp, vals, env, cont):
    return MakeEnvCont(make_env_k, mexp, vals, env, cont)


# (env-ref e n): (lambda (val) (apply-cont cont (vector-ref val n)))

class EnvRefCont(Cont):
    _immutable_fields_ = ["index", "cont"]

    def __init__(self, fn, index, cont):
        Cont.__init__(self, fn)
        self.index = index
        self.cont = cont


def env_ref_k(k, val):
    assert isinstance(k, EnvRefCont)
    if not isinstance(val, VectorVal):
        raise SchemeError()
    if k.index >= len(val.items):
        raise SchemeError()
    return apply_cont(k.cont, val.items[k.index])


def env_ref_cont(index, cont):
    return EnvRefCont(env_ref_k, index, cont)


# (apply-closure c e*): c の値をすぐにコード部分と環境に分け、残りの引数を左から右へ評価する
# vals = ⟨コード, 環境, 引数...⟩。残りがなければ (apply-procedure/k vals[0] vals[1:] cont)

class ApplyClosureCont(Cont):
    _immutable_fields_ = ["aexp", "vals[*]", "env", "cont"]

    def __init__(self, fn, aexp, vals, env, cont):
        Cont.__init__(self, fn)
        self.aexp = aexp
        self.vals = vals
        self.env = env
        self.cont = cont


def apply_args(aexp, vals, env, cont):
    i = len(vals) - 2
    rands = aexp.rands
    if i < len(rands):
        return rands[i].eval_cps(env, ApplyClosureCont(apply_closure_args_k, aexp, vals, env, cont))
    return vals[0].apply_procedure_k(vals[1:], cont)


def apply_closure_k(k, val):
    # クロージャの値を受け取ったところ
    assert isinstance(k, ApplyClosureCont)
    if not isinstance(val, PairVal):
        raise SchemeError()
    return apply_args(k.aexp, [val.car, val.cdr], k.env, k.cont)


def apply_closure_args_k(k, val):
    # 引数の値を 1 つ受け取ったところ
    assert isinstance(k, ApplyClosureCont)
    return apply_args(k.aexp, k.vals + [val], k.env, k.cont)


def apply_closure_cont(aexp, env, cont):
    return ApplyClosureCont(apply_closure_k, aexp, [], env, cont)
