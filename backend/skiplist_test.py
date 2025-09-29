import unittest
import random
from skiplist import SkipList

class TestSkipList(unittest.TestCase):
    def setUp(self):
        # Fix random seed so skip list levels are deterministic for test reproducibility
        random.seed(12345)

    def test_insert_and_search_single(self):
        s = SkipList()
        s.insert((10.0, "a"), "a")
        self.assertEqual(s.search((10.0, "a")), ((10.0, "a"), "a"))
        self.assertIsNone(s.search((5.0, "x")))

    def test_iter_descending_and_ties(self):
        s = SkipList()
        s.insert((10.0, "a"), "a")
        s.insert((12.0, "b"), "b")
        s.insert((11.0, "c"), "c")
        # Same score different ids (tie-break by id)
        s.insert((12.0, "d"), "d")
        out = [kv for kv in s.iter_descending()]
        # Highest score (12.0), id "d" comes before "b"
        self.assertEqual(out[0][0], (12.0, "d"))
        self.assertEqual(out[1][0], (12.0, "b"))
        # Lowest score is last
        self.assertEqual(out[-1][0], (10.0, "a"))

    def test_delete_value_only_when_multiple_values_share_key(self):
        s = SkipList()
        key = (10.0, "k")
        s.insert(key, "v1")
        s.insert(key, "v2")
        # Node should hold two values
        vals = [v for (k, v) in s.iter_descending() if k == key]
        self.assertCountEqual(vals, ["v1", "v2"])
        # Delete only v1
        self.assertTrue(s.delete(key, "v1"))
        vals_after = [v for (k, v) in s.iter_descending() if k == key]
        self.assertEqual(vals_after, ["v2"])
        # Delete remaining value removes node
        self.assertTrue(s.delete(key, "v2"))
        self.assertIsNone(s.search(key))

    def test_delete_entire_node(self):
        s = SkipList()
        s.insert((10.0, "a"), "a")
        s.insert((11.0, "b"), "b")
        self.assertTrue(s.delete((10.0, "a")))
        self.assertIsNone(s.search((10.0, "a")))
        # Deleting non-existent node returns False
        self.assertFalse(s.delete((9.0, "x")))

    def test_iter_descending_from_cursor(self):
        s = SkipList()
        keys = [(10.0, "a"), (11.0, "a"), (11.0, "b"), (12.0, "a")]
        for k in keys:
            s.insert(k, k[1])
        start_key = (11.0, "z")  # greatest key <= this → (11.0, "b")
        out = [kv[0] for kv in s.iter_descending_from(start_key)]
        self.assertEqual(out[0], (11.0, "b"))
        self.assertIn((10.0, "a"), out)

    def test_clear(self):
        s = SkipList()
        s.insert((10.0, "a"), "a")
        s.insert((12.0, "b"), "b")
        s.clear()
        self.assertIsNone(s.search((10.0, "a")))
        self.assertEqual(list(s.iter_descending()), [])

    def test_many_insertions_order(self):
        s = SkipList()
        for i in range(100):
            s.insert((float(i), f"id{i:03d}"), f"id{i:03d}")
        keys = [k for (k, _) in s.iter_descending()]
        # Should yield from 99 down to 0
        self.assertEqual(keys[0], (99.0, "id099"))
        self.assertEqual(keys[-1], (0.0, "id000"))

if __name__ == "__main__":
    unittest.main()
