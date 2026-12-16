"""Give real observations the early shape steps and final refinements."""


def condition_order(poses, steps):
    real = [i for i, p in enumerate(poses) if p["origin"] != "generated"]
    inferred = [i for i, p in enumerate(poses) if p["origin"] == "generated"]
    if not real or not inferred:
        return list(range(len(poses)))
    if steps < 2 * len(poses):
        raise ValueError("Too few steps to preserve primary views")
    # Each inferred camera participates once. The remaining steps cycle through photos.
    start = max(len(real), steps // 3)
    indices = {start + j * (steps - start - 1) // len(inferred): i for j, i in enumerate(inferred)}
    order = []
    k = 0
    for t in range(steps):
        if t in indices:
            order.append(indices[t])
        else:
            order.append(real[k % len(real)])
            k += 1
    return order
