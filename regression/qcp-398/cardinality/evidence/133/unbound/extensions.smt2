; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x12110 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x13325 (= (_ NaN 8 24) |var::x|)))
(let (($x11005 (or true)))
(let (($x2637 (and $x11005)))
(let (($x4831 (and $x2637 $x13325)))
(and $x4831 $x12110)))))))
(check-sat)
