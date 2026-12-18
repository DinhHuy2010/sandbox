# from itertools import count

# from more_itertools import ilen


# def collatz(n):
#     if n <= 0:
#         raise ValueError("Input must be a positive integer.")
#     while n > 1:
#         yield n
#         if n % 2 == 0:
#             n //= 2
#         else:
#             n = 3 * n + 1
#     yield 1


# largest_length = 0
# for i in count(1):
#     length = ilen(collatz(i))
#     if length > largest_length:
#         largest_length = length
#         print(f"New longest Collatz sequence found for {i} with length {length}.")

from functools import cache
from itertools import count


@cache
def collatz_length(n: int) -> int:
    if n == 1:
        return 1

    return 1 + collatz_length(3 * n + 1 if n & 1 else n // 2)


record = 0

for n in count(1):
    length = collatz_length(n)

    if length > record:
        record = length
        print(f"New record: {n:,}, length={length}")
