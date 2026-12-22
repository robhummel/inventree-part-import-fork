# inventree-part-import-fork

## Project Purpose

A fork of `inventree-part-import`, a command-line tool that imports parts from suppliers (DigiKey, LCSC, Mouser and others) into InvenTree. The fork adds a McMaster-Carr supplier (mutual-TLS login, a `dlt` pipeline into DuckDB, then InvenTree) and a supplier setup guide for DigiKey, Mouser and McMaster-Carr. `AGENTS.MD` and `MCMASTER_API_TO_INVENTREE.MD` describe the McMaster integration.

## Exceptions to global rules

A fork, so its default branch is `master` (as upstream); work lands on `master`, not `main`. `README.md`, `LICENSE` and most of the code are upstream's. Not a server app: no onepage deployment.
