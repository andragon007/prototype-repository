public class Test {
    public static int divide(int a, int b) {
        // Bug: no check for division by zero
        return a / b;
    }

    public static void main(String[] args) {
        System.out.println(divide(10, 0));
    }
}
