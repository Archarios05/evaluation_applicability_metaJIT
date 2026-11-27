(define call2 (lambda (f x y)((car f) (cdr f) x y)));fからcar fでコード取り出して、car　fを実行

(define c1;もともとあったlambda
  (lambda (env m acc)
    (loop (- (car env) 1) (remainder (+ acc m) 1000003))))   ; (car env) = n、envは要素が一つだけ



(define loop
  (lambda (n acc)
    (if (= n 0)
        acc
        (call2 (cons c1 (cons n '()))
               (+ (+ (quotient n 100) (quotient n 10)) (remainder n 10))
               acc))))


(display (loop 10000000 0))

;必ずクロージャを生成する
;let版、脱糖、㏄、答え、生成タイミングを変えたやつを送る
;関数呼び出しをバーチャルに乗っかったやつnletにする、など、ネイティブに用意できたものとする、など
;ループインバリアント、種類の違う最適化
;サンプル
;答え合わせの手段