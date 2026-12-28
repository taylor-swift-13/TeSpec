; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x26583 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x10648 (= (_ NaN 8 24) |var::x|)))
(let (($x24229 (or true)))
(let (($x2810 (and $x24229)))
(let (($x2947 (and $x2810 $x10648)))
(and $x2947 $x26583)))))))
(check-sat)
