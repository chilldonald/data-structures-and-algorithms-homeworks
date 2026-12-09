#!/usr/bin/env python3
"""ДЗ 4. Точный косинусный поиск и LSH в синтетических данных hh.ru."""

from __future__ import annotations

import argparse
import csv
import heapq
import json
import math
import random
import statistics
import time
from collections.abc import Callable, Sequence
from pathlib import Path

import numpy as np

K = 10
M_BITS = (2, 4, 8, 12, 16)
REPEATS = 5


def load_vectors(path: Path) -> tuple[list[str], np.ndarray]:
    with path.open(encoding="utf-8", newline="") as source:
        rows = csv.reader(source)
        header = next(rows, [])
        if len(header) < 2 or header[0] != "id":
            raise ValueError(f"Ожидался CSV с идентификатором и координатами: {path}")
        ids: list[str] = []
        vectors: list[list[float]] = []
        for number, row in enumerate(rows, 2):
            if len(row) != len(header):
                raise ValueError(f"Неверная размерность в {path}, строка {number}")
            ids.append(row[0])
            vectors.append([float(coordinate) for coordinate in row[1:]])
    if len(set(ids)) != len(ids):
        raise ValueError(f"Повторяющийся идентификатор в {path}")
    return ids, np.asarray(vectors, dtype=np.float64).reshape((len(ids), len(header) - 1))


def unit_rows(vectors: np.ndarray) -> np.ndarray:
    """Единичные векторы. Для нулевого вектора косинус не определён."""
    scales = np.max(np.abs(vectors), axis=1)
    if np.any(~np.isfinite(scales)) or np.any(scales == 0):
        raise ValueError("Косинусный поиск требует ненулевых конечных векторов")
    scaled = vectors / scales[:, None]
    norms = np.linalg.norm(scaled, axis=1)
    return scaled / norms[:, None]


def cosine_similarity(u: Sequence[float], v: Sequence[float]) -> float:
    left, right = unit_rows(np.asarray([u, v], dtype=np.float64))
    return float(left @ right)


def choose_top_k(scores: np.ndarray, ids: Sequence[int], k: int) -> list[int]:
    """Отбор кучей, при равном значении преимущество у меньшего индекса."""
    if k <= 0:
        return []
    heap: list[tuple[float, int]] = []
    for score, index in zip(scores, ids):
        item = (float(score), -index)
        if len(heap) < k:
            heapq.heappush(heap, item)
        elif item > heap[0]:
            heapq.heapreplace(heap, item)
    return [-index for _, index in sorted(heap, reverse=True)]


def exact_top_k(query: np.ndarray, base: np.ndarray, k: int) -> list[int]:
    """Все строки базы и запрос уже нормированы к единичной длине."""
    return choose_top_k(base @ query, range(len(base)), k)


def lsh_signature(vector: np.ndarray, planes: np.ndarray) -> int:
    signature = 0
    for nonnegative in planes @ vector >= 0:
        signature = (signature << 1) | int(nonnegative)
    return signature


class BucketHashTable:
    """Хеш-таблица с отдельными цепочками; значения — списки индексов."""

    def __init__(self, capacity: int = 8) -> None:
        self.buckets: list[list[tuple[int, list[int]]]] = [[] for _ in range(capacity)]
        self.size = 0

    def _index(self, signature: int) -> int:
        return signature % len(self.buckets)

    def add(self, signature: int, index: int) -> None:
        bucket = self.buckets[self._index(signature)]
        for key, candidates in bucket:
            if key == signature:
                candidates.append(index)
                return
        bucket.append((signature, [index]))
        self.size += 1
        if self.size * 4 > len(self.buckets) * 3:
            old_buckets = self.buckets
            self.buckets = [[] for _ in range(2 * len(old_buckets))]
            for old_bucket in old_buckets:
                for entry in old_bucket:
                    self.buckets[self._index(entry[0])].append(entry)

    def get(self, signature: int) -> list[int]:
        for key, candidates in self.buckets[self._index(signature)]:
            if key == signature:
                return candidates
        return []


class LSHIndex:
    def __init__(self, base: np.ndarray, planes: np.ndarray) -> None:
        self.base = base
        self.planes = planes
        self.table = BucketHashTable()
        for index, vector in enumerate(base):
            self.table.add(lsh_signature(vector, planes), index)

    def candidates(self, query: np.ndarray) -> list[int]:
        return self.table.get(lsh_signature(query, self.planes))

    def search(self, query: np.ndarray, k: int) -> list[int]:
        candidates = self.candidates(query)
        if not candidates or k <= 0:
            return []
        return choose_top_k(self.base[candidates] @ query, candidates, k)


def recall_at_k(exact: Sequence[int], approximate: Sequence[int]) -> float:
    return len(set(exact).intersection(approximate)) / len(exact) if exact else 0.0


def reference_top_k(query: np.ndarray, base: np.ndarray, k: int) -> list[int]:
    def similarity(row: np.ndarray) -> float:
        dot = math.fsum(float(a) * float(b) for a, b in zip(query, row))
        return dot / (math.hypot(*query) * math.hypot(*row))

    return sorted(range(len(base)), key=lambda index: (-similarity(base[index]), index))[:k]


def verify_table(table: BucketHashTable) -> None:
    assert sum(map(len, table.buckets)) == table.size
    assert all(table._index(key) == i for i, bucket in enumerate(table.buckets) for key, _ in bucket)


def self_check(seed: int) -> None:
    assert math.isclose(cosine_similarity([1, 0], [4, 0]), 1.0)
    assert cosine_similarity([1, 0], [0, 3]) == 0.0
    assert math.isclose(cosine_similarity([1, 2], [-1, -2]), -1.0)
    query = np.asarray([1.0, 0.0])
    base = unit_rows(np.asarray([[0.5, 0.5], [5, 0], [2, 0], [-1, 0]]))
    assert exact_top_k(query, base[1:2], 1) == [0]
    assert exact_top_k(query, base, 8) == [1, 2, 0, 3]
    assert exact_top_k(query, base, 1) == [1]
    assert exact_top_k(query, base[:0], 10) == exact_top_k(query, base, 0) == []
    try:
        unit_rows(np.zeros((1, 2)))
    except ValueError:
        pass
    else:
        raise AssertionError("Нулевой вектор должен быть отклонён")

    rng = np.random.default_rng(seed)
    random_bits = random.Random(seed)
    for _ in range(200):
        raw_base = rng.normal(size=(random_bits.randint(1, 40), 5))
        raw_query = rng.normal(size=5)
        k = random_bits.randint(1, len(raw_base) + 2)
        normalized_query = unit_rows(raw_query[None, :])[0]
        assert exact_top_k(normalized_query, unit_rows(raw_base), k) == reference_top_k(raw_query, raw_base, k)

    planes = np.eye(2)
    assert lsh_signature(np.asarray([-5.0, 2.0]), planes) == 1
    assert lsh_signature(np.asarray([-10.0, 4.0]), planes) == 1
    assert lsh_signature(query, planes) == 3  # Нулевая проекция даёт бит 1.
    small_index = LSHIndex(base, planes)
    assert small_index.search(query, 10) == [1, 2, 0]
    assert small_index.search(np.asarray([0.0, -1.0]), 10) == []

    table = BucketHashTable(capacity=4)
    table.add(1, 0)
    table.add(65, 1)
    assert table._index(1) == table._index(65)
    assert table.get(1) == [0] and table.get(65) == [1]
    expected = {1: [0], 65: [1]}
    for index in range(2, 302):
        signature = random_bits.randrange(64)
        table.add(signature, index)
        expected.setdefault(signature, []).append(index)
    assert len(table.buckets) > 4
    verify_table(table)
    assert all(table.get(signature) == expected.get(signature, []) for signature in range(70))
    assert recall_at_k([1, 2, 3, 4], [1, 2, 9, 9]) == 0.5
    assert recall_at_k([1], []) == recall_at_k([], [1]) == 0.0
    assert recall_at_k([1], [1]) == 1.0
    print("Самопроверка пройдена: 200 сверок точного поиска, границы, LSH и коллизии.")


def check_ground_truth(path: Path, resume_ids: list[str], vacancy_ids: list[str],
                       exact_answers: list[list[int]]) -> dict[str, int | float]:
    truth = json.loads(path.read_text(encoding="utf-8"))
    matches = truth["matches"]
    known_ids = set(vacancy_ids)
    if set(matches) != set(resume_ids):
        raise ValueError("Идентификаторы резюме в эталоне и данных расходятся")
    relevant_found = returned = set_count = 0
    min_relevant = len(vacancy_ids)
    max_relevant = 0
    for resume_id, answer in zip(resume_ids, exact_answers):
        relevant = set(matches[resume_id])
        if not relevant or not relevant <= known_ids:
            raise ValueError(f"Некорректная разметка вакансий для {resume_id}")
        hits = sum(vacancy_ids[index] in relevant for index in answer)
        relevant_found += hits
        returned += len(answer)
        set_count += hits == len(answer)
        min_relevant = min(min_relevant, len(relevant))
        max_relevant = max(max_relevant, len(relevant))
    return {
        "clusters": truth["k"], "relevant_found": relevant_found, "returned": returned,
        "all_relevant_queries": set_count, "min_relevant": min_relevant, "max_relevant": max_relevant,
    }


def bench_queries(fn: Callable[[np.ndarray], list[int]], queries: np.ndarray) -> float:
    def run() -> None:
        for query in queries:
            fn(query)

    run()
    times = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        run()
        times.append((time.perf_counter() - start) / len(queries))
    return 1e6 * statistics.median(times)


def build_and_measure(base: np.ndarray, planes: np.ndarray) -> tuple[LSHIndex, float]:
    index = LSHIndex(base, planes)  # Прогрев.
    times = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        new_index = LSHIndex(base, planes)
        times.append(time.perf_counter() - start)
        index = new_index
    return index, 1e3 * statistics.median(times)


def run_experiment(seed: int, base: np.ndarray, queries: np.ndarray,
                   exact: list[list[int]]) -> tuple[list[dict], list[dict]]:
    exact_us = bench_queries(lambda q: exact_top_k(q, base, K), queries)
    rows = [{"m": 0, "query_us": exact_us, "recall": 1.0, "mean_candidates": len(base),
             "max_candidates": len(base), "empty": 0, "short": 0, "buckets": None, "build_ms": None}]
    print(f"Точный поиск: {exact_us:.3f} мкс/запрос")
    all_planes = np.random.default_rng(seed).standard_normal((max(M_BITS), base.shape[1]))
    previous_counts = [len(base)] * len(queries)
    previous_recalls = [1.0] * len(queries)
    for m in M_BITS:
        index, build_ms = build_and_measure(base, all_planes[:m])
        verify_table(index.table)
        assert sum(len(ids) for bucket in index.table.buckets for _, ids in bucket) == len(base)

        candidate_counts = [len(index.candidates(query)) for query in queries]
        approximate = [index.search(query, K) for query in queries]
        recalls = [recall_at_k(expected, actual) for expected, actual in zip(exact, approximate)]
        assert all(current <= previous for current, previous in zip(candidate_counts, previous_counts))
        assert all(current <= previous for current, previous in zip(recalls, previous_recalls))
        assert all(len(answer) == len(set(answer)) == min(K, count)
                   for answer, count in zip(approximate, candidate_counts))
        previous_counts, previous_recalls = candidate_counts, recalls

        avg_us = bench_queries(lambda q: index.search(q, K), queries)
        row = {"m": m, "query_us": avg_us, "recall": statistics.fmean(recalls),
               "mean_candidates": statistics.fmean(candidate_counts), "max_candidates": max(candidate_counts),
               "empty": candidate_counts.count(0), "short": sum(count < K for count in candidate_counts),
               "buckets": index.table.size, "build_ms": build_ms}
        rows.append(row)
        print(f"m={m:>2}: {avg_us:>8.3f} мкс; recall@10={row['recall']:.5f}; "
              f"кандидатов={row['mean_candidates']:.2f}; пустых={row['empty']}; "
              f"меньше 10={row['short']}; построение={build_ms:.3f} мс")

    scale = []
    for n in (250, 500, 1_000):
        if n < len(base):
            prefix = base[:n]
            duration = bench_queries(lambda q: exact_top_k(q, prefix, K), queries)
            scale.append({"n": n, "query_us": duration})
    scale.append({"n": len(base), "query_us": exact_us})
    return rows, scale


def save_graph(rows: list[dict], seed: int, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    figure, axis = plt.subplots(figsize=(8, 4.6), layout="constrained")
    lsh_rows = rows[1:]
    axis.semilogx([row["query_us"] for row in lsh_rows], [100 * row["recall"] for row in lsh_rows],
                  "o-", color="#126d73", label="LSH, один бакет")
    exact = rows[0]
    axis.scatter(exact["query_us"], 100, marker="D", color="#aa472b", label="Точный скан")
    for row in lsh_rows:
        axis.annotate(f"m={row['m']}", (row["query_us"], 100 * row["recall"]),
                      xytext=(7, -4), textcoords="offset points", fontsize=9)
    axis.set_title(f"Время и полнота поиска вакансий · seed={seed}", loc="left", pad=12)
    axis.set_xlabel("Медианное время на запрос, мкс (логарифмическая шкала)")
    axis.set_ylabel("Recall@10, %")
    axis.set_ylim(-3, 107)
    axis.set_xticks([25, 30, 50, 75, 100, 150, 250], labels=["25", "30", "50", "75", "100", "150", "250"])
    axis.set_axisbelow(True)
    axis.grid(color="#dfe4eb")
    axis.legend(loc="lower right", frameon=False)
    figure.savefig(path, dpi=180)
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, help="явное зерно генератора")
    parser.add_argument("--variant", type=int, required=True)
    parser.add_argument("--data", type=Path, default=Path("data/generated"))
    parser.add_argument("--result", type=Path, help="сохранить таблицы эксперимента в JSON")
    parser.add_argument("--graph", type=Path, help="сохранить график в PNG")
    args = parser.parse_args()
    seed = args.seed if args.seed is not None else 30 + args.variant

    manifest = json.loads((args.data / "manifest.json").read_text(encoding="utf-8"))
    if (manifest["variant"], manifest["seed"]) != (args.variant, seed) or "embeddings" not in manifest["sets"]:
        parser.error("паспорт данных embeddings не соответствует варианту и seed")
    resume_ids, resumes = load_vectors(args.data / "embeddings_resumes.csv")
    vacancy_ids, vacancies = load_vectors(args.data / "embeddings_vacancies.csv")
    if not len(resumes) or not len(vacancies) or resumes.shape[1] != vacancies.shape[1]:
        parser.error("ожидаются непустые наборы одинаковой размерности")

    print(f"Вариант {args.variant}, seed={seed}, вакансий {len(vacancies)}, резюме {len(resumes)}, d={vacancies.shape[1]}")
    self_check(seed)
    base = unit_rows(vacancies)
    queries = unit_rows(resumes)
    exact = [exact_top_k(query, base, K) for query in queries]
    truth = check_ground_truth(args.data / "embeddings_ground_truth.json", resume_ids, vacancy_ids, exact)
    print(f"Точный топ-10: {truth['relevant_found']} из {truth['returned']} вакансий в кластере резюме.")
    rows, scale = run_experiment(seed, base, queries, exact)
    print("Точный поиск по размерам: " + ", ".join(f"{row['n']} → {row['query_us']:.3f} мкс" for row in scale))
    if args.result:
        result = {"seed": seed, "k": K, "n": len(base), "queries": len(queries), "d": base.shape[1],
                  "truth": truth, "rows": rows, "scale": scale}
        args.result.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.graph:
        save_graph(rows, seed, args.graph)


if __name__ == "__main__":
    main()
