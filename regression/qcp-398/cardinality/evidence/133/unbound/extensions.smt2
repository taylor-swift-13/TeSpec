; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x10272 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x7295 (= (_ NaN 8 24) |var::x|)))
(let (($x10277 (or true)))
(let (($x13683 (and $x10277)))
(let (($x19376 (and $x13683 $x7295)))
(and $x19376 $x10272)))))))
(check-sat)
