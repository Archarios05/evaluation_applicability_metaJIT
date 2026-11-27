;; lambda-optimization-cases.scm
;;
;; 15 Scheme examples for evaluating lambda/closure optimizations.
;;
;; Each case contains:
;;   1. the original program
;;   2. one possible manually optimized equivalent
;;
;; The optimized forms are illustrative targets, not claims about the
;; transformations performed by any particular compiler or JIT.
;;
;; Assumptions:
;;   - A Scheme with the usual procedures: map, reverse, list, car, cdr,
;;     cadr, null?, cons, +, *, -, and set!.
;;   - Inputs are well-formed lists of the shapes indicated by each example.
;;   - No mutation of input lists or redefinition of the standard procedures.
;;
;; Run the original definitions directly. Optimized versions are included
;; as comments so that the two versions do not overwrite one another.


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 1. A higher-order function passed through an intermediate function
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case01-apply-twice f x)
  (f (f x)))

(define (case01 xs)
  (map (lambda (x)
         (case01-apply-twice
          (lambda (y) (+ y 1))
          x))
       xs))

;; Possible optimized equivalent:
;;
;; (define (case01-optimized xs)
;;   (map (lambda (x)
;;          (+ (+ x 1) 1))
;;        xs))
;;
;; If map is also expanded, its traversal can become an explicit loop.


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 2. Higher-order functions passed through multiple levels
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case02-make-adder k)
  (lambda (x) (+ x k)))

(define (case02-transform f g x)
  (f (g x)))

(define (case02 xs)
  (let ((f (case02-make-adder 10))
        (g (case02-make-adder 20)))
    (map (lambda (x)
           (case02-transform f g x))
         xs)))

;; Possible optimized equivalent:
;;
;; (define (case02-optimized xs)
;;   (map (lambda (x)
;;          (+ (+ x 20) 10))
;;        xs))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 3. A closure created and immediately called in each loop iteration
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case03 xs)
  (let loop ((xs xs) (n 0))
    (if (null? xs)
        '()
        (let ((f (lambda (x) (+ x n))))
          (cons (f (car xs))
                (loop (cdr xs) (+ n 1)))))))

;; Possible optimized equivalent:
;;
;; (define (case03-optimized xs)
;;   (let loop ((xs xs) (n 0))
;;     (if (null? xs)
;;         '()
;;         (cons (+ (car xs) n)
;;               (loop (cdr xs) (+ n 1))))))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 4. A loop-created closure passed to map
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

;; xs is a list of lists.
(define (case04 xss)
  (let loop ((xss xss) (n 0))
    (if (null? xss)
        '()
        (let ((f (lambda (x) (+ x n))))
          (cons (map f (car xss))
                (loop (cdr xss) (+ n 1)))))))

;; Possible optimized equivalent, with both traversals made explicit:
;;
;; (define (case04-optimized xss)
;;   (let outer ((xss xss) (n 0))
;;     (if (null? xss)
;;         '()
;;         (cons
;;          (let inner ((ys (car xss)))
;;            (if (null? ys)
;;                '()
;;                (cons (+ (car ys) n)
;;                      (inner (cdr ys)))))
;;          (outer (cdr xss) (+ n 1))))))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 5. Selecting a function using a condition
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case05 xs flag)
  (let ((f (if flag
               (lambda (x) (+ x 1))
               (lambda (x) (* x 2)))))
    (map (lambda (x) (f x)) xs)))

;; Possible optimized equivalent:
;;
;; (define (case05-optimized xs flag)
;;   (if flag
;;       (map (lambda (x) (+ x 1)) xs)
;;       (map (lambda (x) (* x 2)) xs)))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 6. A function-producing function with a captured variable and a branch
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case06-make-operation mode k)
  (if mode
      (lambda (x) (+ x k))
      (lambda (x) (* x k))))

(define (case06 xs mode k)
  (let ((f (case06-make-operation mode k)))
    (map (lambda (x) (f (+ x 1))) xs)))

;; Possible optimized equivalent:
;;
;; (define (case06-optimized xs mode k)
;;   (if mode
;;       (map (lambda (x) (+ (+ x 1) k)) xs)
;;       (map (lambda (x) (* (+ x 1) k)) xs)))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 7. Partially applied functions passed to a higher-order function
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case07-add x y)
  (+ x y))

(define (case07-multiply x y)
  (* x y))

(define (case07 xs k)
  (let ((add-k (lambda (x) (case07-add x k)))
        (mul-k (lambda (x) (case07-multiply x k))))
    (map (lambda (x)
           (add-k (mul-k x)))
         xs)))

;; Possible optimized equivalent:
;;
;; (define (case07-optimized xs k)
;;   (map (lambda (x)
;;          (+ (* x k) k))
;;        xs))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 8. Multiple stages of function composition
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case08-compose f g)
  (lambda (x) (f (g x))))

(define (case08 xs)
  (let* ((f (lambda (x) (+ x 1)))
         (g (lambda (x) (* x 2)))
         (h (lambda (x) (- x 3)))
         (fg (case08-compose f g))
         (fgh (case08-compose fg h)))
    (map fgh xs)))

;; Possible optimized equivalent:
;;
;; (define (case08-optimized xs)
;;   (map (lambda (x)
;;          (+ (* (- x 3) 2) 1))
;;        xs))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 9. Nested maps and a captured variable
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case09 xss k)
  (map
   (lambda (xs)
     (map
      (lambda (x)
        (+ x k))
      xs))
   xss))

;; Possible optimized equivalent, with both maps expanded:
;;
;; (define (case09-optimized xss k)
;;   (let outer ((xss xss))
;;     (if (null? xss)
;;         '()
;;         (cons
;;          (let inner ((xs (car xss)))
;;            (if (null? xs)
;;                '()
;;                (cons (+ (car xs) k)
;;                      (inner (cdr xs)))))
;;          (outer (cdr xss)))))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 10. A nested closure capturing a variable derived from an outer loop
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case10 xss)
  (let outer ((xss xss) (i 0))
    (if (null? xss)
        '()
        (let ((k (+ i 10)))
          (cons
           (map
            (lambda (x)
              (+ x k i))
            (car xss))
           (outer (cdr xss) (+ i 1)))))))

;; Possible optimized equivalent, with the inner map expanded:
;;
;; (define (case10-optimized xss)
;;   (let outer ((xss xss) (i 0))
;;     (if (null? xss)
;;         '()
;;         (cons
;;          (let inner ((xs (car xss)))
;;            (if (null? xs)
;;                '()
;;                (cons (+ (car xs) (+ i 10) i)
;;                      (inner (cdr xs)))))
;;          (outer (cdr xss) (+ i 1))))))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 11. A recursive higher-order function
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case11-map-acc f xs acc)
  (if (null? xs)
      acc
      (case11-map-acc f
                      (cdr xs)
                      (cons (f (car xs)) acc))))

(define (case11 xs k)
  (reverse
   (case11-map-acc
    (lambda (x) (+ x k))
    xs
    '())))

;; Possible optimized equivalent:
;;
;; (define (case11-optimized xs k)
;;   (let loop ((xs xs) (acc '()))
;;     (if (null? xs)
;;         (reverse acc)
;;         (loop (cdr xs)
;;               (cons (+ (car xs) k) acc)))))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 12. A recursive traversal receiving a function argument
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

;; This procedure traverses a flat list recursively. The name "walk" is
;; deliberately used instead of "tree": the data structure here is a list.
(define (case12-walk xs f)
  (if (null? xs)
      '()
      (cons (f (car xs))
            (case12-walk (cdr xs) f))))

(define (case12 xs k)
  (case12-walk xs
               (lambda (x) (+ x k))))

;; Possible optimized equivalent:
;;
;; (define (case12-optimized xs k)
;;   (let loop ((xs xs))
;;     (if (null? xs)
;;         '()
;;         (cons (+ (car xs) k)
;;               (loop (cdr xs)))))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 13. Functions stored in a data structure and then retrieved
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case13 xs k)
  (let* ((f (lambda (x) (+ x k)))
         (g (lambda (x) (* x k)))
         (ops (list f g)))
    (map
     (lambda (x)
       ((car ops)
        ((cadr ops) x)))
     xs)))

;; Possible optimized equivalent:
;;
;; (define (case13-optimized xs k)
;;   (map (lambda (x)
;;          (+ (* x k) k))
;;        xs))
;;
;; This target assumes the compiler can determine the contents and uses
;; of the local list "ops" and eliminate the list as well as its closures.


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 14. A returned closure passed through another higher-order function
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case14-make-pipeline k)
  (let ((f (lambda (x) (+ x k)))
        (g (lambda (x) (* x 2))))
    (lambda (x)
      (f (g x))))

(define (case14-apply-pipeline p xs)
  (map (lambda (x) (p x)) xs))

(define (case14 xs k)
  (case14-apply-pipeline (case14-make-pipeline k) xs))

;; Possible optimized equivalent:
;;
;; (define (case14-optimized xs k)
;;   (map (lambda (x)
;;          (+ (* x 2) k))
;;        xs))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; 15. A closure capturing a mutable variable
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;

(define (case15 xs)
  (let ((n 0))
    (let ((f (lambda (x)
               (set! n (+ n 1))
               (+ x n))))
      (map f xs))))

;; Possible optimized equivalent:
;;
;; (define (case15-optimized xs)
;;   (let ((n 0))
;;     (let loop ((xs xs))
;;       (if (null? xs)
;;           '()
;;           (begin
;;             (set! n (+ n 1))
;;             (cons (+ (car xs) n)
;;                   (loop (cdr xs))))))))


;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
;; End of test cases
;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;;
