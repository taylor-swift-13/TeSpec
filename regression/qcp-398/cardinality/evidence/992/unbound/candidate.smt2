; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(assert
 (let (($x37680 (= (_ NaN 8 24) |var::x|)))
(let (($x8773 (or true)))
(let (($x25890 (and $x8773)))
(and $x25890 $x37680)))))
(check-sat)
