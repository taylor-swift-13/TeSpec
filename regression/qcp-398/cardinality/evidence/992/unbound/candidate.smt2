; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(assert
 (let (($x18083 (= (_ NaN 8 24) |var::x|)))
(let (($x37106 (or true)))
(let (($x34915 (and $x37106)))
(and $x34915 $x18083)))))
(check-sat)
