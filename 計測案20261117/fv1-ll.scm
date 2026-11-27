; 自由変数 1 個の例 (3) fv1-nested に lambda lifting だけを適用したもの
; - 内側の lambda をトップ・レベルの関数 c1 に出し、自由変数 n を引数に足す
;   (計測案20261116/env-ll.scm と同じく、足した引数は最後に置く)
; - c1 は定義元が分かっているので直接呼ぶ。
(define c1
  (lambda (m acc n)
    (loop (- n 1) (remainder (+ acc m) 1000003))))

(define loop
  (lambda (n acc)
    (if (= n 0)
        acc
        (c1 (+ (+ (quotient n 100) (quotient n 10)) (remainder n 10))
            acc
            n))))
            
(display (loop 10000000 0))

;ネイティブなクロージャ変換じゃない
;