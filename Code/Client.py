#Implementerer legitime HTTP-klienter, som sender GET-requests til serveren og måler latenstid
import time         #Bruges til tidsmåling og pauser mellem requests
import argparse     #Bruges til at angive parametre ved kørsel af programmet
import http.client  #Bruges til at sende HTTP-requests og modtage HTTP-responses
import socket       #Bruges til at håndtere netværksforbindelser

#Importerer nødvendige biblioteker til at gemme i CSV-filer
import csv
from datetime import datetime
from pathlib import Path

#Imports for offset og randomization
import random

#Import for threading
import threading


#Serverens IP og port i Mininet
SERVER_IP = "10.0.0.1"
SERVER_PORT = 5000

MIN_REQUESTS_PER_CONNECTION = 10
MAX_REQUESTS_PER_CONNECTION = 30

CSV_LOCK = threading.Lock() #threading safety


""" brugt til at teste HTTP1.1 persistent connections i stedet for HTTP1.0. 
def test_persistent_connection():

    connection = http.client.HTTPConnection(
        SERVER_IP, SERVER_PORT, timeout=5
    )

    try:
        for i in range(3):

            connection.request("GET", "/")

            response = connection.getresponse()
            data = response.read()

            print(
                f"Request {i + 1}: "
                f"HTTP {response.status}, "
                f"{len(data)} bytes"
            )

            print(f"Socket: {connection.sock.getsockname()}")

    finally:
        connection.close()
"""

class PersistentConnection:

    def __init__(self, client_id, log_dir):
        self.connection = None
        self.reader = None

        self.client_id = client_id
        self.log_dir = log_dir
        self.connection_id = 0
        self.requests_sent = 0 #counter for at kunne disconnect efter random antal
        self.request_limit = random.randint(
            MIN_REQUESTS_PER_CONNECTION, #10
            MAX_REQUESTS_PER_CONNECTION #30
        )

    def connect(self):

        # Opretter kun en TCP-forbindelse, hvis der ikke findes en
        if self.connection is None:

            self.connection_id += 1
            connection_start = time.perf_counter()

            try:
                self.connection = socket.create_connection(
                    (SERVER_IP, SERVER_PORT), timeout=5
                )

                connection_end = time.perf_counter()
                connection_time_ms = (connection_end - connection_start) * 1000

            except OSError as error:

                connection_end = time.perf_counter()
                connection_time_ms = (connection_end - connection_start) * 1000

                if isinstance(error, TimeoutError):
                    status = "TIMEOUT"
                else:
                    status = "FAILED"

                log_connection(
                    client_id=self.client_id,
                    connection_id=self.connection_id,
                    connection_time_ms=connection_time_ms,
                    status=status,
                    log_dir=self.log_dir,
                    error_message=str(error)
                )

                raise

            log_connection(
                client_id=self.client_id,
                connection_id=self.connection_id,
                connection_time_ms=connection_time_ms,
                status="SUCCESS",
                log_dir=self.log_dir
            )

            self.reader = self.connection.makefile("rb")


    def close(self):

        try:
            if self.reader is not None:
                self.reader.close()
        finally:
            try:
                if self.connection is not None:
                    self.connection.close()
            finally:
                self.reader = None
                self.connection = None

                self.requests_sent = 0
                self.request_limit = random.randint( #ny grænse efter hver lukning
                    MIN_REQUESTS_PER_CONNECTION,
                    MAX_REQUESTS_PER_CONNECTION
                )


def send_pipelined_requests(request_ids, client_id, log_dir, persistent):

    start_times = {}
    completed_requests = set()

    connection_start = time.perf_counter()

    try:
        # Opretter eller genbruger TCP-forbindelsen
        persistent.connect()

        connection = persistent.connection
        reader = persistent.reader

        # Definerer et HTTP/1.1 GET-request
        request = (
            "GET / HTTP/1.1\r\n"
            f"Host: {SERVER_IP}:{SERVER_PORT}\r\n"
            "Connection: keep-alive\r\n"
            "\r\n"
        ).encode()

        # Sender alle requests uden at vente på responses
        for i, request_id in enumerate(request_ids):

            if i == 0:
                start_times[request_id] = connection_start
            else:
                start_times[request_id] = time.perf_counter()

            connection.sendall(request)
            persistent.requests_sent += 1

        # Modtager responses i samme rækkefølge
        for request_id in request_ids:

            status_line = reader.readline().decode().strip()
            content_length = None
            connection_close = False

            # Kontrollerer HTTP-statuslinjen
            if not status_line.startswith("HTTP/"):
                raise ValueError("Invalid HTTP status line")

            status_code = int(status_line.split()[1])

            # Læser HTTP-headers
            while True:

                line = reader.readline()

                if not line:
                    raise ConnectionError(
                        "Unexpected end while reading HTTP headers"
                    )

                if line == b"\r\n":
                    break

                if line.lower().startswith(b"content-length:"):
                    content_length = int(line.split(b":", 1)[1])

                if line.lower().startswith(b"connection:"):
                    connection_close = b"close" in [
                        token.strip()
                        for token in line.split(b":", 1)[1].lower().split(b",")
                    ]

            if content_length is None or content_length < 0:
                raise ValueError("Missing Content-Length")

            # Læser HTTP-response body
            data = reader.read(content_length)

            if len(data) != content_length:
                raise ConnectionError("Incomplete response")

            # Beregner individuel latency
            request_end = time.perf_counter()

            latency_ms = (
                request_end - start_times[request_id]
            ) * 1000

            error_message = None

            # Kontrollerer HTTP-response
            if status_code == 200 and len(data) == 10240:
                status = "SUCCESS"
            else:
                status = "FAILED"

                error_message = (
                    f"HTTP status: {status_code}, "
                    f"Received bytes: {len(data)}, "
                    f"Expected bytes: 10240"
                )

            # Logger det individuelle request
            log_request(
                client_id=client_id,
                request_id=request_id,
                latency=latency_ms,
                status=status,
                log_dir=log_dir,
                error_message=error_message
            )

            completed_requests.add(request_id)

            # Lukker forbindelsen, hvis serveren kræver det
            if connection_close:

                persistent.close()

                if len(completed_requests) < len(request_ids):
                    raise ConnectionError(
                        "Server closed pipelined connection"
                    )

    except (OSError, ValueError, IndexError) as error:

        if isinstance(error, TimeoutError):
            status = "TIMEOUT"
        elif isinstance(error, OSError):
            status = "CONNECTION_ERROR"
        else:
            status = "HTTP_ERROR"

        # Lukker den defekte TCP-forbindelse
        persistent.close()

        # Logger alle requests, som ikke blev færdigbehandlet
        for request_id in request_ids:

            if request_id not in completed_requests:

                log_request(
                    client_id=client_id,
                    request_id=request_id,
                    latency=None,
                    status=status,
                    log_dir=log_dir,
                    error_message=str(error)
                )
                  


def send_single_request(request_id, client_id, log_dir):

    connection = None
    latency_ms = None
    error_message = None

    try:
        #Opretter en individuel HTTP-forbindelse
        connection = http.client.HTTPConnection(
            SERVER_IP, SERVER_PORT, timeout=5
        )

        #Starter tidsmålingen
        request_start = time.perf_counter()

        #Sender HTTP GET-request
        connection.request("GET", "/")

        #Modtager HTTP-response og læser data
        response = connection.getresponse()
        data = response.read()

        #Stopper tidsmålingen
        request_end = time.perf_counter()
        latency_ms = (request_end - request_start) * 1000

        #Kontrollerer HTTP-response
        if response.status == 200 and len(data) == 10240:
            status = "SUCCESS"
        else:
            status = "FAILED"
            error_message = (
                f"HTTP status: {response.status}, "
                f"Received bytes: {len(data)}, "
                f"Expected bytes: 10240"
            )

            """debugging af HTTP-respons
            print(
            f"Request {request_id}: {status} | "
            f"HTTP {response.status} | "
            f"{len(data)} bytes | "
            f"Latency: {latency_ms:.3f} ms"
            )"""

    except TimeoutError as error:
        status = "TIMEOUT"
        error_message = str(error)
        print(f"Request {request_id}: TIMEOUT - {error}")

    except OSError as error:
        status = "CONNECTION_ERROR"
        error_message = str(error)
        print(f"Request {request_id}: CONNECTION_ERROR - {error}")

    except http.client.HTTPException as error:
        status = "HTTP_ERROR"
        error_message = str(error)
        print(f"Request {request_id}: HTTP_ERROR - {error}")

    finally:
        if connection is not None:
            connection.close()

    #Gemmer resultatet i klientens CSV-logfil
    log_request(
        client_id=client_id,
        request_id=request_id,
        latency=latency_ms,
        status=status,
        log_dir=log_dir,
        error_message=error_message
    )


def send_requests(
    num_requests,
    interval,
    client_id,
    duration=None,
    log_dir="logs",
    parallel_probability=0.10,
    max_extra_connections=4
):

    # Starter tidsmålingen for hele eksperimentet
    experiment_start = time.perf_counter()
    i = 0

    # Initialiserer én persistent connection pr. klient
    persistent = PersistentConnection(client_id, log_dir)

    try:

        while True:

            # Stopper når det ønskede antal requests er sendt
            if num_requests is not None and i >= num_requests:
                break

            # Stopper når forsøgsvarigheden er nået
            if duration is not None:

                elapsed_time = (
                    time.perf_counter() - experiment_start
                )

                if elapsed_time >= duration:
                    break

            # Bestemmer antallet af HTTP-requests i gruppen
            group_size = 1

            # Sandsynlighed for ekstra pipelined requests
            if random.random() < parallel_probability:

                group_size += random.randint(
                    1, max_extra_connections
                )

            # Sikrer at det maksimale antal requests ikke overskrides
            if num_requests is not None:

                group_size = min(
                    group_size, num_requests - i
                )

            remaining_requests = (
                persistent.request_limit - persistent.requests_sent
            )

            group_size = min(group_size, remaining_requests) #overskrider ikke grænsen med pipelining

            # Opretter en liste med request IDs
            request_ids = list(
                range(i + 1, i + group_size + 1)
            )

            i += group_size

            # Sender requests over den persistente forbindelse
            send_pipelined_requests(
                request_ids,
                client_id,
                log_dir,
                persistent
            )

            if persistent.requests_sent >= persistent.request_limit:
                persistent.close()

            # Venter et eksponentialfordelt interval
            if num_requests is None or i < num_requests:

                delay = random.expovariate(1 / interval)

                if duration is None:
                    time.sleep(delay)

                else:

                    remaining_time = duration - (
                        time.perf_counter() - experiment_start
                    )

                    if remaining_time > 0:

                        time.sleep(
                            min(delay, remaining_time)
                        )

    finally:

        # Lukker forbindelsen, når klienten afsluttes
        persistent.close()


def log_request(client_id, request_id, latency, status, log_dir, error_message=None):

    #Opretter en mappe til logfiler
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    #Opretter en separat logfil for hver klient
    log_file = log_dir / f"client_{client_id}_log.csv"

    #Gemmer tidspunktet inden tråden eventuelt skal vente på låsen
    timestamp = datetime.now().isoformat()

    #Sikrer at kun én tråd skriver til CSV-filen ad gangen
    with CSV_LOCK:

        #Tjekker om logfilen allerede eksisterer
        file_exists = log_file.exists()

        with open(log_file, mode="a", newline="") as csvfile:

            fieldnames = [
                "timestamp",
                "request_id",
                "latency_ms",
                "status",
                "error_message"
            ]

            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            if not file_exists:
                writer.writeheader()

            writer.writerow({
                "timestamp": timestamp,
                "request_id": request_id,
                "latency_ms": latency,
                "status": status,
                "error_message": error_message
            })

#Logges til TCP forbindelse
def log_connection(client_id, connection_id, connection_time_ms, status, log_dir, error_message=None):

    #Opretter en mappe til logfiler
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    #Opretter en separat logfil for hver klient
    log_file = log_dir / f"client_{client_id}_tcp.csv"

    #Gemmer tidspunktet inden tråden eventuelt skal vente på låsen
    timestamp = datetime.now().isoformat()

    #Sikrer at kun én tråd skriver til CSV-filen ad gangen
    with CSV_LOCK:

        #Tjekker om logfilen allerede eksisterer
        file_exists = log_file.exists()

        with open(log_file, mode="a", newline="") as csvfile:

            fieldnames = [
                "timestamp",
                "connection_id",
                "connection_time_ms",
                "status",
                "error_message"
            ]

            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

            if not file_exists:
                writer.writeheader()

            writer.writerow({
                "timestamp": timestamp,
                "connection_id": connection_id,
                "connection_time_ms": connection_time_ms,
                "status": status,
                "error_message": error_message
            })


#Udføres kun, når Client.py køres direkte
if __name__ == "__main__":

    #Opretter en parser til kommandolinjeargumenter
    parser = argparse.ArgumentParser(
        description="Legitimate HTTP client for Mininet DDoS experiments"
    )

    #Antal HTTP-requests, som klienten skal sende
    parser.add_argument(
        "--requests",
        type=int,
        default=None,
        help="Number of requests to send"
    )

    #Forsøgsvarighed angivet i sekunder
    parser.add_argument(
        "--duration",
        type=float,
        default=None,
        help="Experiment duration in seconds"
    )

    #Ventetid mellem requests i sekunder
    parser.add_argument(
        "--interval",
        type=float,
        default=1.0,
        help="Seconds between requests"
    )

    #Identifikation af klienten, som bruges til navngivning af logfilen
    parser.add_argument(
        "--client-id",
        type=str,
        default="client1",
        help="Identifier for the client"
    )

    #Path for specifikt eksperiment
    parser.add_argument(
        "--log-dir",
        type=str,
        default="logs",
        help="Directory for client log files"
    )

    #Sandsynlighed for ekstra parallelle HTTP-forbindelser
    parser.add_argument(
        "--parallel-probability",
        type=float,
        default=0.10,
        help="Probability of extra parallel HTTP connections"
    )

    #Maksimalt antal ekstra parallelle forbindelser
    parser.add_argument(
        "--max-extra-connections",
        type=int,
        default=4,
        help="Maximum number of extra parallel connections"
    )

    #Indlæser argumenterne fra kommandolinjen
    args = parser.parse_args()

    #Hvis hverken antal requests eller varighed er angivet,
    #sendes som standard 3 requests
    if args.requests is None and args.duration is None:
        args.requests = 3

    #Kontrollerer at antallet af requests er positivt
    if args.requests is not None and args.requests < 1:
        parser.error("--requests must be positive")

    #Kontrollerer at forsøgsvarigheden er positiv
    if args.duration is not None and args.duration <= 0:
        parser.error("--duration must be positive")

    #Tillader ikke at både antal requests og varighed angives
    if args.requests is not None and args.duration is not None:
        parser.error("Specify either --requests or --duration, not both")

    #Kontrollerer at intervallet ikke er negativt
    if args.interval <= 0:
        parser.error("--interval must be positive")

    #Kontrollerer at sandsynligheden ligger mellem 0 og 1
    if not 0 <= args.parallel_probability <= 1:
        parser.error("--parallel-probability must be between 0 and 1")

    #Kontrollerer at maksimalt antal ekstra forbindelser er positivt
    if args.max_extra_connections < 1:
        parser.error("--max-extra-connections must be positive")

    #Starter klienten med de angivne parametre
    send_requests(
        args.requests,
        args.interval,
        args.client_id,
        args.duration,
        args.log_dir,
        args.parallel_probability,
        args.max_extra_connections
    )
