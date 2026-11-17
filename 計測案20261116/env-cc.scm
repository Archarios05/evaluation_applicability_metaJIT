; 環境の影響 (2) env-nested をクロージャ変換したもの (小宮先生メールの方式)
; - lambda 式はすべて「グローバル関数 (コード) + 自由変数の値」のレコードにする: (cons コード 環境)
; - 環境は自由変数の値を並べたリスト (ベクタがないので cons で作る)。フラットに作り、外側の環境は共有しない
; - 定義元が分かっているトップ・レベルの run は直接呼ぶ (メールの f と同じ扱い)
; - ペアは書き換えられないので loop のクロージャは自分自身を環境に入れられない。
;   そのためコードは環境ではなくクロージャ自身 self を第 1 引数で受け取り、環境は (cdr self) から読む
; - 補助手続き (make-clos, env-ref など) を関数として書くとその呼出しが入るので、cons/car/cdr を直接書く。
;   call だけは引数を 2 回使うので call2/call3 として定義する
; loop のクロージャ:  (loop-code  . (a b c d e))
; 内側のクロージャ:   (inner-code . (a b c d e loop))   <- ループ 1 周ごとに cons 7 個
(define call2 (lambda (f x y) ((car f) f x y)))
(define call3 (lambda (f x y z) ((car f) f x y z)))
(define inner-code
  (lambda (self m n acc)
    (call2 (car (cdr (cdr (cdr (cdr (cdr (cdr self)))))))                 ; loop
           (- n 1)
           (remainder (+ acc (+ (+ (* (car (cdr self)) m)                  ; a
                                   (car (cdr (cdr self))))                 ; b
                                (+ (+ (car (cdr (cdr (cdr self))))         ; c
                                      (car (cdr (cdr (cdr (cdr self))))))  ; d
                                   (car (cdr (cdr (cdr (cdr (cdr self))))))))) ; e
                      1000003))))
(define loop-code
  (lambda (self n acc)
    (if (= n 0)
        acc
        (call3 (cons inner-code
                     (cons (car (cdr self))                                ; a
                           (cons (car (cdr (cdr self)))                    ; b
                                 (cons (car (cdr (cdr (cdr self))))        ; c
                                       (cons (car (cdr (cdr (cdr (cdr self)))))  ; d
                                             (cons (car (cdr (cdr (cdr (cdr (cdr self)))))) ; e
                                                   (cons self '())))))))   ; loop
               (remainder n 10) n acc))))
(define run
  (lambda (a b c d e)
    (call2 (cons loop-code (cons a (cons b (cons c (cons d (cons e '()))))))
           10000000 0)))
(display (run 1 2 3 4 5))
