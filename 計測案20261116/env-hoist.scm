; 環境の影響 (4) 書き換えでクロージャ生成を抑えたもの 
; 内側の lambda は loop の仮引数 (n, acc) に依存しないループインバリアントなので、
; aux と名前を付けて loop の外 (run の letrec) に出す。生成は run の呼出しにつき 1 回になる。
; 入れ子の構造と自由変数 (a b c d e loop の 6 個) は env-nested と同じまま残る
(define run
  (lambda (a b c d e)
    (letrec ((aux (lambda (m n acc)
                    (loop (- n 1)
                          (remainder (+ acc (+ (+ (* a m) b) (+ (+ c d) e))) 1000003))))
             (loop (lambda (n acc)
                     (if (= n 0)
                         acc
                         (aux (remainder n 10) n acc)))))
      (loop 10000000 0))))
(display (run 1 2 3 4 5))


;クロージャデータの何番か？？
;pypyのレジスタのどれか？
;一歩先を見て、次何をするべきか