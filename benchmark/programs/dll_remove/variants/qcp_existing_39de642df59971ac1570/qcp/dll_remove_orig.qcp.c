#include "verification_stdlib.h"
#include "dll_def.h"
struct node_and_int *remove(struct node *n)
/*@ With h p q (ll: list Z) (lr: list Z) Require (n != 0 && data_at(&n->data,int,h) * data_at(&n->prev,struct node*,p) * data_at(&n->next,struct node*,q) * DLLLeft(p,n,ll) * DLLRight(q,n,lr)) Ensure __return != 0 &&
  (exists t v,
    data_at(&__return->node,struct node*,t) *
    data_at(&__return->data,int,h) *
    ((p == 0 && q == 0 && t == 0 && emp) ||
     (q != 0 && t != 0 && Dll(t,ll,v,dll_tail(lr))) ||
     (q == 0 && p != 0 && t != 0 && Dll(t,dll_tail(ll),v,lr)))) */
{
    struct node *temp = 0;
    if (n->prev != 0) {
        n->prev->next = n->next;
        temp = n->prev;
    }
    if (n->next != 0) {
        n->next->prev = n->prev;
        temp = n->next;
    }
    struct node_and_int *pair = malloc_node_and_int();
    pair->node = temp;
    pair->data = n->data;
    free_node(n);
    return pair;
}
