; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x29119 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x43247 (= (_ NaN 11 53) |var::x|)))
(let (($x15500 (or true)))
(let (($x30894 (and $x15500)))
(let (($x22409 (and $x30894 $x43247)))
(and $x22409 $x29119)))))))
(check-sat)
