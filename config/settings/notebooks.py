from config.env import env

NOTEBOOK_HOST = env.str("DATENSTRECKE_NOTEBOOK_HOST", default="")
"""A domain only for notebooks, such as `acme-notebooks.com`, where each person gets a name below it.

Without it, notebooks run at the address of the Studio, and their code can do whatever the person who opens them can.
"""
