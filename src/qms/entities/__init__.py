"""Entity (module) declarations grouped by QMS functional area.

Scope: automotive aftermarket parts manufacturer & supplier. Shipping,
receiving, inventory and warehouse functions are intentionally excluded.
"""

from qms.entities import master, suppliers, problem, development, production, resources, system

ALL_ENTITIES = (
    master.ENTITIES
    + suppliers.ENTITIES
    + problem.ENTITIES
    + development.ENTITIES
    + production.ENTITIES
    + resources.ENTITIES
    + system.ENTITIES
)
