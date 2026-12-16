import argparse
import csv
import subprocess
import time
from datetime import datetime


def get_syn_backlog():

    result = subprocess.run(
        [
            "ss",
            "-Hnt",
            "state",
            "syn-recv",
            "( sport = :5000 )"
        ],
        capture_output=True,
        text=True,
        check=True
    )

    return len(result.stdout.splitlines())


def monitor_backlog(output_file, duration, interval):

    start = time.monotonic()

    with open(output_file, "w", newline="") as file:

        writer = csv.writer(file)

        writer.writerow([
            "timestamp",
            "elapsed_seconds",
            "syn_recv_count"
        ])

        while time.monotonic() - start < duration:

            timestamp = datetime.now().isoformat()
            elapsed = time.monotonic() - start
            backlog = get_syn_backlog()

            writer.writerow([
                timestamp,
                round(elapsed, 4),
                backlog
            ])

            file.flush()

            time.sleep(interval)


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument("--output", required=True)
    parser.add_argument("--duration", type=float, required=True)
    parser.add_argument("--interval", type=float, default=1.0)

    args = parser.parse_args()

    monitor_backlog(
        args.output,
        args.duration,
        args.interval
    )