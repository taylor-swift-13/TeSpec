; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(assert
 (let (($x17722 (= (_ NaN 8 24) |var::x|)))
(let (($x22392 (or true)))
(let (($x19744 (and $x22392)))
(and $x19744 $x17722)))))
(check-sat)
