; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x21034 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x15788 (= (_ NaN 11 53) |var::x|)))
(let (($x5684 (or true)))
(let (($x91671 (and $x5684)))
(let (($x14105 (and $x91671 $x15788)))
(and $x14105 $x21034)))))))
(check-sat)
