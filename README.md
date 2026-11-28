[![pypi](https://img.shields.io/pypi/v/inventree-part-import)](https://pypi.org/project/inventree-part-import/)
[![python](https://img.shields.io/badge/Python-3.11+-blue)](https://www.python.org/)
[![mit](https://img.shields.io/badge/license-MIT-lightgrey)](LICENSE)

# InvenTree Part Import

This project offers a command line interface to easily import parts from suppliers like
DigiKey, LCSC, Mouser, McMaster-Carr, etc. into your InvenTree instance.

## Installation

```console
pipx install inventree-part-import
```

*(`pip` should also work, but [`pipx`](https://github.com/pypa/pipx) is the new recommended way
to install standalone applications)*

### Arch Linux

Latest version from PyPI is available on AUR as
[python-inventree-part-import](https://aur.archlinux.org/packages/python-inventree-part-import).<br>
Git master version is available as
[python-inventree-part-import-git](https://aur.archlinux.org/packages/python-inventree-part-import-git).<br>
(Thanks to [@randrej](https://github.com/randrej)!)

### From Source

#### Using `uv` (recommended)

If you have [`uv`](https://github.com/astral-sh/uv) installed, you can run the tool directly from the project root:

```console
uv run inventree-part-import <part_number>
```

#### Using `pip`

You can install the package in editable mode:

```console
pip install -e .
inventree-part-import <part_number>
```

## Getting Started

### Initial Configuration

When using the CLI tool for the first time, it will guide you through creating your own
configuration.

When configuring suppliers, it's **highly recommended** to always enable the DigiKey API:

```console
select the suppliers you want to setup: (SPACEBAR to toggle, ENTER to confirm)
> [x] DigiKey
  [ ] LCSC
  [ ] Mouser
  [ ] Reichelt
  [ ] TME
```

#### Default categories/parameters configuration

```console
setup default categories/parameters configuration:
> Copy categories from InvenTree
  Copy default categories configuration
  Create empty configuration (manual setup)
```

If you have already been using InvenTree for some time (so you already have setup your category
structure, parts, etc.), select the `Copy categories from InvenTree` option, to automatically
setup a configuration which matches your InvenTree database.

If you are a new user, you can select the `Copy default categories configuration` to create
a basic configuration which you can extend in the future.

You can also create your own configuration from scratch (or manually copy
[someones existing configuration](https://github.com/30350n/inventree_part_import_config)
) by selecting the `Create empty configuration (manual setup)` option.

### Basic Usage

To import parts, simply use the `inventree-part-import` command, followed by the supplier or
manufacturer part numbers of the parts you want to import.

```console
$ inventree-part-import <part_number_1> <part_number_2> ...
```

You can also batch import multiple parts from tabular data files (`.csv`, `.xlsx`, etc.) like
so:

```console
$ inventree-part-import parts.csv
```

## Supplier Setup

Each supplier is configured once with `inventree-part-import --configure <supplier>`, which
prompts for its settings and saves them to [`suppliers.yaml`](#suppliersyaml) in your config
directory. Press Enter at a prompt to accept the default shown in brackets. Optional fields
with an empty default (`[]`) can be left blank this way.

`currency`, `language` and `location` come from [`config.yaml`](#configyaml) unless you
override them per supplier in `suppliers.yaml`.

> [!WARNING]
> `suppliers.yaml` stores API keys and passwords in plain text. Keep it private and never
> commit it (the config directory's `.gitignore` already excludes it).

### DigiKey

1. Sign in to the [DigiKey API portal](https://developer.digikey.com) and create an
   organization if you don't have one.
2. Create a [**Production App**](https://developer.digikey.com/documentation?atab=tab_link_3)
   and enable the **ProductInformation V4** API for it. **A Sandbox app will not work.**
   The OAuth callback URL isn't used by this tool (it uses the client-credentials flow), so
   any value such as `https://localhost` is fine.
3. Copy the app's **Client ID** and **Client Secret**, then run:

   ```console
   $ inventree-part-import --configure digikey
   ```

   | Prompt | Value |
   | --- | --- |
   | `client_id` | Client ID from the portal |
   | `client_secret` | Client Secret from the portal |

DigiKey only accepts some currencies, languages and locations; an unsupported value in
`config.yaml` makes setup fail with a message naming it.

### Mouser

1. Request a **Search API** key from the [Mouser API Hub](https://www.mouser.com/api-hub/).
2. Run:

   ```console
   $ inventree-part-import --configure mouser
   ```

   | Prompt | Value |
   | --- | --- |
   | `api_key` | Your Mouser Search API key |
   | `browser_cookies` | Leave blank unless you use scraping (see below) |
   | `locale_url` | Press Enter for `www.mouser.com`, or your regional Mouser domain |

**Using Mouser without scraping:** set `scraping: false` in `config.yaml` and leave
`browser_cookies` blank. Mouser then uses only the official API: stock, pricing,
description and datasheet still import, but part parameters and the category path can't be
retrieved, so you'll pick the category yourself.

**Using Mouser with scraping:** if Mouser blocks the scraper, set `browser_cookies` to the
name of a browser you've visited mouser.com in (for example `firefox` or `chrome`) so its
cookies are reused.

### McMaster-Carr

McMaster-Carr's API uses a client certificate (mTLS) plus a username and password. You need:

- The approved `.pfx` client certificate McMaster-Carr issued you, and its import password
- Your mcmaster.com website username and password (the account the certificate was issued for)

1. **Convert the certificate to PEM.** This tool can't read `.pfx` files directly. From the
   repository root, run the included converter, which works the same on Windows, macOS and
   Linux:

   ```console
   $ uv run scripts/pfx_to_pem.py path/to/mcmaster.pfx
   ```

   It asks for the `.pfx` import password (the password that protects the certificate file,
   usually not your API password) and writes `mcmaster.pem` next to the `.pfx`. Use
   `-o <path>` to choose another location, or `--force` to overwrite an existing file.
   `uv` installs the `cryptography` package it needs on the fly.

   McMaster-Carr certificates often use old RC2-40 encryption, which OpenSSL 3 rejects
   unless its legacy provider is installed (Git for Windows' copy usually doesn't have it).
   The script reads these files without OpenSSL. If you'd rather use OpenSSL and it has the
   legacy provider:

   ```console
   $ openssl pkcs12 -legacy -in mcmaster.pfx -out mcmaster.pem -nodes
   ```

   > [!WARNING]
   > The `.pem` file contains your private key without a password. Keep it private and out
   > of version control.

2. **Configure the supplier:**

   ```console
   $ inventree-part-import --configure mcmaster
   ```

   | Prompt | Value |
   | --- | --- |
   | `cert path (.pem)` | Full path to `mcmaster.pem` (quotes are fine) |
   | `website username` | The username you sign in to mcmaster.com with |
   | `website password` | Your mcmaster.com website password |
   | `currency` | Press Enter for `USD` |

   McMaster-Carr's API logs in with your **mcmaster.com website account**, the one the
   certificate was issued for. It is not a separate API password, and not the `.pfx`
   import password. These are saved in `suppliers.yaml` as `cert`, `username` and
   `password`.

3. **Test it** with a single part number:

   ```console
   $ inventree-part-import 90600A134
   ```

   The first lookup of a part subscribes you to that product in McMaster-Carr's system.
   Product data is cached in `./data/mcmaster.duckdb`, relative to the directory you run the
   command from. See [Bulk Sync to DuckDB](#bulk-sync-to-duckdb) to fetch many parts at once.

## Configuration

### `inventree.yaml`

This file is used to configure authentication to your InvenTree host.
It has two parameters:

- `host`: the host url to connect to (including port, if required)
- `token`: the user token to authenticate with (this will be retrieved automatically by the CLI)

### `config.yaml`

This file is used to configure general settings of the CLI tool, as well as default locales.
The following parameters have to be set:

- `currency`: the default currency to use when searching suppliers (ISO4217 code)
- `language`: the default language to use when searching suppliers (ISO639 code)
- `location`: the default location to use when searching suppliers (ISO3166 code)
- `scrape`: whether or not web page scraping is allowed (this can get you temporarily blocked)
- `interactive_part_matches`: the maximum number of parts to display in interactive mode
  (set to null to disable)
- `interactive_category_matches`: the maximum number of categories to display in interactive mode
- `interactive_parameter_matches`: the maximum number of parameters to display in interactive mode
- `part_selection_format`: standard python format str used to format each line of the
  interactive part selection menu (any fields from the `ApiPart` dataclass can be used,
  defaults to: `"{MPN} | {manufacturer} | {SKU} | {supplier_link}"`)
- `auto_detect_columns`: list of column names in tabular data files that will be automatically
  detected (defaults to `["Manufacturer Part Number", "MPN", "part_id"]`)

### `suppliers.yaml`

This file is used to configure supplier specific behavior.
The following parameters are always available:

- `currency`: overrides the currency for searching this supplier (see [`config.yaml`](#configyaml))
- `language`: overrides the language for searching this supplier (see [`config.yaml`](#configyaml))
- `location`: overrides the location for searching this supplier (see [`config.yaml`](#configyaml))

Additionally suppliers can have extra parameters for authentifcation to their respective APIs.
These can be set via the CLI like so: `inventree-part-import --configure <supplier>`.

#### McMaster-Carr

See [Supplier Setup: McMaster-Carr](#mcmaster-carr) for credentials and certificate setup.

**Note**: This integration uses a two-stage process. Data is first synced from the API to a local **DuckDB** database (located at `./data/mcmaster.duckdb`) using **dlt**. This ensures that product details and your "subscription" status for parts are persisted even if the import to InvenTree fails.

#### Bulk Sync to DuckDB

You can bulk-sync McMaster product data directly to a local DuckDB database without importing into InvenTree using the `--mcmaster-sync` option:

```console
$ inventree-part-import --mcmaster-sync 90600A134 90591A250 parts_list.csv
```

Optional parameters:
- `--db-path`: Override the default database path (default: `./data/mcmaster.duckdb`).

This is useful for pre-populating a local cache or maintaining a local product database.

**Note**: Searching for a part number for the first time will automatically "subscribe" you to that product in the McMaster-Carr system if you aren't already.

#### DigiKey

See [Supplier Setup: DigiKey](#digikey).

#### Mouser

See [Supplier Setup: Mouser](#mouser).

#### TME

Request an API key at the [Developers Page](https://developers.tme.eu/).

### `categories.yaml`

This file should specify all your InvenTree categories, as well as metadata like category
aliases, parameters, etc. for them.

It's defined as hierarchical tree structure where every 'node' represents a category.
For example:

```yaml
Electronics:
    Capacitors:
        Ceramic:
        Electrolytic:
Products:
```

Additionally you can define the following meta attributes (starting with `_`):

- `_aliases` has to be a list of supplier category names which will be mapped to that category
- `_description` specifies the categories description (defaults to category name)
- `_ignore` makes `inventree-part-import` ignore that category, as well as any subcategories
- `_parameters` has to be a list of parameter names (for parameters defined in
  [`parameters.yaml`](#parametersyaml)) this category uses<br>
  **note: parameters get inherited by sub categories**
- `_omit_parameters` has to be a list of parameters names defined in parent categories that
  get omitted from the category
  **note: this is disfunctional in InvenTree >= 1.2.0 as parameter inheritance happens directly in InvenTree**
- `_structural` can be set to `true` to make the category structural

Here's an example for a config with special attributes:

```yaml
Electronics:
    _description: Electronic Components # custom description
    _structural: true # no parts are allowed to be directly in this category
    Capacitors:
        _parameters: # parameters for both the 'Ceramic' and 'Electrolytic' categories
            - Capacitance
            - Tolerance
        Ceramic:
        Electrolytic:
            _aliases: # category names mapped to this category from various suppliers
                - Aluminum Electrolytic Capacitors
                - Aluminum Electrolytic Capacitors - SMD
                - Aluminum Electrolytic Capacitors - Leaded
                - Electrolyte Capacitors
Products:
    _ignore: true # this category contains our own products, so we won't import anything into it
```

### `parameters.yaml`

This file should specify all your InvenTree parameters, as well as metadata for them.

The following meta attributes are available:

- `_aliases` has to be a list of supplier parameter names which will be mapped to that parameter
- `_description` specifies the parameters description (defaults to parameter name)
- `_unit` specifies the parameters unit (experimental)

Here's an example for a single parameter:

```yaml
Input Voltage:
    _aliases:
        - Voltage - Input
        - Voltage - Input (Max)
        - Maximum Input Voltage
    _description: Max Input Voltage # optional
    _unit: V # experimental, this can lead to import problems
```

### Pre Creation Hooks (`hooks.py`)

Pre creation hooks are functions that get run after part information has been parsed from a
supplier, but before the InvenTree part gets created. They basically let you modify a part,
before it gets imported. This can be very useful in some cases.

For example, here's one that assigns transistors into different categories, based on their type:

```py
def fix_transistor_categories(api_part):
    if "BJT" in api_part.category_path[-1] or "Bipolar (BJT)" in api_part.category_path:
        transistor_type = api_part.parameters.get("Transistor Type", "")
        if "NPN" in transistor_type:
            api_part.category_path.append("NPN")
        elif "PNP" in transistor_type:
            api_part.category_path.append("PNP")
```

You can define any number of them in a `hooks.py` file in your configuration directory.
They'll get called in the order they're defined in.

For more examples, checkout my [config repository](https://github.com/30350n/inventree_part_import_config).

## Goal

The end goal of this project is to not exist anymore in it's current form. Ideally everything
the CLI tool does would be directly available from the InvenTree web interface. This will most
likely be done by implementing plugins which offer the required functionality for each supplier.

## Credits

- [InvenTree](https://inventree.org/) ([@SchrodingersGat](https://github.com/SchrodingersGat) and [@matmair](https://github.com/matmair))
  This project wouldn't exist without their brilliant work on creating the awesome open-source
  inventory management solution.

- [Ki-nTree](https://github.com/sparkmicro/Ki-nTree) ([@eeintech](https://github.com/eeintech))
  This project is inspired by Ki-nTree and aims to fix most of the issues I've had with it.
  It only provides the part importing functionality, but tries to improve it in every way.

- Thanks to [@atanisoft](https://github.com/atanisoft) for extensive beta testing!

## License

- This project is licensed under the [MIT](LICENSE) license.
