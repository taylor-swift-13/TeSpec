; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x6604 (= (_ NaN 11 53) |var::x|)))
(let (($x563 (or true)))
(let (($x240 (and $x563)))
(and $x240 $x6604)))))
(check-sat)
