; 環境の影響 (1) もとの入れ子プログラム
; 内側の lambda (関数位置。let を展開したもの) はループ 1 周ごとに生成される
; 内側のlambdaの自由変数は a b c d e loop の 6 個 、n, acc は仮引数
(define run
  (lambda (a b c d e)
    (letrec ((loop (lambda (n acc)
                     (if (= n 0)
                         acc
                         ((lambda (m n acc)
                            (loop (- n 1)
                                  (remainder (+ acc (+ (+ (* a m) b) (+ (+ c d) e))) 1000003)));acc ← (acc + (a*m + b) + (c+d+e)) mod 1000003
                          (remainder n 10) n acc)))))
      (loop 10000000 0))))
(display (run 1 2 3 4 5))