; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x11628 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x13728 (= (_ NaN 11 53) |var::x|)))
(let (($x12133 (or true)))
(let (($x4180 (and $x12133)))
(let (($x11382 (and $x4180 $x13728)))
(and $x11382 $x11628)))))))
(check-sat)
