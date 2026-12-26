"""Собирает build/runtime: всё, что нужно приложению кроме Electron, — Python с backend, FFmpeg и лицензии.

Работает и в Windows, и в Linux: программы для Windows здесь только распаковываются и проверяются.
Источники закреплены в runtime.lock.json вместе с контрольными суммами.

Запуск: uv run --project backend --group packaging python packaging/build_runtime.py
"""

from __future__ import annotations

import argparse
import compileall
import hashlib
import itertools
import json
import py_compile
import shutil
import subprocess
import sys
import time
import tomllib
import urllib.request
import zipfile
from importlib.metadata import Distribution, distributions
from pathlib import Path
from typing import TypedDict

import pefile

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
RUNTIME = BUILD / "runtime"

PYTHON_EXTRAS = (
    "include/",
    "libs/",
    "pythonw.exe",
    "Lib/site-packages/",
    "Lib/ensurepip/",
    "Lib/venv/",
    "Lib/pydoc_data/",
)
"""Нужны разработчику, а не работающей программе."""

WINDOWS_DLLS = """
advapi32 avicap32 avrt bcrypt bcryptprimitives cfgmgr32 crypt32 d2d1 d3d11 d3d12 dnsapi dwmapi dwrite
dxgi gdi32 imm32 iphlpapi kernel32 msimg32 msvcrt ncrypt ntdll ole32 oleaut32 opengl32 pdh powrprof
propsys psapi rpcrt4 secur32 setupapi shell32 shlwapi user32 userenv usp10 uuid version winmm ws2_32
wtsapi32
"""
"""Входят в Windows. Библиотек Visual C++ и Media Foundation здесь нет намеренно: они есть не везде."""

LICENSE_IN_MODULE = {"nvidia-ml-py": "pynvml.py"}
"""Пакеты, у которых текст лицензии есть только в начале модуля."""


FFMPEG_NOTICE = """\
FFmpeg {version}

MEXEDIT запускает FFmpeg как отдельную программу. FFmpeg распространяется по лицензии
GNU GPL версии 3, её полный текст приведён ниже. Программа не изменялась.

MEXEDIT runs FFmpeg as a separate program. FFmpeg is licensed under the GNU GPL version 3,
the full text follows. The program is distributed unmodified.

Готовая сборка / Binary:        {url}
Исходный код / Source code:     {source}
Сценарии сборки и библиотеки /
Build scripts and libraries:    {build_scripts}
"""


class Component(TypedDict):
    version: str
    url: str
    sha256: str


class FfmpegComponent(Component):
    source: str
    build_scripts: str


def main() -> None:
    parser = argparse.ArgumentParser(description="Сборка build/runtime")
    parser.add_argument("--only-ffmpeg", action="store_true", help="этого хватает проверкам backend")
    arguments = parser.parse_args()
    started = time.monotonic()
    lock = json.loads((ROOT / "packaging" / "runtime.lock.json").read_text(encoding="utf-8"))
    if arguments.only_ffmpeg:
        unpack_ffmpeg(lock["ffmpeg"])
        return
    check_versions(lock["python"])
    shutil.rmtree(RUNTIME, ignore_errors=True)

    build_python(lock["python"])
    build_ffmpeg(lock["ffmpeg"])
    check_dlls()

    files = [path for path in RUNTIME.rglob("*") if path.is_file()]
    size = sum(path.stat().st_size for path in files) / 1024**2
    print(f"Готово: {len(files)} файлов, {size:.0f} МБ, {time.monotonic() - started:.0f} с")


def check_versions(python: Component) -> None:
    backend = tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text(encoding="utf-8"))
    desktop = json.loads((ROOT / "desktop" / "package.json").read_text(encoding="utf-8"))
    if backend["project"]["version"] != desktop["version"]:
        sys.exit("Версии в backend/pyproject.toml и desktop/package.json должны совпадать")
    # Байт-код понимает только та же минорная версия Python.
    if python["version"].split(".")[:2] != [str(part) for part in sys.version_info[:2]]:
        sys.exit(f"Сборку нужно запускать из Python {python['version']}")


def download(component: Component) -> Path:
    path = BUILD / "cache" / component["url"].rsplit("/", 1)[1]
    if not path.exists():
        print(f"Загружаю {path.name}")
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_suffix(".part")
        with urllib.request.urlopen(component["url"], timeout=60) as response, partial.open("wb") as file:  # noqa: S310
            shutil.copyfileobj(response, file)
        partial.replace(path)
    with path.open("rb") as file:
        actual = hashlib.file_digest(file, "sha256").hexdigest()
    if actual != component["sha256"]:
        path.unlink()
        sys.exit(f"Контрольная сумма {path.name} не совпала: {actual}")
    return path


def extract(archive: Path, folder: str, target: Path, *, skip: tuple[str, ...] = ()) -> None:
    """Распаковывает содержимое одной папки архива."""
    with zipfile.ZipFile(archive) as package:
        for item in package.infolist():
            name = item.filename.removeprefix(folder)
            if name == item.filename or item.is_dir() or name.startswith(skip):
                continue
            path = target / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with package.open(item) as source, path.open("wb") as file:
                shutil.copyfileobj(source, file)


def build_python(component: Component) -> None:
    target = RUNTIME / "python"
    packages = target / "Lib" / "site-packages"
    extract(download(component), "tools/", target, skip=PYTHON_EXTRAS)
    # Этот файл заменяет собой пути из реестра и переменных среды: чужой Python не повлияет на наш.
    major, minor, _ = component["version"].split(".")
    (target / f"python{major}{minor}._pth").write_text("Lib\nDLLs\nLib\\site-packages\n", encoding="ascii")

    requirements = BUILD / "requirements.txt"
    wheels = BUILD / "wheels"
    shutil.rmtree(wheels, ignore_errors=True)
    backend = str(ROOT / "backend")
    uv("export", "--project", backend, "--no-dev", "--no-emit-project", "--locked", "-o", str(requirements))
    uv("build", "--wheel", backend, "--out-dir", str(wheels))
    install = ("pip", "install", "--target", str(packages), "--python-platform", "x86_64-pc-windows-msvc")
    uv(*install, "--only-binary", ":all:", "--require-hashes", "-r", str(requirements))
    uv(*install, "--no-deps", *map(str, wheels.glob("*.whl")))
    shutil.rmtree(packages / "bin", ignore_errors=True)
    # Здесь записан путь к папке сборки, а в нём может быть имя пользователя.
    for origin in packages.glob("*.dist-info/direct_url.json"):
        origin.unlink()

    collect_python_licenses(packages, target)
    # Проверять исходник по дате незачем, а в Program Files обновить байт-код всё равно нельзя.
    compiled = compileall.compile_dir(
        target / "Lib",
        quiet=1,
        workers=0,
        stripdir=target,
        invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH,
    )
    if not compiled:
        sys.exit("Не удалось скомпилировать файлы Python")


def uv(*args: str) -> None:
    subprocess.run(["uv", "--quiet", *args], check=True)  # noqa: S607


def collect_python_licenses(packages: Path, python: Path) -> None:
    target = RUNTIME / "licenses" / "python"
    target.mkdir(parents=True)
    shutil.move(python / "LICENSE.txt", target / "Python.txt")
    for package in distributions(path=[str(packages)]):
        name = package.metadata["Name"]
        if name == "mexedit":
            continue
        texts = [path.read_text(encoding="utf-8") for path in license_files(package)]
        if name in LICENSE_IN_MODULE:
            texts.append(leading_comment(packages / LICENSE_IN_MODULE[name]))
        if not any(text.strip() for text in texts):
            sys.exit(f"В пакете {name} нет текста лицензии")
        header = f"{name} {package.version}\n{package.metadata.get('Home-page') or project_url(package)}\n"
        (target / f"{name}.txt").write_text("\n\n".join([header, *texts]), encoding="utf-8")


def license_files(package: Distribution) -> list[Path]:
    names = ("license", "licence", "copying", "notice", "authors")
    return [
        Path(str(file.locate()))
        for file in package.files or []
        if ".dist-info" in file.parts[0] and file.name.lower().startswith(names)
    ]


def leading_comment(module: Path) -> str:
    lines = module.read_text(encoding="utf-8").splitlines()
    comment = itertools.takewhile(lambda line: line.startswith("#"), lines)
    return "\n".join(line.strip("#").strip() for line in comment).strip()


def project_url(package: Distribution) -> str:
    urls = package.metadata.get_all("Project-URL") or [""]
    return str(urls[0]).split(", ", 1)[-1]


def unpack_ffmpeg(component: FfmpegComponent) -> Path:
    archive = download(component)
    target = RUNTIME / "ffmpeg"
    shutil.rmtree(target, ignore_errors=True)
    extract(archive, f"{archive.stem}/bin/", target, skip=("ffplay",))
    return archive


def build_ffmpeg(component: FfmpegComponent) -> None:
    archive = unpack_ffmpeg(component)
    with zipfile.ZipFile(archive) as package:
        gpl = package.read(f"{archive.stem}/LICENSE.txt").decode("utf-8")
    notice = FFMPEG_NOTICE.format(**component)
    (RUNTIME / "licenses" / "FFmpeg.txt").write_text(f"{notice}\n{gpl}", encoding="utf-8")


def check_dlls() -> None:
    """Каждая DLL, которая понадобится программам, лежит рядом или входит в Windows."""
    system = {f"{name}.dll" for name in WINDOWS_DLLS.split()}
    missing: dict[str, set[str]] = {}
    binaries = [path for path in RUNTIME.rglob("*") if path.suffix in {".exe", ".dll", ".pyd"}]
    for binary in binaries:
        root = RUNTIME / binary.relative_to(RUNTIME).parts[0]
        available = system | {
            path.name.lower() for folder in (root, binary.parent) for path in folder.iterdir()
        }
        for name in imports(binary) - available:
            if not name.startswith(("api-ms-win-", "ext-ms-win-")):
                missing.setdefault(name, set()).add(binary.name)
    if missing:
        lines = [f"  {name}: {', '.join(sorted(users))}" for name, users in sorted(missing.items())]
        sys.exit("Не хватает библиотек:\n" + "\n".join(lines))
    print(f"Зависимости {len(binaries)} программ и библиотек на месте")


def imports(binary: Path) -> set[str]:
    with pefile.PE(str(binary), fast_load=True) as image:
        image.parse_data_directories(
            directories=[
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"],
                pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT"],
            ]
        )
        entries = [
            *getattr(image, "DIRECTORY_ENTRY_IMPORT", []),
            *getattr(image, "DIRECTORY_ENTRY_DELAY_IMPORT", []),
        ]
        return {entry.dll.decode("ascii").lower() for entry in entries}


if __name__ == "__main__":
    main()
