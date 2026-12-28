; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(assert
 (let (($x7295 (= (_ NaN 8 24) |var::x|)))
(let (($x10277 (or true)))
(let (($x13683 (and $x10277)))
(and $x13683 $x7295)))))
(check-sat)
