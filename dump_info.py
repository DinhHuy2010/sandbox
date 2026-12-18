import importlib
import importlib.metadata
import inspect
import os
import platform
import sysconfig
from pathlib import Path
from pprint import pprint

print("Platform information:")
print("======================")
for name, obj in inspect.getmembers(platform):
    if not inspect.isfunction(obj):
        continue
    sig = inspect.signature(obj)
    try:
        sig.bind()
    except TypeError:
        continue
    try:
        result = obj()
    except Exception as e:
        result = f"Error: {e}"
    print(f"platform.{name}()={result!r}")
print()
print("paths:")
print("======")
pprint(sysconfig.get_paths())
print("packages:")
for pkg in importlib.metadata.distributions():
    print(f"{pkg.name}=={pkg.version}")

print("Available binaries:")
paths = os.environ["PATH"].split(os.pathsep)
for path in map(Path, paths):
    if not path.is_dir():
        continue
    for file in path.iterdir():
        if file.is_file() and os.access(file, os.X_OK):
            print(file.name)

print("Having network access?")
try:
    import socket

    socket.create_connection(("google.com", 80), timeout=3)
    print("Yes!")
except OSError:
    print("No!")
