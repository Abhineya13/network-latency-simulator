# Network Latency Simulator

A small Python simulation of packet transmission, queueing, propagation and processing delay on a single FIFO network link. It demonstrates how congestion affects latency and packet drops using reproducible synthetic traffic.

## Features

- Configurable bandwidth, packet size, arrival rate and finite queue.
- Mean, 95th-percentile and maximum one-way latency.
- Packet loss and average queueing delay.
- Optional CSV export and built-in self-tests.
- No third-party dependencies; Python 3.8+.

## Run

```bash
python latency_simulator.py
python latency_simulator.py --rate 1400 --bandwidth 10 --buffer 20
python latency_simulator.py --csv results.csv
python latency_simulator.py --self-test
```

Transmission delay is packet bits divided by link bandwidth. Packets wait in FIFO order; packets arriving when the waiting buffer and transmitter are occupied are dropped. Propagation and processing are fixed per-packet delays outside the transmission queue.

Try increasing the arrival rate above the link capacity to see queueing and drops. The random seed makes comparisons reproducible. The model is a teaching example, not a measurement of a real network; it does not simulate TCP congestion control, retransmissions, multiple hops or variable packet sizes.
