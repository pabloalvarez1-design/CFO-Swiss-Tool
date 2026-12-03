"""Módulos de tareas. Importar un módulo lo registra en cfo_tool.registry.TASKS.

Para añadir una tarea nueva: crea un archivo aquí con una función decorada con
@task(...) que devuelva un TaskResult, e impórtalo en esta lista.
"""
from cfo_tool.modules import accruals, close_checklist, ebitda, gl_structure, reconciliation, variance  # noqa: F401
