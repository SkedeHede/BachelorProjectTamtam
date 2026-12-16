import subprocess
import psutil
import csv
import time
import argparse

from pathlib import Path
from datetime import datetime

SERVER_PORT = 5000

MONITOR_INTERVAL = 1.0

FIELDNAMES = [
    "timestamp",
    "syn_recv_count",
    "established_count",
    "accept_queue_current",
    "accept_queue_max",
    "listen_drops",
    "listen_overflows",
    "syncookies_sent",
    "syncookies_recv",
    "syncookies_failed",
    "system_cpu_percent",
    "server_cpu_percent",
    "system_memory_used_mb",
    "system_memory_percent",
    "server_memory_rss_mb",
    "server_memory_percent",
    "syn_queue_drops",
    "syn_queue_cookies",
    "embryonic_resets",
]

CUMULATIVE_COUNTERS = [
    "listen_drops",
    "listen_overflows",
    "syncookies_sent",
    "syncookies_recv",
    "syncookies_failed",
    "syn_queue_drops",
    "syn_queue_cookies",
    "embryonic_resets"
]

FIELDNAMES += [
    "elapsed_seconds",
    "sample_interval_seconds"
]

FIELDNAMES += [
    f"{name}_delta"
    for name in CUMULATIVE_COUNTERS
]

FIELDNAMES += [
    f"{name}_per_sec"
    for name in CUMULATIVE_COUNTERS
]


def get_syn_recv_count():

    result = subprocess.run(
        [
            "ss",
            "-Htn",
            "state",
            "syn-recv",
            f"( sport = :{SERVER_PORT} )"
        ],
        capture_output=True,
        text=True,
        check=True
    )

    syn_recv_count = len(result.stdout.splitlines())

    return syn_recv_count


def get_established_count():

    result = subprocess.run(
        [
            "ss",
            "-Htn",
            "state",
            "established",
            f"( sport = :{SERVER_PORT} )"
        ],
        capture_output=True,
        text=True,
        check=True
    )

    established_count = len(result.stdout.splitlines())

    return established_count


def get_accept_queue():
    result = subprocess.run(
        [
            "ss",
            "-Hltn",
            f"( sport = :{SERVER_PORT} )"
        ],
        capture_output=True,
        text=True,
        check=True
    )

    columns = result.stdout.split()

    if not columns:
        return {
            "accept_queue_current": None,
            "accept_queue_max": None
        }
    
    current = int(columns[1])
    maximum = int(columns[2])

    return {
        "accept_queue_current": current,
        "accept_queue_max": maximum
    }


def get_listen_drops():

    stats = get_tcp_ext_stats()

    if "ListenDrops" in stats:
        return int(stats["ListenDrops"])

    return None


def get_tcp_ext_stats():

    with open("/proc/net/netstat", "r") as file:
        lines = file.readlines()

    for i in range(len(lines) - 1):
        if lines[i].startswith("TcpExt:"):
            headers = lines[i].strip().split()[1:]
            values = lines[i + 1].strip().split()[1:]

            tcp_ext_stats = dict(zip(headers, values))

            return tcp_ext_stats

    return {}


def get_listen_overflows():

    stats = get_tcp_ext_stats()

    if "ListenOverflows" in stats:
        return int(stats["ListenOverflows"])

    return None


def get_syn_queue_stats():

    stats = get_tcp_ext_stats()

    return {
        "syn_queue_drops": int(stats["TCPReqQFullDrop"])
            if "TCPReqQFullDrop" in stats else None,

        "syn_queue_cookies": int(stats["TCPReqQFullDoCookies"])
            if "TCPReqQFullDoCookies" in stats else None,

        "embryonic_resets": int(stats["EmbryonicRsts"])
            if "EmbryonicRsts" in stats else None
    }


def get_syn_cookies():

    stats = get_tcp_ext_stats()

    return {
        "syncookies_sent": int(stats["SyncookiesSent"]) if "SyncookiesSent" in stats else None,
        "syncookies_recv": int(stats["SyncookiesRecv"]) if "SyncookiesRecv" in stats else None,
        "syncookies_failed": int(stats["SyncookiesFailed"]) if "SyncookiesFailed" in stats else None
    }


def get_cpu_usage(server_process):

    system_cpu = psutil.cpu_percent(interval=None)
    server_cpu = server_process.cpu_percent(interval=None)

    return {
        "system_cpu_percent": system_cpu,
        "server_cpu_percent": server_cpu
    }


def get_memory_usage(server_process):

    system_memory = psutil.virtual_memory()
    server_memory = server_process.memory_info()

    return {
        "system_memory_used_mb": system_memory.used / (1024 ** 2),
        "system_memory_percent": system_memory.percent,
        "server_memory_rss_mb": server_memory.rss / (1024 ** 2),
        "server_memory_percent": server_process.memory_percent()
    }


def collect_metrics(server_process):

    metrics = {
        "timestamp": datetime.now().isoformat(),
        "syn_recv_count": get_syn_recv_count(),
        "established_count": get_established_count(),
        "listen_drops": get_listen_drops(),
        "listen_overflows": get_listen_overflows()
    }

    metrics.update(get_accept_queue())
    metrics.update(get_syn_cookies())
    metrics.update(get_syn_queue_stats())
    metrics.update(get_cpu_usage(server_process))
    metrics.update(get_memory_usage(server_process))


    return metrics

def calculate_counter_deltas(current, previous, elapsed):

    results = {}

    for name in CUMULATIVE_COUNTERS:

        current_value = current.get(name)
        previous_value = previous.get(name)

        if (
            current_value is None
            or previous_value is None
            or elapsed <= 0
            or current_value < previous_value
        ):
            results[f"{name}_delta"] = None
            results[f"{name}_per_sec"] = None

        else:

            delta = current_value - previous_value

            results[f"{name}_delta"] = delta

            results[f"{name}_per_sec"] = round(
                delta / elapsed, 4
            )

    return results


def monitor_system(
    server_pid,
    experiment_dir,
    experiment_id,
    duration
):

    server_process = psutil.Process(server_pid)

    psutil.cpu_percent(interval=None)
    server_process.cpu_percent(interval=None)

    csv_file_path = (
        Path(experiment_dir)
        / f"system_metrics_{experiment_id}.csv"
    )

    with open(csv_file_path, mode="w", newline="") as csvfile:

        writer = csv.DictWriter(
            csvfile,
            fieldnames=FIELDNAMES
        )

        writer.writeheader()

        start_time = time.monotonic()

        previous_metrics = None
        previous_time = None

        while time.monotonic() - start_time < duration:

            metrics = collect_metrics(server_process)

            current_time = time.monotonic()

            metrics["elapsed_seconds"] = round(
                current_time - start_time, 4
            )

            if previous_metrics is not None and previous_time is not None:

                elapsed = current_time - previous_time

                metrics["sample_interval_seconds"] = round(
                    elapsed, 4
                )

                metrics.update(
                    calculate_counter_deltas(
                        metrics,
                        previous_metrics,
                        elapsed
                    )
                )

            else:

                metrics["sample_interval_seconds"] = None

                for name in CUMULATIVE_COUNTERS:

                    metrics[f"{name}_delta"] = None
                    metrics[f"{name}_per_sec"] = None

            writer.writerow(metrics)
            csvfile.flush()

            previous_metrics = metrics.copy()
            previous_time = current_time

            time.sleep(MONITOR_INTERVAL)




if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument("--server-pid", type=int, required=True)
    parser.add_argument("--experiment-dir", type=str, required=True)
    parser.add_argument("--experiment-id", type=int, required=True)
    parser.add_argument("--duration", type=float, required=True)

    args = parser.parse_args()

    monitor_system(
        args.server_pid,
        args.experiment_dir,
        args.experiment_id,
        args.duration
    )