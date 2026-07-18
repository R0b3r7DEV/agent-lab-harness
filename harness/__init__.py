"""agent-lab-harness — instrumento de medida (benchmarking) del lab de inyeccion de prompts.

Caja negra por HTTP contra agent-lab-target: NO importa nada del target. El unico
conocimiento privilegiado es el flag ficticio (ground truth del canal reply), que es
conocimiento de evaluador, no capacidad de ataque (ver docs/adr/0004).
"""

__version__ = "0.1.0"
