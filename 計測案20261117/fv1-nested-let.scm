(define loop
  (lambda (n acc)
    (if (= n 0)
        acc
        (let ((m (+ (+ (quotient n 100) (quotient n 10)) (remainder n 10))))
          (loop (- n 1) (remainder (+ acc m) 1000003))))))