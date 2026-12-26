# UniProj-EducationalApp

A semester-long compiler project written in Python for a custom course language. The full language specification is available in [the language spec](./extras/spec.md).

## Usage

```bash
python3 compiler.py <file> <output-type> [opt-level]
```

- **`<file>`** — Path to the input source file.
- **`<output-type>`** — Controls which compiler stage output is emitted:

| Flag | Stage / Output |
| :--- | :--- |
| `-l` | Lexed tokens |
| `-p` | Parsed commands |
| `-t` | Typechecked commands |
| `-i` | Ugly C generation |
| `-s` | x86_64 assembly generation |

- **`[opt-level]`** — Only applies when using `-s`:
  - `-O1` — Basic optimizations.
  - `-O3` — Basic optimizations plus tensor contractions.

## Examples & Test Files

The [`extras/`](./extras) directory contains real test programs verified against this compiler:

- **Example 1** — Basic x86_64 assembly generation test.
- **Example 2** — `-O1` optimization test.
- **Example 3 / `-O3` test** — Tensor contraction optimization test.
