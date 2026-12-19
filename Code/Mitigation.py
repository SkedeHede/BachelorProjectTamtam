def mitigate(source_ip):
    print(f"Mitigation activated for {source_ip}", flush=True)

    # Mitigation implementeres her
#1 antal tokens (rate limiting) for hver IP addresse. alle Ip'er får en bucket.
#hvis tom -> drop pakker
#2 tilføj token refill (og max bucket size) +1 hvert 5 sekund?
#3 tilføj en ydre bucket der tjekker om en IP har send mere end 4 pakker på 10 sekunder. refilles ikke
