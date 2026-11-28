"""Guardian Agent — an autonomous opportunity scout with hard safety gates.

Small, auditable loop: collect -> extract -> firewall -> gates -> file -> trace.
No LLM is required: default mode is deterministic (regex/schema) extraction.
An optional LLM may assist extraction only, behind GUARDIAN_LLM_MODE, and
never decides a gate — gates are plain code in gates.py.
"""

__version__ = "0.1.0"
