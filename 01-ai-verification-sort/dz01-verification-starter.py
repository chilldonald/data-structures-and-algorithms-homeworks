#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ДЗ 1. Верификация исходной сортировки.

Запуск: python dz01-verification-starter.py --seed 14
"""
from __future__ import annotations

import argparse
import importlib.util
import random
import statistics
import time
from pathlib import Path

from collections import Counter

# ---------------------------------------------------------------------------
# 0. Загрузка проверяемого кода
# ---------------------------------------------------------------------------
# Имя файла содержит дефисы, поэтому обычный import не подходит —
# модуль загружается по пути через importlib.

AI_CODE_PATH = Path(__file__).with_name("dz01-ai-code.py")


def load_quicksort():
    """Загружает функцию quicksort из соседнего файла dz01-ai-code.py."""
    spec = importlib.util.spec_from_file_location("dz01_ai_code", AI_CODE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.quicksort


quicksort = load_quicksort()

# ---------------------------------------------------------------------------
# 1. Шаг 1 методики: инварианты сортировки
# ---------------------------------------------------------------------------


def is_sorted(a: list[int]) -> bool:
    """Инвариант 1: последовательность упорядочена по неубыванию."""
    # TODO: реализовать проверку соседних пар
    for i in range(len(a)-1):
        if a[i] > a[i+1]:
            return False
    return True


def same_multiset(a: list[int], b: list[int]) -> bool:
    """Инвариант 2: b — перестановка a (мультимножества элементов совпадают)."""
    # TODO: реализовать через collections.Counter
    return Counter(a) == Counter(b)


def check_invariants(original: list[int], result: list[int]) -> list[str]:
    """Возвращает список нарушенных инвариантов (пустой список — нарушений нет)."""
    # TODO: проверить оба инварианта и вернуть понятные сообщения о нарушениях
    errors = []

    if not is_sorted(result):
        errors.append('не отсортировано')
    if not same_multiset(original, result):
        errors.append('нарушено сохранение элементов')
    return errors


# ---------------------------------------------------------------------------
# 2. Шаг 2 методики: репрезентативные тесты
# ---------------------------------------------------------------------------


def representative_cases(rng: random.Random) -> list[tuple[str, list[int]]]:
    """Именованные тестовые входы по классам методики.

    Обязательные классы: граничные (пустой, один, два элемента);
    вырожденные (все элементы равны, уже отсортированный, обратно
    отсортированный); типовые случайные с дубликатами и отрицательными
    числами (генерируются через rng — seed по варианту).
    """
    # TODO: вернуть список пар (название класса, вход)
    return [
    ("пустой", []),  # Нет элементов
    ("один элемент", [7]),  # Переставлять нечего
    ("два по возрастанию", [1, 2]),  # Уже правильный порядок
    ("два по убыванию", [2, 1]),  # Нужно поменять порядок
    ("два равных", [2, 2]),  # Проверяем, сохранятся ли оба одинаковых элемента
    ("все равны", [4, 4, 4, 4]),  # Несколько одинаковых элементов
    ("уже отсортированный", [1, 2, 3, 4, 5]),  # Возрастающий порядок
    ("обратно отсортированный", [5, 4, 3, 2, 1]),  # Убывающий порядок
    ("случайный с повторами", [rng.randint(-10, 10) for _ in range(20)] + [-1, -1]),
    ]


def run_representative_tests(rng: random.Random) -> None:
    """Прогоняет quicksort по всем классам входов и печатает нарушения инвариантов."""
    # TODO: для каждого входа вызвать quicksort и check_invariants;
    # TODO: зафиксировать, какой класс входов вскрывает какой дефект.
    for name, data in representative_cases(rng):  # Берём название и вход каждого теста
        result = quicksort(data)  # Запускаем проверяемую сортировку
        errors = check_invariants(data, result)  # Проверяем оба свойства
        print(name, result, errors)  # Показываем название, результат и нарушения


# ---------------------------------------------------------------------------
# 3. Шаг 3 методики: сравнение с эталоном sorted()
# ---------------------------------------------------------------------------


def compare_with_reference(rng: random.Random, runs: int = 300) -> None:
    """Сверка quicksort с sorted() на сотнях случайных входов.

    Генерируйте входы разных размеров (включая маленькие: именно на них
    удобно локализовать расхождение), обязательно с дубликатами и
    отрицательными числами. Каждое расхождение печатайте вместе со входом,
    чтобы затем свести его к минимальному контрпримеру.
    """
    # TODO: цикл на runs итераций: вход -> quicksort(вход) vs sorted(вход);
    # TODO: подсчитать и напечатать число расхождений и минимальный контрпример.
    
    failures = 0  # Количество несовпадений
    shortest = None  # Пока контрпример не найден

    for _ in range(runs):  # Выполняем 300 тестов
        n = rng.randint(0, 50)  # Выбираем размер списка
        data = [rng.randint(-10, 10) for _ in range(n)]  # Создаём вход

        actual = quicksort(data)  # Проверяемая сортировка
        expected = sorted(data)  # Эталон

        if actual != expected:  # Если результаты различаются
            failures += 1  # Увеличиваем счётчик
            if shortest is None or len(data) < len(shortest):
                shortest = data.copy()
        
            print("Вход:", data, "Получено:", actual, "Ожидалось:", expected)
    print("Самый короткий найденный контрпример:", shortest)

    print("Число расхождений:", failures)  # Итог после всех тестов


# ---------------------------------------------------------------------------
# 4. Шаг 4 методики: бенчмарк на трёх классах входов
# (методика — docs/reproducibility.md: прогрев, >=5 повторов, медиана)
# ---------------------------------------------------------------------------

SIZES = [500, 1_000, 2_000, 4_000, 8_000]
REPEATS = 5
INPUT_KINDS = ("random", "sorted", "reversed")


def make_input(rng: random.Random, n: int, kind: str) -> list[int]:
    """Вход размера n одного из трёх классов: random / sorted / reversed."""
    a = [rng.randint(-1000, 1000) for _ in range(n)]
    if kind == "sorted":
        a.sort()
    elif kind == "reversed":
        a.sort(reverse=True)
    return a


def bench(fn, data: list[int]) -> float:
    """Медиана времени выполнения fn(data) по REPEATS запускам, с прогревом."""
    fn(data)  # прогрев — не учитывается
    times = []
    for _ in range(REPEATS):
        t0 = time.perf_counter()
        fn(data)
        times.append(time.perf_counter() - t0)
    return statistics.median(times)


def run_benchmarks(seed: int) -> None:
    """Замеры quicksort на трёх классах входов; аварийные завершения фиксируются."""
    rng = random.Random(seed)
    for kind in INPUT_KINDS:
        print(f"\nкласс входа: {kind}")
        for n in SIZES:
            data = make_input(rng, n, kind)
            try:
                print(f"  n={n:>6}  t={bench(quicksort, data):.6f} c")
            except RecursionError:
                # Аварийное завершение — тоже результат верификации:
                # зафиксируйте его в отчёте вместе с размером входа.
                print(f"  n={n:>6}  RecursionError")


# ---------------------------------------------------------------------------
# 5. Самопроверка каркаса (граничные случаи + сверка с эталоном stdlib)
# ---------------------------------------------------------------------------


def self_check() -> None:
    """Проверяет вспомогательные функции до основной верификации."""
    assert is_sorted([]) and is_sorted([7]) and is_sorted([1, 2, 2, 3])
    assert not is_sorted([3, 1, 2])
    assert same_multiset([], []) and same_multiset([2, 1, 2], [1, 2, 2])
    assert not same_multiset([1, 1, 2], [1, 2, 2])
    rng = random.Random(0)
    for _ in range(100):  # сверка помощников с эталоном стандартной библиотеки
        a = [rng.randint(-20, 20) for _ in range(rng.randint(0, 30))]
        assert is_sorted(sorted(a))          # эталон sorted() упорядочен
        assert same_multiset(a, sorted(a))   # эталон — перестановка входа
    print("self_check: OK")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    seed_source = ap.add_mutually_exclusive_group(required=True)
    seed_source.add_argument("--seed", type=int, help="явное зерно генератора")
    seed_source.add_argument("--variant", type=int, help="номер варианта по КИМ-01")
    args = ap.parse_args()
    seed = args.seed if args.seed is not None else 30 + args.variant
    random.seed(seed)
    self_check()
    rng = random.Random(seed)
    run_representative_tests(rng)          # шаги 1–2
    compare_with_reference(rng, runs=300)  # шаг 3
    run_benchmarks(seed)                   # шаг 4


if __name__ == "__main__":
    main()
