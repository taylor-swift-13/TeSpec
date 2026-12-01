#include "verification_stdlib.h"
#define ACTIVE 1
#define INACTIVE 0
struct State { int ModeA; int ModeD; int W_A; int W_D; int Runway_Time; int Plane_Counter; };
struct State increment_Plane_Counter(struct State s)
/*@ With a0 d0 wa0 wd0 t0 c0 Require s.ModeA == a0 && s.ModeD == d0 && s.W_A == wa0 && s.W_D == wd0 && s.Runway_Time == t0 && s.Plane_Counter == c0 && (s.ModeA == 0 || s.ModeA == 1) && (s.ModeD == 0 || s.ModeD == 1) && (s.ModeA == 0 || s.ModeD == 0) && s.W_A >= 0 && s.W_D >= 0 && 0 <= s.Runway_Time && s.Runway_Time <= 5 && 0 <= s.Plane_Counter && s.Plane_Counter <= 3 && (s.ModeA != 0 || s.ModeD != 0 || s.Plane_Counter == 0) && (s.Runway_Time <= 0 || s.ModeA == 1 || s.ModeD == 1) && (s.Plane_Counter <= 0 || s.ModeA != 1 || s.W_D > 0) && (s.Plane_Counter <= 0 || s.ModeD != 1 || s.W_A > 0) && s.Plane_Counter <= 2 && (s.ModeA == 1 || s.ModeD == 1) && (s.ModeA != 1 || s.W_D > 0) && (s.ModeD != 1 || s.W_A > 0) && emp Ensure (__return.ModeA == 0 || __return.ModeA == 1) && (__return.ModeD == 0 || __return.ModeD == 1) && (__return.ModeA == 0 || __return.ModeD == 0) && __return.W_A >= 0 && __return.W_D >= 0 && 0 <= __return.Runway_Time && __return.Runway_Time <= 5 && 0 <= __return.Plane_Counter && __return.Plane_Counter <= 3 && (__return.ModeA != 0 || __return.ModeD != 0 || __return.Plane_Counter == 0) && (__return.Runway_Time <= 0 || __return.ModeA == 1 || __return.ModeD == 1) && (__return.Plane_Counter <= 0 || __return.ModeA != 1 || __return.W_D > 0) && (__return.Plane_Counter <= 0 || __return.ModeD != 1 || __return.W_A > 0) && __return.Plane_Counter == c0+1 && __return.ModeA == a0 && __return.ModeD == d0 && __return.W_A == wa0 && __return.W_D == wd0 && __return.Runway_Time == t0 && emp */
{
  struct State temp = s;
  temp.Plane_Counter = s.Plane_Counter + 1;
  return temp;
}
struct State reset_Plane_Counter(struct State s)
/*@ With a0 d0 wa0 wd0 t0 Require s.ModeA == a0 && s.ModeD == d0 && s.W_A == wa0 && s.W_D == wd0 && s.Runway_Time == t0 && (s.ModeA == 0 || s.ModeA == 1) && (s.ModeD == 0 || s.ModeD == 1) && (s.ModeA == 0 || s.ModeD == 0) && s.W_A >= 0 && s.W_D >= 0 && 0 <= s.Runway_Time && s.Runway_Time <= 5 && 0 <= s.Plane_Counter && s.Plane_Counter <= 3 && (s.ModeA != 0 || s.ModeD != 0 || s.Plane_Counter == 0) && (s.Runway_Time <= 0 || s.ModeA == 1 || s.ModeD == 1) && (s.Plane_Counter <= 0 || s.ModeA != 1 || s.W_D > 0) && (s.Plane_Counter <= 0 || s.ModeD != 1 || s.W_A > 0) && emp Ensure (__return.ModeA == 0 || __return.ModeA == 1) && (__return.ModeD == 0 || __return.ModeD == 1) && (__return.ModeA == 0 || __return.ModeD == 0) && __return.W_A >= 0 && __return.W_D >= 0 && 0 <= __return.Runway_Time && __return.Runway_Time <= 5 && 0 <= __return.Plane_Counter && __return.Plane_Counter <= 3 && (__return.ModeA != 0 || __return.ModeD != 0 || __return.Plane_Counter == 0) && (__return.Runway_Time <= 0 || __return.ModeA == 1 || __return.ModeD == 1) && (__return.Plane_Counter <= 0 || __return.ModeA != 1 || __return.W_D > 0) && (__return.Plane_Counter <= 0 || __return.ModeD != 1 || __return.W_A > 0) && __return.Plane_Counter == 0 && __return.ModeA == a0 && __return.ModeD == d0 && __return.W_A == wa0 && __return.W_D == wd0 && __return.Runway_Time == t0 && emp */
{
  struct State temp = s;
  temp.Plane_Counter = 0;
  return temp;
}
struct State increment_Runway_Time(struct State s)
/*@ With a0 d0 c0 Require s.ModeA == a0 && s.ModeD == d0 && s.Plane_Counter == c0 && (s.ModeA == 0 || s.ModeA == 1) && (s.ModeD == 0 || s.ModeD == 1) && (s.ModeA == 0 || s.ModeD == 0) && s.W_A >= 0 && s.W_D >= 0 && 0 <= s.Runway_Time && s.Runway_Time <= 5 && 0 <= s.Plane_Counter && s.Plane_Counter <= 3 && (s.ModeA != 0 || s.ModeD != 0 || s.Plane_Counter == 0) && (s.Runway_Time <= 0 || s.ModeA == 1 || s.ModeD == 1) && (s.Plane_Counter <= 0 || s.ModeA != 1 || s.W_D > 0) && (s.Plane_Counter <= 0 || s.ModeD != 1 || s.W_A > 0) && s.Runway_Time <= 4 && (s.ModeA == 1 || s.ModeD == 1) && emp Ensure (__return.ModeA == 0 || __return.ModeA == 1) && (__return.ModeD == 0 || __return.ModeD == 1) && (__return.ModeA == 0 || __return.ModeD == 0) && __return.W_A >= 0 && __return.W_D >= 0 && 0 <= __return.Runway_Time && __return.Runway_Time <= 5 && 0 <= __return.Plane_Counter && __return.Plane_Counter <= 3 && (__return.ModeA != 0 || __return.ModeD != 0 || __return.Plane_Counter == 0) && (__return.Runway_Time <= 0 || __return.ModeA == 1 || __return.ModeD == 1) && (__return.Plane_Counter <= 0 || __return.ModeA != 1 || __return.W_D > 0) && (__return.Plane_Counter <= 0 || __return.ModeD != 1 || __return.W_A > 0) && __return.ModeA == a0 && __return.ModeD == d0 && __return.Plane_Counter == c0 && emp */
{
  struct State temp = s;
  temp.Runway_Time = s.Runway_Time + 1;
  return temp;
}
struct State reset_Runway_Time(struct State s)
/*@ With a0 d0 wa0 wd0 c0 Require s.ModeA == a0 && s.ModeD == d0 && s.W_A == wa0 && s.W_D == wd0 && s.Plane_Counter == c0 && (s.ModeA == 0 || s.ModeA == 1) && (s.ModeD == 0 || s.ModeD == 1) && (s.ModeA == 0 || s.ModeD == 0) && s.W_A >= 0 && s.W_D >= 0 && 0 <= s.Runway_Time && s.Runway_Time <= 5 && 0 <= s.Plane_Counter && s.Plane_Counter <= 3 && (s.ModeA != 0 || s.ModeD != 0 || s.Plane_Counter == 0) && (s.Runway_Time <= 0 || s.ModeA == 1 || s.ModeD == 1) && (s.Plane_Counter <= 0 || s.ModeA != 1 || s.W_D > 0) && (s.Plane_Counter <= 0 || s.ModeD != 1 || s.W_A > 0) && emp Ensure (__return.ModeA == 0 || __return.ModeA == 1) && (__return.ModeD == 0 || __return.ModeD == 1) && (__return.ModeA == 0 || __return.ModeD == 0) && __return.W_A >= 0 && __return.W_D >= 0 && 0 <= __return.Runway_Time && __return.Runway_Time <= 5 && 0 <= __return.Plane_Counter && __return.Plane_Counter <= 3 && (__return.ModeA != 0 || __return.ModeD != 0 || __return.Plane_Counter == 0) && (__return.Runway_Time <= 0 || __return.ModeA == 1 || __return.ModeD == 1) && (__return.Plane_Counter <= 0 || __return.ModeA != 1 || __return.W_D > 0) && (__return.Plane_Counter <= 0 || __return.ModeD != 1 || __return.W_A > 0) && __return.Runway_Time == 0 && __return.ModeA == a0 && __return.ModeD == d0 && __return.W_A == wa0 && __return.W_D == wd0 && __return.Plane_Counter == c0 && emp */
{
  struct State temp = s;
  temp.Runway_Time = 0;
  return temp;
}
struct State arrive(struct State s)
/*@ With a0 d0 wd0 t0 c0 Require s.ModeA == a0 && s.ModeD == d0 && s.W_D == wd0 && s.Runway_Time == t0 && s.Plane_Counter == c0 && (s.ModeA == 0 || s.ModeA == 1) && (s.ModeD == 0 || s.ModeD == 1) && (s.ModeA == 0 || s.ModeD == 0) && s.W_A >= 0 && s.W_D >= 0 && 0 <= s.Runway_Time && s.Runway_Time <= 5 && 0 <= s.Plane_Counter && s.Plane_Counter <= 3 && (s.ModeA != 0 || s.ModeD != 0 || s.Plane_Counter == 0) && (s.Runway_Time <= 0 || s.ModeA == 1 || s.ModeD == 1) && (s.Plane_Counter <= 0 || s.ModeA != 1 || s.W_D > 0) && (s.Plane_Counter <= 0 || s.ModeD != 1 || s.W_A > 0) && s.ModeA == 1 && s.W_A >= 1 && s.Plane_Counter <= 2 && emp Ensure (__return.ModeA == 0 || __return.ModeA == 1) && (__return.ModeD == 0 || __return.ModeD == 1) && (__return.ModeA == 0 || __return.ModeD == 0) && __return.W_A >= 0 && __return.W_D >= 0 && 0 <= __return.Runway_Time && __return.Runway_Time <= 5 && 0 <= __return.Plane_Counter && __return.Plane_Counter <= 3 && (__return.ModeA != 0 || __return.ModeD != 0 || __return.Plane_Counter == 0) && (__return.Runway_Time <= 0 || __return.ModeA == 1 || __return.ModeD == 1) && (__return.Plane_Counter <= 0 || __return.ModeA != 1 || __return.W_D > 0) && (__return.Plane_Counter <= 0 || __return.ModeD != 1 || __return.W_A > 0) && __return.ModeA == a0 && __return.ModeD == d0 && __return.W_D == wd0 && __return.Runway_Time == t0 && (wd0 != 0 || __return.Plane_Counter == c0) && (wd0 <= 0 || __return.Plane_Counter == c0+1) && emp */
{
  struct State temp = s;
  temp.W_A = s.W_A - 1;
  if (s.W_D > 0) {
    temp = increment_Plane_Counter(temp);
  }
  return temp;
}
struct State depart(struct State s)
/*@ With a0 d0 wa0 t0 Require s.ModeA == a0 && s.ModeD == d0 && s.W_A == wa0 && s.Runway_Time == t0 && (s.ModeA == 0 || s.ModeA == 1) && (s.ModeD == 0 || s.ModeD == 1) && (s.ModeA == 0 || s.ModeD == 0) && s.W_A >= 0 && s.W_D >= 0 && 0 <= s.Runway_Time && s.Runway_Time <= 5 && 0 <= s.Plane_Counter && s.Plane_Counter <= 3 && (s.ModeA != 0 || s.ModeD != 0 || s.Plane_Counter == 0) && (s.Runway_Time <= 0 || s.ModeA == 1 || s.ModeD == 1) && (s.Plane_Counter <= 0 || s.ModeA != 1 || s.W_D > 0) && (s.Plane_Counter <= 0 || s.ModeD != 1 || s.W_A > 0) && s.ModeD == 1 && s.W_D >= 1 && s.Plane_Counter <= 2 && emp Ensure (__return.ModeA == 0 || __return.ModeA == 1) && (__return.ModeD == 0 || __return.ModeD == 1) && (__return.ModeA == 0 || __return.ModeD == 0) && __return.W_A >= 0 && __return.W_D >= 0 && 0 <= __return.Runway_Time && __return.Runway_Time <= 5 && 0 <= __return.Plane_Counter && __return.Plane_Counter <= 3 && (__return.ModeA != 0 || __return.ModeD != 0 || __return.Plane_Counter == 0) && (__return.Runway_Time <= 0 || __return.ModeA == 1 || __return.ModeD == 1) && (__return.Plane_Counter <= 0 || __return.ModeA != 1 || __return.W_D > 0) && (__return.Plane_Counter <= 0 || __return.ModeD != 1 || __return.W_A > 0) && __return.ModeA == a0 && __return.ModeD == d0 && __return.W_A == wa0 && __return.Runway_Time == t0 && emp */
{
  struct State temp = s;
  temp.W_D = s.W_D - 1;
  if (s.W_A > 0) {
    temp = increment_Plane_Counter(temp);
  }
  return temp;
}
struct State switch_modes(struct State s)
/*@ With a0 d0 wa0 wd0 t0 c0 Require s.ModeA == a0 && s.ModeD == d0 && s.W_A == wa0 && s.W_D == wd0 && s.Runway_Time == t0 && s.Plane_Counter == c0 && (s.ModeA == 0 || s.ModeA == 1) && (s.ModeD == 0 || s.ModeD == 1) && (s.ModeA == 0 || s.ModeD == 0) && s.W_A >= 0 && s.W_D >= 0 && 0 <= s.Runway_Time && s.Runway_Time <= 5 && 0 <= s.Plane_Counter && s.Plane_Counter <= 3 && (s.ModeA != 0 || s.ModeD != 0 || s.Plane_Counter == 0) && (s.Runway_Time <= 0 || s.ModeA == 1 || s.ModeD == 1) && (s.Plane_Counter <= 0 || s.ModeA != 1 || s.W_D > 0) && (s.Plane_Counter <= 0 || s.ModeD != 1 || s.W_A > 0) && (s.ModeA == 1 || s.ModeD == 1) && s.Plane_Counter == 0 && emp Ensure (__return.ModeA == 0 || __return.ModeA == 1) && (__return.ModeD == 0 || __return.ModeD == 1) && (__return.ModeA == 0 || __return.ModeD == 0) && __return.W_A >= 0 && __return.W_D >= 0 && 0 <= __return.Runway_Time && __return.Runway_Time <= 5 && 0 <= __return.Plane_Counter && __return.Plane_Counter <= 3 && (__return.ModeA != 0 || __return.ModeD != 0 || __return.Plane_Counter == 0) && (__return.Runway_Time <= 0 || __return.ModeA == 1 || __return.ModeD == 1) && (__return.Plane_Counter <= 0 || __return.ModeA != 1 || __return.W_D > 0) && (__return.Plane_Counter <= 0 || __return.ModeD != 1 || __return.W_A > 0) && (__return.ModeA == 1 || __return.ModeD == 1) && __return.ModeA == d0 && __return.ModeD == a0 && __return.W_A == wa0 && __return.W_D == wd0 && __return.Runway_Time == t0 && __return.Plane_Counter == c0 && emp */
{
  struct State temp = s;
  if (s.ModeA == INACTIVE) {
    temp.ModeA = ACTIVE;
  } else {
    temp.ModeA = INACTIVE;
  }
  if (s.ModeD == INACTIVE) {
    temp.ModeD = ACTIVE;
  } else {
    temp.ModeD = INACTIVE;
  }
  return temp;
}
struct State tick(struct State s)
/*@ With wa0 wd0 t0 Require s.ModeA == 0 && s.ModeD == 0 && s.W_A == 0 && s.W_D == 0 && s.Runway_Time == 0 && s.Plane_Counter == 0 && s.W_A == wa0 && s.W_D == wd0 && s.Runway_Time == t0 && (s.ModeA == 0 || s.ModeA == 1) && (s.ModeD == 0 || s.ModeD == 1) && (s.ModeA == 0 || s.ModeD == 0) && s.W_A >= 0 && s.W_D >= 0 && 0 <= s.Runway_Time && s.Runway_Time <= 5 && 0 <= s.Plane_Counter && s.Plane_Counter <= 3 && (s.ModeA != 0 || s.ModeD != 0 || s.Plane_Counter == 0) && (s.Runway_Time <= 0 || s.ModeA == 1 || s.ModeD == 1) && (s.Plane_Counter <= 0 || s.ModeA != 1 || s.W_D > 0) && (s.Plane_Counter <= 0 || s.ModeD != 1 || s.W_A > 0) && s.Plane_Counter < 2147483647 && s.W_A < 2147483647 && s.W_D < 2147483647 && emp Ensure (__return.ModeA == 0 || __return.ModeA == 1) && (__return.ModeD == 0 || __return.ModeD == 1) && (__return.ModeA == 0 || __return.ModeD == 0) && __return.W_A >= 0 && __return.W_D >= 0 && 0 <= __return.Runway_Time && __return.Runway_Time <= 5 && 0 <= __return.Plane_Counter && __return.Plane_Counter <= 3 && (__return.ModeA != 0 || __return.ModeD != 0 || __return.Plane_Counter == 0) && (__return.Runway_Time <= 0 || __return.ModeA == 1 || __return.ModeD == 1) && (__return.Plane_Counter <= 0 || __return.ModeA != 1 || __return.W_D > 0) && (__return.Plane_Counter <= 0 || __return.ModeD != 1 || __return.W_A > 0) && (wa0 <= 0 || wd0 != 0 || t0 != 0 || __return.ModeA == 1) && (wd0 <= 0 || wa0 != 0 || t0 != 0 || __return.ModeD == 1) && emp */
{
    if (s.Runway_Time > 0)
    {
      if (s.Runway_Time == 5)
      {
        s = reset_Runway_Time(s);
      } else {
        s = increment_Runway_Time(s);
      }
      return s;
    }
    else if (s.ModeA == ACTIVE && s.W_A > 0 && s.Plane_Counter < 3) {
      s = arrive(s);
      s = increment_Runway_Time(s);
      return s;
    }
    else if (s.ModeD == ACTIVE && s.W_D > 0 && s.Plane_Counter < 3) {
      s = depart(s);
      s = increment_Runway_Time(s);
      return s;
    }
    else {
      if (s.ModeA == ACTIVE) {
        s = reset_Plane_Counter(s);
        s = switch_modes(s);
        if (s.W_D > 0) {
          s = depart(s);
          s = increment_Runway_Time(s);
        }
        return s;
      }
      else if (s.ModeD == ACTIVE) {
        s = reset_Plane_Counter(s);
        s = switch_modes(s);
        if (s.W_A > 0) {
          s = arrive(s);
          s = increment_Runway_Time(s);
        }
        return s;
      }
      else {
        if (s.W_A > 0) {
          s.ModeA = ACTIVE;
          s = arrive(s);
          s = increment_Runway_Time(s);
          return s;
        } else if (s.W_D > 0) {
          s.ModeD = ACTIVE;
          s = depart(s);
          s = increment_Runway_Time(s);
          return s;
        } else {
          s.ModeA = ACTIVE;
          return s;
        }
      }
    }
}
