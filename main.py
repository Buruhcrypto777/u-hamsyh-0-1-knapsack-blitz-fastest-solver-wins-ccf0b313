"""Exact 0/1 knapsack solver, pure standard library.

Reads one batch of cases from /input/<id>.in (the only file in /input)
and writes one optimal total value per case to /output/<id>.out.

Per case the solver picks the cheapest exact method for the bound that
case meets: everything fits, a DP over capacities, a DP over values,
meet-in-the-middle for few items, or a Pareto-frontier sweep as a
fallback.  Only the standard library is used and nothing is read from
outside /input.
"""

import os
from bisect import bisect_right

INPUT_DIR = os.environ.get("INPUT_DIR", "/input")
OUTPUT_DIR = os.environ.get("OUTPUT_DIR", "/output")


def solve_cap(items, W):
    """Best value by capacity: dp[c] = best value with weight <= c.

    One list comprehension per item does the whole capacity sweep in
    C-speed loop code: dp[w + j] = max(dp[w + j], dp[j] + v).
    """
    dp = [0] * (W + 1)
    for w, v in items:
        shifted = [x + v for x in dp[:W + 1 - w]]
        dp[w:] = [a if a >= b else b for a, b in zip(dp[w:], shifted)]
    return dp[W]


def solve_val(items, W, total_value):
    """Best value by value: dp[x] = least weight reaching value x.

    One list comprehension per item: dp[v + j] =
    min(dp[v + j], dp[j] + w).  The answer is the largest value whose
    least weight still fits.
    """
    INF = 1 << 62
    dp = [INF] * (total_value + 1)
    dp[0] = 0
    for w, v in items:
        shifted = [x + w for x in dp[:total_value + 1 - v]]
        dp[v:] = [a if a <= b else b for a, b in zip(dp[v:], shifted)]
    fits = [wt <= W for wt in dp]
    return len(fits) - 1 - fits[::-1].index(True)


def _pruned_subsets(part, W):
    """All subset (weight, value) pairs of part that fit, pruned so no
    pair is beaten by a lighter pair with at least as much value."""
    sums = [(0, 0)]
    for w, v in part:
        sums += [(sw + w, sv + v) for sw, sv in sums if sw + w <= W]
    sums.sort()
    out = []
    best = -1
    for sw, sv in sums:
        if sv > best:
            out.append((sw, sv))
            best = sv
    return out


def solve_mitm(items, W):
    """Meet in the middle: split the items, enumerate each half's
    subsets, prune, then combine with a binary search per pair."""
    half = len(items) // 2
    left = _pruned_subsets(items[:half], W)
    right = _pruned_subsets(items[half:], W)
    r_weights = [w for w, _ in right]
    r_values = [v for _, v in right]
    ans = 0
    for lw, lv in left:
        j = bisect_right(r_weights, W - lw) - 1
        if j >= 0:
            total = lv + r_values[j]
            if total > ans:
                ans = total
    return ans


def solve_frontier(items, W, limit=4000):
    """Pareto frontier: keep the (weight, value) pairs no other pair
    beats, sweeping one item at a time.  The frontier stays small
    whenever few distinct weights can be best, which makes this fast
    when both DP tables would be huge.  Returns None if the frontier
    grows past limit, so the caller can switch to a DP instead."""
    front = [(0, 0)]
    for w, v in items:
        cand = [(fw + w, fv + v) for fw, fv in front if fw + w <= W]
        if not cand:
            continue
        merged = front + cand
        merged.sort()
        out = []
        best = -1
        for fw, fv in merged:
            if fv > best:
                out.append((fw, fv))
                best = fv
        front = out
        if len(front) > limit:
            return None
    return front[-1][1]


def solve_case(items, W, total_weight, total_value):
    """Pick the cheapest exact method for this case and run it.

    The frontier sweep is fastest on typical data, so it runs first
    with a size cap; when the frontier explodes, the case falls back
    to whichever DP its bound makes cheap, or to meet-in-the-middle
    for few items.  Every case meets at least one bound, so a fallback
    always exists; the uncapped frontier is the last resort."""
    n = len(items)
    if n == 0:
        return 0
    if total_weight <= W:
        return total_value
    cap_ok = n * W <= 2_000_000
    val_ok = n * total_value <= 2_000_000
    ans = solve_frontier(items, W)
    if ans is not None:
        return ans
    if cap_ok and (not val_ok or n * W <= n * total_value):
        return solve_cap(items, W)
    if val_ok:
        return solve_val(items, W, total_value)
    if n <= 30:
        return solve_mitm(items, W)
    return solve_frontier(items, W, limit=1 << 30)


def main():
    names = sorted(nm for nm in os.listdir(INPUT_DIR) if nm.endswith(".in"))
    in_name = names[0]
    with open(os.path.join(INPUT_DIR, in_name), "rb") as f:
        nums = list(map(int, f.read().split()))

    answers = []
    i = 1
    for _ in range(nums[0]):
        n = nums[i]
        W = nums[i + 1]
        i += 2
        items = []
        total_weight = 0
        total_value = 0
        for _ in range(n):
            w = nums[i]
            v = nums[i + 1]
            i += 2
            if w <= W and v:
                items.append((w, v))
                total_weight += w
                total_value += v
        answers.append(str(solve_case(items, W, total_weight, total_value)))

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_name = in_name[:-3] + ".out"
    with open(os.path.join(OUTPUT_DIR, out_name), "w") as f:
        f.write("\n".join(answers))
        f.write("\n")


if __name__ == "__main__":
    main()
