import psutil
from prometheus_client import Gauge, start_http_server

cpu_usage = Gauge("system_cpu_usage_percent", "CPU usage percentage")
memory_usage = Gauge("system_memory_usage_percent", "Memory usage percentage")


def main():
    start_http_server(9101, addr="127.0.0.1")
    while True:
        cpu_usage.set(psutil.cpu_percent(interval=1))
        memory_usage.set(psutil.virtual_memory().percent)


if __name__ == "__main__":
    main()
