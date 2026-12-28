; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(assert
 (let (($x13308 (= (_ NaN 8 24) |var::x|)))
(let (($x16216 (or true)))
(let (($x7154 (and $x16216)))
(and $x7154 $x13308)))))
(check-sat)
