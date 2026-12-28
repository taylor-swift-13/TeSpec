; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x18189 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x9076 (= (_ NaN 8 24) |var::x|)))
(let (($x879 (or true)))
(let (($x5491 (and $x879)))
(let (($x11317 (and $x5491 $x9076)))
(and $x11317 $x18189)))))))
(check-sat)
