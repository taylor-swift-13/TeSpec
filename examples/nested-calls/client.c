int difference(int x, int y)
/*@ With (large : Z) (small : Z)
    Require x == large && y == small && 0 <= small && small <= large && large <= 100 && emp
    Ensure __return == large - small && emp */;

int distance(int x, int y)
/*@ With (a : Z) (b : Z)
    Require x == a && y == b && 0 <= a && a <= 100 && 0 <= b && b <= 100 && emp
    Ensure ((a >= b && __return == a - b) || (a < b && __return == b - a)) && emp */
{
    if (x < y)
        return distance(y, x) /*@ where a = b, b = a */;
    return difference(x, y) /*@ where large = a, small = b */;
}

int client(int x, int y)
/*@ With (a : Z) (b : Z)
    Require x == a && y == b && 0 <= a && a <= 100 && 0 <= b && b <= 100 && emp
    Ensure ((a >= b && __return == a - b) || (a < b && __return == b - a)) && emp */
{
    return distance(x, y) /*@ where a = a, b = b */;
}
