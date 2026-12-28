; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x25738 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x16791 (= (_ NaN 11 53) |var::x|)))
(let (($x16143 (or true)))
(let (($x8031 (and $x16143)))
(let (($x6346 (and $x8031 $x16791)))
(and $x6346 $x25738)))))))
(check-sat)
