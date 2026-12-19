import csv
import json
import argparse
import statistics
from pathlib import Path
from datetime import datetime


def load_experiment(experiment_id):

    experiment_dir = (
        Path("logs") / "csv" / f"experiment_{experiment_id:03d}"
    )

    with open(experiment_dir / "experiment_status.json", "r") as file:
        status = json.load(file)

    if status.get("valid") is not True:
        raise RuntimeError(
            f"Experiment {experiment_id} is invalid. "
            f"Failed processes: {status.get('failed_processes')}"
        )

    with open(experiment_dir / "config.json", "r") as file:
        config = json.load(file)

    with open(experiment_dir / "timestamps.json", "r") as file:
        timestamps = json.load(file)

    with open(experiment_dir / f"merged_results_{experiment_id}.csv", "r") as file:
        results = list(csv.DictReader(file))

    with open(experiment_dir / f"merged_tcp_{experiment_id}.csv", "r") as file:
        tcp_results = list(csv.DictReader(file))

    return config, timestamps, results, tcp_results


def calculate_latency(results):

    latencies = [
        float(row["latency_ms"])
        for row in results
        if row["status"] == "SUCCESS"
    ]

    if not latencies:
        return None

    latency_stats = {
        "mean_ms": statistics.mean(latencies),
        "median_ms": statistics.median(latencies),
        "min_ms": min(latencies),
        "max_ms": max(latencies),
        "std_ms": statistics.pstdev(latencies),
        "p95_ms": None,
        "p99_ms": None
    }

    if len(latencies) >= 2:
        percentiles = statistics.quantiles(
            latencies,
            n=100,
            method="inclusive"
        )

        latency_stats["p95_ms"] = percentiles[94]
        latency_stats["p99_ms"] = percentiles[98]

    return latency_stats


def calculate_connection_latency(tcp_results):

    connection_latencies = [
        float(row["connection_time_ms"])
        for row in tcp_results
        if row["status"] == "SUCCESS"
    ]

    if not connection_latencies:
        return None

    latency_stats = {
        "mean_ms": statistics.mean(connection_latencies),
        "median_ms": statistics.median(connection_latencies),
        "min_ms": min(connection_latencies),
        "max_ms": max(connection_latencies),
        "std_ms": statistics.pstdev(connection_latencies),
        "p95_ms": None,
        "p99_ms": None
    }

    if len(connection_latencies) >= 2:
        percentiles = statistics.quantiles(
            connection_latencies,
            n=100,
            method="inclusive"
        )

        latency_stats["p95_ms"] = percentiles[94]
        latency_stats["p99_ms"] = percentiles[98]

    return latency_stats



def calculate_successrate(results):

    total_requests = len(results)

    successful_requests = sum(
        1 for row in results
        if row["status"] == "SUCCESS"
    )

    failed_requests = total_requests - successful_requests

    if total_requests == 0:
        successrate = None
    else:
        successrate = (successful_requests / total_requests) * 100

    return {
        "total_requests": total_requests,
        "successful_requests": successful_requests,
        "failed_requests": failed_requests,
        "successrate_percent": successrate
    }

def calculate_client_availability(results, timestamps, config, interval=5):

    experiment_start = datetime.fromisoformat(
        timestamps["experiment_start"]
    )

    experiment_end = datetime.fromisoformat(
        timestamps["experiment_end"]
    )

    duration = (
        experiment_end - experiment_start
    ).total_seconds()

    num_clients = config["num_clients"]

    intervals = {}

    # Opretter alle komplette måleintervaller
    for start in range(0, int(duration) - interval + 1, interval):

        intervals[start] = {
            "successful_clients": set(),
            "failed_clients": set(),
            "successful_requests": 0,
            "failed_requests": 0
        }

    # Fordeler requests i deres respektive intervaller
    for row in results:

        timestamp = datetime.fromisoformat(row["timestamp"])

        elapsed = (
            timestamp - experiment_start
        ).total_seconds()

        if elapsed < 0:
            continue

        interval_start = int(elapsed // interval) * interval

        if interval_start not in intervals:
            continue

        client_id = row["client_id"]

        if row["status"] == "SUCCESS":

            intervals[interval_start]["successful_clients"].add(
                client_id
            )

            intervals[interval_start]["successful_requests"] += 1

        else:

            intervals[interval_start]["failed_clients"].add(
                client_id
            )

            intervals[interval_start]["failed_requests"] += 1

    availability_results = []

    # Beregner availability for hvert interval
    for start, data in intervals.items():

        successful_clients = len(data["successful_clients"])

        failed_clients = len(data["failed_clients"])

        observed_clients = len(
            data["successful_clients"] |
            data["failed_clients"]
        )

        failed_only_clients = len(
            data["failed_clients"] -
            data["successful_clients"]
        )

        unobserved_clients = num_clients - observed_clients

        availability = (
            successful_clients / num_clients
        ) * 100

        if observed_clients > 0:
            observed_availability = (
                successful_clients / observed_clients
            ) * 100
        else:
            observed_availability = None

        availability_results.append({
        "interval_start": start,
        "interval_end": start + interval,
        "successful_clients": successful_clients,
        "failed_clients": failed_clients,
        "observed_clients": observed_clients,
        "failed_only_clients": failed_only_clients,
        "unobserved_clients": unobserved_clients,
        "clients_without_success": num_clients - successful_clients,
        "successful_requests": data["successful_requests"],
        "failed_requests": data["failed_requests"],
        "availability_percent": availability,
        "observed_availability_percent": observed_availability
    })

    return availability_results



def calculate_connection_successrate(tcp_results):

    total_connections = len(tcp_results)

    successful_connections = sum(
        1 for row in tcp_results
        if row["status"] == "SUCCESS"
    )

    failed_connections = total_connections - successful_connections

    if total_connections == 0:
        successrate = None
        failurerate = None
    else:
        successrate = (successful_connections / total_connections) * 100
        failurerate = (failed_connections / total_connections) * 100

    return {
        "total_connections": total_connections,
        "successful_connections": successful_connections,
        "failed_connections": failed_connections,
        "successrate_percent": successrate,
        "failurerate_percent": failurerate
    }


def calculate_throughput(results, duration):

    successful_requests = sum(
        1 for row in results
        if row["status"] == "SUCCESS"
    )

    if duration <= 0:
        return None

    throughput = successful_requests / duration

    return throughput

def calculate_goodput(results, duration, response_size_bytes):

    if duration <= 0:
        return None

    successful_requests = sum(
        1 for row in results
        if row["status"] == "SUCCESS"
    )

    total_bytes = (
        successful_requests * response_size_bytes
    )

    goodput_mbps = (
        total_bytes * 8 / duration
    ) / 1_000_000

    return goodput_mbps

def calculate_timeouts(results):

    total_requests = len(results)

    timeout_requests = sum(
        1 for row in results
        if row["status"] == "TIMEOUT"
    )

    if total_requests == 0:
        timeout_rate = None
    else:
        timeout_rate = (timeout_requests / total_requests) * 100

    return {
        "timeout_requests": timeout_requests,
        "timeout_rate_percent": timeout_rate
    }


def calculate_connection_timeouts(tcp_results):

    total_connections = len(tcp_results)

    timeout_connections = sum(
        1 for row in tcp_results
        if row["status"] == "TIMEOUT"
    )

    if total_connections == 0:
        timeout_rate = None
    else:
        timeout_rate = (timeout_connections / total_connections) * 100

    return {
        "timeout_connections": timeout_connections,
        "timeout_rate_percent": timeout_rate
    }

def validate_timestamps(timestamps):

    start = datetime.fromisoformat(
        timestamps["experiment_start"]
    )

    end = datetime.fromisoformat(
        timestamps["experiment_end"]
    )

    if end <= start:
        raise ValueError("Invalid experiment duration")

    attack_start = timestamps["attack_start"]
    attack_end = timestamps["attack_end"]

    if attack_start is None and attack_end is None:
        return

    if attack_start is None or attack_end is None:
        raise ValueError("Incomplete attack timestamps")

    attack_start = datetime.fromisoformat(attack_start)
    attack_end = datetime.fromisoformat(attack_end)

    if not start <= attack_start < attack_end <= end:
        raise ValueError("Invalid chronological order")

def split_phases(results, timestamps):

    phases = {
        "before": [],
        "during": [],
        "after": []
    }

    if timestamps["attack_start"] is None:
        return {"baseline": results}

    attack_start = datetime.fromisoformat(
        timestamps["attack_start"]
    )

    attack_end = datetime.fromisoformat(
        timestamps["attack_end"]
    )

    for row in results:

        request_timestamp = datetime.fromisoformat(
            row["timestamp"]
        )

        if request_timestamp < attack_start:
            phases["before"].append(row)

        elif request_timestamp < attack_end:
            phases["during"].append(row)

        else:
            phases["after"].append(row)

    return phases



def calculate_phase_durations(timestamps):

    experiment_start = datetime.fromisoformat(
        timestamps["experiment_start"]
    )

    experiment_end = datetime.fromisoformat(
        timestamps["experiment_end"]
    )

    total_duration = (
        experiment_end - experiment_start
    ).total_seconds()

    if timestamps["attack_start"] is None:
        return {"baseline": total_duration}

    attack_start = datetime.fromisoformat(
        timestamps["attack_start"]
    )

    attack_end = datetime.fromisoformat(
        timestamps["attack_end"]
    )

    return {
        "before": (attack_start - experiment_start).total_seconds(),
        "during": (attack_end - attack_start).total_seconds(),
        "after": (experiment_end - attack_end).total_seconds()
    }

def analyze_phase(results, duration, response_size_bytes):

    return {
        "duration_seconds": duration,
        "latency": calculate_latency(results),
        "successrate": calculate_successrate(results),
        "throughput_req_per_sec": calculate_throughput(
            results, duration
        ),
        "goodput_mbps": calculate_goodput(
            results, duration, response_size_bytes
        ),
        "timeouts": calculate_timeouts(results)
    }

def analyze_tcp_phase(tcp_results, duration):

    return {
        "duration_seconds": duration,
        "connection_latency": calculate_connection_latency(tcp_results),
        "connection_successrate": calculate_connection_successrate(tcp_results),
        "connection_timeouts": calculate_connection_timeouts(tcp_results)
    }


def save_analysis(experiment_id, analysis):

    experiment_dir = (
        Path("logs") / "csv" / f"experiment_{experiment_id:03d}"
    )

    analysis_path = experiment_dir / f"analysis_{experiment_id}.json"

    with open(analysis_path, "w") as file:
        json.dump(analysis, file, indent=4)

    print(f"Analysis saved to {analysis_path}")


def save_client_availability(experiment_id, results):

    experiment_dir = (
        Path("logs") / "csv" /
        f"experiment_{experiment_id:03d}"
    )

    output_path = experiment_dir / "client_availability.csv"

    fieldnames = [
        "interval_start",
        "interval_end",
        "successful_clients",
        "failed_clients",
        "observed_clients",
        "failed_only_clients",
        "unobserved_clients",
        "clients_without_success",
        "successful_requests",
        "failed_requests",
        "availability_percent",
        "observed_availability_percent"
    ]

    with open(output_path, "w", newline="") as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames
        )

        writer.writeheader()
        writer.writerows(results)

    print(f"Client availability saved to {output_path}")



def main():

    parser = argparse.ArgumentParser(
        description="Analyze experiment results"
    )

    parser.add_argument(
        "--experiment-id",
        type=int,
        required=True,
        help="ID of the experiment to analyze"
    )

    args = parser.parse_args()

    config, timestamps, results, tcp_results = load_experiment(
        args.experiment_id
    )

    validate_timestamps(timestamps)

    phases = split_phases(results, timestamps)
    tcp_phases = split_phases(tcp_results, timestamps)

    phase_durations = calculate_phase_durations(timestamps)

    total_duration = sum(phase_durations.values())

    analysis = {
        "experiment_id": args.experiment_id,
        "config": config,
        "timestamps": timestamps,
        "overall": analyze_phase(
            results,
            total_duration,
            config["response_size_bytes"]
        ),
        "phases": {},
        "tcp_overall": analyze_tcp_phase(tcp_results, total_duration),
        "tcp_phases": {}
    }

    # Analyserer HTTP-målinger for hver fase
    for phase_name, phase_results in phases.items():

        analysis["phases"][phase_name] = analyze_phase(
            phase_results,
            phase_durations[phase_name],
            config["response_size_bytes"]
        )

    # Analyserer TCP-målinger for hver fase
    for phase_name, phase_results in tcp_phases.items():
    
        analysis["tcp_phases"][phase_name] = analyze_tcp_phase(
            phase_results,
            phase_durations[phase_name]
        )


    save_analysis(args.experiment_id, analysis)


    client_availability = calculate_client_availability(
        results,
        timestamps,
        config,
        interval=5
    )

    save_client_availability(
        args.experiment_id,
        client_availability
    )


    print(json.dumps(analysis, indent=4))


if __name__ == "__main__":
    main()