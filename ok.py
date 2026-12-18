import atexit
import base64
import sys
from inspect import getargvalues
from os import fspath
from shlex import join


def safe_str(obj):
    if isinstance(obj, bytes):
        return (
            f"<data:application/octet-stream;base64,{base64.b64encode(obj).decode()}>"
        )

    if type(obj).__repr__ is object.__repr__:
        return f"/python/objects/{id(obj):x}"

    try:
        return str(obj)
    except Exception:
        return object.__repr__(obj)


def shell_print(*args, **kwargs):
    argv = list(map(safe_str, args))

    for k, v in kwargs.items():
        flag = f"--{k.replace('_', '-')}"

        if isinstance(v, bool):
            if v:
                argv.append(flag)
        elif v is not None:
            argv.extend((flag, str(v)))

    print("$", join(argv))


@atexit.register
def cleanup():
    sys.settrace(None)
    shell_print("exit")


def add(a: int, b: int):
    return a + b


def multiply(a: int, b: int):
    return a * b


def whoami():
    return "root"


def echo(*args, **kwargs):
    return " ".join(map(str, args))


CUSTOM_PATH = {}


def add_custom_path(func, path):
    CUSTOM_PATH[func.__code__] = path


add_custom_path(add, "/usr/math/add")
add_custom_path(multiply, "/usr/math/multiply")
add_custom_path(whoami, "/usr/whoami")
add_custom_path(echo, "/usr/echo")


def hell(frame, event, arg):
    if event != "call":
        return

    # if frame.f_globals is not globals():
    #     return None

    if frame.f_code.co_name in {"cleanup", "shell_print"}:
        return

    info = getargvalues(frame)

    args = [info.locals[name] for name in info.args]

    if info.varargs:
        args.extend(info.locals[info.varargs])

    kwargs = info.locals[info.keywords] if info.keywords else {}

    path = CUSTOM_PATH.get(frame.f_code)

    shell_print(
        path or f"/python/frames/current/locals/{frame.f_code.co_name}",
        *args,
        **kwargs,
    )

    return


sys.settrace(hell)

print(whoami())
print(add(1, 2))
print(multiply(5, 6))
print(echo("Hello", "World", exclamation=True))
import random

random.seed(42)
print(random.randint(1, 100))
