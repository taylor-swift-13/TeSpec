int choose(int low)
/*@ Require 0 <= low && low < 10 && emp
    Ensure (low <= __return && __return <= 10 && emp) ||
           (__return == 12 && emp) */;

int client(int low)
/*@ Require low == 3 && emp
    Ensure __return == 3 && emp */
{
    return choose(low);
}
