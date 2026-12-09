"""Таблица частот для ДЗ 3: хеширование пар строк, цепочки и рехеширование."""

Key = str | tuple[str, str]


class HashTable:
    def __init__(self) -> None:
        self.buckets: list[list[tuple[Key, int]]] = [[] for _ in range(8)]
        self.size = 0

    def _index(self, key: Key) -> int:
        value = 0
        fields = (key,) if isinstance(key, str) else key
        for field in fields:
            for char in field:
                value = (value * 131 + ord(char)) & 0xFFFFFFFFFFFFFFFF
            value = (value * 131 + 0x110000) & 0xFFFFFFFFFFFFFFFF
        return value % len(self.buckets)

    def get(self, key: Key, default: int | None = None) -> int | None:
        for stored_key, value in self.buckets[self._index(key)]:
            if stored_key == key:
                return value
        return default

    def put(self, key: Key, value: int) -> None:
        bucket = self.buckets[self._index(key)]
        for position, (stored_key, _) in enumerate(bucket):
            if stored_key == key:
                bucket[position] = (key, value)
                return

        bucket.append((key, value))
        self.size += 1
        if self.size * 4 > len(self.buckets) * 3:
            old_buckets = self.buckets
            self.buckets = [[] for _ in range(2 * len(old_buckets))]
            for old_bucket in old_buckets:
                for entry in old_bucket:
                    self.buckets[self._index(entry[0])].append(entry)

    def delete(self, key: Key) -> None:
        bucket = self.buckets[self._index(key)]
        for position, (stored_key, _) in enumerate(bucket):
            if stored_key == key:
                del bucket[position]
                self.size -= 1
                return

    def __len__(self) -> int:
        return self.size

    def items(self):
        for bucket in self.buckets:
            yield from bucket
