import csv
from collections import Counter
from scapy.all import IP, TCP, PcapReader
from Detection_thresh import is_syn_packet
from datetime import datetime
import math


def analyse_syn_rate(pcap_file, output_file,
                     experiment_start, experiment_end):

    start = datetime.fromisoformat(
        experiment_start
    ).timestamp()

    end = datetime.fromisoformat(
        experiment_end
    ).timestamp()

    duration = math.ceil(end - start)
    syn_counts = Counter()

    with PcapReader(str(pcap_file)) as packets:

        for packet in packets:

            if is_syn_packet(packet):

                timestamp = float(packet.time)

                if start <= timestamp < end:

                    second = int(timestamp - start)
                    syn_counts[second] += 1

    with open(output_file, "w", newline="") as file:

        writer = csv.writer(file)

        writer.writerow([
            "second",
            "syn_count",
            "syn_rate"
        ])

        for second in range(duration):

            interval = min(1.0, end - start - second)

            writer.writerow([
                second,
                syn_counts[second],
                syn_counts[second] / interval
            ])