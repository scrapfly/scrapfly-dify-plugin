# Development and release of the plugin. uv runs the tests; scripts/dify-plugin.sh fetches the dify CLI of the pinned release.
VERSION := $(shell sed -n 's/^version = "\(.*\)"$$/\1/p' pyproject.toml)
PACKAGE := dist/scrapfly-$(VERSION).difypkg
DIFY := $(CURDIR)/scripts/dify-plugin.sh
# The Python of the Dify plugin runtime (manifest.yaml); PYTHON=3.15 runs the tests on another.
PYTHON ?= 3.12
RUN := uv run --frozen --python $(PYTHON)
# patch, minor, major or a version such as 1.2.0.
BUMP ?= patch

.PHONY: help test runtime live lock package check release

help: ## Show the targets
	@awk 'BEGIN {FS = ":.*?## "} /^[a-z-]+:.*?## / {printf "  %-10s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

test: ## Run the unit tests
	$(RUN) pytest

runtime: ## Run every tool in the Dify plugin runtime, with the dify CLI
	DIFY_CLI_PATH=$(DIFY) $(RUN) pytest -m runtime

live: ## Run every tool against Scrapfly with the key in SCRAPFLY_API_KEY, which spends its credits
	$(RUN) pytest -m live

lock: ## Lock the dependencies again after a change of pyproject.toml
	uv lock

package: ## Build the plugin package in dist/
	mkdir -p dist
	$(DIFY) plugin package . -o $(PACKAGE)

check: package ## Check the package with the Dify Marketplace validator, and that the package and the source archive leave out development files
	scripts/marketplace-check.sh $(PACKAGE)
	! unzip -Z1 $(PACKAGE) | grep -E '^(tests|scripts|docs|\.github)/|^Makefile$$'
	! git archive --worktree-attributes HEAD | tar -t | grep -E '^(tests|scripts|\.github)/|^(Makefile|\.difyignore|\.env\.example|\.gitattributes|\.gitignore)$$'

release: ## Set the next version (BUMP=patch, minor, major or 1.2.0), commit, tag and push it: the release workflow publishes it
	scripts/release.sh $(BUMP)
