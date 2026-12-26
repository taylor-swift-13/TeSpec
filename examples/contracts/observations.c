int read(int *p)
/*@ With v
    Require *p == v
    Ensure __return == v && *p == v */;

int weak(int *p)
/*@ With v
    Require *p == v
    Ensure exists w, __return == v && data_at(p, int, w) */;

int lost(int *p)
/*@ With v
    Require *p == v
    Ensure __return == v && emp */;
