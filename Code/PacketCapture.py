from scapy.all import sniff, PcapWriter

import argparse
from pathlib import Path

parser = argparse.ArgumentParser(
    description="Capture TCP packets from Mininet server"
)

parser.add_argument(
    "--output",
    type=str,
    default="logs/pcap/captured_packets.pcap",
    help="Path to the output PCAP file"
)

parser.add_argument(
    "--duration",
    type=float,
    default=310,
    help="Duration of packet capture in seconds"
)

args = parser.parse_args()

output_file = Path(args.output)
output_file.parent.mkdir(parents=True, exist_ok=True)

# Opfang de pakker i angivet tidsrum.
with PcapWriter(args.output, append=False, sync=True) as writer:
    sniff(
        iface="server-eth0",
        filter="tcp port 5000",
        timeout=args.duration,
        prn=writer.write,
        store=False
    )

print(f"PCAP file saved to {output_file}")