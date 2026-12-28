; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x7352 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x13308 (= (_ NaN 8 24) |var::x|)))
(let (($x16216 (or true)))
(let (($x7154 (and $x16216)))
(let (($x19490 (and $x7154 $x13308)))
(and $x19490 $x7352)))))))
(check-sat)
