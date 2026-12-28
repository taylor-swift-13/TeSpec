; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x12599 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x37680 (= (_ NaN 8 24) |var::x|)))
(let (($x8773 (or true)))
(let (($x25890 (and $x8773)))
(let (($x1095 (and $x25890 $x37680)))
(and $x1095 $x12599)))))))
(check-sat)
