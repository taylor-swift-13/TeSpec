struct Entry {
    unsigned char mark;
    int key;
};

struct Entry advance(struct Entry e)
/*@ With k m
    Require e.key == k && m == e.mark && 0 <= k && k < 100 && emp
    Ensure __return.key == k + 1 && __return.mark == m && emp */
{
    e.key += 1;
    return e;
}
