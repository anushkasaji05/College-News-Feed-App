
from __future__ import annotations
from typing import Any, Optional, Tuple, Iterator, List
import random

class _Node:
    __slots__ = ("key", "values", "forward", "prev")
    def __init__(self, key: Optional[Tuple]=None, level: int=0) -> None:
        self.key: Optional[Tuple] = key
        self.values: List[Any] = []
        self.forward: List[Optional["_Node"]] = [None] * (level + 1)
        self.prev: Optional["_Node"] = None

class SkipList:
    def __init__(self, max_level: int = 16, p: float = 0.5) -> None:
        self.max_level = max_level
        self.p = p
        self.level = 0
        self.head = _Node(key=None, level=max_level)
        self.tail: Optional[_Node] = None

    def _random_level(self) -> int:
        lvl = 0
        while random.random() < self.p and lvl < self.max_level:
            lvl += 1
        return lvl

    def _find_predecessors(self, key: Tuple) -> List[_Node]:
        update: List[_Node] = [self.head] * (self.max_level + 1)
        x = self.head
        for i in range(self.level, -1, -1):
            while x.forward[i] is not None and x.forward[i].key < key:
                x = x.forward[i]
            update[i] = x
        return update

    def _search_le(self, key: Tuple) -> Optional[_Node]:
        x = self.head
        for i in range(self.level, -1, -1):
            while x.forward[i] is not None and x.forward[i].key <= key:
                x = x.forward[i]
        if x is self.head:
            return None
        return x

    def clear(self) -> None:
        self.level = 0
        self.head = _Node(key=None, level=self.max_level)
        self.tail = None

    def search(self, key: Tuple) -> Optional[Tuple[Tuple, Any]]:
        update = self._find_predecessors(key)
        x = update[0].forward[0]
        if x is not None and x.key == key and x.values:
            return (x.key, x.values[0])
        return None

    def insert(self, key: Tuple, value: Any) -> None:
        update = self._find_predecessors(key)
        x = update[0].forward[0]
        if x is not None and x.key == key:
            if value not in x.values:
                x.values.append(value)
            return

        lvl = self._random_level()
        if lvl > self.level:
            for i in range(self.level + 1, lvl + 1):
                update[i] = self.head
            self.level = lvl

        node = _Node(key=key, level=lvl)
        node.values.append(value)
        for i in range(lvl + 1):
            node.forward[i] = update[i].forward[i]
            update[i].forward[i] = node

        node.prev = update[0] if update[0] is not self.head else None
        if node.forward[0] is not None:
            node.forward[0].prev = node
        else:
            self.tail = node

        if self.tail is None:
            cur = self.head.forward[0]
            prev = None
            while cur is not None:
                prev = cur
                cur = cur.forward[0]
            self.tail = prev

    def delete(self, key: Tuple, value: Optional[Any] = None) -> bool:
        update = self._find_predecessors(key)
        x = update[0].forward[0]
        if x is None or x.key != key:
            return False

        if value is not None and len(x.values) > 1:
            try:
                x.values.remove(value)
                return True
            except ValueError:
                pass

        for i in range(self.level + 1):
            if update[i].forward[i] is x:
                update[i].forward[i] = x.forward[i]

        if x.forward[0] is not None:
            x.forward[0].prev = x.prev
        else:
            self.tail = x.prev

        while self.level > 0 and self.head.forward[self.level] is None:
            self.level -= 1
        return True

    def iter_descending(self) -> Iterator[Tuple[Tuple, Any]]:
        cur = self.tail
        while cur is not None:
            for v in cur.values:
                yield (cur.key, v)
            cur = cur.prev

    def iter_descending_from(self, start_key: Tuple) -> Iterator[Tuple[Tuple, Any]]:
        cur = self._search_le(start_key)
        while cur is not None:
            for v in cur.values:
                yield (cur.key, v)
            cur = cur.prev
