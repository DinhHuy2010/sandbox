#!/usr/bin/env bash
set -euo pipefail

generated_dir=$(mktemp -d)
trap 'rm -rf -- "$generated_dir"' EXIT

datamodel-codegen \
    --input schemas/openalex_openapi.json \
    --input-file-type openapi \
    --output-model-type msgspec.Struct \
    --target-python-version 3.12 \
    --use-msgspec-nullable-enum-alias \
    --use-standard-collections \
    --use-union-operator \
    --use-schema-description \
    --use-field-description \
    --disable-timestamp \
    --allow-population-by-field-name \
    --collapse-reuse-models \
    --collapse-root-models \
    --keep-model-order \
    --reuse-model \
    --strict-nullable \
    --use-default \
    --use-frozen-field \
    --use-generic-base-class \
    --extra-fields ignore \
    --field-constraints \
    --use-field-description-example \
    --use-inline-field-description \
    --use-annotated \
    --formatters ruff-check ruff-format \
    --output "$generated_dir/raw_models.py"

python consolidate_models.py "$generated_dir/raw_models.py" > "$generated_dir/dhoa_models_generated.py"
ruff format "$generated_dir/dhoa_models_generated.py"
mv -- "$generated_dir/dhoa_models_generated.py" dhoa_models_generated.py
