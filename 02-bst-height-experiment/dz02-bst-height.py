#!/usr/bin/env python3
"""ДЗ 2. Сравнение обычных BST на случайном и возрастающем потоках вставок."""

from __future__ import annotations

import argparse
import importlib.util
import math
import random
import statistics
import time
from pathlib import Path
from typing import NamedTuple


def load_lab05():
    path = Path(__file__).with_name("lab05-bst.py")
    spec = importlib.util.spec_from_file_location("lab05_bst", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Не удалось загрузить реализацию BST из файла {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lab05 = load_lab05()
BST = lab05.BST
Node = lab05.Node

SIZES = (100, 300, 1_000, 3_000, 10_000)
REPEATS = 5
QUERY_COUNT = 1_000


class DepthStats(NamedTuple):
    height: int
    count: int
    total_depth: int

    @property
    def average_depth(self) -> float:
        return self.total_depth / self.count if self.count else 0.0


class Result(NamedTuple):
    n: int
    shuffled: DepthStats
    ordered: DepthStats
    shuffled_search_ms: float
    ordered_search_ms: float


def build_bst(keys: list[int]) -> BST:
    tree = BST()
    for key in keys:
        tree.insert(key)
    return tree


def depth_stats(root: Node | None) -> DepthStats:
    height = -1
    count = total_depth = 0
    stack = [(root, 0)] if root is not None else []
    while stack:
        node, depth = stack.pop()
        height = max(height, depth)
        count += 1
        total_depth += depth
        if node.right is not None:
            stack.append((node.right, depth + 1))
        if node.left is not None:
            stack.append((node.left, depth + 1))
    return DepthStats(height, count, total_depth)


def inorder_keys(root: Node | None) -> list[int]:
    keys: list[int] = []
    stack: list[Node] = []
    node = root
    while node is not None or stack:
        while node is not None:
            stack.append(node)
            node = node.left
        node = stack.pop()
        keys.append(node.key)
        node = node.right
    return keys


def checked_stats(tree: BST, keys: list[int]) -> DepthStats:
    expected = sorted(set(keys))
    stats = depth_stats(tree.root)
    assert inorder_keys(tree.root) == expected, "Нарушен инвариант BST"
    assert stats.count == tree.size() == len(expected), "Неверное число узлов"
    assert stats.height == tree.height(), "Высота расходится с методом из ЛР 5"
    return stats


def self_check(seed: int) -> None:
    cases = (
        ([], DepthStats(-1, 0, 0), 0.0),
        ([42], DepthStats(0, 1, 0), 0.0),
        ([2, 1, 3], DepthStats(1, 3, 2), 2 / 3),
        ([2, 1, 2, -3, 1], DepthStats(2, 3, 3), 1.0),
        (list(range(1, 101)), DepthStats(99, 100, 4_950), 49.5),
        (list(range(100, 0, -1)), DepthStats(99, 100, 4_950), 49.5),
    )
    for keys, expected, average in cases:
        stats = checked_stats(build_bst(keys), keys)
        assert stats == expected and stats.average_depth == average

    rng = random.Random(seed)
    for _ in range(200):
        keys = rng.sample(range(-1_000, 1_000), rng.randint(1, 60))
        tree = build_bst(keys)
        checked_stats(tree, keys)
        assert inorder_keys(tree.root) == tree.in_order()
        assert all(tree.search(key) for key in keys) and not tree.search(1_000)
    print("Самопроверка ДЗ 2: 6 контрольных деревьев и 200 случайных наборов — OK")


def bench_search(tree: BST, queries: list[int]) -> float:
    search = tree.search

    def run() -> None:
        for key in queries:
            search(key)

    run()
    times = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        run()
        times.append(time.perf_counter() - start)
    return statistics.median(times) * 1_000


def run_experiment(seed: int) -> list[Result]:
    order_rng = random.Random(seed)
    query_rng = random.Random(seed)
    results = []
    print("      n  h_случ  d_случ  h_упор   d_упор  log2(n)  t_случ, мс  t_упор, мс")
    for n in SIZES:
        ordered_keys = list(range(1, n + 1))
        shuffled_keys = ordered_keys.copy()
        order_rng.shuffle(shuffled_keys)
        queries = query_rng.choices(ordered_keys, k=QUERY_COUNT)

        shuffled = build_bst(shuffled_keys)
        ordered = build_bst(ordered_keys)
        shuffled_stats = checked_stats(shuffled, shuffled_keys)
        ordered_stats = checked_stats(ordered, ordered_keys)
        assert ordered_stats == DepthStats(n - 1, n, n * (n - 1) // 2)
        assert all(shuffled.search(key) and ordered.search(key) for key in queries)

        shuffled_ms = bench_search(shuffled, queries)
        ordered_ms = bench_search(ordered, queries)
        results.append(Result(n, shuffled_stats, ordered_stats, shuffled_ms, ordered_ms))
        print(f"{n:>7} {shuffled_stats.height:>7} {shuffled_stats.average_depth:>7.2f} "
              f"{ordered_stats.height:>7} {ordered_stats.average_depth:>8.2f} "
              f"{math.log2(n):>8.2f} {shuffled_ms:>11.3f} {ordered_ms:>11.3f}")
    return results


def save_graph(results: list[Result], seed: int, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sizes = [row.n for row in results]
    reference_log = [math.log2(n) for n in sizes]
    panels = (
        ("Высота дерева", [row.shuffled.height for row in results],
         [row.ordered.height for row in results]),
        ("Средняя глубина узла", [row.shuffled.average_depth for row in results],
         [row.ordered.average_depth for row in results]),
    )
    figure, axes = plt.subplots(1, 2, figsize=(10.8, 4.5), sharey=True, layout="constrained")
    figure.suptitle(f"Форма BST при двух порядках вставки · seed={seed}", fontsize=15)
    for axis, (title, shuffled_values, ordered_values) in zip(axes, panels):
        axis.loglog(sizes, sizes, linestyle="--", color="#667085", label="$n$")
        axis.loglog(sizes, reference_log, linestyle=":", color="#3d485c", label="$\\log_2 n$")
        axis.loglog(sizes, shuffled_values, marker="o", color="#106b70", label="Случайный поток")
        axis.loglog(sizes, ordered_values, marker="s", color="#a34429", label="Возрастающий поток")
        axis.set_title(title)
        axis.set_xlabel("Число ключей $n$")
        axis.set_xticks(sizes, [f"{n:,}".replace(",", " ") for n in sizes])
        axis.grid(True, which="major", color="#dfe3e9", linewidth=0.7)
    axes[0].set_ylabel("Число рёбер")
    handles, labels = axes[0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="outside lower center", ncols=4, frameon=False)
    figure.savefig(path, dpi=180)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, help="явное зерно генератора")
    parser.add_argument("--variant", type=int, required=True, help="номер варианта по КИМ-02")
    parser.add_argument("--graph", type=Path, default=Path("dz02-bst-metrics.png"),
                        help="путь к графику PNG")
    args = parser.parse_args()
    seed = args.seed if args.seed is not None else 30 + args.variant
    print(f"Вариант {args.variant}, seed={seed}")
    lab05.self_check()
    self_check(seed)
    results = run_experiment(seed)
    save_graph(results, seed, args.graph)
    print(f"График сохранён в {args.graph}")


if __name__ == "__main__":
    main()
