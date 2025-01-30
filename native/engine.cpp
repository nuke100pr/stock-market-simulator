#include <algorithm>
#include <chrono>
#include <cstdint>
#include <iostream>
#include <map>
#include <mutex>
#include <thread>
#include <vector>
using I = int64_t;
struct Order {
  I seq, owner, price, qty;
};
struct Fill {
  I seq, qty, price;
};
static std::mutex lanes[64];
// Input comes from a transaction snapshot, ordered by database sequence.
// Per-level vectors preserve FIFO and remain valid throughout traversal.
extern "C" I match(I lane, I buy, I owner, I bound, I qty, const Order *rows,
                   I n, Fill *out, I *self) noexcept {
  try {
    std::lock_guard guard(lanes[uint64_t(lane) % 64]);
    std::map<I, std::vector<const Order *>> levels;
    for (I i = 0; i < n; ++i) {
      auto &r = rows[i];
      if (buy ? r.price <= bound : r.price >= bound)
        levels[buy ? r.price : -r.price].push_back(&r);
    }
    I count = 0;
    *self = 0;
    for (auto &[price, orders] : levels) {
      for (auto r : orders) {
        if (!qty)
          return count;
        if (r->owner == owner) {
          *self = 1;
          return count;
        }
        auto take = std::min(qty, r->qty);
        out[count++] = {r->seq, take, r->price};
        qty -= take;
      }
    }
    return count;
  } catch (...) {
    return -1;
  }
}
// Portfolio totals checked before conversion to the API's safe integer range.
struct Position {
  I qty, mark, basis, realised;
};
extern "C" int value(I cash, const Position *rows, I n, I *out) {
  __int128 gross = 0, basis = 0, realized = 0, largest = 0;
  for (I i = 0; i < n; i++) {
    auto p = rows[i];
    auto amount = __int128(p.qty) * p.mark;
    gross += amount;
    basis += p.basis;
    realized += p.realised;
    largest = std::max(largest, amount);
  }
  auto equity = gross + cash;
  if (equity > 9007199254740991LL || basis > 9007199254740991LL ||
      realized > 9007199254740991LL || realized < -9007199254740991LL)
    return -1;
  out[0] = equity;
  out[1] = basis;
  out[2] = realized;
  out[3] = gross - basis;
  out[4] = equity ? gross * 10000 / equity : 0;
  out[5] = equity ? largest * 10000 / equity : 0;
  return 0;
}
#ifdef BENCH
int main() {
  using clock = std::chrono::steady_clock;
  for (int depth : {10, 100, 1000}) {
    std::vector<std::thread> workers;
    std::vector<std::vector<I>> samples(4);
    auto start = clock::now();
    for (int j = 0; j < 4; j++)
      workers.emplace_back([&, j] {
        std::vector<Order> orders;
        for (int i = 0; i < depth; i++)
          orders.push_back({i, 1, 100 + i, 1});
        std::vector<Fill> fills(depth);
        for (int i = 0; i < 5100; i++) {
          I self;
          auto t = clock::now();
          if (match(j, 1, 2, 2000, depth, orders.data(), depth, fills.data(),
                    &self) != depth)
            std::abort();
          if (i >= 100)
            samples[j].push_back(
                std::chrono::duration_cast<std::chrono::nanoseconds>(
                    clock::now() - t)
                    .count());
        }
      });
    for (auto &w : workers)
      w.join();
    auto elapsed = std::chrono::duration<double>(clock::now() - start).count();
    std::vector<I> all;
    for (auto &s : samples)
      all.insert(all.end(), s.begin(), s.end());
    std::sort(all.begin(), all.end());
    std::cout << depth << " levels, ns p50/p95/p99 " << all[10000] << " "
              << all[19000] << " " << all[19800] << ", calls/s incl warmup "
              << int(20400 / elapsed) << "\n";
  }
}
#endif
