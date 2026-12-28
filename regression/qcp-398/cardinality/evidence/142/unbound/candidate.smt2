; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x8253 (= (_ NaN 11 53) |var::x|)))
(let (($x7328 (or true)))
(let (($x9088 (and $x7328)))
(and $x9088 $x8253)))))
(check-sat)
