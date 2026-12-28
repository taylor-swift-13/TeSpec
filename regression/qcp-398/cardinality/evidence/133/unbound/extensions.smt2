; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x8305 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x17906 (= (_ NaN 8 24) |var::x|)))
(let (($x2477 (or true)))
(let (($x19325 (and $x2477)))
(let (($x6802 (and $x19325 $x17906)))
(and $x6802 $x8305)))))))
(check-sat)
