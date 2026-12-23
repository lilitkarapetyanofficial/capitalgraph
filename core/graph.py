class Edge:
    __slots__ = ("count", "value")

    def __init__(self):
        self.count = 0
        self.value = 0

class InvestmentGraph:
    def __init__(self):
        self.adj = {}
        self.edge_count = 0
        self.record_count = 0
        self.total_value = 0

    def add(self, record):
        u = ("M", record.manager_cik)
        v = ("S", record.cusip)
        if u not in self.adj:
            self.adj[u] = {}
        if v not in self.adj:
            self.adj[v] = {}
        edge = self.adj[u].get(v)
        if edge is None:
            edge = Edge()
            self.adj[u][v] = edge
            # Store the same edge in both directions
            self.adj[v][u] = edge
            self.edge_count += 1
        edge.count += 1
        edge.value += record.market_value
        self.record_count += 1
        self.total_value += record.market_value

    def remove(self, record):
        u = ("M", record.manager_cik)
        v = ("S", record.cusip)
        edge = self.adj[u][v]
        edge.count -= 1
        edge.value -= record.market_value
        # Remove the edge if no holdings remain
        if edge.count == 0:
            del self.adj[u][v]
            del self.adj[v][u]
            self.edge_count -= 1
            for node in (u, v):
                if not self.adj[node]:
                    del self.adj[node]
        self.record_count -= 1
        self.total_value -= record.market_value

    def bfs(self, source):
        if source not in self.adj:
            return [], {}, {}
        queue = [source]
        distance = {source: 0}
        parent = {source: None}
        front = 0
        # Process the vertices in queue order
        while front < len(queue):
            u = queue[front]
            front += 1
            for v in self.adj[u]:
                # Visit each vertex only once
                if v not in distance:
                    distance[v] = distance[u] + 1
                    parent[v] = u
                    queue.append(v)
        return queue, distance, parent

    def shortest_path(self, source, target):
        _, distance, parent = self.bfs(source)
        if target not in distance:
            return []
        path = []
        current = target
        # Follow the parents back to the source
        while current is not None:
            path.append(current)
            current = parent[current]
        path.reverse()
        return path

    def dfs(self, source):

        if source not in self.adj:
            return {}, {}, {}
        discovery, finish, parent = {source: 1}, {}, {source: None}
        time = 1
        stack = [(source, iter(self.adj[source]))]
        while stack:
            u, neighbors = stack[-1]
            v = next(neighbors, None)
            # Record the finish time after exploring all neighbors
            if v is None:
                stack.pop()
                time += 1
                finish[u] = time
            elif v not in discovery:
                time += 1
                discovery[v] = time
                parent[v] = u
                stack.append((v, iter(self.adj[v])))
        return discovery, finish, parent

    def shared_managers(self, source, k=10):
        from core.analytics import top_k

        if source[0] != "M" or source not in self.adj or k <= 0:
            return []
        # Count the securities shared with each manager
        counts = {}
        for security in self.adj[source]:
            for manager in self.adj[security]:
                if manager != source:
                    counts[manager] = counts.get(manager, 0) + 1
        return top_k(((count, manager) for manager, count in counts.items()), k)

    def components(self):
        visited = set()
        result = []
        # Start a new component from each unvisited vertex
        for source in self.adj:
            if source in visited:
                continue
            group = [source]
            visited.add(source)
            front = 0
            while front < len(group):
                u = group[front]
                front += 1
                for v in self.adj[u]:
                    if v not in visited:
                        visited.add(v)
                        group.append(v)
            result.append(group)
        return result