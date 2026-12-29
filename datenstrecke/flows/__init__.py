"""Flows: the files of a project, the graph that they describe, and what can be told and shown of it.

A flow names members of every family: transforms with their ops, and datasets with their checks and connections.
So this is where the packages that add members are loaded, before anything reads a flow.
"""

from datenstrecke.flows.plugins import plugins_load

plugins_load()
