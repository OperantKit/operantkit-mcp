# operantkit-mcp

:gb: [English README](https://github.com/OperantKit/operantkit-mcp/blob/main/README.md)

**AI アシスタントの答えを、実際に走らせたスケジュールに変えます。** 強化スケジュールの検査・シミュレーション・Method 節・ログの分析を、アシスタントの道具として渡す MCP サーバです。

> 切り替え遅延 2 秒の並立 VI 30 秒 VI 60 秒スケジュールを書いて。30 分シミュレーションして、Procedure の段落もください。

こう頼まれたアシスタントに、サーバが返すものです。

| 工程 | 返るもの |
|---|---|
| スケジュールを検査する | `Conc(VI30s, VI60s, COD=2s)`、エラーなし |
| 30 分シミュレーションする | 2 つのオペランダムで反応 1,761 回と 1,760 回、強化子 31 回と 20 回 |
| 段落を書く | 「Responses were reinforced under a concurrent VI 30-s VI 60-s schedule. A 2-s changeover delay was in effect.」と参考文献 |
| 累積記録を描く | 下の図 |

<p align="center"><img src="https://raw.githubusercontent.com/OperantKit/operantkit-mcp/main/docs/assets/conc.png" width="560" alt="並立 VI 30-s VI 60-s の 30 分のシミュレーションの累積記録。反応 550 回ごとにペンが 0 に戻り、強化子の位置に短い印がある"></p>

- **数字は推測ではありません。** 反応数も強化子数も、走らせたセッションから数えたものです。
- **間違った式は、走る前に止まります。** `FR 0` と書けば、消去なら `EXT` を使うように、と返ります。
- **論文と行き来できます。** Method 節をスケジュールに、スケジュールを Method 節に。
- **自分のログも読ませられます。** 休止、反応間時間、対応法則、累積記録。
- **手元で動きます。** サーバは外へ何も送りません。

## つなぐ

```bash
pip install operantkit-mcp
claude mcp add --transport stdio operantkit -- operantkit-mcp
claude mcp list
# operantkit: operantkit-mcp  - ✔ Connected
```

Python 3.11 以上で使えます。Claude Code 以外でも、Model Context Protocol (MCP) に対応したアシスタントなら、`operantkit-mcp` を stdio のサーバとして登録します。つながらないときは、`-- /path/to/.venv/bin/operantkit-mcp` のようにフルパスで書きます。

Claude Code には、いつこの道具を使うかまで教える[プラグイン](https://github.com/OperantKit/claude-plugin)もあります。

## 切り替え遅延を入れると、強化子は何回減る?

比べたいときは、2 回走らせるだけです。模擬の被験体が両方のレバーを押し続ける 1 時間では、こうなります。

| スケジュール | 強化子 (VI 30 秒側、VI 60 秒側) |
|---|---|
| `Conc(VI 30-s, VI 60-s)` | 115 回、59 回 |
| `Conc(VI 30-s, VI 60-s, COD=2-s)` | 62 回、42 回 |

絶えず切り替える被験体では、2 秒の遅延が強化子を 4 割減らしました。実験箱を使う前に分かることです。[この例と上の例の呼び出し →](https://github.com/OperantKit/operantkit-mcp/blob/main/docs/ja/tools.md#呼び出しと結果)

## 頼めること

| 頼みごと | 道具 |
|---|---|
| このスケジュールの書き方は正しい? | `check_dsl` |
| 30 分で強化子は何回出る? | `simulate` |
| Method 節を書いて | `dsl_to_method` |
| この Method 節をスケジュールにして | `method_to_dsl` |
| このログでは何が起きた? | `summarize_okl` |
| このログを分析して描いて | `analyze_okl` |
| この確率に割引の曲線を当てはめて | `fit_probability_discounting` |

[道具ごとの入力と出力 →](https://github.com/OperantKit/operantkit-mcp/blob/main/docs/ja/tools.md)

中で動いているのは [contingency-dsl-py](https://github.com/OperantKit/contingency-dsl-py)、[contingency-py](https://github.com/OperantKit/contingency-py)、[contingency-dsl2procedure](https://github.com/OperantKit/contingency-dsl2procedure)、[contingency-procedure2dsl](https://github.com/OperantKit/contingency-procedure2dsl)、[session-analyzer](https://github.com/OperantKit/session-analyzer) です。同じものを、自分のプログラムからも呼べます。

## 知っておくこと

- 模擬の被験体は一定の率で反応し、学習しません。分かるのはスケジュールが何を出すかで、動物がどう振る舞うかではありません。
- ログで数えるのは、スケジュールが効いている時間だけです。馴化の反応は混ざりません。ほかの部分を見たいときは、フェイズかログ全体を指定するよう頼みます。
- VI・VR・VT の値は、走らせるたびに変わります。固定したいときは乱数の種を指定するよう頼みます。スケジュールに `@algorithm("fleshler-hoffman", seed=1)` が付きます。
- `method_to_dsl` は規則で読み取るので、取りこぼすことがあります。読めなかった部分も一緒に返します。
- アシスタントが自分の提供元に送る内容は、アシスタント側の決まりに従います。

開発するときは、clone した中で `pip install -e ".[test]"` と `pytest` を実行します。

MIT ライセンスです。[LICENSE](https://github.com/OperantKit/operantkit-mcp/blob/main/LICENSE) を参照してください。
