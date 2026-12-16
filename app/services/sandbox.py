"""Disposable Docker-based pytest runner. No host subprocess execution of uploaded code."""
import os, shutil, subprocess, tempfile, zipfile
from pathlib import Path, PurePosixPath
from app.config import settings


def _safe_extract(archive: zipfile.ZipFile, destination: Path, max_bytes: int):
    total = 0
    for info in archive.infolist():
        name = info.filename.replace("\\", "/")
        path = PurePosixPath(name)
        if path.is_absolute() or ".." in path.parts or not path.parts:
            raise ValueError("Unsafe path in ZIP archive")
        # Reject symlinks and special files.
        mode = (info.external_attr >> 16) & 0o170000
        if mode not in (0, 0o100000, 0o040000):
            raise ValueError("ZIP contains a special file or symlink")
        total += info.file_size
        if total > max_bytes:
            raise ValueError("Uncompressed workspace exceeds configured size limit")
        target = destination.joinpath(*path.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        if info.is_dir():
            target.mkdir(exist_ok=True)
        else:
            with archive.open(info) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)


def run_pytest_zip(data: bytes) -> dict:
    if not settings.enable_docker_runner:
        raise RuntimeError("Docker runner is disabled. Set ENABLE_DOCKER_RUNNER=true after building the worker image.")
    max_bytes = settings.workspace_max_mb * 1024 * 1024
    with tempfile.TemporaryDirectory(prefix="enterprise-ai-job-") as temp:
        work = Path(temp) / "workspace"
        work.mkdir()
        os.chmod(temp, 0o755)
        os.chmod(work, 0o755)
        import io
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            _safe_extract(archive, work, max_bytes)
        for item in work.rglob("*"):
            try:
                os.chmod(item, 0o755 if item.is_dir() else 0o644)
            except OSError:
                pass
        if not any(work.rglob("test_*.py")) and not any(work.rglob("*_test.py")):
            raise ValueError("No Python test files found in uploaded workspace")
        command = ["docker", "run", "--rm", "--network", "none", "--read-only", "--memory", "384m", "--cpus", "0.75", "--pids-limit", "64", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", "65534:65534", "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m", "-v", f"{work}:/workspace:ro", "-w", "/workspace", settings.docker_worker_image, "python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
        try:
            proc = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
        except FileNotFoundError:
            raise RuntimeError("Docker CLI was not found on the server")
        except subprocess.TimeoutExpired:
            return {"status": "timeout", "exit_code": None, "stdout": "", "stderr": "Test execution exceeded 120 seconds"}
        return {"status": "passed" if proc.returncode == 0 else "failed", "exit_code": proc.returncode,
                "stdout": proc.stdout[-12000:], "stderr": proc.stderr[-12000:]}
