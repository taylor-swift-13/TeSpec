; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x2678 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x2109 (= (_ NaN 11 53) |var::x|)))
(let (($x24229 (or true)))
(let (($x9809 (and $x24229)))
(let (($x1406 (and $x9809 $x2109)))
(and $x1406 $x2678)))))))
(check-sat)
