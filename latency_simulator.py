"""Simulate packet latency and congestion on a single FIFO network link."""

import argparse
import csv
import math
import random
import statistics
from collections import deque
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Packet:
    arrival_ms: float
    size_bytes: int


@dataclass(frozen=True)
class Result:
    packet: int
    arrival_ms: float
    size_bytes: int
    dropped: bool
    queue_ms: float = 0.0
    transmission_ms: float = 0.0
    latency_ms: float = 0.0


def simulate(packets, bandwidth_mbps=10, propagation_ms=5,
             processing_ms=0.2, buffer_packets=10):
    """Model one outgoing link, with a finite waiting queue."""
    if (not all(math.isfinite(x) for x in
                (bandwidth_mbps, propagation_ms, processing_ms))
            or bandwidth_mbps <= 0 or propagation_ms < 0
            or processing_ms < 0 or buffer_packets < 0):
        raise ValueError("Invalid link configuration.")

    outstanding = deque()
    results = []
    previous_arrival = -1.0

    for index, packet in enumerate(packets, start=1):
        arrival = packet.arrival_ms
        if (not math.isfinite(arrival) or arrival < 0
                or arrival < previous_arrival or packet.size_bytes <= 0):
            raise ValueError("Packets need sorted nonnegative times and positive sizes.")
        previous_arrival = arrival

        # Completed transmissions no longer consume queue capacity.
        while outstanding and outstanding[0] <= arrival:
            outstanding.popleft()

        # One packet can be transmitting in addition to the waiting buffer.
        if len(outstanding) >= buffer_packets + 1:
            results.append(Result(index, arrival, packet.size_bytes, True))
            continue

        start = max(arrival, outstanding[-1]) if outstanding else arrival
        transmission = packet.size_bytes * 8 / (bandwidth_mbps * 1000)
        finish = start + transmission
        outstanding.append(finish)
        waiting = start - arrival
        latency = waiting + transmission + propagation_ms + processing_ms
        results.append(Result(index, arrival, packet.size_bytes, False,
                              waiting, transmission, latency))
    return results


def generate_packets(count, arrival_rate, size, seed):
    """Generate reproducible Poisson arrivals with exponentially spaced gaps."""
    if (count < 1 or not math.isfinite(arrival_rate)
            or arrival_rate <= 0 or size <= 0):
        raise ValueError("Count, arrival rate and packet size must be positive.")
    rng = random.Random(seed)
    arrival = 0.0
    packets = []
    for _ in range(count):
        arrival += rng.expovariate(arrival_rate) * 1000
        packets.append(Packet(arrival, size))
    return packets


def percentile(values, fraction):
    """Linearly interpolate the requested percentile."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower)


def summarize(results):
    delivered = [row for row in results if not row.dropped]
    dropped = len(results) - len(delivered)
    print(f"Packets sent: {len(results)}")
    print(f"Delivered:    {len(delivered)}")
    loss = 100 * dropped / len(results) if results else 0
    print(f"Dropped:      {dropped} ({loss:.2f}%)")
    if not delivered:
        return
    latencies = [row.latency_ms for row in delivered]
    waits = [row.queue_ms for row in delivered]
    print(f"Mean latency: {statistics.mean(latencies):.3f} ms")
    print(f"P95 latency:  {percentile(latencies, 0.95):.3f} ms")
    print(f"Max latency:  {max(latencies):.3f} ms")
    print(f"Mean queue:   {statistics.mean(waits):.3f} ms")


def export_csv(results, path):
    with path.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["packet", "arrival_ms", "size_bytes", "status",
                         "queue_ms", "transmission_ms", "latency_ms"])
        for row in results:
            values = ["", "", ""] if row.dropped else [
                f"{row.queue_ms:.6f}", f"{row.transmission_ms:.6f}",
                f"{row.latency_ms:.6f}"]
            writer.writerow([row.packet, f"{row.arrival_ms:.6f}",
                             row.size_bytes, "dropped" if row.dropped else "delivered",
                             *values])


def self_test():
    # 1,000 bytes at 1 Mbps takes 8 ms to transmit.
    rows = simulate([Packet(0, 1000), Packet(1, 1000), Packet(2, 1000),
                     Packet(8, 1000)], bandwidth_mbps=1, propagation_ms=2,
                    processing_ms=1, buffer_packets=1)
    assert rows[0].latency_ms == 11
    assert rows[1].queue_ms == 7
    assert rows[1].latency_ms == 18
    assert rows[2].dropped
    assert rows[3].queue_ms == 8
    assert not rows[3].dropped

    no_queue = simulate([Packet(0, 1000), Packet(0, 1000)],
                        bandwidth_mbps=1, buffer_packets=0)
    assert no_queue[1].dropped
    idle = simulate([Packet(0, 1000), Packet(100, 1000)], bandwidth_mbps=1)
    assert idle[1].queue_ms == 0
    assert percentile([0, 10], 0.95) == 9.5
    assert generate_packets(10, 500, 1000, 42) == generate_packets(10, 500, 1000, 42)
    try:
        simulate([Packet(2, 1000), Packet(1, 1000)])
    except ValueError:
        pass
    else:
        raise AssertionError("Unsorted arrivals were accepted")
    print("All self-tests passed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--packets", type=int, default=500)
    parser.add_argument("--rate", type=float, default=800, help="Packets per second")
    parser.add_argument("--size", type=int, default=1500, help="Packet size in bytes")
    parser.add_argument("--bandwidth", type=float, default=10, help="Link rate in Mbps")
    parser.add_argument("--propagation", type=float, default=5, help="One-way delay in ms")
    parser.add_argument("--processing", type=float, default=0.2, help="Fixed delay in ms")
    parser.add_argument("--buffer", type=int, default=10, help="Waiting queue capacity")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--csv", type=Path, help="Export results to a new CSV file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    try:
        packets = generate_packets(args.packets, args.rate, args.size, args.seed)
        results = simulate(packets, args.bandwidth, args.propagation,
                           args.processing, args.buffer)
        print(f"Offered load: {args.rate * args.size * 8 / 1e6:.3f} Mbps")
        summarize(results)
        if args.csv:
            export_csv(results, args.csv)
            print(f"Exported {args.csv}")
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
