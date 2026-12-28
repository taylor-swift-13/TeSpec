; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x17273 (= (_ NaN 11 53) |var::x|)))
(let (($x16216 (or true)))
(let (($x19013 (and $x16216)))
(and $x19013 $x17273)))))
(check-sat)
