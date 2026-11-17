; 環境の影響 (3) env-nested を lambda lifting
; 自由変数をすべて引数に足して、関数をトップレベルに　実行時にクロージャは 1 つも作られないはず
(define inner
  (lambda (m n acc a b c d e)
    (loop (- n 1)
          (remainder (+ acc (+ (+ (* a m) b) (+ (+ c d) e))) 1000003)
          a b c d e)))
(define loop
  (lambda (n acc a b c d e)
    (if (= n 0)
        acc
        (inner (remainder n 10) n acc a b c d e))))
(define run
  (lambda (a b c d e)
    (loop 10000000 0 a b c d e)))
(display (run 1 2 3 4 5))
