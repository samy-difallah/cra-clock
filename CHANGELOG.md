# Changelog

All notable changes to this project are documented in this file.

## 0.1.4 - 2026-12-31

### Bug fixes

- **case**: Refuse a repeated fix or filing, which moved deadlines later (#42)
- **case**: Refuse impossible dates, which delayed deadlines or hid late filings (#43)
- **cli**: Say in plain words what each command and option does (#44)

### Documentation

- **design**: Plan open --id and the renaming of --root to --cases-dir in v0.2 (#45)

### Miscellaneous

- **github**: Add issue forms for bugs and feature requests (#46)

## 0.1.3 - 2026-12-31

### Bug fixes

- **reports**: Follow SRP glossary 1.8 (#38)
- **case**: Say how to quote yes, no and numbers in case files (#39)

### Build

- Write the author name without capitals (#37)

## 0.1.2 - 2026-12-30

### Documentation

- **security**: State that log tampering is not detected yet (#29)
- **readme**: Show the deadlines as a table (#30)
- **readme**: Link the regulation, the platform and the design (#31)
- **readme**: Mark v0.1 as released in the roadmap (#32)
- **readme**: Show command output as terminal images (#34)

### Build

- Mark the package as alpha and link its changelog (#33)

## 0.1.1 - 2026-12-27

### Bug fixes

- **case**: Report a last event line without its final newline (#14)
- **cli**: Round the current time up to a whole second (#15)
- **cli**: Lay out status in aligned tables readable at 80 columns (#16)
- **cli**: Lay out draft in sections readable at 80 columns (#17)
- **cli**: Lay out csirt like the other commands, links whole (#18)
- **cli**: Group validate problems by case, with a marker and a summary (#19)
- **cli**: Show recorded events as readable lines and hint what follows open (#20)
- **cli**: Show every error in one format and in command-line terms (#21)
- **cli**: Show file errors as a message, never a traceback (#22)
- **cli**: Report a root that does not exist instead of showing no case (#23)
- **cli**: Refuse a CASE that is not a case ID as a usage error (#24)
- **cli**: Show help with plain argument names, aligned and in workflow order (#25)

### Documentation

- **readme**: Show the Python library and split the usage notes (#26)

## 0.1.0 - 2026-12-20

### Features

- **models**: Add the data contract models and JSON Schemas (#3)
- **case**: Open, record and validate case folders (#4)
- **models**: Follow SRP glossary 1.7 (#5)
- **reports**: Add report drafts and the draft command (#6)
- **clock**: Add deadlines, states, flags and the status command (#7)
- **csirt**: Add the CSIRT lookup and the csirt command (#8)

### Bug fixes

- **cli**: Keep status tables and command descriptions whole, with no type on flags (#10)

### Documentation

- Settle the open v0.1 design questions (#2)
- **readme**: Add installation and roadmap sections (#11)
- **readme**: Add version, Python, CI and license badges

### Tests

- **examples**: Run status and draft on example cases (#9)

### Miscellaneous

- Scaffold the repository (#1)
