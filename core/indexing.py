class AVLTree:
    class Node:
        __slots__ = ("key", "value", "left", "right", "height", "size")

        def __init__(self, key, value):
            self.key = key
            self.value = value
            self.left = None
            self.right = None
            self.height = 1
            self.size = 1

    def __init__(self):
        self.root = None

    def height(self, node):
        return 0 if node is None else node.height

    def size(self, node):
        return 0 if node is None else node.size

    def __len__(self):
        return self.size(self.root)

    def _update(self, node):
        node.height = 1 + max(self.height(node.left), self.height(node.right))
        node.size = 1 + self.size(node.left) + self.size(node.right)

    def _balance(self, node):
        return self.height(node.left) - self.height(node.right)

    def _rotate_left(self, node):
        right = node.right
        node.right = right.left
        right.left = node
        self._update(node)
        self._update(right)
        return right

    def _rotate_right(self, node):
        left = node.left
        node.left = left.right
        left.right = node
        self._update(node)
        self._update(left)
        return left

    def _rebalance(self, node):
        self._update(node)
        balance = self._balance(node)
        if balance > 1:
            if self._balance(node.left) < 0:
                node.left = self._rotate_left(node.left)
            return self._rotate_right(node)
        if balance < -1:
            if self._balance(node.right) > 0:
                node.right = self._rotate_right(node.right)
            return self._rotate_left(node)
        return node

    def search(self, key):
        current = self.root
        while current is not None:
            if key == current.key:
                return current.value
            if key < current.key:
                current = current.left
            else:
                current = current.right
        return None

    def insert(self, key, value):
        def insert_node(node):
            if node is None:
                return self.Node(key, value)
            if key < node.key:
                node.left = insert_node(node.left)
            elif key > node.key:
                node.right = insert_node(node.right)
            else:
                node.value = value
                return node
            return self._rebalance(node)

        self.root = insert_node(self.root)

    def delete(self, key):
        def delete_node(node, k):
            if node is None:
                return None
            if k < node.key:
                node.left = delete_node(node.left, k)
            elif k > node.key:
                node.right = delete_node(node.right, k)
            else:
                if node.left is None:
                    return node.right
                if node.right is None:
                    return node.left
                successor = node.right
                while successor.left is not None:
                    successor = successor.left
                node.key, node.value = successor.key, successor.value
                node.right = delete_node(node.right, successor.key)
            return self._rebalance(node)

        self.root = delete_node(self.root, key)

    def build_sorted(self, items):

        def build(low, high):
            if low >= high:
                return None
            mid = (low + high) // 2
            key, value = items[mid]
            node = self.Node(key, value)
            node.left = build(low, mid)
            node.right = build(mid + 1, high)
            self._update(node)
            return node

        self.root = build(0, len(items))

    def range_items(self, low, high):

        def visit(node):
            if node is None:
                return
            if node.key > low:
                yield from visit(node.left)
            if low <= node.key <= high:
                yield node.key, node.value
            if node.key < high:
                yield from visit(node.right)

        if low <= high:
            yield from visit(self.root)

    def rank(self, key, inclusive=False):

        result = 0
        current = self.root
        while current is not None:
            if key < current.key or (key == current.key and not inclusive):
                current = current.left
            else:
                result += 1 + self.size(current.left)
                current = current.right
        return result

    def select(self, index):

        if not 0 <= index < len(self):
            raise IndexError("Invalid rank")
        current = self.root
        while current is not None:
            left_size = self.size(current.left)
            if index == left_size:
                return current.key, current.value
            if index < left_size:
                current = current.left
            else:
                index -= left_size + 1
                current = current.right

    def validate(self):

        def check(node, low, high):
            if node is None:
                return 0, 0
            assert low is None or low < node.key
            assert high is None or node.key < high
            lh, ls = check(node.left, low, node.key)
            rh, rs = check(node.right, node.key, high)
            assert abs(lh - rh) <= 1
            assert node.height == 1 + max(lh, rh)
            assert node.size == 1 + ls + rs
            return node.height, node.size

        return check(self.root, None, None)