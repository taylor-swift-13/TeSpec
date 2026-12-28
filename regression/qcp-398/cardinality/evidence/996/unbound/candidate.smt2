; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x40408 (= (_ NaN 11 53) |var::x|)))
(let (($x25349 (or true)))
(let (($x27470 (and $x25349)))
(and $x27470 $x40408)))))
(check-sat)
