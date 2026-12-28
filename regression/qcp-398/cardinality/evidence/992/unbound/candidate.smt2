; benchmark generated from python API
(set-info :status unknown)
(declare-fun |var::x| () (_ FloatingPoint 8 24))
(assert
 (let (($x17982 (= (_ NaN 8 24) |var::x|)))
(let (($x31137 (or true)))
(let (($x22205 (and $x31137)))
(and $x22205 $x17982)))))
(check-sat)
