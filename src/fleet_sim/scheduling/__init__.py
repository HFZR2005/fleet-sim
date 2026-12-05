"""Ways to schedule a fleet's batteries for one day.

Every way implements ``Scheduler`` (``scheduler.py``): a fleet and a day in,
the prices and each allocation's schedules out. ``independent.py`` solves
each home alone at fixed prices. ``market.py`` solves the price equilibrium
of the fleet in the loop. A coordinator is a new module here with a class
that implements ``Scheduler``.
"""
