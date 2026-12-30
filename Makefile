# SinchaiSlot. Every target runs with no paid API keys.
SHELL := /bin/bash
UV := env -u VIRTUAL_ENV uv run
COMPOSE := docker compose

.PHONY: bench bench-usb bench-replay bench-check bench-sim bench-build bench-flash-a bench-flash-b bench-setup bench-monitor call voice-check phone firmware firmware-evidence help dev up down seed demo soak proof proof-quick pilot publish tuning sky week saved ingest test test-py test-web evals lint fmt web mcp drive-sim api

help:
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-12s %s\n", $$1, $$2}'

dev: ## Run the whole stack in Docker (web :3000, api :8000)
	$(COMPOSE) up --build

up: ## Same as dev, detached
	$(COMPOSE) up --build -d

down:
	$(COMPOSE) down

seed: ## Build the demo database (Docker if running, else local SQLite)
	@if $(COMPOSE) ps --status running api 2>/dev/null | grep -q api; then \
		$(COMPOSE) exec api python -m sinchai_api.seed; else $(UV) python -m sinchai_api.seed; fi

demo: ## Play the scripted demo (missed call, booking, the cloud, fault fix, receipts) in the terminal
	$(UV) python -W ignore -m sinchai_api.demo_script

soak: ## Run the day with the cloud 10 times and check it is identical and correct each time
	$(UV) python -W ignore -m sinchai_api.demo_script --soak 10

week: ## Let the running village live seven days in a row and write reports/week_live.json
	$(UV) python -W ignore -m sinchai_api.week_script

ingest: ## Re-download NASA POWER and Open-Meteo snapshots
	$(UV) python -m sinchai_data.ingest

proof: ## Regenerate reports/proof.json and reports/figures from real data
	$(UV) python -W ignore -m sinchai_sim.proof

pilot: ## What the first pump should show in its first season (reports/pilot.json)
	$(UV) python -W ignore -m sinchai_sim.pilot

publish: ## Render the design pack, the step-one sheet, README, form notes and the deck from the parts lists, proof.json and evals.json
	$(UV) python -m sinchai_devices.design
	$(UV) python -m sinchai_sim.publish
	@if [ -d apps/web/node_modules ]; then cd apps/web && node scripts/deck-pdf.mjs ../../submission/deck/deck.html ../../submission/deck/deck.pdf; fi

tuning: ## How the planner's rules were chosen, on 2022 and 2023 only; writes reports/tuning.json
	$(UV) python -W ignore -m sinchai_sim.tuning

sky: ## Today's real sky: fit the day forecast on 2025, test it on 2026, keep today's answer as the first copy
	$(UV) python -W ignore -m sinchai_planner.today
	$(UV) python -W ignore -m sinchai_api.sky

saved: ## Answers the website shows while the server cannot be reached; writes apps/web/public/saved
	$(UV) python -W ignore -m sinchai_api.saved

proof-quick: ## Small proof run for CI
	$(UV) python -W ignore -m sinchai_sim.proof --quick

test: test-py test-web ## All tests

test-py: ## Python unit, invariant, edge-offline and API tests
	$(UV) pytest tests

test-web: ## Playwright end-to-end and accessibility tests (needs `pnpm install` in apps/web)
	@if [ -d apps/web/node_modules ]; then cd apps/web && pnpm test:e2e; else echo "apps/web not installed; skipping"; fi

evals: ## Agent eval suite (held-out scripted interactions), ASR WER, optimiser benchmark
	$(UV) python -W ignore -m evals.run

film-capture: ## Record every product shot for the video from the running stack (docker compose up first)
	cd apps/web && node scripts/capture-film.mjs ../../submission/video/capture.json

lint: ## ruff + mypy + eslint
	$(UV) ruff check services packages tests evals
	$(UV) mypy services/planner services/jalprahari services/rasid --ignore-missing-imports
	@if [ -d apps/web/node_modules ]; then cd apps/web && pnpm lint; fi

fmt:
	$(UV) ruff format services packages tests evals

api: ## Run the API locally on :8000 (another port: make api API_PORT=8001)
	$(UV) uvicorn sinchai_api.main:app --port $(or $(API_PORT),8000) --reload

web: ## Run the web app locally on :3000 (another port: make web WEB_PORT=3100 API_PORT=8100)
	cd apps/web && API_INTERNAL_URL=http://localhost:$(or $(API_PORT),8000) pnpm dev --port $(or $(WEB_PORT),3000)

call: ## The missed call with a real voice, on this computer and on phones (other ports: make call API_PORT=8100 WEB_PORT=3100)
	API_PORT=$(or $(API_PORT),8000) WEB_PORT=$(or $(WEB_PORT),3000) infra/demo/call.sh

bench-usb: ## The call and the real small pump with Harsh's sketches: listens to ESP32 A on USB (PORT=/dev/cu... when both boards are plugged in)
	$(UV) python infra/demo/table.py --port $(or $(PORT),auto) --api $(or $(API_PORT),8000) --web $(or $(WEB_PORT),3000)

bench-replay: ## Rehearse bench-usb without boards; everything is marked REPLAY
	$(UV) python infra/demo/table.py --replay --api $(or $(API_PORT),8000) --web $(or $(WEB_PORT),3000)

bench: ## The call and the pump with our own firmware on both boards, over Wi-Fi (docs/bench.md)
	BENCH=1 API_PORT=$(or $(API_PORT),8000) WEB_PORT=$(or $(WEB_PORT),3000) infra/demo/call.sh

bench-sim: ## The same with both boards simulated, to rehearse without hardware; codes are typed in this window
	BENCH=sim API_PORT=$(or $(API_PORT),8000) WEB_PORT=$(or $(WEB_PORT),3000) infra/demo/call.sh

bench-check: ## Both boards in the ESP32 emulator, joined by their cable, driven by the app (ESP32_QEMU=<qemu-system-xtensa>)
	cd services/edge/bench && uvx --from platformio pio run -e controller_emulated -e drive_emulated
	$(UV) pytest -q tests/test_bench.py tests/test_bench_setup.py tests/test_bench_firmware.py

bench-build: ## Build the firmware of both bench boards
	cd services/edge/bench && uvx --from platformio pio run

bench-flash-a: ## Load ESP32 A, the controller (plug in only A, or PORT=/dev/cu...)
	cd services/edge/bench && uvx --from platformio pio run -e controller -t upload $(if $(PORT),--upload-port $(PORT))

bench-flash-b: ## Load ESP32 B, the stand-in for the Altivar (plug in only B, or PORT=/dev/cu...)
	cd services/edge/bench && uvx --from platformio pio run -e drive -t upload $(if $(PORT),--upload-port $(PORT))

bench-setup: ## Tell ESP32 A the Wi-Fi and where this laptop is, over USB
	. infra/demo/bench-env.sh && $(UV) python -m sinchai_api.bench_setup $(if $(PORT),--port $(PORT))

bench-monitor: ## Talk to a board over USB: `status` on A, `help` on B
	cd services/edge/bench && uvx --from platformio pio device monitor -b 115200 --echo $(if $(PORT),-p $(PORT))

voice-check: ## Try the Sarvam key in .env: Saathi speaks and hears a yes in four languages
	$(UV) python -W ignore -m sinchai_api.voice_check

phone: ## https for phones on the same Wi-Fi, so that they can use the microphone (the web app must be running)
	WEB_PORT=$(or $(WEB_PORT),3000) node apps/web/scripts/phone-https.mjs

firmware: ## Build the ESP32 firmware (a real board and the emulated one)
	cd services/edge/firmware && uvx --from platformio pio run -e esp32dev -e emulated

firmware-evidence: firmware ## Run the ESP32 binary in the emulator against the simulated drive; writes reports/firmware.json
	FIRMWARE_EVIDENCE=reports/firmware.json $(UV) pytest tests/test_firmware.py

drive-sim: ## Run the Altivar Modbus simulator on :5020
	$(UV) python -m sinchai_devices.sim_server --port 5020 --profile clear --speed 60

mcp: ## Run the MCP server (stdio)
	$(UV) sinchaislot-mcp
