(define c2 (lambda (f x y) ((car f) (cdr f) x y)))

(define c1
  (lambda (env m acc)
    (loop (- (car env) 1) (remainder (+ acc m) 1000003))))   ; (car env) = n

(define loop
  (lambda (n acc)
    (if (= n 0)
        acc
        (c2 (cons c1 (cons n '()))
               (+ (+ (quotient n 100) (quotient n 10)) (remainder n 10))
               acc))))
(display (loop 10000000 0))