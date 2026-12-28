; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x15788 (= (_ NaN 11 53) |var::x|)))
(let (($x5684 (or true)))
(let (($x91671 (and $x5684)))
(and $x91671 $x15788)))))
(check-sat)
