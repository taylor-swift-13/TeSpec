; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x16791 (= (_ NaN 11 53) |var::x|)))
(let (($x16143 (or true)))
(let (($x8031 (and $x16143)))
(and $x8031 $x16791)))))
(check-sat)
