#hvor meget plads jeg har i min syn backlock
#syn backlog: 512 (512 pladser til syn requests)
#syn cookies 1: #allerede implementeret i kernel
#accept backlog: 4096 #hvor mange requests der kan accepteres af serveren

from scapy.all import IP, TCP, sniff
import time
window_start = time.monotonic() #better for tids intervaller end bare time

#___________________________________Detection
SERVER_IP = "10.0.0.1"
SERVER_PORT = 5000

WINDOW_SIZE = 10 #10 sekunder
THRESHOLD = 15 #hver klient sender i gennemsnit 30 synfiler igennem 5 minutter. 15 på 10 sekunder er usansynligt
INTERFACE = "server-eth0"
syn_counts = {} #running counter


def start_detection():
    print("Threshold detection started", flush=True)

    sniff(
        iface=INTERFACE,
        filter="tcp port 5000",
        prn=process_packet,
        store=False
    )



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

def process_packet(packet, on_suspicious=None):
    global window_start

    now = time.monotonic()

    # Start et nyt tidsvindue
    if now - window_start >= WINDOW_SIZE:
        syn_counts.clear()
        window_start = now

    if is_syn_packet(packet):
        source_ip = packet[IP].src

        if source_ip not in syn_counts:
            syn_counts[source_ip] = 0

        syn_counts[source_ip] += 1

        #Threshold detection
        if syn_counts[source_ip] == THRESHOLD:
            print(
                f"ALERT: Suspicious SYN traffic from {source_ip}",
                flush=True
            )
            if on_suspicious is not None:
                on_suspicious(source_ip)



if __name__ == "__main__":
    start_detection()