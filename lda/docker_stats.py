import asyncio
from contextlib import closing

import docker
from requests import RequestException


def _get_docker_data():
    try:
        with closing(docker.from_env(timeout=3)) as client:
            running = len(client.containers.list())
    except (docker.errors.DockerException, RequestException):
        return {"running_containers": 0, "status": "unavailable"}

    return {
        "running_containers": running,
        "status": "running" if running else "0 containers running",
    }


async def docker_info():
    return await asyncio.to_thread(_get_docker_data)
