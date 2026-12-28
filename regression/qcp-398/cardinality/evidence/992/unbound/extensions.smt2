; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x106456 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x100974 (= (_ NaN 8 24) |var::x|)))
(let (($x98468 (or true)))
(let (($x107856 (and $x98468)))
(let (($x106470 (and $x107856 $x100974)))
(and $x106470 $x106456)))))))
(check-sat)
