import math
import random
from typing import NamedTuple

UNITS = ("B", "KiB", "MiB", "GiB", "TiB", "PiB", "EiB", "ZiB", "YiB")


def bytes2human(n: float) -> str:
    i = 0
    while n >= 1024 and i < len(UNITS) - 1:
        n /= 1024
        i += 1
    return f"{n:.1f}{UNITS[i]}" if i else f"{int(n)}B"


class Archive(NamedTuple):
    name: str
    size: int
    objects: int


# Distribution parameters: (mean, stddev)
OBJ_SIZE = (30 * 1024, 10 * 1024)  # bytes per object
OBJS_PER_FILE = (1000, 500)  # scaled down to something plausible
FILES_PER_ARCHIVE = (5000, 1500)
TAR_BLOCK = 512
COMPRESSION_LEVEL = 22  # higher is better, 0 is no compression
N_ARCHIVES = 50000

def lognormal_count(rng: random.Random, mean: float, sd: float) -> int:
    """Positive integer draw with the given mean and stddev (lognormal)."""
    s2 = math.log1p((sd / mean) ** 2)
    return max(1, round(rng.lognormvariate(math.log(mean) - s2 / 2, math.sqrt(s2))))

def sum_of_n(rng: random.Random, n: int, mean: float, sd: float) -> int:
    """Approximate sum of n iid draws via CLT: one draw instead of n."""
    return max(0, round(rng.gauss(n * mean, math.sqrt(n) * sd)))


def simulate(seed: int = 0) -> list[Archive]:
    rng = random.Random(seed)
    archives = []
    for i in range(N_ARCHIVES):
        n_files = max(1, lognormal_count(rng, *FILES_PER_ARCHIVE))
        n_objects = sum_of_n(rng, n_files, *OBJS_PER_FILE)
        payload = sum_of_n(rng, n_objects, *OBJ_SIZE)
        # header per member + avg half-block padding per member + 2 end blocks
        tar_overhead = n_objects * (TAR_BLOCK + TAR_BLOCK // 2) + 2 * TAR_BLOCK
        size = int(payload + tar_overhead)
        if COMPRESSION_LEVEL > 0:
            size = int(size * (1 - COMPRESSION_LEVEL / 23))
        archives.append(Archive(f"part-{i:05d}.tar.zst", size, n_objects))
    return archives


if __name__ == "__main__":
    seed = 0
    print(f"Simulating {N_ARCHIVES} archives with seed {seed}...")
    print("--- params ---")
    print(f"object size: {bytes2human(OBJ_SIZE[0])} ± {bytes2human(OBJ_SIZE[1])}")
    print(f"objects per file: {OBJS_PER_FILE[0]} ± {OBJS_PER_FILE[1]}")
    print(f"files per archive: {FILES_PER_ARCHIVE[0]} ± {FILES_PER_ARCHIVE[1]}")
    print(f"tar block size: {TAR_BLOCK} bytes")
    print(f"compression level: {COMPRESSION_LEVEL}")
    archives = simulate(seed)
    total = sum(a.size for a in archives)
    sizes = sorted(a.size for a in archives)
    print("--- results ---")
    print(
        f"{len(archives)} archives, {bytes2human(total)}, "
        f"{sum(a.objects for a in archives):.3e} objects"
    )
    print(
        f"min {bytes2human(sizes[0])}  median {bytes2human(sizes[len(sizes) // 2])}  "
        f"max {bytes2human(sizes[-1])}"
    )
