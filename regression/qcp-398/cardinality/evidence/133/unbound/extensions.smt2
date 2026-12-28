; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x11062 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x13412 (= (_ NaN 8 24) |var::x|)))
(let (($x8204 (or true)))
(let (($x8005 (and $x8204)))
(let (($x13030 (and $x8005 $x13412)))
(and $x13030 $x11062)))))))
(check-sat)
