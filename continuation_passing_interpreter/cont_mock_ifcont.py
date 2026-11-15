
class Cont(object):
    # (Cont, Value) -> Bounce
    # 第 1 引数の型は Cont になる
    _immutable_fields_ = ["fn"]

    def __init__(self, fn):
        self.fn = fn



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

