def get_average(numbers):
    # Bug: This will crash if the list is empty (ZeroDivisionError)
    return sum(numbers) / len(numbers)


# Test case that will trigger the bug
print(get_average([]))
