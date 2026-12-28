; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x19151 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x8253 (= (_ NaN 11 53) |var::x|)))
(let (($x7328 (or true)))
(let (($x9088 (and $x7328)))
(let (($x6505 (and $x9088 $x8253)))
(and $x6505 $x19151)))))))
(check-sat)
