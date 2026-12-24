# operantkit-mcp

:jp: [日本語版 README](https://github.com/OperantKit/operantkit-mcp/blob/main/README.ja.md)

**Turn your AI assistant's answer into a schedule that was really run.** An MCP server that gives an assistant the tools to check a reinforcement schedule, simulate it, write its Method section, and analyze its logs.

> Write a concurrent VI 30-s VI 60-s schedule with a 2-s changeover delay. Simulate 30 minutes, and give me the Procedure paragraph.

This is what the server returns to an assistant asked that.

| Step | What comes back |
|---|---|
| Check the schedule | `Conc(VI30s, VI60s, COD=2s)`, no errors |
| Simulate 30 minutes | responses 1,761 and 1,760, reinforcers 31 and 20 on the two operanda |
| Write the paragraph | "Responses were reinforced under a concurrent VI 30-s VI 60-s schedule. A 2-s changeover delay was in effect." with its references |
| Draw the cumulative record | the figure below |

<p align="center"><img src="https://raw.githubusercontent.com/OperantKit/operantkit-mcp/main/docs/assets/conc.png" width="560" alt="Cumulative record of a 30-minute simulation of concurrent VI 30-s VI 60-s. The pen returns to 0 every 550 responses, and short marks show the reinforcers"></p>

- **The numbers are not guesses.** Responses and reinforcers are counted from a session that ran.
- **A wrong expression stops before it runs.** Write `FR 0`, and the answer tells you to use `EXT` for extinction.
- **Back and forth with papers.** A Method section becomes a schedule, and a schedule becomes a Method section.
- **It reads your own logs, too.** Pauses, interresponse times, the matching law, cumulative records.
- **It runs on your computer.** The server sends nothing out.

## Connect it

```bash
pip install operantkit-mcp
claude mcp add --transport stdio operantkit -- operantkit-mcp
claude mcp list
# operantkit: operantkit-mcp  - ✔ Connected
```

Python 3.11 or newer. Outside Claude Code, any assistant that speaks the Model Context Protocol (MCP) can use it: register `operantkit-mcp` as a stdio server. If it does not connect, give the full path, for example `-- /path/to/.venv/bin/operantkit-mcp`.

For Claude Code there is also a [plugin](https://github.com/OperantKit/claude-plugin) that teaches Claude when to use these tools.

## How many reinforcers does a changeover delay cost?

To compare, run it twice. For one hour in which a simulated subject keeps pressing both levers:

| Schedule | Reinforcers (VI 30-s side, VI 60-s side) |
|---|---|
| `Conc(VI 30-s, VI 60-s)` | 115, 59 |
| `Conc(VI 30-s, VI 60-s, COD=2-s)` | 62, 42 |

For a subject that switches all the time, a 2-s delay took away 40% of the reinforcers. You know that before you use a chamber. [The calls behind both examples →](https://github.com/OperantKit/operantkit-mcp/blob/main/docs/en/tools.md#calls-and-results)

## What you can ask for

| Request | Tool |
|---|---|
| Is this schedule written correctly? | `check_dsl` |
| How many reinforcers in 30 minutes? | `simulate` |
| Write the Method section | `dsl_to_method` |
| Turn this Method section into a schedule | `method_to_dsl` |
| What happened in this log? | `summarize_okl` |
| Analyze this log and draw it | `analyze_okl` |
| Fit a discounting curve to these probabilities | `fit_probability_discounting` |

[Inputs and outputs of each tool →](https://github.com/OperantKit/operantkit-mcp/blob/main/docs/en/tools.md)

Inside are [contingency-dsl-py](https://github.com/OperantKit/contingency-dsl-py), [contingency-py](https://github.com/OperantKit/contingency-py), [contingency-dsl2procedure](https://github.com/OperantKit/contingency-dsl2procedure), [contingency-procedure2dsl](https://github.com/OperantKit/contingency-procedure2dsl), and [session-analyzer](https://github.com/OperantKit/session-analyzer). You can call the same packages from your own program.

## Good to know

- The simulated subject responds at a constant rate and does not learn. The simulation shows what the schedule delivers, not how an animal would behave.
- Logs are counted only while a schedule was in effect, so habituation does not mix in. Ask for a phase or the whole log to see the rest.
- VI, VR, and VT values change from run to run. To fix them, ask for a seed, which adds `@algorithm("fleshler-hoffman", seed=1)` to the schedule.
- `method_to_dsl` works by rules and can miss parts of a text. It returns the parts it could not read.
- What your assistant sends to its own provider is up to the assistant.

To work on this package, run `pip install -e ".[test]"` and `pytest` in a clone.

MIT License. See [LICENSE](https://github.com/OperantKit/operantkit-mcp/blob/main/LICENSE).
