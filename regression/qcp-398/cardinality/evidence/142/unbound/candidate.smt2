; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x15363 (= (_ NaN 11 53) |var::x|)))
(let (($x13204 (or true)))
(let (($x15407 (and $x13204)))
(and $x15407 $x15363)))))
(check-sat)
