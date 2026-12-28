; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x11763 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x15363 (= (_ NaN 11 53) |var::x|)))
(let (($x13204 (or true)))
(let (($x15407 (and $x13204)))
(let (($x15810 (and $x15407 $x15363)))
(and $x15810 $x11763)))))))
(check-sat)
