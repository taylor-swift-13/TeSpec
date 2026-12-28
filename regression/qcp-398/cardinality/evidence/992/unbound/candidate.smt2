; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(assert
 (let (($x10648 (= (_ NaN 8 24) |var::x|)))
(let (($x24229 (or true)))
(let (($x2810 (and $x24229)))
(and $x2810 $x10648)))))
(check-sat)
