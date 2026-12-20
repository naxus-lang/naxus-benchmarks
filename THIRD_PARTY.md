# Third-party dependencies

The [async Rust comparison](benchmarks/async-src/Cargo.lock.in) fetches
tokio 1.54.1 (MIT) and pin-project-lite 0.2.19 (Apache-2.0 OR MIT).
The [ORM comparison manifest](benchmarks/orm-src/package.json) lists the
direct Node packages. No node_modules tree is included. Resolve and review
the complete dependency graph before redistributing benchmark binaries.

The compiler checkout supplies Naxus examples, packages and runtime sources.
See [Naxus licensing](https://github.com/naxus-lang/naxus-compiler/blob/main/LICENSE)
for the terms applicable to those files. External compilers, language
runtimes and database tools are installed separately.
