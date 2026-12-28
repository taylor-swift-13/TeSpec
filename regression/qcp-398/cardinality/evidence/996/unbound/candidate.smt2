; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x2109 (= (_ NaN 11 53) |var::x|)))
(let (($x24229 (or true)))
(let (($x9809 (and $x24229)))
(and $x9809 $x2109)))))
(check-sat)
