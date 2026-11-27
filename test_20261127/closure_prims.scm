;; 1028komiya_mail.md の例を、クロージャ変換用の演算子 (仕様書第5版 4.8 節) で書いたもの
;;   (make-closure コード 環境)      = (cons コード 環境)
;;   (make-env e ...)                 = 値を並べた新しいベクタ (一時リストを作らない)
;;   (env-ref 環境 n)                 = (vector-ref 環境 n)。n は整数リテラル
;;   (apply-closure クロージャ e ...) = ((car c) (cdr c) e ...)
;; いずれも処理系の構文なので、Scheme の手続き呼出しは入らない。

(define seq (lambda (a b) b))

(define c1                              ; グローバル関数．envはこの関数の自由変数の値を保持
  (lambda (env y)
    (make-closure c2 (make-env (env-ref env 0)   ; x (*)
                               y))))             ; y (**)

(define c2
  (lambda (env z)
    (+ (+ (env-ref env 0)               ; x (*)
          (env-ref env 1))              ; y (**)
       z)))

(define f
  (lambda (x)
    (apply-closure (make-closure c1 (make-env x))
                   (+ x 1))))

(define c (f 10))

(define mymap
  (lambda (f arglist)
    (if (null? arglist)
        '()
        (cons (apply-closure f (car arglist)) (mymap f (cdr arglist))))))

(seq (display (apply-closure c 5))      ; 26
     (seq (newline)
          (seq (display (mymap c (cons 1 (cons 2 (cons 3 (cons 4 (cons 5 '())))))))  ; (22 23 24 25 26)
               (newline))))
