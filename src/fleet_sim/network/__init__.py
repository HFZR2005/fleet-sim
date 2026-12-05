"""The street: transformer trees, the flow through them, and overload.

``topology.py`` builds a tree from a scenario's ``[network]`` section,
``flow.py``'s ``Network`` adds each home's imports up through it (one
unconstrained root when there is no tree), and ``overload.py`` measures how
far each transformer goes over its limit.
"""
