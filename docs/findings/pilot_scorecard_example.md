# Pilot scorecard example (from fixture records)

Generated strictly from validated result records. Suites are separated and host envelopes are never pooled.

## Suite: raw

### Host envelope: `Mac17,6-128gb-wired0`

| Engine            | Model                                                      | Cache                                   | Draft | State         | Status | TTFT (s) | Prefill (tok/s) | Decode (tok/s) | Caveats / Reason                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | Record                       |
| :---------------- | :--------------------------------------------------------- | :-------------------------------------- | :---- | :------------ | :----- | -------: | --------------: | -------------: | :-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | :--------------------------- |
| ollama (defaults) | qwen3.5:35b-a3b-coding-nvfp4 (safetensors/nvfp4, 4.99 bpw) | ollama-native (engine_native, declared) | none  | cold r1.1     | ok     |    1.306 |          2694.4 |          123.3 | cache: declared; n=1                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            | [396419e1](#record-396419e1) |
| ollama (defaults) | qwen3.5:35b-a3b-coding-nvfp4 (safetensors/nvfp4, 4.99 bpw) | ollama-native (engine_native, declared) | none  | cold r1.1     | failed |        — |               — |              — | failed: HTTP 500: llama-server process has terminated: exit status 1: error: Failed to load mmproj model from /Users/thomashan/.ollama/models/blobs/sha256-f5ee307a2982106a6eb82b62b2c00b575c9072145a759ae4660378acda8dcf2d error loading model: error loading model hyperparameters: key qwen35moe.rope.dimension_sections has wrong array length; expected 4, got 3 error loading model: error loading model hyperparameters: key qwen35moe.rope.dimension_sections has wrong array length; expected 4, got 3 | [c4292237](#record-c4292237) |
| ollama (defaults) | qwen3.5:35b-a3b-coding-nvfp4 (safetensors/nvfp4, 4.99 bpw) | ollama-native (engine_native, declared) | none  | ram_warm r1.1 | ok     |    1.306 |           362.5 |          123.6 | cache: declared; n=1                                                                                                                                                                                                                                                                                                                                                                                                                                                                                            | [b2ed7b4a](#record-b2ed7b4a) |

## Suite: cache

_No records for this suite._

## Suite: draft

_No records for this suite._

## Records

| Anchor                                                                                         | Record ID  | Created              | Envelope             | Engine | Model                        | Status |
| :--------------------------------------------------------------------------------------------- | :--------- | :------------------- | :------------------- | :----- | :--------------------------- | :----- |
| <a id="record-396419e1"></a>`396419e1456448f1092edded948aa0c3ea4de7d9e130ab2a3a74ff25f9515b22` | `396419e1` | 2026-12-11T03:28:05Z | Mac17,6-128gb-wired0 | ollama | qwen3.5:35b-a3b-coding-nvfp4 | ok     |
| <a id="record-c4292237"></a>`c429223757da45909e90c859d16bb0c5ee39b5193576b3eaf0456e919e0bdf76` | `c4292237` | 2026-12-11T03:28:05Z | Mac17,6-128gb-wired0 | ollama | qwen3.5:35b-a3b-coding-nvfp4 | failed |
| <a id="record-b2ed7b4a"></a>`b2ed7b4a847f52a7694f2246bd0ef7618c5f35ebe50a0c676e1e590dbc37e426` | `b2ed7b4a` | 2026-12-11T03:28:05Z | Mac17,6-128gb-wired0 | ollama | qwen3.5:35b-a3b-coding-nvfp4 | ok     |
