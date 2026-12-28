; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x10016 (= (_ NaN 11 53) |var::x|)))
(let (($x5287 (or true)))
(let (($x14767 (and $x5287)))
(and $x14767 $x10016)))))
(check-sat)
