# -*- coding: utf-8 -*-
# ../lambda-optimization-cases.scm の 15 ケースを、対象言語 (sotsuron_scheme/specification.md) で
# 動く計測用プログラムに書き直して caseNN.scm / caseNN-opt.scm を書き出す
#   python3 test_20261127/lambda-cases/gen.py
#
# 書き直しの規則 (意味は変えない)
#   (define (f x) e)          -> (define f (lambda (x) e))
#   (let ((v e) ...) b)       -> ((lambda (v ...) b) e ...)
#   (let* ((v1 e1) (v2 e2)) b)-> ((lambda (v1) ((lambda (v2) b) e2)) e1)
#   (let loop ((v e) ...) b)  -> ((letrec ((loop (lambda (v ...) b))) loop) e ...)
#   (begin e1 e2)             -> (seq e1 e2)            ; seq = (lambda (a b) b)、左から右に評価
#   (+ a b c)                 -> (+ (+ a b) c)
#   (list a b) / (cadr x)     -> (cons a (cons b '())) / (car (cdr x))
#   map, reverse は標準手続きにないので、トップ・レベルの手続きとして定義する
#     (map は左から右に f を適用する。case15 の結果はこの順序に依存する)
#
# 入力と駆動部
#   平たいリスト: (iota 0 100) = 0..99。リストのリスト: 10 本 x 10 要素 (iota2)
#   flag = #t, mode = #t, k = 3
#   (drive R 0 入力) が caseNN を R 回呼び、結果の総和 (リストのリストは総和の総和) を
#   mod 1000003 で足し込んで出力する。R は 10000000 と書いておき、run_alloc.py --n で置き換える
#
# クロージャ変換版 (caseNN-cc.scm / caseNN-opt-cc.scm, 下の CC)
#   クロージャ変換用の演算子 (仕様書 4.8 節) を使い、本題部分と差し支えるところだけを変換する
#   - 変換する: 値として渡す・返す・格納する lambda 式 (各ケースの本題)。
#     トップ・レベルのコード caseNN-cK (env 引数 ...) に出し、自由変数は make-env で値を写して
#     env-ref で読む。その場で (make-closure caseNN-cK (make-env 自由変数 ...)) を作る
#   - 差し支えるところ: それを受け取って呼ぶ側 (map, apply-twice, compose, walk など) の
#     呼出しを apply-closure にする。map は apply-closure 版 (DEFS["map-cc"]) を使う
#   - 変換しない: 名前で直接呼ぶトップ・レベルの手続き、let 由来の ((lambda (v ...) b) e ...)、
#     名前付き let 由来の letrec ループ (どれも本題ではない)
#   - 最適化版: map に渡す lambda 式が残るものだけ同じ規則で変換して -opt-cc にする。
#     lambda 式が残らないもの (03, 04, 09, 10, 11, 12) は -opt をそのまま比べる相手にする
#   - case15 は set! される自由変数 n を持つので、box のない本言語では変換できない (4.8 節)。作らない
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))

DEFS = {
    "seq": "(define seq (lambda (a b) b))",
    "map": """(define map
  (lambda (f xs)
    (if (null? xs)
        '()
        (cons (f (car xs)) (map f (cdr xs))))))""",
    "map-cc": """(define map
  (lambda (f xs)
    (if (null? xs)
        '()
        (cons (apply-closure f (car xs)) (map f (cdr xs))))))""",
    "reverse": """(define reverse-onto
  (lambda (xs acc)
    (if (null? xs)
        acc
        (reverse-onto (cdr xs) (cons (car xs) acc)))))
(define reverse (lambda (xs) (reverse-onto xs '())))""",
}

COMMON = """(define iota
  (lambda (i n)
    (if (= i n)
        '()
        (cons i (iota (+ i 1) n)))))
(define iota2
  (lambda (i m n)
    (if (= i m)
        '()
        (cons (iota (* i n) (* (+ i 1) n)) (iota2 (+ i 1) m n)))))
(define sum
  (lambda (xs acc)
    (if (null? xs)
        acc
        (sum (cdr xs) (+ acc (car xs))))))
(define sum2
  (lambda (xss acc)
    (if (null? xss)
        acc
        (sum2 (cdr xss) (sum (car xss) acc)))))"""

FLAT = "(iota 0 100)"
NESTED = "(iota2 0 10 10)"

# (名前, 使う補助定義, 入力, 集計手続き, 呼出し式 (入力は xs), 元の定義, 最適化版の定義)
CASES = []


def case(no, uses, inp, agg, call, orig, opt):
    CASES.append((no, uses, inp, agg, call, orig.strip("\n"), opt.strip("\n")))


case(1, ["map"], FLAT, "sum", "(case01 xs)", """
(define case01-apply-twice
  (lambda (f x)
    (f (f x))))
(define case01
  (lambda (xs)
    (map (lambda (x)
           (case01-apply-twice
            (lambda (y) (+ y 1))
            x))
         xs)))
""", """
(define case01
  (lambda (xs)
    (map (lambda (x)
           (+ (+ x 1) 1))
         xs)))
""")

case(2, ["map"], FLAT, "sum", "(case02 xs)", """
(define case02-make-adder
  (lambda (k)
    (lambda (x) (+ x k))))
(define case02-transform
  (lambda (f g x)
    (f (g x))))
(define case02
  (lambda (xs)
    ((lambda (f g)
       (map (lambda (x)
              (case02-transform f g x))
            xs))
     (case02-make-adder 10)
     (case02-make-adder 20))))
""", """
(define case02
  (lambda (xs)
    (map (lambda (x)
           (+ (+ x 20) 10))
         xs)))
""")

case(3, [], FLAT, "sum", "(case03 xs)", """
(define case03
  (lambda (xs)
    ((letrec ((loop
               (lambda (xs n)
                 (if (null? xs)
                     '()
                     ((lambda (f)
                        (cons (f (car xs))
                              (loop (cdr xs) (+ n 1))))
                      (lambda (x) (+ x n)))))))
       loop)
     xs 0)))
""", """
(define case03
  (lambda (xs)
    ((letrec ((loop
               (lambda (xs n)
                 (if (null? xs)
                     '()
                     (cons (+ (car xs) n)
                           (loop (cdr xs) (+ n 1)))))))
       loop)
     xs 0)))
""")

case(4, ["map"], NESTED, "sum2", "(case04 xs)", """
(define case04
  (lambda (xss)
    ((letrec ((loop
               (lambda (xss n)
                 (if (null? xss)
                     '()
                     ((lambda (f)
                        (cons (map f (car xss))
                              (loop (cdr xss) (+ n 1))))
                      (lambda (x) (+ x n)))))))
       loop)
     xss 0)))
""", """
(define case04
  (lambda (xss)
    ((letrec ((outer
               (lambda (xss n)
                 (if (null? xss)
                     '()
                     (cons
                      ((letrec ((inner
                                 (lambda (ys)
                                   (if (null? ys)
                                       '()
                                       (cons (+ (car ys) n)
                                             (inner (cdr ys)))))))
                         inner)
                       (car xss))
                      (outer (cdr xss) (+ n 1)))))))
       outer)
     xss 0)))
""")

case(5, ["map"], FLAT, "sum", "(case05 xs #t)", """
(define case05
  (lambda (xs flag)
    ((lambda (f)
       (map (lambda (x) (f x)) xs))
     (if flag
         (lambda (x) (+ x 1))
         (lambda (x) (* x 2))))))
""", """
(define case05
  (lambda (xs flag)
    (if flag
        (map (lambda (x) (+ x 1)) xs)
        (map (lambda (x) (* x 2)) xs))))
""")

case(6, ["map"], FLAT, "sum", "(case06 xs #t 3)", """
(define case06-make-operation
  (lambda (mode k)
    (if mode
        (lambda (x) (+ x k))
        (lambda (x) (* x k)))))
(define case06
  (lambda (xs mode k)
    ((lambda (f)
       (map (lambda (x) (f (+ x 1))) xs))
     (case06-make-operation mode k))))
""", """
(define case06
  (lambda (xs mode k)
    (if mode
        (map (lambda (x) (+ (+ x 1) k)) xs)
        (map (lambda (x) (* (+ x 1) k)) xs))))
""")

case(7, ["map"], FLAT, "sum", "(case07 xs 3)", """
(define case07-add
  (lambda (x y)
    (+ x y)))
(define case07-multiply
  (lambda (x y)
    (* x y)))
(define case07
  (lambda (xs k)
    ((lambda (add-k mul-k)
       (map (lambda (x)
              (add-k (mul-k x)))
            xs))
     (lambda (x) (case07-add x k))
     (lambda (x) (case07-multiply x k)))))
""", """
(define case07
  (lambda (xs k)
    (map (lambda (x)
           (+ (* x k) k))
         xs)))
""")

case(8, ["map"], FLAT, "sum", "(case08 xs)", """
(define case08-compose
  (lambda (f g)
    (lambda (x) (f (g x)))))
(define case08
  (lambda (xs)
    ((lambda (f)
       ((lambda (g)
          ((lambda (h)
             ((lambda (fg)
                ((lambda (fgh)
                   (map fgh xs))
                 (case08-compose fg h)))
              (case08-compose f g)))
           (lambda (x) (- x 3))))
        (lambda (x) (* x 2))))
     (lambda (x) (+ x 1)))))
""", """
(define case08
  (lambda (xs)
    (map (lambda (x)
           (+ (* (- x 3) 2) 1))
         xs)))
""")

case(9, ["map"], NESTED, "sum2", "(case09 xs 3)", """
(define case09
  (lambda (xss k)
    (map
     (lambda (xs)
       (map
        (lambda (x)
          (+ x k))
        xs))
     xss)))
""", """
(define case09
  (lambda (xss k)
    ((letrec ((outer
               (lambda (xss)
                 (if (null? xss)
                     '()
                     (cons
                      ((letrec ((inner
                                 (lambda (xs)
                                   (if (null? xs)
                                       '()
                                       (cons (+ (car xs) k)
                                             (inner (cdr xs)))))))
                         inner)
                       (car xss))
                      (outer (cdr xss)))))))
       outer)
     xss)))
""")

case(10, ["map"], NESTED, "sum2", "(case10 xs)", """
(define case10
  (lambda (xss)
    ((letrec ((outer
               (lambda (xss i)
                 (if (null? xss)
                     '()
                     ((lambda (k)
                        (cons
                         (map
                          (lambda (x)
                            (+ (+ x k) i))
                          (car xss))
                         (outer (cdr xss) (+ i 1))))
                      (+ i 10))))))
       outer)
     xss 0)))
""", """
(define case10
  (lambda (xss)
    ((letrec ((outer
               (lambda (xss i)
                 (if (null? xss)
                     '()
                     (cons
                      ((letrec ((inner
                                 (lambda (xs)
                                   (if (null? xs)
                                       '()
                                       (cons (+ (+ (car xs) (+ i 10)) i)
                                             (inner (cdr xs)))))))
                         inner)
                       (car xss))
                      (outer (cdr xss) (+ i 1)))))))
       outer)
     xss 0)))
""")

case(11, ["reverse"], FLAT, "sum", "(case11 xs 3)", """
(define case11-map-acc
  (lambda (f xs acc)
    (if (null? xs)
        acc
        (case11-map-acc f
                        (cdr xs)
                        (cons (f (car xs)) acc)))))
(define case11
  (lambda (xs k)
    (reverse
     (case11-map-acc
      (lambda (x) (+ x k))
      xs
      '()))))
""", """
(define case11
  (lambda (xs k)
    ((letrec ((loop
               (lambda (xs acc)
                 (if (null? xs)
                     (reverse acc)
                     (loop (cdr xs)
                           (cons (+ (car xs) k) acc))))))
       loop)
     xs '())))
""")

case(12, [], FLAT, "sum", "(case12 xs 3)", """
(define case12-walk
  (lambda (xs f)
    (if (null? xs)
        '()
        (cons (f (car xs))
              (case12-walk (cdr xs) f)))))
(define case12
  (lambda (xs k)
    (case12-walk xs
                 (lambda (x) (+ x k)))))
""", """
(define case12
  (lambda (xs k)
    ((letrec ((loop
               (lambda (xs)
                 (if (null? xs)
                     '()
                     (cons (+ (car xs) k)
                           (loop (cdr xs)))))))
       loop)
     xs)))
""")

case(13, ["map"], FLAT, "sum", "(case13 xs 3)", """
(define case13
  (lambda (xs k)
    ((lambda (f)
       ((lambda (g)
          ((lambda (ops)
             (map
              (lambda (x)
                ((car ops)
                 ((car (cdr ops)) x)))
              xs))
           (cons f (cons g '()))))
        (lambda (x) (* x k))))
     (lambda (x) (+ x k)))))
""", """
(define case13
  (lambda (xs k)
    (map (lambda (x)
           (+ (* x k) k))
         xs)))
""")

case(14, ["map"], FLAT, "sum", "(case14 xs 3)", """
(define case14-make-pipeline
  (lambda (k)
    ((lambda (f g)
       (lambda (x)
         (f (g x))))
     (lambda (x) (+ x k))
     (lambda (x) (* x 2)))))
(define case14-apply-pipeline
  (lambda (p xs)
    (map (lambda (x) (p x)) xs)))
(define case14
  (lambda (xs k)
    (case14-apply-pipeline (case14-make-pipeline k) xs)))
""", """
(define case14
  (lambda (xs k)
    (map (lambda (x)
           (+ (* x 2) k))
         xs)))
""")

case(15, ["map", "seq"], FLAT, "sum", "(case15 xs)", """
(define case15
  (lambda (xs)
    ((lambda (n)
       ((lambda (f)
          (map f xs))
        (lambda (x)
          (seq (set! n (+ n 1))
               (+ x n)))))
     0)))
""", """
(define case15
  (lambda (xs)
    ((lambda (n)
       ((letrec ((loop
                  (lambda (xs)
                    (if (null? xs)
                        '()
                        (seq (set! n (+ n 1))
                             (cons (+ (car xs) n)
                                   (loop (cdr xs))))))))
          loop)
        xs))
     0)))
""")


# クロージャ変換版: CC[番号] = (元の変換版, 最適化版の変換版 または None)
CC = {}

CC[1] = ("""
(define case01-apply-twice
  (lambda (f x)
    (apply-closure f (apply-closure f x))))
(define case01-c1                       ; (lambda (y) (+ y 1))
  (lambda (env y) (+ y 1)))
(define case01-c2                       ; map に渡す (lambda (x) ...)
  (lambda (env x)
    (case01-apply-twice
     (make-closure case01-c1 (make-env))
     x)))
(define case01
  (lambda (xs)
    (map (make-closure case01-c2 (make-env)) xs)))
""", """
(define case01-c1                       ; (lambda (x) (+ (+ x 1) 1))
  (lambda (env x) (+ (+ x 1) 1)))
(define case01
  (lambda (xs)
    (map (make-closure case01-c1 (make-env)) xs)))
""")

CC[2] = ("""
(define case02-c1                       ; (lambda (x) (+ x k)), env = (k)
  (lambda (env x) (+ x (env-ref env 0))))
(define case02-make-adder
  (lambda (k)
    (make-closure case02-c1 (make-env k))))
(define case02-transform
  (lambda (f g x)
    (apply-closure f (apply-closure g x))))
(define case02-c2                       ; map に渡す (lambda (x) ...), env = (f g)
  (lambda (env x)
    (case02-transform (env-ref env 0) (env-ref env 1) x)))
(define case02
  (lambda (xs)
    ((lambda (f g)
       (map (make-closure case02-c2 (make-env f g)) xs))
     (case02-make-adder 10)
     (case02-make-adder 20))))
""", """
(define case02-c1                       ; (lambda (x) (+ (+ x 20) 10))
  (lambda (env x) (+ (+ x 20) 10)))
(define case02
  (lambda (xs)
    (map (make-closure case02-c1 (make-env)) xs)))
""")

CC[3] = ("""
(define case03-c1                       ; (lambda (x) (+ x n)), env = (n)
  (lambda (env x) (+ x (env-ref env 0))))
(define case03
  (lambda (xs)
    ((letrec ((loop
               (lambda (xs n)
                 (if (null? xs)
                     '()
                     ((lambda (f)
                        (cons (apply-closure f (car xs))
                              (loop (cdr xs) (+ n 1))))
                      (make-closure case03-c1 (make-env n)))))))
       loop)
     xs 0)))
""", None)

CC[4] = ("""
(define case04-c1                       ; (lambda (x) (+ x n)), env = (n)
  (lambda (env x) (+ x (env-ref env 0))))
(define case04
  (lambda (xss)
    ((letrec ((loop
               (lambda (xss n)
                 (if (null? xss)
                     '()
                     ((lambda (f)
                        (cons (map f (car xss))
                              (loop (cdr xss) (+ n 1))))
                      (make-closure case04-c1 (make-env n)))))))
       loop)
     xss 0)))
""", None)

CC[5] = ("""
(define case05-c1                       ; (lambda (x) (+ x 1))
  (lambda (env x) (+ x 1)))
(define case05-c2                       ; (lambda (x) (* x 2))
  (lambda (env x) (* x 2)))
(define case05-c3                       ; (lambda (x) (f x)), env = (f)
  (lambda (env x) (apply-closure (env-ref env 0) x)))
(define case05
  (lambda (xs flag)
    ((lambda (f)
       (map (make-closure case05-c3 (make-env f)) xs))
     (if flag
         (make-closure case05-c1 (make-env))
         (make-closure case05-c2 (make-env))))))
""", """
(define case05-c1                       ; (lambda (x) (+ x 1))
  (lambda (env x) (+ x 1)))
(define case05-c2                       ; (lambda (x) (* x 2))
  (lambda (env x) (* x 2)))
(define case05
  (lambda (xs flag)
    (if flag
        (map (make-closure case05-c1 (make-env)) xs)
        (map (make-closure case05-c2 (make-env)) xs))))
""")

CC[6] = ("""
(define case06-c1                       ; (lambda (x) (+ x k)), env = (k)
  (lambda (env x) (+ x (env-ref env 0))))
(define case06-c2                       ; (lambda (x) (* x k)), env = (k)
  (lambda (env x) (* x (env-ref env 0))))
(define case06-make-operation
  (lambda (mode k)
    (if mode
        (make-closure case06-c1 (make-env k))
        (make-closure case06-c2 (make-env k)))))
(define case06-c3                       ; (lambda (x) (f (+ x 1))), env = (f)
  (lambda (env x) (apply-closure (env-ref env 0) (+ x 1))))
(define case06
  (lambda (xs mode k)
    ((lambda (f)
       (map (make-closure case06-c3 (make-env f)) xs))
     (case06-make-operation mode k))))
""", """
(define case06-c1                       ; (lambda (x) (+ (+ x 1) k)), env = (k)
  (lambda (env x) (+ (+ x 1) (env-ref env 0))))
(define case06-c2                       ; (lambda (x) (* (+ x 1) k)), env = (k)
  (lambda (env x) (* (+ x 1) (env-ref env 0))))
(define case06
  (lambda (xs mode k)
    (if mode
        (map (make-closure case06-c1 (make-env k)) xs)
        (map (make-closure case06-c2 (make-env k)) xs))))
""")

CC[7] = ("""
(define case07-add
  (lambda (x y)
    (+ x y)))
(define case07-multiply
  (lambda (x y)
    (* x y)))
(define case07-c1                       ; add-k = (lambda (x) (case07-add x k)), env = (k)
  (lambda (env x) (case07-add x (env-ref env 0))))
(define case07-c2                       ; mul-k = (lambda (x) (case07-multiply x k)), env = (k)
  (lambda (env x) (case07-multiply x (env-ref env 0))))
(define case07-c3                       ; map に渡す (lambda (x) ...), env = (add-k mul-k)
  (lambda (env x)
    (apply-closure (env-ref env 0) (apply-closure (env-ref env 1) x))))
(define case07
  (lambda (xs k)
    ((lambda (add-k mul-k)
       (map (make-closure case07-c3 (make-env add-k mul-k)) xs))
     (make-closure case07-c1 (make-env k))
     (make-closure case07-c2 (make-env k)))))
""", """
(define case07-c1                       ; (lambda (x) (+ (* x k) k)), env = (k)
  (lambda (env x) (+ (* x (env-ref env 0)) (env-ref env 0))))
(define case07
  (lambda (xs k)
    (map (make-closure case07-c1 (make-env k)) xs)))
""")

CC[8] = ("""
(define case08-c1                       ; compose の (lambda (x) (f (g x))), env = (f g)
  (lambda (env x)
    (apply-closure (env-ref env 0) (apply-closure (env-ref env 1) x))))
(define case08-compose
  (lambda (f g)
    (make-closure case08-c1 (make-env f g))))
(define case08-c2 (lambda (env x) (+ x 1)))   ; f
(define case08-c3 (lambda (env x) (* x 2)))   ; g
(define case08-c4 (lambda (env x) (- x 3)))   ; h
(define case08
  (lambda (xs)
    ((lambda (f)
       ((lambda (g)
          ((lambda (h)
             ((lambda (fg)
                ((lambda (fgh)
                   (map fgh xs))
                 (case08-compose fg h)))
              (case08-compose f g)))
           (make-closure case08-c4 (make-env))))
        (make-closure case08-c3 (make-env))))
     (make-closure case08-c2 (make-env)))))
""", """
(define case08-c1                       ; (lambda (x) (+ (* (- x 3) 2) 1))
  (lambda (env x) (+ (* (- x 3) 2) 1)))
(define case08
  (lambda (xs)
    (map (make-closure case08-c1 (make-env)) xs)))
""")

CC[9] = ("""
(define case09-c1                       ; 内側の (lambda (x) (+ x k)), env = (k)
  (lambda (env x) (+ x (env-ref env 0))))
(define case09-c2                       ; 外側の (lambda (xs) (map ... xs)), env = (k)
  (lambda (env xs)
    (map (make-closure case09-c1 (make-env (env-ref env 0))) xs)))
(define case09
  (lambda (xss k)
    (map (make-closure case09-c2 (make-env k)) xss)))
""", None)

CC[10] = ("""
(define case10-c1                       ; (lambda (x) (+ (+ x k) i)), env = (k i)
  (lambda (env x) (+ (+ x (env-ref env 0)) (env-ref env 1))))
(define case10
  (lambda (xss)
    ((letrec ((outer
               (lambda (xss i)
                 (if (null? xss)
                     '()
                     ((lambda (k)
                        (cons
                         (map (make-closure case10-c1 (make-env k i)) (car xss))
                         (outer (cdr xss) (+ i 1))))
                      (+ i 10))))))
       outer)
     xss 0)))
""", None)

CC[11] = ("""
(define case11-map-acc
  (lambda (f xs acc)
    (if (null? xs)
        acc
        (case11-map-acc f
                        (cdr xs)
                        (cons (apply-closure f (car xs)) acc)))))
(define case11-c1                       ; (lambda (x) (+ x k)), env = (k)
  (lambda (env x) (+ x (env-ref env 0))))
(define case11
  (lambda (xs k)
    (reverse
     (case11-map-acc
      (make-closure case11-c1 (make-env k))
      xs
      '()))))
""", None)

CC[12] = ("""
(define case12-walk
  (lambda (xs f)
    (if (null? xs)
        '()
        (cons (apply-closure f (car xs))
              (case12-walk (cdr xs) f)))))
(define case12-c1                       ; (lambda (x) (+ x k)), env = (k)
  (lambda (env x) (+ x (env-ref env 0))))
(define case12
  (lambda (xs k)
    (case12-walk xs
                 (make-closure case12-c1 (make-env k)))))
""", None)

CC[13] = ("""
(define case13-c1                       ; f = (lambda (x) (+ x k)), env = (k)
  (lambda (env x) (+ x (env-ref env 0))))
(define case13-c2                       ; g = (lambda (x) (* x k)), env = (k)
  (lambda (env x) (* x (env-ref env 0))))
(define case13-c3                       ; map に渡す (lambda (x) ...), env = (ops)
  (lambda (env x)                       ; ops はプログラムのデータ (リスト) なので car/cdr で取り出す
    (apply-closure (car (env-ref env 0))
                   (apply-closure (car (cdr (env-ref env 0))) x))))
(define case13
  (lambda (xs k)
    ((lambda (f)
       ((lambda (g)
          ((lambda (ops)
             (map (make-closure case13-c3 (make-env ops)) xs))
           (cons f (cons g '()))))
        (make-closure case13-c2 (make-env k))))
     (make-closure case13-c1 (make-env k)))))
""", """
(define case13-c1                       ; (lambda (x) (+ (* x k) k)), env = (k)
  (lambda (env x) (+ (* x (env-ref env 0)) (env-ref env 0))))
(define case13
  (lambda (xs k)
    (map (make-closure case13-c1 (make-env k)) xs)))
""")

CC[14] = ("""
(define case14-c1                       ; f = (lambda (x) (+ x k)), env = (k)
  (lambda (env x) (+ x (env-ref env 0))))
(define case14-c2                       ; g = (lambda (x) (* x 2))
  (lambda (env x) (* x 2)))
(define case14-c3                       ; (lambda (x) (f (g x))), env = (f g)
  (lambda (env x)
    (apply-closure (env-ref env 0) (apply-closure (env-ref env 1) x))))
(define case14-make-pipeline
  (lambda (k)
    ((lambda (f g)
       (make-closure case14-c3 (make-env f g)))
     (make-closure case14-c1 (make-env k))
     (make-closure case14-c2 (make-env)))))
(define case14-c4                       ; (lambda (x) (p x)), env = (p)
  (lambda (env x) (apply-closure (env-ref env 0) x)))
(define case14-apply-pipeline
  (lambda (p xs)
    (map (make-closure case14-c4 (make-env p)) xs)))
(define case14
  (lambda (xs k)
    (case14-apply-pipeline (case14-make-pipeline k) xs)))
""", """
(define case14-c1                       ; (lambda (x) (+ (* x 2) k)), env = (k)
  (lambda (env x) (+ (* x 2) (env-ref env 0))))
(define case14
  (lambda (xs k)
    (map (make-closure case14-c1 (make-env k)) xs)))
""")


def program(no, uses, inp, agg, call, body, variant):
    parts = ["; case%02d (%s) -- generated by gen.py from ../lambda-optimization-cases.scm"
             % (no, variant)]
    for u in ("seq", "map", "reverse"):
        if u in uses:
            parts.append(DEFS["map-cc" if u == "map" and variant.endswith("cc") else u])
    parts.append(COMMON)
    parts.append(body)
    parts.append("""(define drive
  (lambda (r acc xs)
    (if (= r 0)
        acc
        (drive (- r 1) (remainder (+ acc (%s %s 0)) 1000003) xs))))""" % (agg, call))
    parts.append("(display (drive 10000000 0 %s))" % inp)
    return "\n".join(parts) + "\n"


def main():
    for no, uses, inp, agg, call, orig, opt in CASES:
        vs = [("orig", orig), ("opt", opt)]
        if no in CC:
            cc, optcc = CC[no]
            vs.append(("cc", cc.strip("\n")))
            if optcc:
                vs.append(("opt-cc", optcc.strip("\n")))
        # 最適化版で使わなくなった補助定義 (map 等) は、使う場合だけ入れる
        for variant, body in vs:
            us = [u for u in uses if re.search(r"\(%s\s" % u, body)]
            name = "case%02d%s.scm" % (no, "" if variant == "orig" else "-" + variant)
            # 改行は CRLF (20261130-1347 の計測で使ったファイルと同じバイト列にする)
            with open(os.path.join(HERE, name), "w", encoding="utf-8", newline="\r\n") as f:
                f.write(program(no, us, inp, agg, call, body, variant))
            print(name)


if __name__ == "__main__":
    main()
