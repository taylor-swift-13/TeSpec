; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x43247 (= (_ NaN 11 53) |var::x|)))
(let (($x15500 (or true)))
(let (($x30894 (and $x15500)))
(and $x30894 $x43247)))))
(check-sat)
