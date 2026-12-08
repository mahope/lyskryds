import os

# Testene kalder load_data flere gange; forvarmning af ø-fliserne i baggrunden ville
# hver gang konkurrere om CPU'en med testene. Fliserne laves stadig, når de hentes.
os.environ.setdefault("WARM_TILES", "0")
