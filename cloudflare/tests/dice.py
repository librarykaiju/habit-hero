"""The same rolls on both servers, so their answers can be compared."""


class Dice:
    def __init__(self):
        self.state = 20261227

    def random(self):
        self.state = (self.state * 1103515245 + 12345) % 2**31
        return self.state / 2**31

    def choice(self, items):
        return items[int(self.random() * len(items))]

    def choices(self, population, weights=None, k=1):
        weights = weights or [1] * len(population)
        out = []
        for _ in range(k):
            left = self.random() * sum(weights)
            for item, weight in zip(population, weights):
                left -= weight
                if left < 0:
                    break
            out.append(item)
        return out
