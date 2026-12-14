"""Build an allowlisted source archive for the AgentArts planner, without workstation state."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ("src/assistant/meter.py","src/assistant/__init__.py","src/assistant/runtime.py","src/assistant/catalog.py",
           "src/assistant/tasks.py","src/screenshot_assistant.py","src/game_capture.py",
           "src/memory_workflow.py","src/memory_history.py","src/memory_selection.py")


def package(path):
    with ZipFile(path,"x",ZIP_DEFLATED) as archive:
        for name in SOURCES:
            archive.writestr(name,(ROOT/name).read_bytes())
        archive.writestr("check_planner.py",(ROOT/"scripts/check_planner.py").read_bytes())
        archive.writestr("requirements.txt",(ROOT/"requirements-agentarts.txt").read_bytes())
        archive.writestr("Dockerfile", """FROM python:3.12-slim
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
