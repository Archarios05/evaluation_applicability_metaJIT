;; 1127mail.md のループを、クロージャ変換用の演算子 (仕様書第5版 4.8 節) で書いたもの。
;; 計測案20261117/fv1-cc-might.scm (cons / car / cdr と apply1 で書いた版) と同じ計算。
;; メールの指示どおり loop 自体はクロージャ変換しない。内側の (lambda (m) ...) だけを変換する。
;;   環境 = #(n acc)。(env-ref env 0) = n, (env-ref env 1) = acc

(define code-inner                      ; (lambda* (env m) ...)
  (lambda (env m)
    (loop (- (env-ref env 0) 1)
          (remainder (+ (env-ref env 1) m) 1000003))))

(define loop
  (lambda (n acc)
    (if (= n 0)
        acc
        (apply-closure (make-closure code-inner (make-env n acc))
                       (+ (+ (quotient n 100) (quotient n 10)) (remainder n 10))))))

(display (loop 10000000 0))
