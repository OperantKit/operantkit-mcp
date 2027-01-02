# Tools and their results

:jp: [日本語版](../ja/tools.md)

## Tools

| Tool | Input | Output |
|---|---|---|
| `check_dsl` | `source` | `ok`, `canonical` (normalized expression), `ast`, `warnings`, `error` (`type`, `message`); errors are returned as data |
| `simulate` | `source`, one of `exit_reinforcers` / `exit_time` (s), `virtual_rate_hz` (1.0), `seed` (0), `reinforcer_duration` (0.5), `output_path`, `overwrite` (false) | `session_seconds`, `counts` per event type, `responses_per_operandum`, `reinforcers_per_operandum`, response and reinforcement rates per minute, `okl_path`. If `output_path` already has content, nothing is run and `ok` is false with `error` (`type`, `message`); pass `overwrite=true` to replace the file |
| `dsl_to_method` | `source`, `style` (`jeab` English / `jaba` Japanese) | `subjects`, `apparatus`, `procedure`, `references`, `markdown` |
| `method_to_dsl` | `text` (Method-section prose) | `dsl`, `schedules` (with `confidence` and `source_text`), `params`, `unrecognized_fragments` |
| `summarize_okl` | `path` (OKL log) | `session_name`, `dsl`, `versions` (of the software that wrote the log), `seed` and `schedule_seed` (from the header; empty or `null` when it does not have them), `clock_type`; `session_seconds`, `counts` per event type, and `operanda` (responses and reinforcers per operandum) for the time a schedule was in effect; `log_seconds` (the whole log); `phases` (`seconds`, `responses`, `reinforcers`, `ended_by`, and `has_schedule` of each phase), `phase_markers`, `notes` |
| `analyze_okl` | `path`, `analyses` (any of `prps` / `irt` / `bouts` / `matching`; default all), `png_path`, `phase` (a phase label), `whole_log` (false) | `prps` and `prp_values`, `irt`, `bouts`, `matching`, `png_path` (cumulative record), `notes` |
| `fit_probability_discounting` | `path` (CSV with the columns `probability` and `value`; probabilities as proportions between 0 and 1), `amount` | `h`, `r_squared`, `n` of the probability-discounting hyperbola of Rachlin, Raineri, and Cross (1991) |

`jeab` follows the Method-section style of the *Journal of the Experimental Analysis of Behavior* (JEAB); `jaba` writes Japanese in the style of the Japanese Association for Behavior Analysis (J-ABA). `prps` are post-reinforcement pauses, `irt` inter-response times, and `bouts` a two-component bout analysis of the inter-response times.

**What is counted.** A log can also hold a habituation period before the session and a period after it. By default `summarize_okl` and `analyze_okl` count only the time a schedule was in effect: from the `state_change` to `RUNNING` to the one to `FINISHED` or `IDLE`. The cumulative record starts at 0 s there. `notes` says how many responses were left out. `analyze_okl` takes `phase="habituation"` to analyze one phase, with or without a schedule, or `whole_log=true` to analyze everything. If the log holds several sessions, inter-response times and pauses are measured within each session and pooled, and the cumulative record draws the sessions end to end. A log without `state_change` lines does not say when a schedule was in effect, so all of it is counted.

## Calls and results

| Call | Result |
|---|---|
| `check_dsl("Conc(VI 30-s, VI 60-s, COD=2-s)")` | `ok: true`, canonical form `Conc(VI30s, VI60s, COD=2s)` |
| `check_dsl("FR 0")` | `ok: false`, `ATOMIC_NONPOSITIVE_VALUE: FR must have a positive value (got 0.0); use EXT for extinction` |
| `dsl_to_method("Conc(VI 30-s, VI 60-s, COD=2-s)")` | "Responses were reinforced under a concurrent VI 30-s VI 60-s schedule. A 2-s changeover delay was in effect." with Fleshler and Hoffman (1962) and Herrnstein (1961) as references |
| `simulate('Conc(VI 30-s, VI 60-s, COD=2-s) @algorithm("fleshler-hoffman", seed=1)', exit_time=1800, output_path="conc.okl")` | 1,800 s of session time; responses 1,761 and 1,760, reinforcers 31 and 20 on the two operanda; the log written to `conc.okl` |
| `analyze_okl("conc.okl", analyses=["matching"])` | relative reinforcement 0.608, relative responses 0.500, sensitivity 0.001 |
| `simulate('Conc(VI 30-s, VI 60-s) @algorithm("fleshler-hoffman", seed=1)', exit_time=3600)` | 115 and 59 reinforcers |
| `simulate('Conc(VI 30-s, VI 60-s, COD=2-s) @algorithm("fleshler-hoffman", seed=1)', exit_time=3600)` | 62 and 42 reinforcers |

The sensitivity near 0 is expected: the simulated subject responds at the same constant rate on both operanda whatever the reinforcement (see [Limitations](#limitations)). The simulation shows how many reinforcers the program delivered on each side (31 on VI 30 s, 20 on VI 60 s); it says nothing about how an animal would distribute its responses. `@algorithm("fleshler-hoffman", seed=1)` fixes the VI values and `simulate`'s `seed` (default 0) fixes the responders, so the same call gives the same numbers and the same log every time; without the annotation the VI values, and so the counts, differ from run to run.

## Limitations

- **The simulated subject does not learn.** `simulate` gives each operandum an independent Poisson responder at `virtual_rate_hz`; reinforcement does not change it. Use simulation to check what the schedule delivers, not to predict behavior.
- **Simulated time.** Between responses the clock advances in 10-ms steps, so fixed-time, variable-time, DRO (differential reinforcement of other behavior), and limited-hold contingencies run even when the subject does not respond. Session times are not wall-clock times.
- **What the 10-ms step affects.** Responses are stamped at the subject's own times, not rounded to a step, so the step size does not change the response and reinforcer counts: in the tests, FR 10, FI 30 s, DRL 2 s, DRO 5 s, FT 30 s, VI 30 s, and concurrent VI 30 s VI 60 s give the same counts for the same seed with steps from 0.01 s to 1 s (10-minute sessions). Events that depend on time alone (fixed time, variable time, DRO, limited holds) are noticed at the first step after they fall due, so each such interval can end up to one step (10 ms) late. A session with `exit_time` ends exactly at `exit_time`; a reinforcer still running then is cut off.
- **VI, VR, and VT values** follow the Fleshler and Hoffman (1962) progression. To fix them, put `@algorithm("fleshler-hoffman", seed=1)` in the expression, with any whole number as the seed; the generator name comes first and cannot be left out. `simulate`'s own `seed` fixes only the responders.
- **`method_to_dsl` is rule-based.** No language model is called. Read `unrecognized_fragments` and fill in what it missed.
- **`analyze_okl` matching uses one condition.** It needs responses on operanda 0 and 1 and fixes log *b* at 0; fit several conditions with [session-analyzer](https://github.com/OperantKit/session-analyzer) for a real bias estimate. Inter-response times are pooled over operanda. An analysis that cannot be computed returns `null` with the reason in `notes`, and so does `png_path` when there are no responses to draw.
- **Paths are on the server's machine.** Relative `output_path`, `path`, and `png_path` are resolved against the server's working directory; the returned paths are absolute.

## References

Fleshler, M., & Hoffman, H. S. (1962). A progression for generating variable-interval schedules. *Journal of the Experimental Analysis of Behavior*, *5*(4), 529–530. https://doi.org/10.1901/jeab.1962.5-529

Herrnstein, R. J. (1961). Relative and absolute strength of response as a function of frequency of reinforcement. *Journal of the Experimental Analysis of Behavior*, *4*(3), 267–272. https://doi.org/10.1901/jeab.1961.4-267

Rachlin, H., Raineri, A., & Cross, D. (1991). Subjective probability and delay. *Journal of the Experimental Analysis of Behavior*, *55*(2), 233–244. https://doi.org/10.1901/jeab.1991.55-233
