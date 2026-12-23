class MinHeap:
    def __init__(self):
        self.data = []

    def add(self, item):
        self.data.append(item)
        i = len(self.data) - 1
        while i > 0:
            p = (i - 1) // 2
            if self.data[p] <= self.data[i]:
                break
            self.data[p], self.data[i] = self.data[i], self.data[p]
            i = p

    def remove_min(self):
        result = self.data[0]
        last = self.data.pop()
        if self.data:
            self.data[0] = last
            i = 0
            while 2 * i + 1 < len(self.data):
                child = 2 * i + 1
                if child + 1 < len(self.data) and self.data[child + 1] < self.data[child]:
                    child += 1
                if self.data[i] <= self.data[child]:
                    break
                self.data[i], self.data[child] = self.data[child], self.data[i]
                i = child
        return result

def top_k(items, k):
    heap = MinHeap()
    if k <= 0:
        return []
    for item in items:
        if len(heap.data) < k:
            heap.add(item)
        elif item > heap.data[0]:
            heap.remove_min()
            heap.add(item)
    result = []
    while heap.data:
        result.append(heap.remove_min())
    result.reverse()
    return result