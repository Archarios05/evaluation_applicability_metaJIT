; map (cc) -- 最小の map 例。
;   要素数 100 のリストに対して minimum-map を 10,000,000 回実行する
;   結果は先頭要素だけ使う (sum のループをトレースに混ぜないため)。期待出力: 1
(define map
  (lambda (f xs)
    (if (null? xs)
        '()
        (cons (apply-closure f (car xs)) (map f (cdr xs))))))
(define iota
  (lambda (i n)
    (if (= i n)
        '()
        (cons i (iota (+ i 1) n)))))

(define minimum-map-01                  ; (lambda (y) (+ y 1))
    (lambda (env y) (+ y 1)))

(define minimum-map
    (lambda (xs)
        (map (make-closure minimum-map-01 (make-env)) xs)))

(define drive
  (lambda (r acc xs)
    (if (= r 0)
        acc
        (drive (- r 1) (car (minimum-map xs)) xs))))
(display (drive 10000000 0 (iota 0 100)))
