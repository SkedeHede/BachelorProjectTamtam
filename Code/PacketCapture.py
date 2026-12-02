
import argparse
import subprocess
import signal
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

# Starter packet capture med tcpdump
capture = subprocess.Popen(
    [
        "tcpdump",
        "-i", "server-eth0",
        "-nn",
        "-s", "0",
        "-B", "65536",
        "-w", str(output_file),
        "tcp port 5000"
    ],
    stderr=subprocess.PIPE,
    text=True
)

try:
    # Opfanger pakker i den angivne varighed
    _, statistics = capture.communicate(
        timeout=args.duration
    )

except (subprocess.TimeoutExpired, KeyboardInterrupt):

    # Stopper tcpdump og modtager capture-statistik
    capture.send_signal(signal.SIGINT)
    _, statistics = capture.communicate()

# Gemmer capture-statistik
statistics_file = output_file.with_suffix(".stats.txt")
statistics_file.write_text(statistics, encoding="utf-8")

print(statistics)

# Kontrollerer om tcpdump afsluttede korrekt
if capture.returncode != 0:
    raise RuntimeError(
        f"tcpdump failed with exit code {capture.returncode}"
    )

print(f"PCAP file saved to {output_file}")
print(f"Capture statistics saved to {statistics_file}")
