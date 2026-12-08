"""0/1 Knapsack Blitz: fastest exact solver.

Reads one batch of knapsack cases from /input/<id>.in and writes the
maximum total value of each case, one per line, to /output/<id>.out.

Every case is guaranteed to meet at least one of four bounds (n counts
the usable items, weight at most W, value above zero):

  (1) n * W <= 2,000,000          -> DP over capacities
  (2) n * total value <= 2,000,000 -> DP over values
  (3) n <= 30                     -> meet in the middle
  (4) total usable weight <= W    -> every usable item fits, sum values

The solver filters each case once (dropping items heavier than W and
items of value zero, which can never help), checks the all-fit bound,
then picks the cheapest valid method case by case.  The capacity and
value DPs use a C-speed vectorised update (map/max/min over slices)
for large tables and a tight reverse loop for small ones; when many
items share a small capacity, items of equal weight are pruned to the
best floor(W / weight) of them before the DP runs.  Meet in the middle
generates both halves by doubling, Pareto-prunes the left half, and
binary-searches it for every right subset.  Everything is deterministic:
the same input always yields the same bytes.
"""

import os
from bisect import bisect_right
from itertools import islice, repeat
from operator import add

INF = 10 ** 18
# Below this table size a plain reverse loop beats the map/slice update
# (measured crossover near 300: the loop wins up to W = 192, the
# vectorised update wins from W = 650, they tie around 320).
SMALL_TABLE = 320
# Cost of one meet-in-the-middle half-subset, in DP-cell units, used to
# compare the methods (measured: 2**15 subsets take about as long as
# ~800k DP cells on this machine).
MITM_UNIT = 24


def dp_capacity(items, W):
    """Max value with total weight at most W; items are (weight, value)."""
    if W <= SMALL_TABLE:
        dp = [0] * (W + 1)
        for w, v in items:
            for c in range(W, w - 1, -1):
                nv = dp[c - w] + v
                if nv > dp[c]:
                    dp[c] = nv
        return dp[W]
    dp = [0] * (W + 1)
    for w, v in items:
        dp[w:] = list(map(max, dp[w:], map(add, dp[:W + 1 - w], repeat(v))))
    return dp[W]


def dp_value(items, W, total_value):
    """Max value with total weight at most W; dp[x] = min weight for value x."""
    V = total_value
    dp = [INF] * (V + 1)
    dp[0] = 0
    if V <= SMALL_TABLE:
        for w, v in items:
            for val in range(V, v - 1, -1):
                nw = dp[val - v] + w
                if nw < dp[val]:
                    dp[val] = nw
    else:
        for w, v in items:
            dp[v:] = list(map(min, dp[v:], map(add, dp[:V + 1 - v], repeat(w))))
    for val in range(V, -1, -1):
        if dp[val] <= W:
            return val
    return 0


def meet_in_the_middle(items, W):
    """Exact solver for small n: split, prune, binary-search the halves."""
    half = len(items) // 2
    left = [(0, 0)]
    for w, v in items[:half]:
        left += [(ww + w, vv + v) for ww, vv in left if ww + w <= W]
    left.sort()
    keep_w = []
    keep_v = []
    best = -1
    for w, v in left:
        if v > best:
            best = v
            keep_w.append(w)
            keep_v.append(v)
    right = [(0, 0)]
    for w, v in items[half:]:
        right += [(ww + w, vv + v) for ww, vv in right if ww + w <= W]
    ans = 0
    for w, v in right:
        i = bisect_right(keep_w, W - w) - 1
        if i >= 0:
            tot = v + keep_v[i]
            if tot > ans:
                ans = tot
    return ans


def dp_frontier(items, W):
    """Pareto-frontier DP; only a safety net if no bound applies."""
    front = [(0, 0)]
    for w, v in items:
        cand = [(ww + w, vv + v) for ww, vv in front if ww + w <= W]
        merged = front + cand
        merged.sort(key=lambda p: (p[0], -p[1]))
        new = []
        best = -1
        for ww, vv in merged:
            if vv > best:
                best = vv
                new.append((ww, vv))
        front = new
    return front[-1][1] if front else 0


def group_by_weight(items, W):
    """Keep, per weight, only the best floor(W / weight) items.

    At most floor(W / w) items of weight w can ever be taken together,
    so lower-valued duplicates of the same weight can never be used.
    Returns the kept items and their total value.
    """
    groups = {}
    for w, v in items:
        g = groups.get(w)
        if g is None:
            groups[w] = [v]
        else:
            g.append(v)
    kept = []
    sum_v = 0
    for w, vals in groups.items():
        vals.sort(reverse=True)
        k = W // w
        if k < len(vals):
            vals = vals[:k]
        sum_v += sum(vals)
        kept.extend((w, v) for v in vals)
    return kept, sum_v


def solve_case(items, W, sum_w, sum_v):
    """items: usable (weight, value) pairs with value > 0; exact answer."""
    n = len(items)
    if n == 0:
        return 0
    if sum_w <= W:
        return sum_v
    if n > W:
        items, sum_v = group_by_weight(items, W)
        n = len(items)
    cap_cost = n * W if n * W <= 2000000 else None
    val_cost = n * sum_v if n * sum_v <= 2000000 else None
    mitm_cost = (1 << (n // 2)) * MITM_UNIT if n <= 30 else None
    best = None
    method = None
    if cap_cost is not None:
        best, method = cap_cost, 0
    if val_cost is not None and (best is None or val_cost < best):
        best, method = val_cost, 1
    if mitm_cost is not None and (best is None or mitm_cost < best):
        best, method = mitm_cost, 2
    if method == 0:
        return dp_capacity(items, W)
    if method == 1:
        return dp_value(items, W, sum_v)
    if method == 2:
        return meet_in_the_middle(items, W)
    # No bound applies (the rules say this never happens): fall back to
    # the cheapest table that still fits in memory, then meet in the
    # middle, then the Pareto frontier.
    if W <= 2000000:
        return dp_capacity(items, W)
    if sum_v <= 2000000:
        return dp_value(items, W, sum_v)
    if n <= 34:
        return meet_in_the_middle(items, W)
    return dp_frontier(items, W)


def solve_all(nums):
    """Parse the flat int list and solve every case, in order.

    A single iterator walks the numbers once; each case's items are
    read as consecutive (weight, value) pairs with zip(it, it).
    """
    it = iter(nums)
    total = next(it)
    out = []
    for _ in range(total):
        n_in = next(it)
        W = next(it)
        usable = []
        sum_w = 0
        sum_v = 0
        for w, v in islice(zip(it, it), n_in):
            if w <= W and v > 0:
                usable.append((w, v))
                sum_w += w
                sum_v += v
        out.append(str(solve_case(usable, W, sum_w, sum_v)))
    return out


def main():
    names = sorted(os.listdir("/input"))
    in_name = next(n for n in names if n.endswith(".in"))
    with open(os.path.join("/input", in_name), "rb") as f:
        data = f.read()
    answers = solve_all(list(map(int, data.split())))
    os.makedirs("/output", exist_ok=True)
    out_name = in_name[:-3] + ".out"
    with open(os.path.join("/output", out_name), "wb") as f:
        f.write("\n".join(answers).encode())
        f.write(b"\n")


if __name__ == "__main__":
    main()
