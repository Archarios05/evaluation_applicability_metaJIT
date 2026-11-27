;   acc <- (acc + m) mod 1000003,  m = n/100 + n/10 + n mod 10


(define loop
  (lambda (n acc)
    (if (= n 0)
        acc
        ((lambda (m)
           (loop (- n 1) (remainder (+ acc m) 1000003)))
         (+ (+ (quotient n 100) (quotient n 10)) (remainder n 10))))))
(display (loop 10000000 0))


