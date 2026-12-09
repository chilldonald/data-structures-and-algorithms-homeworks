#!/usr/bin/env python3
"""ДЗ 3. Поиск всплесков и текстовых сигнатур в синтетическом журнале."""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import random
import statistics
import time
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

from dz03_hash_table import HashTable
from generate_data import SIGNATURES, _BURST_TYPES

Record = tuple[float, str, str, str]
Step = tuple[str | None, str]
Signature = tuple[str, tuple[Step, ...]]

WINDOW = 10.0
DEFAULT_THRESHOLD = 10
SIZES = (1_000, 3_000, 10_000, 30_000, 100_000)
REPEATS = 5


def load_lab07():
    path = Path(__file__).with_name("lab07-substring-search.py")
    spec = importlib.util.spec_from_file_location("lab07_substring_search", path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Не удалось загрузить КМП из {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lab07 = load_lab07()


class Window(NamedTuple):
    event_type: str
    start: float
    end: float
    count: int


class Match(NamedTuple):
    line: int
    signature: str
    step: int
    position: int


class Sequence(NamedTuple):
    signature: str
    process: str
    lines: tuple[int, ...]


def parse_log(path: Path) -> list[Record]:
    """Время в секундах из заготовки или ISO 8601 из генератора курса."""
    records: list[Record] = []
    origin: datetime | None = None
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, delimiter=";")
        if next(reader, None) != ["timestamp", "process", "event_type", "details"]:
            raise ValueError(f"Неверный заголовок CSV в {path}")
        for number, row in enumerate(reader, 2):
            if len(row) != 4:
                raise ValueError(f"Строка CSV {number}: ожидалось четыре поля")
            raw, process, event_type, details = row
            try:
                stamp = float(raw)
            except ValueError:
                date = datetime.fromisoformat(raw)
                if origin is None:
                    if records:
                        raise ValueError(f"Строка CSV {number}: смешаны форматы времени")
                    origin = date
                stamp = (date - origin).total_seconds()
            else:
                if origin is not None:
                    raise ValueError(f"Строка CSV {number}: смешаны форматы времени")
            if not math.isfinite(stamp) or (records and stamp < records[-1][0]):
                raise ValueError(f"Строка CSV {number}: ожидалось неубывающее время")
            records.append((stamp, process, event_type, details))
    return records


def event_frequencies(records: list[Record]) -> HashTable:
    counts = HashTable()
    for _, process, event_type, _ in records:
        key = (process, event_type)
        counts.put(key, (counts.get(key) or 0) + 1)
    return counts


def burst_windows(records: list[Record], event_types: tuple[str, ...],
                  threshold: int) -> tuple[list[Window], set[int]]:
    groups: dict[str, list[tuple[float, int]]] = {kind: [] for kind in event_types}
    for line, (stamp, _, kind, _) in enumerate(records):
        if kind in groups:
            groups[kind].append((stamp, line))

    windows: list[Window] = []
    found: set[int] = set()
    for kind, events in groups.items():
        left = right = covered = 0
        while left < len(events):
            start = events[left][0]
            end = start + WINDOW
            while right < len(events) and events[right][0] < end:
                right += 1
            next_left = left + 1
            while next_left < len(events) and events[next_left][0] == start:
                next_left += 1

            count = right - left
            if count > threshold:
                windows.extend([Window(kind, start, end, count)] * (next_left - left))
                found.update(events[index][1] for index in range(max(left, covered), right))
                covered = right
            left = next_left
    return windows, found


def find_signatures(records: list[Record], signatures: list[Signature]) -> tuple[list[Match], list[Sequence]]:
    checks: dict[str | None, list[tuple[str, int, str, list[int]]]] = {}
    for name, steps in signatures:
        for step, (kind, pattern) in enumerate(steps):
            prefix = lab07.prefix_function(pattern)
            checks.setdefault(kind, []).append((name, step, pattern, prefix))

    matches: list[Match] = []
    wildcard = checks.get(None, ())
    for line, (_, _, event_type, details) in enumerate(records):
        for candidates in (checks.get(event_type, ()), wildcard):
            for name, step, pattern, prefix in candidates:
                if len(pattern) <= len(details):
                    positions, _ = lab07.kmp_search(details, pattern, prefix=prefix)
                    matches.extend(Match(line, name, step, position) for position in positions)

    lengths = {name: len(steps) for name, steps in signatures}
    detected_steps = {(hit.line, hit.signature, hit.step) for hit in matches}
    sequences: list[Sequence] = []
    starts: set[tuple[int, str]] = set()
    for hit in matches:
        if hit.step != 0 or (hit.line, hit.signature) in starts:
            continue
        starts.add((hit.line, hit.signature))
        process = records[hit.line][1]
        count = lengths[hit.signature]
        if all((hit.line + step, hit.signature, step) in detected_steps
               and records[hit.line + step][1] == process for step in range(1, count)):
            sequences.append(Sequence(hit.signature, process, tuple(range(hit.line, hit.line + count))))
    return matches, sequences


def read_answers(path: Path, size: int) -> tuple[set[int], set[int]]:
    answer = json.loads(path.read_text(encoding="utf-8"))
    bursts: set[int] = set()
    signatures: set[int] = set()
    for entry in answer["bursts"]:
        start, end = entry["start_index"], entry["end_index"]
        if not 0 <= start <= end < size:
            raise ValueError("Границы всплеска в разметке вне журнала")
        bursts.update(range(start, end + 1))
    for entry in answer["signatures"]:
        for line in entry["indices"]:
            if not 0 <= line < size:
                raise ValueError("Позиция сигнатуры в разметке вне журнала")
            signatures.add(line)
    return bursts, signatures


def score(found: set[int], expected: set[int]) -> dict:
    tp = len(found & expected)
    return {
        "tp": tp, "fp": sorted(found - expected), "fn": sorted(expected - found),
        "precision": tp / len(found) if found else 0.0,
        "recall": tp / len(expected) if expected else 0.0,
    }


def check_frequencies(records: list[Record], table: HashTable) -> None:
    assert dict(table.items()) == Counter((p, e) for _, p, e, _ in records)
    assert sum(map(len, table.buckets)) == len(table)
    assert all(table._index(key) == i for i, bucket in enumerate(table.buckets) for key, _ in bucket)


def naive_windows(records: list[Record], threshold: int) -> tuple[list[Window], set[int]]:
    windows: list[Window] = []
    found: set[int] = set()
    for start, _, kind, _ in records:
        if kind != "login":
            continue
        indices = {i for i, (stamp, _, event, _) in enumerate(records)
                   if event == kind and start <= stamp < start + WINDOW}
        if len(indices) > threshold:
            windows.append(Window(kind, start, start + WINDOW, len(indices)))
            found.update(indices)
    return windows, found


def self_check(seed: int) -> None:
    lab07.self_check()
    rng = random.Random(seed)
    ref: dict[str, int] = {}
    table = HashTable()
    for _ in range(500):
        key = f"test_{rng.randrange(80)}"
        operation = rng.randrange(3)
        if operation == 0:
            table.delete(key)
            ref.pop(key, None)
        elif operation == 1:
            value = rng.randrange(1_000)
            table.put(key, value)
            ref[key] = value
        else:
            assert table.get(key) == ref.get(key)
        assert dict(table.items()) == ref and len(table) == len(ref)
        assert all(table._index(k) == i for i, bucket in enumerate(table.buckets) for k, _ in bucket)

    check_frequencies([], HashTable())
    boundary = [(t, "proc", "login", "") for t in (0.0, 0.0, 9.0, 10.0)]
    assert burst_windows(boundary, ("login",), 3) == ([], set())
    window = Window("login", 0.0, 10.0, 3)
    assert burst_windows(boundary, ("login",), 2) == ([window, window], {0, 1, 2})
    for _ in range(200):
        stamps = sorted(rng.randrange(45) for _ in range(rng.randrange(50)))
        records = [(float(t), rng.choice(("proc1", "proc2")), rng.choice(("login", "exec")), "") for t in stamps]
        check_frequencies(records, event_frequencies(records))
        threshold = rng.randrange(8)
        assert burst_windows(records, ("login",), threshold) == naive_windows(records, threshold)

    simple = [(0.0, "p", "x", "aaaa"), (0.0, "p", "y", "b"), (1.0, "q", "y", "b")]
    matches, sequences = find_signatures(simple, [("test", (("x", "aa"), ("y", "b")))])
    assert [hit.position for hit in matches if hit.line == 0] == [0, 1, 2]
    assert sequences == [Sequence("test", "p", (0, 1))]
    assert find_signatures([simple[0], simple[2]], [("test", (("x", "aa"), ("y", "b")))])[1] == []
    assert score(set(), {1})["recall"] == 0.0 and score({1}, set())["precision"] == 0.0
    print("Самопроверка ДЗ 3 пройдена: 500 операций таблицы и 200 сверок частот и окон.")


def bench(fn, *args) -> float:
    fn(*args)
    times = []
    for _ in range(REPEATS):
        start = time.perf_counter()
        fn(*args)
        times.append(time.perf_counter() - start)
    return statistics.median(times) * 1_000


def run_benchmarks(records: list[Record], event_types: tuple[str, ...], threshold: int,
                   signatures: list[Signature]) -> list[dict]:
    results = []
    print(f"{'n':>7} {'частоты, мс':>12} {'окна, мс':>12} {'КМП и цепочки, мс':>20}")
    for n in SIZES:
        if n > len(records):
            break
        prefix = records[:n]
        t_freq = bench(event_frequencies, prefix)
        t_burst = bench(burst_windows, prefix, event_types, threshold)
        t_kmp = bench(find_signatures, prefix, signatures)
        results.append({"n": n, "freq_ms": t_freq, "burst_ms": t_burst, "signature_ms": t_kmp})
        print(f"{n:>7} {t_freq:>12.3f} {t_burst:>12.3f} {t_kmp:>20.3f}")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, help="явное зерно генератора")
    parser.add_argument("--variant", type=int, required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--answers", type=Path, help="JSON только для итоговой оценки")
    parser.add_argument("--event-type", action="append", help="тип всплеска, можно повторять")
    parser.add_argument("--threshold", type=int, default=DEFAULT_THRESHOLD,
                        help="окно отмечается, если число событий строго больше порога")
    parser.add_argument("--signature", action="append", help="отдельная подстрока, можно повторять")
    parser.add_argument("--result", type=Path, help="путь для экспорта окон и совпадений в JSON")
    args = parser.parse_args()
    if args.threshold < 0 or (args.signature and not all(args.signature)):
        parser.error("требуются неотрицательный порог и непустые сигнатуры")

    event_types = tuple(dict.fromkeys(args.event_type or _BURST_TYPES))
    if args.signature:
        signatures = [(f"custom-{i}", ((None, pattern),)) for i, pattern in enumerate(args.signature, 1)]
    else:
        signatures = [(entry["name"], entry["steps"]) for entry in SIGNATURES]

    seed = args.seed if args.seed is not None else 30 + args.variant
    manifest_path = args.log.with_name("manifest.json")
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (manifest["variant"], manifest["seed"]) != (args.variant, seed) or "logs" not in manifest["sets"]:
            parser.error("паспорт журнала logs не соответствует варианту и seed")

    print(f"Вариант {args.variant}, seed={seed}, типы всплесков: {', '.join(event_types)}, порог > {args.threshold}")
    self_check(seed)
    records = parse_log(args.log)
    frequencies = event_frequencies(records)
    check_frequencies(records, frequencies)
    windows, burst_lines = burst_windows(records, event_types, args.threshold)
    matches, sequences = find_signatures(records, signatures)
    signature_lines = {line for sequence in sequences for line in sequence.lines}
    benchmarks = run_benchmarks(records, event_types, args.threshold, signatures)
    print(f"Записей: {len(records)}, пар процесс/тип: {len(frequencies)}")
    print(f"Всплесковых окон: {len(windows)}, строк во всплесках: {len(burst_lines)}")
    print(f"Совпадений КМП: {len(matches)}, полных цепочек: {len(sequences)}")

    evaluations = {}
    if args.answers:
        expected_bursts, expected_signatures = read_answers(args.answers, len(records))
        evaluations = {
            "bursts": score(burst_lines, expected_bursts),
            "signatures": score(signature_lines, expected_signatures),
            "all": score(burst_lines | signature_lines, expected_bursts | expected_signatures),
        }
        for label, item in evaluations.items():
            print(f"{label}: TP={item['tp']}, FP={len(item['fp'])}, FN={len(item['fn'])}, "
                  f"precision={item['precision']:.4f}, recall={item['recall']:.4f}")

    if args.result:
        result = {
            "size": len(records), "seed": seed, "threshold": args.threshold,
            "event_types": event_types, "benchmarks": benchmarks,
            "frequencies": sorted((p, e, count) for (p, e), count in frequencies.items()),
            "windows": [window._asdict() for window in windows],
            "burst_lines": sorted(burst_lines), "matches": [hit._asdict() for hit in matches],
            "sequences": [sequence._asdict() for sequence in sequences], "scores": evaluations,
        }
        args.result.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
