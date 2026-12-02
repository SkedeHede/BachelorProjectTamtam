from scapy.all import rdpcap, IP, TCP
from pathlib import Path


SERVER_IP = "10.0.0.1"
SERVER_PORT = 5000

WINDOW_SIZE = 1.0
THRESHOLD = 50


def load_packets(pcap_file):
    packets = rdpcap(str(pcap_file))
    return packets


def is_syn_packet(packet): #tjekker om det er en syn pakke der er sent. 
    if IP not in packet or TCP not in packet:
        return False

    if packet[IP].dst != SERVER_IP:
        return False

    if packet[TCP].dport != SERVER_PORT:
        return False

    flags = int(packet[TCP].flags)

    syn = bool(flags & 0x02) #hex for syn
    ack = bool(flags & 0x10) #hex for ack

    return syn and not ack


def count_syn_packets(packets): #tæller alle syn pakker sendt til serveren
    syn_count = 0

    for packet in packets: #går igennem alle pakker
        if is_syn_packet(packet):
            syn_count += 1

    return syn_count

def count_syn_per_source(packets): #tjekker hvor mange syn pakker en klient har sendt
    syn_counts = {}

    for packet in packets:
        if is_syn_packet(packet):

            source_ip = packet[IP].src

            if source_ip not in syn_counts:
                syn_counts[source_ip] = 0

            syn_counts[source_ip] += 1

    return syn_counts

if __name__ == "__main__":
    packets = load_packets("../logs/pcap/experiment_008.pcap") #test på eks 8

    syn_count = count_syn_packets(packets)
    syn_counts = count_syn_per_source(packets)

    print(f"Total packets: {len(packets)}")
    print(f"SYN packets: {syn_count}")

    print("\nSYN packets per source IP:")

    for source_ip, count in syn_counts.items():
        print(f"{source_ip}: {count}")