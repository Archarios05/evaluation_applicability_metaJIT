; 小宮先生メールの例 (1): let を関数位置の lambda に展開したまま。ループ 1 周ごとにクロージャを作る
; begin・片側 if がないので、副作用は seq で並べ、loop の呼出しは末尾位置に置く
(define seq (lambda (a b) b))
(define loop
  (lambda (n)
    ((lambda (m n)
       (if (seq (if (= m 10) (seq (display n) (newline)) #f) (= n 0))
           #t
           (loop (- n 1))))
     (+ (+ (quotient n 100) (quotient n 10)) (remainder n 10))
     n)))
(display (loop 10000000))
