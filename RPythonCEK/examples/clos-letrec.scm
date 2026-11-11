; 小宮先生メールの例 (2): lambda に aux という名前を付けて内部定義にしたもの (内部定義は letrec で書く)
; aux は loop の呼出しごとに作られるので、生成回数は (1) と変わらない
(define seq (lambda (a b) b))
(define loop
  (lambda (n)
    (letrec ((aux (lambda (m n)
                    (if (seq (if (= m 10) (seq (display n) (newline)) #f) (= n 0))
                        #t
                        (loop (- n 1))))))
      (aux (+ (+ (quotient n 100) (quotient n 10)) (remainder n 10))
           n))))
(display (loop 10000000))
