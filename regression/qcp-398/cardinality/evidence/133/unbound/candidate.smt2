; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(assert
 (let (($x17906 (= (_ NaN 8 24) |var::x|)))
(let (($x2477 (or true)))
(let (($x19325 (and $x2477)))
(and $x19325 $x17906)))))
(check-sat)
