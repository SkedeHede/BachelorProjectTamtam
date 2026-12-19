#detection undersøger SYN pakker
#Hvis ip flagges, kald mitigate()
#token bucket oprettes for flagged ip
#allow_packet() undersøger, om IP-adressen har en tilgængelig token.
#Pakken accepteres eller droppes.

import time
import argparse
import subprocess
import signal
import csv

from pathlib import Path
from scapy.all import IP

from Detection_thresh import (
    process_packet,
    SERVER_IP,
    SERVER_PORT,
    INTERFACE
)

BUCKET_CAPACITY = 4
REFILL_RATE = 1 / 5

buckets = {}


class TokenBucket:

    def __init__(self):
        self.tokens = float(BUCKET_CAPACITY)
        self.last_refill = time.monotonic()

        self.allowed = 0
        self.dropped = 0

    def allow(self):

        now = time.monotonic()

        elapsed = now - self.last_refill

        # Refill tokens
        self.tokens = min(
            BUCKET_CAPACITY,
            self.tokens + elapsed * REFILL_RATE
        )

        self.last_refill = now

        # Tjek om der er en token tilgængelig
        if self.tokens >= 1:
            self.tokens -= 1
            self.allowed += 1
            return True

        self.dropped += 1
        return False


def mitigate(source_ip):

    if source_ip not in buckets:

        buckets[source_ip] = TokenBucket()

        print(
            f"Mitigation activated for {source_ip}",
            flush=True
        )


def allow_packet(source_ip):

    # IP er ikke flagget
    if source_ip not in buckets:
        return True

    # IP er flagget
    return buckets[source_ip].allow()

def handle_packet(queued_packet):

    packet = IP(queued_packet.get_payload())
    source_ip = packet.src

    # Detection undersøger pakken
    process_packet(
        packet,
        on_suspicious=mitigate
    )

    # Mitigation træffer beslutningen
    if allow_packet(source_ip):
        queued_packet.accept()

    else:
        queued_packet.drop()

def save_mitigation_stats(experiment_dir): #til logning

    output_file = Path(experiment_dir) / "mitigation_stats.csv"

    with open(output_file, "w", newline="") as file:

        writer = csv.writer(file)

        writer.writerow([
            "source_ip",
            "allowed_syn",
            "dropped_syn"
        ])

        for source_ip, bucket in buckets.items():

            writer.writerow([
                source_ip,
                bucket.allowed,
                bucket.dropped
            ])

def stop_mitigation(signum, frame):
    raise SystemExit(0)


def start_mitigation(experiment_dir):

    from netfilterqueue import NetfilterQueue

    signal.signal(signal.SIGTERM, stop_mitigation)

    queue = NetfilterQueue()
    queue.bind(1, handle_packet)

    # Kun indkommende SYN-pakker til serveren
    rule = [
        "-i", INTERFACE,
        "-d", SERVER_IP,
        "-p", "tcp",
        "--dport", str(SERVER_PORT),
        "--syn",
        "-j", "NFQUEUE",
        "--queue-num", "1"
    ]

    rule_installed = False

    ready_file = Path(experiment_dir) / "mitigation.ready"

    try:

        subprocess.run(
            ["iptables", "-I", "INPUT"] + rule,
            check=True
        )

        rule_installed = True

        ready_file.touch()

        print("Mitigation started", flush=True)

        queue.run()

    finally:

        try:
            if rule_installed:
                subprocess.run(
                    ["iptables", "-D", "INPUT"] + rule,
                    check=True
                )
        finally:
            queue.unbind()
            ready_file.unlink(missing_ok=True)
            save_mitigation_stats(experiment_dir)


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--log-dir",
        required=True
    )

    args = parser.parse_args()

    start_mitigation(args.log_dir)