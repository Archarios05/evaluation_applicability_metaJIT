; ベクタの動作確認 (仕様書 6.8 節)
(define seq (lambda (a b) b))
(define v (list->vector (cons 10 (cons 20 (cons 30 '())))))
(define sumv
  (lambda (v i acc)
    (if (= i (vector-length v))
        acc
        (sumv v (+ i 1) (+ acc (vector-ref v i))))))
(seq (display v)
     (seq (display (vector? v))
          (seq (display (sumv v 0 0))
               (vector-ref v 3))))
