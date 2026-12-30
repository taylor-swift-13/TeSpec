int *client(int x);

int main(void) {
    int *pair = client(9);
    return pair[0] + pair[1];
}
