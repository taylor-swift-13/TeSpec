; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x7297 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x17722 (= (_ NaN 8 24) |var::x|)))
(let (($x22392 (or true)))
(let (($x19744 (and $x22392)))
(let (($x34465 (and $x19744 $x17722)))
(and $x34465 $x7297)))))))
(check-sat)
