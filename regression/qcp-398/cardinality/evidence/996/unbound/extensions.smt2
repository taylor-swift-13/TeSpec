; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 11 53))
(declare-fun |var::retval| () (_ FloatingPoint 11 53))
(assert
 (let (($x38351 (or false (or (and (or true) (and (fp.eq |var::retval| |var::x|)))))))
(let (($x4901 (= (_ NaN 11 53) |var::x|)))
(let (($x18336 (or true)))
(let (($x31536 (and $x18336)))
(let (($x5351 (and $x31536 $x4901)))
(and $x5351 $x38351)))))))
(check-sat)
