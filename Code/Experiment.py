from Topology import create_network
from Merge import merge_csv, merge_tcp_csv
from SYNanalysis import analyse_syn_rate
import time
from mininet.log import setLogLevel #for at teste fejl
from pathlib import Path
import json
from datetime import datetime
from Server import PROCESSING_DELAY, data
import shutil
from subprocess import TimeoutExpired

#===========================================#
#        Experiment configurations          #
#===========================================#

CLIENT_OFFSET = 0.1                                             #Sekunder mellem klienters start (for at undgå synkronisering)
NUM_CLIENTS = 100                                                 #Antal legitime klienter
DURATION = 300  + CLIENT_OFFSET*NUM_CLIENTS                      #Eksperimentets varighed i sekunder
CLIENT_INTERVAL = 0.5                                           #Gennemsnitlig ventetid mellem requests
CAPTURE_DURATION = DURATION + 15 + CLIENT_OFFSET*NUM_CLIENTS    #Varighed af packet capture


NUM_ATTACKERS = 0                                   #Antal angribere (0 = baseline)
ATTACK_START = 15 + CLIENT_OFFSET*NUM_CLIENTS
ATTACK_DURATION = 60 + CLIENT_OFFSET*NUM_CLIENTS
ATTACK_RATE = 10    #Er dette SYN packets per sekund?


EXPERIMENT_TYPE = "baseline"  #baseline / attack / mitigation

#Network configurations
SERVER_BW = 20      #Mbps
HOST_BW = 20         #Mbps
LINK_DELAY = "5ms"    #delay per link /network delay

#Parallel HTTP configurations
PARALLEL_PROBABILITY = 0.1  #10% sandsynlighed
MAX_EXTRA_CONNECTIONS = 4   #Maksimalt 4 ekstra forbindelser


#Global counter til eksåerimentforsøg
Counter_file = Path("Experiment_Counter.txt")

def get_next_experiment_ID():
    counter_file = Path("Experiment_Counter.txt")

    if counter_file.exists():
        experiment_id = int(counter_file.read_text().strip())
    else:
        experiment_id = 0

    counter_file.write_text(str(experiment_id + 1))

    return experiment_id

#Udfører kommando til at starte server
def start_server(server):

    process = server.popen(
        "python3",
        "Code/Server.py"
    )

    return process

def start_mitigation(server, experiment_dir):

    process = server.popen(
        "python3",
        "Code/Mitigation.py",
        "--log-dir", str(experiment_dir),
        stdout=None,
        stderr=None
    )

    return process

#Udfører kommando til at starte en klient
def start_client(client, duration, experiment_dir, interval):
    process = client.popen(
    "python3",
    "Code/Client.py",
    "--duration", str(duration),
    "--interval", str(interval),
    "--client-id", client.name,
    "--log-dir", str(experiment_dir),
    "--parallel-probability", str(PARALLEL_PROBABILITY),
    "--max-extra-connections", str(MAX_EXTRA_CONNECTIONS),
    stdout=None, #test
    stderr=None #test
    )
    return process

def start_clients(net, num_clients, duration, experiment_dir, interval):
    processes = []

    for i in range(1, num_clients + 1):
        client = net.get(f"client{i}")
        process = start_client(client, duration, experiment_dir, interval)
        processes.append(process)

        if i < num_clients: #OFFSET
            time.sleep(CLIENT_OFFSET)  #Vent mellem klienter for at undgå synkronisering

    return processes

def start_attacker(attacker, duration, rate, experiment_dir):
    process = attacker.popen(
        "python3",
        "Code/Attacker.py",
        "--attacker-id", attacker.name,
        "--duration", str(duration),
        "--rate", str(rate),
        "--log-dir", str(experiment_dir),
        stderr=None,
        stdout=None
    )

    return process


def start_attackers(net, num_attackers, duration, rate, experiment_dir):
    processes = []

    for i in range(1, num_attackers + 1):
        attacker = net.get(f"attacker{i}")

        process = start_attacker(
            attacker,
            duration,
            rate,
            experiment_dir
        )

        processes.append(process)

    return processes



def start_Capture(server, pcap_file, capture_duration):

    process = server.popen(
        "python3",
        "-u",
        "Code/PacketCapture.py",
        "--output",
        str(pcap_file),
        "--duration",
        str(capture_duration),
        stdout=None,
        stderr=None
    )

    return process

def start_system_monitor(server, server_pid, experiment_dir, experiment_id, duration):

    process = server.popen(
        "python3",
        "Code/SystemMonitor.py",
        "--server-pid", str(server_pid),
        "--experiment-dir", str(experiment_dir),
        "--experiment-id", str(experiment_id),
        "--duration", str(duration),
        stdout=None,
        stderr=None
    )

    return process



def save_kernel_stats(server, experiment_dir, phase):

    statistics = server.cmd("nstat -az")

    output_file = (
        Path(experiment_dir) / f"kernel_stats_{phase}.txt"
    )

    output_file.write_text(statistics)


def save_kernel_config(server, experiment_dir):

    settings = {
        "tcp_max_syn_backlog": server.cmd(
            "sysctl -n net.ipv4.tcp_max_syn_backlog"
        ).strip(),

        "tcp_syncookies": server.cmd(
            "sysctl -n net.ipv4.tcp_syncookies"
        ).strip(),

        "somaxconn": server.cmd(
            "sysctl -n net.core.somaxconn"
        ).strip()
    }

    output_file = Path(experiment_dir) / "kernel_config.json"

    with open(output_file, "w") as file:
        json.dump(settings, file, indent=4)


def save_experiment_config(experiment_dir, experiment_id):
    config = {
        "experiment_id": experiment_id,
        "experiment_type": EXPERIMENT_TYPE,
        "timestamp": datetime.now().isoformat(),
        "num_clients": NUM_CLIENTS,
        "num_attackers": NUM_ATTACKERS,
        "duration_seconds": DURATION,
        "client_interval_distribution": "exponential",
        "client_interval_seconds": CLIENT_INTERVAL,
        "client_interval_lambda": 1 / CLIENT_INTERVAL,
        "capture_duration_seconds": CAPTURE_DURATION,
        "attack_start_seconds": ATTACK_START,
        "attack_duration_seconds": ATTACK_DURATION,
        "attack_rate_per_attacker": ATTACK_RATE,
        "server_bandwidth_mbps": SERVER_BW,
        "host_bandwidth_mbps": HOST_BW,
        "link_delay": LINK_DELAY,
        "parallel_probability": PARALLEL_PROBABILITY,
        "max_extra_connections": MAX_EXTRA_CONNECTIONS,
        "server_processing_delay_seconds": PROCESSING_DELAY,
        "response_size_bytes": len(data),
        "client_offset_seconds": CLIENT_OFFSET,
        "http_version": "HTTP/1.1",
    }

    config_path = Path(experiment_dir) / "config.json"

    with open(config_path, "w") as file:
        json.dump(config, file, indent=4)

    print(f"Experiment configuration saved to {config_path}")

def save_experiment_timestamps(
    experiment_dir,
    experiment_start,
    attack_start,
    attack_end,
    experiment_end
):
    timestamps = {
        "experiment_start": experiment_start,
        "attack_start": attack_start,
        "attack_end": attack_end,
        "experiment_end": experiment_end
    }

    timestamps_path = Path(experiment_dir) / "timestamps.json"

    with open(timestamps_path, "w") as file:
        json.dump(timestamps, file, indent=4)

    print(f"Experiment timestamps saved to {timestamps_path}")


def save_experiment_status(experiment_dir, failed_processes):

    status = {
        "valid": len(failed_processes) == 0,
        "failed_processes": failed_processes
    }

    output_file = Path(experiment_dir) / "experiment_status.json"

    with open(output_file, "w") as file:
        json.dump(status, file, indent=4)


def main():

    # Kontrollerer konfigurationen
    if NUM_ATTACKERS > 0 and ATTACK_START + ATTACK_DURATION > DURATION:
        raise ValueError("Attack duration exceeds experiment duration")

    experiment_id = get_next_experiment_ID()

    experiment_dir = (
        Path("logs") / "csv" / f"experiment_{experiment_id:03d}"
    )
    experiment_dir.mkdir(parents=True, exist_ok=True)

    # pcap_dir = Path("logs") / "pcap"
    pcap_dir = Path("/tmp/bachelor_pcap")
    pcap_dir.mkdir(parents=True, exist_ok=True)

    pcap_file = pcap_dir / f"experiment_{experiment_id:03d}.pcap"

    save_experiment_config(experiment_dir, experiment_id)

    net = create_network(
        num_clients=NUM_CLIENTS,
        num_attackers=NUM_ATTACKERS,
        interactive=False,
        server_bw=SERVER_BW,
        host_bw=HOST_BW,
        link_delay=LINK_DELAY
    )

    server_process = None
    monitor_process = None
    capture_process = None
    mitigation_process = None

    try:
        # Starter serveren
        server = net.get("server")
        server_process = start_server(server)
        time.sleep(1)

        if EXPERIMENT_TYPE == "mitigation":
        
            mitigation_process = start_mitigation(
            server,
            experiment_dir
            )

            ready_file = experiment_dir / "mitigation.ready"

            deadline = time.monotonic() + 5

            while not ready_file.exists():

                if mitigation_process.poll() is not None:
                    raise RuntimeError("Mitigation failed to start")

                if time.monotonic() >= deadline:
                    raise RuntimeError("Mitigation startup timed out")

                time.sleep(0.1)

        save_kernel_config(server, experiment_dir)

        save_kernel_stats(
            server,
            experiment_dir,
            "before"
        )

        # Starter system monitorering
        monitor_process = start_system_monitor(
            server,
            server_process.pid,
            experiment_dir,
            experiment_id,
            CAPTURE_DURATION
        )

        # Starter packet capture
        capture_process = start_Capture(
            server,
            pcap_file,
            CAPTURE_DURATION
        )
        time.sleep(1)

        experiment_start = time.perf_counter()
        experiment_start_timestamp = datetime.now().isoformat()


        # Starter legitime klienter
        processes = start_clients(
            net,
            num_clients=NUM_CLIENTS,
            duration=DURATION,
            experiment_dir=experiment_dir,
            interval=CLIENT_INTERVAL
        )

        

        # Starter attackers efter den angivne forsinkelse
        attacker_processes = []
        attack_start_timestamp = None
        attack_end_timestamp = None

        if NUM_ATTACKERS > 0:
            remaining = ATTACK_START - (
                time.perf_counter() - experiment_start
            )

            if remaining > 0:
                time.sleep(remaining)

            print("Starting attackers")

            attack_start_timestamp = datetime.now().isoformat()

            attacker_processes = start_attackers(
                net,
                num_attackers=NUM_ATTACKERS,
                duration=ATTACK_DURATION,
                rate=ATTACK_RATE,
                experiment_dir=experiment_dir
            )

        i = 1
        j = 1

        failed_processes = []

        for process in attacker_processes:

            exit_code = process.wait()
            print(f"Attacker{i} exit code: {exit_code}")

            if exit_code != 0:
                failed_processes.append(f"Attacker{i}")

            i += 1

        if NUM_ATTACKERS > 0:
            attack_end_timestamp = datetime.now().isoformat()

        for process in processes:

            exit_code = process.wait()
            print(f"Client{j} exit code: {exit_code}")

            if exit_code != 0:
                failed_processes.append(f"Client{j}")

            j += 1

        experiment_end_timestamp = datetime.now().isoformat()

        save_kernel_stats(
            server,
            experiment_dir,
            "after"
        )

        save_experiment_timestamps(
            experiment_dir,
            experiment_start_timestamp,
            attack_start_timestamp,
            attack_end_timestamp,
            experiment_end_timestamp
        )

        # Venter på packet capture
        capture_exit_code = capture_process.wait()
        print(f"PacketCapture exit code: {capture_exit_code}")

        monitor_exit_code = monitor_process.wait()
        print(f"SystemMonitor exit code: {monitor_exit_code}")

        # Registrerer eventuelle procesfejl
        if capture_exit_code != 0:
            failed_processes.append("PacketCapture")

        if monitor_exit_code != 0:
            failed_processes.append("SystemMonitor")


        if mitigation_process is not None:

            if mitigation_process.poll() is not None:
                failed_processes.append("Mitigation")

            else:
                mitigation_process.terminate()

                try:
                    exit_code = mitigation_process.wait(timeout=5)

                    if exit_code != 0:
                        failed_processes.append("Mitigation")

                except TimeoutExpired:
                    mitigation_process.kill()
                    mitigation_process.wait()
                    failed_processes.append("Mitigation")


        # Gemmer forsøgets status
        save_experiment_status(
            experiment_dir,
            failed_processes
        )

        if monitor_exit_code != 0:
            raise RuntimeError("System monitoring failed")

        # Kopierer PCAP og capture-statistik til projektmappen
        if capture_exit_code == 0:

            destination = Path("logs") / "pcap"
            destination.mkdir(parents=True, exist_ok=True)

            statistics_file = pcap_file.with_suffix(".stats.txt")

            shutil.copy2(pcap_file, destination)
            shutil.copy2(statistics_file, destination)

            print(f"PCAP and statistics copied to {destination}")

            analyse_syn_rate(
                pcap_file,
                experiment_dir / "syn_rate.csv",
                experiment_start_timestamp,
                experiment_end_timestamp
            )

            print("SYN-rate analysis completed")

            # Sletter midlertidige filer efter succesfuld kopiering
            pcap_file.unlink()
            statistics_file.unlink()
        else:
            raise RuntimeError("Packet capture failed")

    finally:

        for process in [
            mitigation_process,
            monitor_process,
            capture_process,
            server_process
        ]:

            if process is not None and process.poll() is None:

                process.terminate()

                try:
                    process.wait(timeout=5)

                except TimeoutExpired:
                    process.kill()
                    process.wait()

        net.stop()

    merge_csv(experiment_dir, experiment_id)
    merge_tcp_csv(experiment_dir, experiment_id)


if __name__ == "__main__":
    setLogLevel("warning") #test fejl.
    main()