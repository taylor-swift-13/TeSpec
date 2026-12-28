; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x15935 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x10016 (= (_ NaN 11 53) |var::x|)))
(let (($x5287 (or true)))
(let (($x14767 (and $x5287)))
(let (($x4749 (and $x14767 $x10016)))
(and $x4749 $x15935)))))))
(check-sat)
