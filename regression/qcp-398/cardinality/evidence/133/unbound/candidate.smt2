; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(assert
 (let (($x13412 (= (_ NaN 8 24) |var::x|)))
(let (($x8204 (or true)))
(let (($x8005 (and $x8204)))
(and $x8005 $x13412)))))
(check-sat)
