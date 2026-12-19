.PHONY: build test web cli demo paired-demo engine-test tui-test analysis-test

build:
	cargo build --locked --manifest-path engine/Cargo.toml --target-dir engine/target
	go -C tui build -o ../cli/bin/interleave-tui .
	npm --prefix frontend run build

test: engine-test tui-test analysis-test

engine-test:
	cargo test --locked --manifest-path engine/Cargo.toml --target-dir engine/target

tui-test:
	go -C tui test ./...

analysis-test:
	uv --directory analysis run --frozen python -m unittest discover -s tests -v

web:
	npm --prefix frontend run dev

cli:
	npx interleave

demo:
	uv --directory analysis run --frozen python inspect_log.py --demo

paired-demo:
	uv --directory analysis run --frozen python -u runoscope_demo.py
