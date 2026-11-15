# -*- coding: utf-8 -*-
# EOPL 5.1節 継続の手続き表現 (procedural representation) を RPython で書いたもの。
# cont.py (データ構造表現, 図5.3) と同じ 6 種の継続を同じ意味で持つ。
#
# EOPL では継続は (lambda (val) ...) というクロージャで、apply-cont は (cont val) である。
# RPython は自由変数を捕まえる関数 (内側の def / lambda) を作れない
# (pypy/rpython/flowspace/objspace.py の "RPython functions cannot create closures")。
# 捕まえない関数なら第一級の値として変数やフィールドに入れてよい
# そこで、クロージャ変換を手で行う:
#   継続 = 関数 fn (何も捕まえないトップレベル関数) + 自由変数の値を入れたレコード
#   (apply-cont k val) = k.fn(k, val)
# レコードは Cont のサブクラスで、fn と自由変数を 1 つのオブジェクトに並べて持つ
# (flat closure)。生成は継続 1 個につき 1 回で、cont.py と同じになる。

# 使う側は cont.apply_cont(val) の代わりに apply_cont(cont, val)、
# IfCont(...) などの代わりに if_cont(...) などを呼ぶ。
# Exp 側のモジュールは import しない
from value import SchemeError, FALSE, UNSPECIFIED, UNDEFINED
from env import assign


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
    return Cont(end_k)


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
