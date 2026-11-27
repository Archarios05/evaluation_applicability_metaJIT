;; 1028komiya_mail.md の「プリミティブ関数」を本言語 (sotsuron_scheme/specification.md 第4版) で書いたもの
;;
;; 本言語の制約による変更点
;;   - (define (f x) ...) 形式はない → (define f (lambda (x) ...))
;;   - 可変長引数・apply はない     → make-env / call は引数の個数ごとに用意する
;;   - vector はない                → list->vector で作る (ベクタは書換え不可能)
;;   - lambda 本体は式1個            → 逐次実行は seq で書く

;; ---- クロージャ = (コード . 環境) ----
(define make-clos (lambda (fun env) (cons fun env)))   ; もちろんconsでなくてもよい
(define clos-fun  (lambda (clos) (car clos)))          ; クロージャからコード部分を取り出す
(define clos-env  (lambda (clos) (cdr clos)))

;; ---- 環境 = 自由変数の値のベクタ (set!される変数は明示的にboxを使用) ----
(define make-env0 (lambda () (list->vector '())))
(define make-env1 (lambda (a) (list->vector (cons a '()))))
(define make-env2 (lambda (a b) (list->vector (cons a (cons b '())))))
(define make-env3 (lambda (a b c) (list->vector (cons a (cons b (cons c '()))))))
(define env-ref   (lambda (env offset) (vector-ref env offset)))

;; ---- 呼出し: (call clos arg ...) = ((clos-fun clos) (clos-env clos) arg ...) ----
(define call0 (lambda (clos) ((clos-fun clos) (clos-env clos))))
(define call1 (lambda (clos a) ((clos-fun clos) (clos-env clos) a)))
(define call2 (lambda (clos a b) ((clos-fun clos) (clos-env clos) a b)))
(define call3 (lambda (clos a b c) ((clos-fun clos) (clos-env clos) a b c)))

;; ---- 例 (メール本文の変換後プログラム) ----
(define seq (lambda (a b) b))

(define c1                                  ; グローバル関数．envはこの関数の自由変数の値を保持
  (lambda (env y)
    (make-clos c2 (make-env2 (env-ref env 0) ; x
                             y))))           ; y

(define c2
  (lambda (env z)
    (+ (+ (env-ref env 0)                   ; x
          (env-ref env 1))                  ; y
       z)))

(define f
  (lambda (x)
    (call1 (make-clos c1 (make-env1 x))
           (+ x 1))))

(define c (f 10))

(define mymap
  (lambda (f arglist)
    (if (null? arglist)
        '()
        (cons (call1 f (car arglist)) (mymap f (cdr arglist))))))

(seq (display (call1 c 5))                  ; 26
     (seq (newline)
          (seq (display (mymap c (cons 1 (cons 2 (cons 3 (cons 4 (cons 5 '())))))))  ; (22 23 24 25 26)
               (newline))))
