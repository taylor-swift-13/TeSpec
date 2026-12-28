; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(declare-fun |var::retval| () (_ FloatingPoint 8 24))
(assert
 (let (($x12915 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x17982 (= (_ NaN 8 24) |var::x|)))
(let (($x31137 (or true)))
(let (($x22205 (and $x31137)))
(let (($x37815 (and $x22205 $x17982)))
(and $x37815 $x12915)))))))
(check-sat)
