# /data/memory/folder1/file2.txt

from __future__ import annotations

import zoneinfo
from collections import deque
from collections.abc import Callable, Iterable
from datetime import datetime, tzinfo
from typing import Any, Protocol, Self, runtime_checkable


class Provider(Protocol):
    @property
    def name(self) -> str: ...


@runtime_checkable
class ProviderWithChildren(Provider, Protocol):
    def get_child(self, name: str) -> Provider: ...


@runtime_checkable
class ProviderCanRead[T](Provider, Protocol):
    def read(self) -> T: ...


@runtime_checkable
class ProviderCanWrite[T](Provider, Protocol):
    def write(self, data: T) -> None: ...


@runtime_checkable
class ProviderCanDelete(Provider, Protocol):
    def delete(self) -> None: ...


@runtime_checkable
class ProviderCanList(Provider, Protocol):
    def iter_children(self) -> Iterable[tuple[str, Provider]]: ...


@runtime_checkable
class ProviderCanCreateChildren(Provider, Protocol):
    def create_child[SubchildrenProvider: Provider](
        self, name: str, provider_factory: Callable[[str, Self], SubchildrenProvider]
    ) -> SubchildrenProvider: ...


@runtime_checkable
class ProviderCanDeleteChildren(Provider, Protocol):
    def delete_child(self, name: str) -> None: ...


@runtime_checkable
class ProviderCanCheckChildren(Provider, Protocol):
    def has_child(self, name: str) -> bool: ...


def resolve(base_provider: Provider, path_parts: list[str]) -> Provider:
    provider = base_provider
    for part in path_parts:
        if not isinstance(provider, ProviderWithChildren):
            raise TypeError(f"Provider {provider} does not support children")
        provider = provider.get_child(part)
    return provider


class GenericContainerProvider(
    ProviderWithChildren,
    ProviderCanCreateChildren,
    ProviderCanDeleteChildren,
    ProviderCanCheckChildren,
    ProviderCanList,
):
    def __init__(self, name: str) -> None:
        self._name = name
        self._children: dict[str, Provider] = {}

    @property
    def name(self) -> str:
        return self._name

    def create_child[T: Provider](
        self, name: str, provider_factory: Callable[[str, Self], T]
    ) -> T:
        if name in self._children:
            raise KeyError(f"Child {name} already exists")
        child_provider = provider_factory(name, self)
        self._children[name] = child_provider
        return child_provider

    def delete_child(self, name: str) -> None:
        if name not in self._children:
            raise KeyError(f"Child {name} not found")
        del self._children[name]

    def get_child(self, name: str) -> Provider:
        if name not in self._children:
            raise KeyError(f"Child {name} not found")
        return self._children[name]

    def has_child(self, name: str) -> bool:
        return name in self._children

    def iter_children(self) -> Iterable[tuple[str, Provider]]:
        return self._children.items()


class RootProvider(GenericContainerProvider):
    def __init__(self) -> None:
        super().__init__(name="")


class InMemoryFileProvider(
    ProviderCanRead[str], ProviderCanWrite[str], ProviderCanDelete
):
    def __init__(
        self,
        name: str,
        parent_for_delete: ProviderCanDeleteChildren | None = None,
        *,
        content: str = "",
    ) -> None:
        self._name = name
        self._content = content
        self._parent_for_delete = parent_for_delete

    @property
    def name(self) -> str:
        return self._name

    def read(self) -> str:
        return self._content

    def write(self, data: str) -> None:
        self._content = data

    def delete(self) -> None:
        if self._parent_for_delete is not None:
            self._parent_for_delete.delete_child(self._name)
        else:
            raise RuntimeError("There is no parent provider to delete this file from.")

    def __repr__(self) -> str:
        return f"InMemoryFileProvider(name={self._name}, content={self._content})"


class InMemoryFolderProvider(GenericContainerProvider, ProviderCanDelete):
    def __init__(
        self,
        name: str,
        parent_for_delete: ProviderCanDeleteChildren | None = None,
    ) -> None:
        super().__init__(name=name)
        self._parent_for_delete = parent_for_delete

    def delete(self) -> None:
        if self._parent_for_delete is not None:
            self._parent_for_delete.delete_child(self._name)
        else:
            raise RuntimeError(
                "There is no parent provider to delete this folder from."
            )

    def __repr__(self) -> str:
        return f"InMemoryFolderProvider(name={self._name}, children={list(self._children.keys())})"


class TZFile(ProviderCanRead[dict[str, Any]]):
    def __init__(self, name: str, parent: Provider, tz: tzinfo) -> None:
        self._name = name
        self._parent = parent
        self._tz = tz

    @property
    def name(self) -> str:
        return self._name

    def read(self):
        now = datetime.now(tz=self._tz)
        return {
            "localtime": now.isoformat(),
            "timezone": self._tz.tzname(now),
            "dst": now.dst().total_seconds() if now.dst() is not None else 0,
            "offset": now.utcoffset().total_seconds()
            if now.utcoffset() is not None
            else 0,
            "timestamp": now.timestamp(),
        }


class TZFolder(InMemoryFolderProvider):
    def __init__(
        self,
        name: str,
        parent: ProviderCanDeleteChildren | None = None,
    ) -> None:
        super().__init__(name=name, parent_for_delete=parent)
        self._populate_timezones()

    def _populate_timezones(self) -> None:
        def fac(real_tz: str):
            def factory(name: str, parent: Provider) -> TZFile:
                tz = zoneinfo.ZoneInfo(real_tz)
                return TZFile(name, parent, tz)

            return factory

        for tz_name in zoneinfo.available_timezones():
            parts = tz_name.split("/")
            current_folder = self
            for part in parts[:-1]:
                if not current_folder.has_child(part):
                    current_folder.create_child(part, InMemoryFolderProvider)
                current_folder = current_folder.get_child(part)  # type: ignore
            current_folder.create_child(parts[-1], fac(tz_name))


def ls(provider: Provider) -> Iterable[tuple[str, Provider]]:
    if not isinstance(provider, ProviderCanList):
        raise TypeError(f"Provider {provider} does not support listing children")
    return provider.iter_children()


type ProviderEntry = tuple[list[str], Provider]
type WalkEntry = tuple[ProviderEntry, list[ProviderEntry]]


def walk(
    provider: Provider,
) -> Iterable[WalkEntry]:
    stacks: deque[tuple[Provider, list[str], list[ProviderEntry]]] = deque(
        [(provider, [], [])]
    )
    while stacks:
        current_provider, current_path, children_entries = stacks.pop()
        ...


ROOT = RootProvider()
data = ROOT.create_child("data", InMemoryFolderProvider)
data.create_child("tz", TZFolder)
memory = data.create_child("memory", InMemoryFolderProvider)
folder1 = memory.create_child("folder1", InMemoryFolderProvider)
file2 = folder1.create_child("file2.txt", InMemoryFileProvider)
file2.write("This is file 2 in folder1.")
path_parts = ["data", "memory", "folder1", "file2.txt"]
pa = resolve(ROOT, path_parts)
print(pa.read())  # Output: This is file 2 in folder1.

tz = resolve(ROOT, ["data", "tz"])
for (name, provider), children in walk(ROOT):
    for c, child_provider in children:
        print(f"{name}/{c}")
        