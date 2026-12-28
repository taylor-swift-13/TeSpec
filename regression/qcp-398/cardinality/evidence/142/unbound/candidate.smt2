; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x13728 (= (_ NaN 11 53) |var::x|)))
(let (($x12133 (or true)))
(let (($x4180 (and $x12133)))
(and $x4180 $x13728)))))
(check-sat)
