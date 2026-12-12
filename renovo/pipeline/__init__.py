"""County pipeline: one command takes a county from raw deliveries to a fully scored platform.

    python -m pipeline 48317 status            what has run, what each stage left behind
    python -m pipeline 48317 plan              the stages that would run, in order
    python -m pipeline 48317 run               every enabled stage, in order
    python -m pipeline 48317 run --from hbp    resume from a stage
    python -m pipeline 48317 run --only lease_rules
    python -m pipeline 48317 coverage          per-tract coverage summary

Stages are listed in pipeline/stages.yaml (shared by every county); a county's
manifest in pipeline/counties/<fips>.yaml names its source files and switches
stages on or off. Run from the db folder with PERMIAN_DSN set.
"""
