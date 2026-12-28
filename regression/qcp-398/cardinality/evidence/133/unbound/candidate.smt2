; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(assert
 (let (($x13325 (= (_ NaN 8 24) |var::x|)))
(let (($x11005 (or true)))
(let (($x2637 (and $x11005)))
(and $x2637 $x13325)))))
(check-sat)
