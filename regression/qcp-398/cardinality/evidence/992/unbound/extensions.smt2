; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x38479 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x18083 (= (_ NaN 8 24) |var::x|)))
(let (($x37106 (or true)))
(let (($x34915 (and $x37106)))
(let (($x32396 (and $x34915 $x18083)))
(and $x32396 $x38479)))))))
(check-sat)
