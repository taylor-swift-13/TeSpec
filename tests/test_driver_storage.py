"""The automatic marker pass leaves values and pointer arithmetic to C."""

import importlib.util
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from spectest.driver_storage import instrument
from spectest.errors import JobError


def mark(body):
    return instrument("int main(void) { " + body + " }", "sample")


def cells(text):
    return re.findall(r"TESPEC_CELL\((.*?)\);", text)


class DriverStorageTests(unittest.TestCase):
    @unittest.skipUnless(
        shutil.which("zig") and importlib.util.find_spec("wasmtime"),
        "requires zig cc and wasmtime",
    )
    def test_capture_computed_values_and_undefined_cells(self):
        from spectest.c_driver import capture

        signature = "int sample(int *p, unsigned short *buf, int n)"
        with tempfile.TemporaryDirectory() as temp:
            source, main = Path(temp) / "sample.c", Path(temp) / "main.c"
            source.write_text(signature + " /*@ Require emp Ensure emp */ {return 0;}")
            main.write_text(
                signature
                + ";\nint main(void) { int n=2; n++; int x; int *p=&x; x=n*7; "
                "unsigned short buf[3]; buf[2]=x; buf[2]+=1; return sample(p,buf,n); }"
            )
            observed = capture(source, "sample", main)
        self.assertEqual(observed["args"], {"p": 4096, "buf": 8192, "n": 3})
        self.assertEqual([c["value"] for c in observed["memory"]], [21, None, None, 22])

    def test_address_taken_scalars_and_computed_assignments(self):
        code = mark(
            "int n=2; n++; int x; int *p=&x; x=n*7; "
            "unsigned short buf[3]; buf[2]=x; buf[2]+=1; return sample(p,buf,n);"
        )
        self.assertEqual(
            cells(code),
            [
                '4096, x, 1, "int"',
                '8192, buf[0], 0, "unsigned short"',
                '8194, buf[1], 0, "unsigned short"',
                '8196, buf[2], 1, "unsigned short"',
            ],
        )
        self.assertIn("x=n*7;", code)
        self.assertLess(code.index("buf[2]+=1;"), code.index("TESPEC_CELL"))
        self.assertLess(code.rindex("TESPEC_CELL"), code.index("return sample"))

    def test_pointer_tables_and_implicit_zero_fill(self):
        code = mark(
            'char s[]="a"; char empty[1]={0}; const char *rows[]={s,empty}; '
            "long long a[2]={12}; double out[2]; sample(rows,a,out);"
        )
        self.assertEqual(
            cells(code),
            [
                '4096, s[0], 1, "char"',
                '4097, s[1], 1, "char"',
                '8192, empty[0], 1, "char"',
                '12288, rows[0], 1, "void*"',
                '12292, rows[1], 1, "void*"',
                '16384, a[0], 1, "long long"',
                '16392, a[1], 1, "long long"',
                '20480, out[0], 0, "double"',
                '20488, out[1], 0, "double"',
            ],
        )

    def test_call_initializer_and_comments_preserve_original_code(self):
        tail = "/* sample(0); */ int answer=sample(&x, &q, a); return answer;"
        code = mark('char a[]=";{}"; int x; int *q=&x; // ; }\n' + tail)
        self.assertIn(tail, code)
        self.assertIn('8192, x, 0, "int"', cells(code))
        self.assertIn('12288, q, 1, "void*"', cells(code))

    def test_no_cells_for_scalar_computation(self):
        main = "int main() { int x=4; x*=2; sample(x+5); return 0; }"
        self.assertEqual(instrument(main, "sample"), main)

    def test_pointer_cast_cannot_leak_an_unrelocated_address(self):
        for expr in (
            "&x",
            "a",
            "p",
            "a+1",
            "rows[0]",
            "(void *)p",
            "x ? p : 0",
            "(x,p)",
        ):
            with (
                self.subTest(expr=expr),
                self.assertRaisesRegex(JobError, "pointer-to-number"),
            ):
                mark(
                    "int x=7; int a[2]={0}; int *p=&x; int *rows[]={p}; "
                    f"unsigned int n=(unsigned int)({expr}); sample(p,n);"
                )
        code = mark(
            "int a[2]={1,2}; int *p=a; "
            "sample((void *)p,(int)(a[0]+2),(int)(p!=0),(int)(p-a),(int *)0);"
        )
        self.assertEqual(len(cells(code)), 2)

    def test_reject_uncertain_initialization_and_lifetime(self):
        for body in (
            "int a[2]; if (1) a[1]=3; sample(a);",
            "int a[2]; int i=1; a[i]=3; sample(a);",
            "int a[2]; a[1]+=1; sample(a);",
            "int x; sample(x);",
            "int a[2]; sample(a[2]);",
            "int x; int *p=&x; *p=5; sample(p);",
            "int a[1]; sample(a, a[0]=3);",
            "int a[1]; int n=sizeof(int[(a[0]=1)]); sample(a);",
            "int *p; { int x=3; p=&x; } sample(p);",
            "int a[2]; fill(a); sample(a);",
            "int a[1], n=sample(a);",
            "static int x; sample(&x);",
            "unsigned long x=0; sample(&x);",
            "int x=1; sample(&x); sample(&x);",
            "int (*sample)(int)=0; sample(2);",
            "int n=3; int a[n]; sample(a);",
            "int a[257]; sample(a);",
            "return 0;",
        ):
            with self.subTest(body=body), self.assertRaises(JobError):
                mark(body)


if __name__ == "__main__":
    unittest.main()
