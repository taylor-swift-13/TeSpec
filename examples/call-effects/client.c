void minimum(int *p)
/*@ Require undef_data_at(p, int)
    Ensure (forall x, 0 <= x * x) && data_at(p, int, 0) */;

int client(int *p)
/*@ Require data_at(p, int, 4)
    Ensure __return == 0 && data_at(p, int, 0) */
{
    minimum(p);
    return *p;
}
