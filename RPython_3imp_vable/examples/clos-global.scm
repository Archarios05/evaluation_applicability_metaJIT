; 小宮先生メールの例 (3): aux は自由変数を持たない (n は仮引数で隠れる) のでループの外 (トップ・レベル) に出す
; クロージャの生成はプログラム全体で 1 回になる
(define seq (lambda (a b) b))
(define aux
  (lambda (m n)
    (if (seq (if (= m 10) (seq (display n) (newline)) #f) (= n 0))
        #t
        (loop (- n 1)))))
(define loop
  (lambda (n)
    (aux (+ (+ (quotient n 100) (quotient n 10)) (remainder n 10))
         n)))
(display (loop 10000000))
