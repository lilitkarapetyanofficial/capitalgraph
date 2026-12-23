# AVL tree with integer-indexed nodes instead of one Python object per node.
# The same rotations, subtree heights and ranks as the course AVL implementation.
# NumPy is used only to build the initial sorted arrays; queries and edits are AVL operations.

from array import array
import numpy as np

class CompactAVL:
    def __init__(self, values=(), ids=None, pairs=False):
        self.pairs = pairs
        values = np.asarray(values, dtype=np.int64)
        n = len(values)
        ids = (
            np.arange(1, n + 1, dtype=np.int64) if ids is None else np.asarray(ids, dtype=np.int64)
        )
        order = np.lexsort((ids, values)) if pairs else np.argsort(values, kind="stable")

        def make(code, dtype, data):
            a = array(code, [0])
            a.frombytes(np.asarray(data, dtype=dtype).tobytes())
            return a

        self.keys = make("q", np.int64, values[order])
        self.ids = make("q", np.int64, ids[order])
        left = np.zeros(n + 1, dtype=np.int32)
        right = left.copy()
        size = left.copy()
        height = np.zeros(n + 1, dtype=np.uint8)
        # Choose the middle element as the root
        self.root = (n + 1) // 2 if n else 0

        if n:
            lo = np.array([1], dtype=np.int32)
            hi = np.array([n], dtype=np.int32)
            while len(lo):
                mid = (lo + hi) // 2
                length = hi - lo + 1
                size[mid] = length
                height[mid] = np.floor(np.log2(length)).astype(np.uint8) + 1
                l = lo < mid
                r = mid < hi
                left[mid[l]] = (lo[l] + mid[l] - 1) // 2
                right[mid[r]] = (mid[r] + 1 + hi[r]) // 2
                lo, hi = np.concatenate((lo[l], mid[r] + 1)), np.concatenate((mid[l] - 1, hi[r]))

        def full(code, data):
            a = array(code)
            a.frombytes(data.tobytes())
            return a

        self.left = full("i", left)
        self.right = full("i", right)
        self.sizes = full("i", size)
        self.heights = full("B", height)
        self.free = []

    def __len__(self):
        return self.sizes[self.root]

    def key(self, n):
        return (self.keys[n], self.ids[n]) if self.pairs else self.keys[n]

    def _update(self, n):
        l, r = self.left[n], self.right[n]
        # Update the subtree size and height
        self.sizes[n] = 1 + self.sizes[l] + self.sizes[r]
        self.heights[n] = 1 + max(self.heights[l], self.heights[r])

    def _balance(self, n):
        return self.heights[self.left[n]] - self.heights[self.right[n]]

    def _rotate_left(self, n):
        # Move the right child up
        r = self.right[n]
        self.right[n] = self.left[r]
        self.left[r] = n
        self._update(n)
        self._update(r)
        return r

    def _rotate_right(self, n):
        # Move the left child up
        l = self.left[n]
        self.left[n] = self.right[l]
        self.right[l] = n
        self._update(n)
        self._update(l)
        return l

    def _rebalance(self, n):
        self._update(n)
        b = self._balance(n)
        # Check if a single or double rotation is needed
        if b > 1:
            if self._balance(self.left[n]) < 0:
                self.left[n] = self._rotate_left(self.left[n])
            return self._rotate_right(n)
        if b < -1:
            if self._balance(self.right[n]) > 0:
                self.right[n] = self._rotate_right(self.right[n])
            return self._rotate_left(n)
        return n

    def search(self, key):
        n = self.root
        while n:
            k = self.key(n)
            if key == k:
                return self.ids[n]
            n = self.left[n] if key < k else self.right[n]
        return None

    def _new(self, key, value):
        k = key[0] if self.pairs else key
        # Reuse a previously deleted node position
        if self.free:
            n = self.free.pop()
            self.keys[n] = k
            self.ids[n] = value
            self.left[n] = self.right[n] = 0
            self.sizes[n] = self.heights[n] = 1
        else:
            n = len(self.keys)
            self.keys.append(k)
            self.ids.append(value)
            self.left.append(0)
            self.right.append(0)
            self.sizes.append(1)
            self.heights.append(1)
        return n

    def insert(self, key, value):
        def visit(n):
            if not n:
                return self._new(key, value)
            k = self.key(n)
            if key < k:
                self.left[n] = visit(self.left[n])
            elif key > k:
                self.right[n] = visit(self.right[n])
            else:
                self.ids[n] = value
                return n
            # Balance the tree after insertion
            return self._rebalance(n)

        self.root = visit(self.root)

    def delete(self, key):
        def visit(n, key):
            if not n:
                return 0
            k = self.key(n)
            if key < k:
                self.left[n] = visit(self.left[n], key)
            elif key > k:
                self.right[n] = visit(self.right[n], key)
            else:
                l, r = self.left[n], self.right[n]
                if not l or not r:
                    self.free.append(n)
                    return l or r
                # Find the smallest node in the right subtree
                s = r
                while self.left[s]:
                    s = self.left[s]
                self.keys[n], self.ids[n] = self.keys[s], self.ids[s]
                self.right[n] = visit(r, self.key(s))
            return self._rebalance(n)

        self.root = visit(self.root, key)

    def rank(self, key, inclusive=False):
        result = 0
        n = self.root
        while n:
            k = self.key(n)
            if key < k or (key == k and not inclusive):
                n = self.left[n]
            else:
                # Count the current node and its left subtree
                result += 1 + self.sizes[self.left[n]]
                n = self.right[n]
        return result

    def select(self, index):
        if not 0 <= index < len(self):
            raise IndexError("Invalid rank")
        n = self.root
        while n:
            # Use the left subtree size to find the sorted position
            s = self.sizes[self.left[n]]
            if index == s:
                return self.key(n), self.ids[n]
            if index < s:
                n = self.left[n]
            else:
                index -= s + 1
                n = self.right[n]

    def range_items(self, low, high):
        def visit(n):
            if not n:
                return
            k = self.key(n)
            # Visit only the subtrees that can contain matching keys
            if low < k:
                yield from visit(self.left[n])
            if low <= k <= high:
                yield k, self.ids[n]
            if k < high:
                yield from visit(self.right[n])

        if low <= high:
            yield from visit(self.root)

    def validate(self):
        def check(n, lo, hi):
            if not n:
                return 0, 0
            k = self.key(n)
            assert lo is None or lo < k
            assert hi is None or k < hi
            lh, ls = check(self.left[n], lo, k)
            rh, rs = check(self.right[n], k, hi)
            # Check the AVL balance, height and subtree size
            assert (
                abs(lh - rh) <= 1
                and self.heights[n] == 1 + max(lh, rh)
                and self.sizes[n] == 1 + ls + rs
            )
            return self.heights[n], self.sizes[n]

        return check(self.root, None, None)