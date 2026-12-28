; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x9201 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x17273 (= (_ NaN 11 53) |var::x|)))
(let (($x16216 (or true)))
(let (($x19013 (and $x16216)))
(let (($x17168 (and $x19013 $x17273)))
(and $x17168 $x9201)))))))
(check-sat)
