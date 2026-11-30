#include "verification_stdlib.h"
#include "queue_guarded_def.h"
/*@ include strategies "/home/yangfp/teSpec/arxiv/benchmark-support/selection/qcp-migration/simple/advanced/queue-guarded/queue_guarded.strategies" */


struct int_queue *mallocIntQueue()
/*@ Require emp Ensure __return != 0 &&
    undef_data_at(&(__return->front),struct int_queueCell *) *
    undef_data_at(&(__return->back),struct int_queueCell *) */;
struct int_queueCell *mallocIntQueueCell()
/*@ Require emp Ensure __return != 0 &&
    undef_data_at(&(__return->first),int) *
    undef_data_at(&(__return->next),struct int_queueCell *) */;
void freeIntQueueCell(struct int_queueCell *p)
/*@ Require undef_data_at(&(p->first),int) *
            undef_data_at(&(p->next),struct int_queueCell *) Ensure emp */;
void push_induction(struct int_queueCell* front, struct int_queueCell* p)
/*@ tespec_heap_2 With x n (l: list Z) Require front == 8192 && p == 12288 && l == cons(2,cons(-1,(nil: list Z))) && p != 0 && front != n && n != 0 && data_at(field_addr(8192,int_queueCell,first),int,2) * data_at(field_addr(8192,int_queueCell,next),struct int_queueCell*,8448) * data_at(field_addr(8448,int_queueCell,first),int,-1) * data_at(field_addr(8448,int_queueCell,next),struct int_queueCell*,12288) * data_at(&p->first,int,x) * data_at(&p->next,struct int_queueCell*,n) Ensure CNQueueAux(front,n,app(l,cons(x,nil))) */
/*@ tespec_heap_3 With x n (l: list Z) Require front == 8192 && p == 12288 && l == cons(2147483647,cons(0,cons(-2147483648,(nil: list Z)))) && p != 0 && front != n && n != 0 && data_at(field_addr(8192,int_queueCell,first),int,2147483647) * data_at(field_addr(8192,int_queueCell,next),struct int_queueCell*,8448) * data_at(field_addr(8448,int_queueCell,first),int,0) * data_at(field_addr(8448,int_queueCell,next),struct int_queueCell*,8704) * data_at(field_addr(8704,int_queueCell,first),int,-2147483648) * data_at(field_addr(8704,int_queueCell,next),struct int_queueCell*,12288) * data_at(&p->first,int,x) * data_at(&p->next,struct int_queueCell*,n) Ensure CNQueueAux(front,n,app(l,cons(x,nil))) */
/*@ With x n (l: list Z) Require p != 0 && front != n && n != 0 && CNQueueAux(front,p,l) * data_at(&p->first,int,x) * data_at(&p->next,struct int_queueCell*,n) Ensure CNQueueAux(front,n,app(l,cons(x,nil))) */
{
    if (front == p) {
        return;
    } else {
        push_induction(front->next, p);
        return;
    }
}

struct int_queue* IntQueue_empty()
/*@ Require emp Ensure (
  (data_at(field_addr(__return,int_queue,front),struct int_queueCell *,0) *
   data_at(field_addr(__return,int_queue,back),struct int_queueCell *,0) && (nil) == (nil: list Z)) ||
  (exists f b last (pre: list Z),
   f != 0 && b != 0 && (nil) == app(pre,cons(last,nil)) &&
   data_at(field_addr(__return,int_queue,front),struct int_queueCell *,f) *
   data_at(field_addr(__return,int_queue,back),struct int_queueCell *,b) *
   CNQueueAux(f,b,pre) * data_at(field_addr(b,int_queueCell,first),int,last) *
   data_at(field_addr(b,int_queueCell,next),struct int_queueCell *,0))) */
{
  struct int_queue *p = mallocIntQueue();
  p->front = 0;
  p->back = 0;
  return p;
}

int IntQueue_pop (struct int_queue *q)
/*@ With x0 (l: list Z) Require (
  (exists h, l == (nil: list Z) && h != 0 &&
   data_at(&(q->front),struct int_queueCell *,h) * data_at(&(q->back),struct int_queueCell *,h) *
   data_at(field_addr(h,int_queueCell,first),int,x0) * data_at(field_addr(h,int_queueCell,next),struct int_queueCell *,0)) ||
  (exists h t b last (pre: list Z), h != 0 && t != 0 && b != 0 && l == app(pre,cons(last,nil)) &&
   data_at(&(q->front),struct int_queueCell *,h) * data_at(&(q->back),struct int_queueCell *,b) *
   data_at(field_addr(h,int_queueCell,first),int,x0) * data_at(field_addr(h,int_queueCell,next),struct int_queueCell *,t) *
   CNQueueAux(t,b,pre) * data_at(field_addr(b,int_queueCell,first),int,last) *
   data_at(field_addr(b,int_queueCell,next),struct int_queueCell *,0))) Ensure __return == x0 && (
  (data_at(field_addr(q,int_queue,front),struct int_queueCell *,0) *
   data_at(field_addr(q,int_queue,back),struct int_queueCell *,0) && (l) == (nil: list Z)) ||
  (exists f b last (pre: list Z),
   f != 0 && b != 0 && (l) == app(pre,cons(last,nil)) &&
   data_at(field_addr(q,int_queue,front),struct int_queueCell *,f) *
   data_at(field_addr(q,int_queue,back),struct int_queueCell *,b) *
   CNQueueAux(f,b,pre) * data_at(field_addr(b,int_queueCell,first),int,last) *
   data_at(field_addr(b,int_queueCell,next),struct int_queueCell *,0))) */
{
  struct int_queueCell* h = q->front;
  int x = h->first;
  q->front = h->next;
  freeIntQueueCell(h);
  if (!q->front) q->back = 0;
  return x;
}

void IntQueue_push_induction (int x, struct int_queue *q)
/*@ With x0 (l: list Z) Require x == x0 && (
  (data_at(field_addr(q,int_queue,front),struct int_queueCell *,0) *
   data_at(field_addr(q,int_queue,back),struct int_queueCell *,0) && (l) == (nil: list Z)) ||
  (exists f b last (pre: list Z),
   f != 0 && b != 0 && (l) == app(pre,cons(last,nil)) &&
   data_at(field_addr(q,int_queue,front),struct int_queueCell *,f) *
   data_at(field_addr(q,int_queue,back),struct int_queueCell *,b) *
   CNQueueAux(f,b,pre) * data_at(field_addr(b,int_queueCell,first),int,last) *
   data_at(field_addr(b,int_queueCell,next),struct int_queueCell *,0))) Ensure (
  (data_at(field_addr(q,int_queue,front),struct int_queueCell *,0) *
   data_at(field_addr(q,int_queue,back),struct int_queueCell *,0) && (app(l,cons(x0,nil))) == (nil: list Z)) ||
  (exists f b last (pre: list Z),
   f != 0 && b != 0 && (app(l,cons(x0,nil))) == app(pre,cons(last,nil)) &&
   data_at(field_addr(q,int_queue,front),struct int_queueCell *,f) *
   data_at(field_addr(q,int_queue,back),struct int_queueCell *,b) *
   CNQueueAux(f,b,pre) * data_at(field_addr(b,int_queueCell,first),int,last) *
   data_at(field_addr(b,int_queueCell,next),struct int_queueCell *,0))) */
{
  struct int_queueCell *c = mallocIntQueueCell();
  c->first = x;
  c->next = 0;
  if (q->back == 0) {
    q->front = c;
    q->back = c;
    return;
  } else {
    struct int_queueCell *oldback = q->back;
    q->back->next = c;
    q->back = c;
    push_induction(q->front, oldback);
    return;
  }
}
