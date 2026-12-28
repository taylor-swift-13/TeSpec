; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x33671 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x40408 (= (_ NaN 11 53) |var::x|)))
(let (($x25349 (or true)))
(let (($x27470 (and $x25349)))
(let (($x24690 (and $x27470 $x40408)))
(and $x24690 $x33671)))))))
(check-sat)
