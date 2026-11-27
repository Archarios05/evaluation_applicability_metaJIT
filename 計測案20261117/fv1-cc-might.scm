(define apply1 (lambda (f x)   ((car f) (cdr f) x)));引数が一つのapply、fがクロージャ
(define apply2 (lambda (f x y) ((car f) (cdr f) x y)));引数が二つ

(define code-inner                    ; (lambda* (env m) ...)
  (lambda (env m)
    (apply2 loop
            (- (car env) 1)                                ; (env-ref env n)
            (remainder (+ (car (cdr env)) m) 1000003))))   ; (env-ref env acc)

(define code-loop                     ; (lambda* (env0 n acc) ...)
  (lambda (env0 n acc)
    (if (= n 0)
        acc
        (apply1 (cons code-inner (cons n (cons acc '())))  ; make-closure + make-env
                (+ (+ (quotient n 100) (quotient n 10)) (remainder n 10))))))

(define loop (cons code-loop '()))    ; 環境が空のクロージャ

(display (apply2 loop 10000000 0))
