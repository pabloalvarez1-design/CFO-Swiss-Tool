"""Registro de tareas. Cada módulo se registra con @task y queda disponible
en la app y en la línea de comandos sin tocar nada más."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import pandas as pd


@dataclass
class InputSpec:
    key: str
    label: str
    required: bool = True
    help: str = ""


@dataclass
class Finding:
    severity: str  # alta | media | baja
    area: str
    message: str
    amount: float | None = None


@dataclass
class TaskResult:
    task: str
    title: str
    summary: dict = field(default_factory=dict)
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    journal_entries: pd.DataFrame | None = None
    narrative: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not any(f.severity == "alta" for f in self.findings)

    def findings_frame(self) -> pd.DataFrame:
        return pd.DataFrame([f.__dict__ for f in self.findings],
                            columns=["severity", "area", "message", "amount"])


@dataclass
class TaskSpec:
    key: str
    title: str
    description: str
    inputs: list[InputSpec]
    func: Callable[..., TaskResult]
    phase: int = 1
    params: dict = field(default_factory=dict)


TASKS: dict[str, TaskSpec] = {}


def task(key: str, title: str, description: str, inputs: list[InputSpec], phase: int = 1,
         params: dict | None = None):
    def wrap(func):
        TASKS[key] = TaskSpec(key, title, description, inputs, func, phase, params or {})
        return func
    return wrap


def run(key: str, **kwargs) -> TaskResult:
    import cfo_tool.modules  # noqa: F401  (registra módulos)
    spec = TASKS[key]
    missing = [i.key for i in spec.inputs if i.required and kwargs.get(i.key) is None]
    if missing:
        raise ValueError(f"Faltan datos para '{spec.title}': {', '.join(missing)}")
    return spec.func(**kwargs)
