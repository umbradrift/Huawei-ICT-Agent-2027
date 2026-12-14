"""Build an allowlisted source archive for the AgentArts planner, without workstation state."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile,ZipInfo,ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("src/assistant/meter.py","src/assistant/__init__.py","src/assistant/runtime.py",
           "src/assistant/protocol.py","src/model_endpoint.py")


def package(path):
    with ZipFile(path,"x",ZIP_DEFLATED) as archive:
        def write(name,data):
            info = ZipInfo(name)  # Fixed epoch and platform metadata for reproducible handoff.
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info,data,compress_type=ZIP_DEFLATED)

        for name in SOURCES:
            write(name,(ROOT/name).read_bytes())
        write("check_planner.py",(ROOT/"scripts/check_planner.py").read_bytes())
        write("requirements.txt",(ROOT/"requirements-agentarts.txt").read_bytes())
        write("Dockerfile", """FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY check_planner.py .
USER 10001
EXPOSE 8080
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
RUN python check_planner.py
CMD ["python","-m","src.assistant.runtime"]
""")
    return sha256(Path(path).read_bytes()).hexdigest()


if __name__=="__main__":
    parser = ArgumentParser()
    parser.add_argument("output",type=Path)
    print(package(parser.parse_args().output))
