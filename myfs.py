from __future__ import annotations

import json
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, Protocol, runtime_checkable
from zoneinfo import ZoneInfo, available_timezones


class Entity(Protocol):
    @property
    def path(self) -> PurePosixPath: ...
    def joinpath(self, *other: str) -> PurePosixPath: ...
    def __truediv__(self, other: str) -> PurePosixPath: ...


class EntityMixin:
    def __init__(self, path: PurePosixPath) -> None:
        if path.anchor != "/" or ".." in path.parts or "\x00" in str(path):
            raise ValueError(f"Invalid absolute path: {path}")
        self._path = path

    @property
    def path(self) -> PurePosixPath:
        return self._path

    def joinpath(self, *other: str) -> PurePosixPath:
        return self.path.joinpath(*other)

    def __truediv__(self, other: str) -> PurePosixPath:
        return self.joinpath(other)

    def __str__(self) -> str:
        return str(self.path)


@runtime_checkable
class EntityReadable(Entity, Protocol):
    def read(self) -> bytes: ...


@runtime_checkable
class EntityWritable(Entity, Protocol):
    def write(self, data: bytes) -> None: ...


@runtime_checkable
class EntityDeletable(Entity, Protocol):
    def delete(self) -> None: ...


@runtime_checkable
class EntityMovable(Entity, Protocol):
    def move(self, dst: PurePosixPath) -> Entity: ...


@runtime_checkable
class EntityCopyable(Entity, Protocol):
    def copy(self, dst: PurePosixPath) -> Entity: ...


@runtime_checkable
class EntityStatable(Entity, Protocol):
    def stat(self) -> dict[str, Any]: ...


@runtime_checkable
class EntityListable(Entity, Protocol):
    def iterdir(self) -> Iterable[Entity]: ...


@runtime_checkable
class EntityCreatableSubEntity(Entity, Protocol):
    def mksubentity(self, name: str) -> Entity: ...


@runtime_checkable
class EntityTraversable(Entity, Protocol):
    def resolve_child(self, name: str) -> Entity: ...


def validate_name(name: str) -> None:
    if not name or name in {".", ".."} or "/" in name or "\x00" in name:
        raise ValueError(f"Invalid child name: {name!r}")


class Root(EntityMixin):
    def __init__(self) -> None:
        super().__init__(PurePosixPath("/"))
        self._mounts: dict[str, Entity] = {}

    def mount(self, path: PurePosixPath, entity: Entity) -> None:
        if path.parent != self.path or path == self.path:
            raise ValueError("Expected a direct child of root")
        validate_name(path.name)
        if entity.path != path:
            raise ValueError("Entity path mismatch")
        if path.name in self._mounts:
            raise FileExistsError(str(path))
        self._mounts[path.name] = entity

    def unmount(self, name: str) -> Entity:
        validate_name(name)
        try:
            return self._mounts.pop(name)
        except KeyError:
            raise FileNotFoundError(str(self / name)) from None

    def iterdir(self) -> Iterable[Entity]:
        return iter(tuple(self._mounts.values()))

    def resolve_child(self, name: str) -> Entity:
        validate_name(name)
        try:
            return self._mounts[name]
        except KeyError:
            raise FileNotFoundError(str(self / name)) from None

    def resolve(self, path: PurePosixPath) -> Entity:
        if path.anchor != "/" or ".." in path.parts or "\x00" in str(path):
            raise ValueError("Expected a canonical absolute path")
        current: Entity = self
        for part in path.parts[1:]:
            if not isinstance(current, EntityTraversable):
                raise NotADirectoryError(str(current.path))
            child = current.resolve_child(part)
            if child.path != current.path / part:
                raise ValueError("Backend returned inconsistent child path")
            current = child
        return current


ROOT = Root()


@contextmanager
def mount_temporary[T: Entity](path: PurePosixPath, entity: T) -> Iterator[T]:
    ROOT.mount(path, entity)
    try:
        yield entity
    finally:
        # Do not remove a replacement mounted by the caller.
        if ROOT._mounts.get(path.name) is entity:
            ROOT.unmount(path.name)


def resolve_entity(path: PurePosixPath) -> Entity:
    return ROOT.resolve(path)


class InMemoryEntity(EntityMixin):
    def __init__(
        self, path: PurePosixPath, on_delete: Callable[[InMemoryEntity], None]
    ) -> None:
        super().__init__(path)
        self._data = b""
        self._on_delete = on_delete
        self._deleted = False

    def _check(self) -> None:
        if self._deleted:
            raise FileNotFoundError(str(self.path))

    def read(self) -> bytes:
        self._check()
        return self._data

    def write(self, data: bytes) -> None:
        self._check()
        self._data = data

    def delete(self) -> None:
        self._check()
        self._on_delete(self)
        self._deleted = True
        self._data = b""

    def stat(self) -> dict[str, Any]:
        self._check()
        return {"type": "memory", "size": len(self._data)}


class InMemoryDirectory(EntityMixin):
    def __init__(self, path: PurePosixPath) -> None:
        super().__init__(path)
        self._children: dict[str, Entity] = {}

    def iterdir(self) -> Iterable[Entity]:
        return iter(tuple(self._children.values()))

    def _check_new(self, name: str) -> None:
        validate_name(name)
        if name in self._children:
            raise FileExistsError(str(self / name))

    def mksubentity(self, name: str) -> InMemoryEntity:
        self._check_new(name)

        def unlink(entity: InMemoryEntity) -> None:
            if self._children.get(name) is not entity:
                raise FileNotFoundError(str(entity.path))
            del self._children[name]

        entity = InMemoryEntity(self / name, unlink)
        self._children[name] = entity
        return entity

    def mkdir(self, name: str) -> InMemoryDirectory:
        self._check_new(name)
        entity = InMemoryDirectory(self / name)
        self._children[name] = entity
        return entity

    def resolve_child(self, name: str) -> Entity:
        validate_name(name)
        try:
            return self._children[name]
        except KeyError:
            raise FileNotFoundError(str(self / name)) from None


class ZoneInfoEntity(EntityMixin):
    def __init__(self, path: PurePosixPath, key: str) -> None:
        super().__init__(path)
        self.key = key

    def read(self) -> bytes:
        tz = ZoneInfo(self.key)
        now = datetime.now(timezone.utc).astimezone(tz)
        offset = now.utcoffset()
        dst = now.dst()
        return json.dumps(
            {
                "timezone": self.key,
                "local_time": now.isoformat(),
                "utc_offset_seconds": int(offset.total_seconds())
                if offset is not None
                else None,
                "abbreviation": now.tzname(),
                "dst_offset_seconds": int(dst.total_seconds())
                if dst is not None
                else None,
            },
            indent=2,
        ).encode("utf-8")

    def stat(self) -> dict[str, Any]:
        return {"type": "timezone", "key": self.key, "dynamic": True}


class ZoneInfoDirectory(EntityMixin):
    def __init__(self, path: PurePosixPath, keys: Iterable[str] | None = None) -> None:
        super().__init__(path)
        # Index relative keys; child entity objects are created lazily.
        self._groups: dict[str, list[str]] = {}
        self._leaves: set[str] = set()
        for key in available_timezones() if keys is None else keys:
            head, sep, tail = key.partition("/")
            if sep:
                self._groups.setdefault(head, []).append(tail)
            else:
                self._leaves.add(head)
        if self._leaves.intersection(self._groups):
            raise ValueError("Timezone leaf/collection collision")
        self._prefix = ""

    def resolve_child(self, name: str) -> Entity:
        validate_name(name)
        key = self._prefix + name
        if name in self._groups:
            child = ZoneInfoDirectory(self / name, self._groups[name])
            child._prefix = key + "/"
            return child
        if name in self._leaves:
            return ZoneInfoEntity(self / name, key)
        raise FileNotFoundError(str(self / name))

    def iterdir(self) -> Iterable[Entity]:
        for name in sorted(self._leaves | self._groups.keys()):
            yield self.resolve_child(name)

    def stat(self) -> dict[str, Any]:
        return {
            "type": "timezone_collection",
            "children": len(self._leaves) + len(self._groups),
        }


def main() -> None:
    tmp = PurePosixPath("/tmp")
    zones = PurePosixPath("/zoneinfo")
    with (
        mount_temporary(tmp, InMemoryDirectory(tmp)) as memory,
        mount_temporary(zones, ZoneInfoDirectory(zones)),
    ):
        file = memory.mkdir("docs").mksubentity("hello.txt")
        file.write(b"Hello virtual world!")
        assert resolve_entity(file.path) is file
        print(file.path, file.read())
        file.delete()
        try:
            resolve_entity(file.path)
        except FileNotFoundError:
            print("Deleted:", file.path)
        asia = resolve_entity(zones / "Asia")
        if isinstance(asia, EntityListable):
            print("Asia children:", len(list(asia.iterdir())))
        entity = resolve_entity(zones / "Asia/Ho_Chi_Minh")
        if isinstance(entity, EntityReadable):
            print(entity.path)
            print(entity.read().decode())
        assert not isinstance(entity, EntityWritable)
        for child in resolve_entity(zones).iterdir():
            print(child.path, child.stat())

    assert not list(ROOT.iterdir())


if __name__ == "__main__":
    main()
