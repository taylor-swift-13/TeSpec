; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(assert
 (let (($x4901 (= (_ NaN 11 53) |var::x|)))
(let (($x18336 (or true)))
(let (($x31536 (and $x18336)))
(and $x31536 $x4901)))))
(check-sat)
