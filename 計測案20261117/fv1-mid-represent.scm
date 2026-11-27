(define loop 
    (make-closure;(make-closure コード 環境) 
        (lambda* (env0 n acc);lambda*はすでに変換済みの項
            (if (= n 0)
                acc
                (apply-closure;(apply-closure  クロージャ   引数1 引数2 ...),引数は何個でもよい
                    (meke-closure
                        (lambda* (env m);loop用の関数
                            (apply-closure loop 
                                (- (env-ref env n) 1)
                                (remainder (+ (env-ref env acc)m)1000003)))
                    (make-env (n n) (acc acc)))
                (+ (+ (quotient n 100)(quotient n 10))(remainder n 10)))))
    (make-env)));一番最初のmake-closureの引数

