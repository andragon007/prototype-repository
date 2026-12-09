#include <iostream>

int divide(int a, int b) {
    // Bug: no check for division by zero
    return a / b;
}

int main() {
    std::cout << divide(10, 0) << std::endl;
    return 0;
}
