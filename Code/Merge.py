
# Samler klienternes individuelle CSV-filer til én samlet fil
# Gør det nemmere at analysere resultaterne fra hvert eksperiment

import csv
import argparse
from pathlib import Path
import json

def validate_client_files(experiment_dir, suffix):

    log_dir = Path(experiment_dir)

    with open(log_dir / "config.json", "r") as file:
        config = json.load(file)

    num_clients = config["num_clients"]

    expected_files = {
        f"client_client{i}_{suffix}.csv"
        for i in range(1, num_clients + 1)
    }

    actual_files = {
        file.name
        for file in log_dir.glob(f"client_*_{suffix}.csv")
    }

    missing_files = expected_files - actual_files
    unexpected_files = actual_files - expected_files

    if missing_files:
        raise RuntimeError(
            f"Missing client files: {sorted(missing_files)}"
        )

    if unexpected_files:
        raise RuntimeError(
            f"Unexpected client files: {sorted(unexpected_files)}"
        )

def validate_rows(rows, id_field):

    if not rows:
        raise RuntimeError("No measurements found")

    seen = set()

    for row in rows:

        key = (
            row["client_id"],
            row[id_field]
        )

        if key in seen:
            raise RuntimeError(
                f"Duplicate measurement: {key}"
            )

        seen.add(key)

def merge_csv(experiment_dir, experiment_id):
    # Angiver mappen for det specifikke eksperiment
    LOG_DIR = Path(experiment_dir)

    # Den samlede CSV-fil gemmes i samme eksperimentmappe
    OUTPUT_FILE = LOG_DIR / f"merged_results_{experiment_id}.csv"

    # Liste til at gemme alle klienternes målinger
    rows = []

    # Definerer kolonnerne i den samlede CSV-fil
    fieldnames = [
        "timestamp",
        "client_id",
        "request_id",
        "latency_ms",
        "status",
        "error_message"
    ]

    # Finder alle klienternes CSV-filer i eksperimentmappen
    validate_client_files(LOG_DIR, "log")

    files = sorted(LOG_DIR.glob("client_*_log.csv"))

    # Gennemgår alle klienternes CSV-filer
    for file in files:

        # Finder klientens ID ud fra filnavnet
        client_id = file.name.removeprefix("client_").removesuffix("_log.csv")

        # Åbner klientens CSV-fil
        with open(file, "r", newline="") as csvfile:
            reader = list(csv.DictReader(csvfile))

            if not reader:
                raise RuntimeError(
                    f"No measurements found in {file.name}"
                )

            # Gennemgår hver måling fra klienten
            for row in reader:
                rows.append({
                    "timestamp": row["timestamp"],
                    "client_id": client_id,
                    "request_id": row["request_id"],
                    "latency_ms": row["latency_ms"],
                    "status": row["status"],
                    "error_message": row["error_message"]
                })

    validate_rows(rows, "request_id")

    # Sorterer alle målinger efter tidspunkt
    rows.sort(key=lambda row: row["timestamp"])

    # Gemmer alle målinger i én samlet CSV-fil
    with open(OUTPUT_FILE, "w", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

        # Skriver kolonneoverskrifter
        writer.writeheader()

        # Skriver alle klienternes målinger
        writer.writerows(rows)

    # Udskriver information om de samlede resultater
    print(f"Samlet {len(files)} klientfiler.")
    print(f"Samlet {len(rows)} requests.")
    print(f"Resultater gemt i {OUTPUT_FILE}")


def merge_tcp_csv(experiment_dir, experiment_id):

    # Angiver mappen for det specifikke eksperiment
    LOG_DIR = Path(experiment_dir)

    # Den samlede TCP CSV-fil gemmes i samme eksperimentmappe
    OUTPUT_FILE = LOG_DIR / f"merged_tcp_{experiment_id}.csv"

    # Liste til at gemme alle klienternes TCP-målinger
    rows = []

    # Definerer kolonnerne i den samlede CSV-fil
    fieldnames = [
        "timestamp",
        "client_id",
        "connection_id",
        "connection_time_ms",
        "status",
        "error_message"
    ]

    # Finder alle klienternes CSV-filer i eksperimentmappen
    validate_client_files(LOG_DIR, "tcp")

    files = sorted(LOG_DIR.glob("client_*_tcp.csv"))

    # Gennemgår alle klienternes CSV-filer
    for file in files:

        # Finder klientens ID ud fra filnavnet
        client_id = file.name.removeprefix("client_").removesuffix("_tcp.csv")

        # Åbner klientens CSV-fil
        with open(file, "r", newline="") as csvfile:
            reader = list(csv.DictReader(csvfile))

            if not reader:
                raise RuntimeError(
                    f"No measurements found in {file.name}"
                )

            # Gennemgår hver måling fra klienten
            for row in reader:
                rows.append({
                    "timestamp": row["timestamp"],
                    "client_id": client_id,
                    "connection_id": row["connection_id"],
                    "connection_time_ms": row["connection_time_ms"],
                    "status": row["status"],
                    "error_message": row["error_message"]
                })

    validate_rows(rows, "connection_id")

    # Sorterer alle målinger efter tidspunkt
    rows.sort(key=lambda row: row["timestamp"])

    # Gemmer alle målinger i én samlet CSV-fil
    with open(OUTPUT_FILE, "w", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

        # Skriver kolonneoverskrifter
        writer.writeheader()

        # Skriver alle klienternes målinger
        writer.writerows(rows)

    # Udskriver information om de samlede resultater
    print(f"Samlet {len(files)} klientfiler.")
    print(f"Samlet {len(rows)} TCP connection attempts.")
    print(f"Resultater gemt i {OUTPUT_FILE}")



# Udføres kun, når Merge.py køres direkte
if __name__ == "__main__":

    # Opretter parser til kommandolinjeargumenter
    parser = argparse.ArgumentParser(
        description="Merge client CSV files from a specific experiment"
    )

    # Angiver hvilket eksperiment der skal samles
    parser.add_argument(
        "--experiment-id",
        type=int,
        required=True,
        help="ID of the experiment to merge"
    )

    # Indlæser argumenterne
    args = parser.parse_args()

    # Kontrollerer at eksperiment-ID ikke er negativt
    if args.experiment_id < 0:
        parser.error("--experiment-id must be non-negative")

    # Finder mappen for det valgte eksperiment
    experiment_dir = Path("logs/csv") / f"experiment_{args.experiment_id:03d}"

    # Samler klienternes CSV-filer
    merge_csv(experiment_dir, args.experiment_id)

    # Samler klienternes TCP CSV-filer
    merge_tcp_csv(experiment_dir, args.experiment_id)
