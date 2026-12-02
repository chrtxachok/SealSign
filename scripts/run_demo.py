"""Install the Windows CPU environment and launch the SealSign demo."""

import argparse
import os
import platform
import subprocess
import sys
import venv
from pathlib import Path

CPU_PACKAGES = ("torch==2.7.1", "torchvision==0.22.1")
DEMO_PACKAGES = ("ultralytics==8.3.228", "Pillow==13.0.0")


def prepare(venv_dir: Path) -> Path:
    import msvcrt

    venv_dir.parent.mkdir(parents=True, exist_ok=True)
    python = venv_dir / "Scripts" / "python.exe"
    marker = venv_dir / "sealsign-versions.txt"
    version = "\n".join((str(sys.version_info[:2]), *CPU_PACKAGES, *DEMO_PACKAGES))
    with (venv_dir.parent / "setup.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise OSError("Установка уже запущена в другом окне.") from exc
        if python.is_file() and marker.is_file() and marker.read_text(encoding="utf-8") == version:
            return python
        marker.unlink(missing_ok=True)
        print(
            "Подготовка CPU-зависимостей. При первом запуске это может занять несколько минут.",
            flush=True,
        )
        venv.EnvBuilder(with_pip=True).create(venv_dir)
        pip = [str(python), "-m", "pip", "--disable-pip-version-check", "--timeout", "60"]
        subprocess.run(
            [*pip, "install", *CPU_PACKAGES, "--index-url", "https://download.pytorch.org/whl/cpu"],
            check=True,
        )
        subprocess.run(
            [*pip, "install", *DEMO_PACKAGES, "--index-url", "https://pypi.org/simple"],
            check=True,
        )
        subprocess.run([*pip, "check"], check=True)
        marker.write_text(version, encoding="utf-8")
    return python


def main() -> int:
    parser = argparse.ArgumentParser(description="Установить и запустить SealSign на Windows.")
    parser.add_argument("--no-browser", action="store_true", help="Показать адрес в консоли.")
    args = parser.parse_args()
    if sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"}:
        parser.error("Для этого сценария нужен Windows x64.")
    if sys.maxsize < 2**32 or sys.version_info[:2] not in {(3, 11), (3, 12)}:
        parser.error("Запустите сценарий с 64-битным Python 3.11 или 3.12.")

    root = Path(__file__).resolve().parents[1]
    env = dict(os.environ, PYTHONPATH=str(root / "src"), PYTHONUTF8="1", YOLO_OFFLINE="true")
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}"
    try:
        python = prepare(root / "artifacts" / "demo" / f"venv-{python_version}")
        options = [] if args.no_browser else ["--open"]
        return subprocess.run(
            [str(python), "-m", "sealsign", "demo", "--port", "0", *options],
            cwd=root,
            env=env,
            check=False,
        ).returncode
    except subprocess.CalledProcessError:
        print("Установка зависимостей завершилась ошибкой. Повторите запуск.", file=sys.stderr)
        return 1
    except OSError as exc:
        print(exc, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
