; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x2160 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x6604 (= (_ NaN 11 53) |var::x|)))
(let (($x563 (or true)))
(let (($x240 (and $x563)))
(let (($x13513 (and $x240 $x6604)))
(and $x13513 $x2160)))))))
(check-sat)
