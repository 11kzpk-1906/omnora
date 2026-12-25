"""Metadata-only module registry; extensions are never imported or executed."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ModuleDescriptor:
    name: str
    version: str
    description: str
    api_version: int = 1
    enabled: bool = True


class ModuleRegistry:
    """Register trusted in-process module metadata without dynamic code loading."""

    def __init__(self, api_version: int = 1) -> None:
        self.api_version = api_version
        self._modules: dict[str, ModuleDescriptor] = {}

    def register(self, module: ModuleDescriptor) -> None:
        if not module.name or module.name.strip() != module.name:
            raise ValueError("Module name must be a non-empty, trimmed string.")
        if module.api_version != self.api_version:
            raise ValueError(
                f"Module {module.name!r} requires API {module.api_version}; "
                f"OMNORA provides API {self.api_version}."
            )
        if module.name in self._modules:
            raise ValueError(f"Module already registered: {module.name}")
        self._modules[module.name] = module

    def get(self, name: str) -> ModuleDescriptor | None:
        return self._modules.get(name)

    def list_modules(self, enabled_only: bool = False) -> tuple[ModuleDescriptor, ...]:
        modules = list(self._modules.values())
        if enabled_only:
            modules = [module for module in modules if module.enabled]
        return tuple(sorted(modules, key=lambda item: item.name))
