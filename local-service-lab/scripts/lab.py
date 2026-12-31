"""Point docker compose at this lab's own project and load the funnel lab's scripts, whose helpers this lab reuses."""
import importlib.util
import os
from pathlib import Path

LAB = Path(__file__).resolve().parents[1]
ROOT = LAB.parent
# Its own project name, so its containers and volumes never mix with the other labs that share docker-compose.yml.
os.environ["COMPOSE_PROJECT_NAME"] = "local-service-lab"
os.environ["COMPOSE_FILE"] = os.pathsep.join(["docker-compose.yml", "local-service-lab/docker-compose.override.yml"])


def funnel(name):
    """A script from funnel-lab/scripts, loaded by path because this lab has scripts with the same names."""
    spec = importlib.util.spec_from_file_location(f"funnel_{name}", ROOT / "funnel-lab" / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
