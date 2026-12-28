; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(assert
 (let (($x100974 (= (_ NaN 8 24) |var::x|)))
(let (($x98468 (or true)))
(let (($x107856 (and $x98468)))
(and $x107856 $x100974)))))
(check-sat)
