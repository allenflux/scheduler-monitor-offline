# Scheduler Monitor

[简体中文](README.md) · English

## About

Report workflow events, node timings, and GPU metrics to a configured endpoint. This extension is temporarily excluded from the default image.

**Features**

- Workflow event logging and execution timing
- GPU metrics collection
- Asynchronous reporting with queued retries

<a name="catalog"></a>

[View parameters and wiring diagram](#ports)

## Examples

<details>
<summary>Trace bottlenecks using timings and VRAM</summary>

Nodes · [Scheduler Monitor (Auto)](#node-1)

![Trace bottlenecks using timings and VRAM (Chinese diagram)](docs-cn/art/workflow.svg)

![Scheduler Monitor (Auto) wiring diagram](docs-cn/art/node-001.svg)

</details>

## Usage

1. Configure the reporting endpoint.
2. Start ComfyUI and run a workflow.
3. Collect timings for each node.
4. Compare timings with VRAM usage.

<a name="install"></a>

## Installation

This extension is excluded from the default image. Use the command only for a separate installation.

Install [ComfyUI](https://github.com/Comfy-Org/ComfyUI) and `comfy-cli`, then configure the CLI to use the registry that hosts this version.

```bash
comfy node install scheduler-monitor-offline@1.0.6 --mode local --no-deps --exit-on-fail
```

`--no-deps` skips dependency installation. The package uses the libraries in the image and the bundle. Restart ComfyUI to load the extension.

Reference environment · Linux x86_64 · Python 3.12 · ComfyUI 0.48.1

<a name="ports"></a>

## Parameters and wiring

<a name="node-1"></a>

<details>
<summary>Scheduler Monitor (Auto)</summary>

Workflow ID `SchedulerMonitorNode` · Menu `utils`

![Scheduler Monitor (Auto) · wiring diagram](docs-cn/art/node-001.svg)

This node can serve as a workflow output.

</details>

---

[Packaging](PACKAGING.md) · [Original documentation](README.md#original)
