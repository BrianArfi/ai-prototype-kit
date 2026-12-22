# The measured runs

The table under [Measured](../README.md#measured) comes from these runs. The brief is made up: [brief.md](brief.md). The words the agent got: [prompt-prototype.txt](prompt-prototype.txt) and [prompt-page.txt](prompt-page.txt).

| 22 December 2026, Claude Sonnet 5.5 | Turns | Text the agent writes | Cost | Time |
| :--- | ---: | ---: | ---: | ---: |
| Prototype of 6 screens, 0.1.3 | 21 | 16,631 tokens | $0.400 | 167 s |
| Prototype of 6 screens, 1.0.0 | 12 | 2,623 tokens | $0.134 | 86 s |
| Page to read, 0.1.3 | 19 | 9,331 tokens | $0.286 | 116 s |
| Page to read, 1.0.0 | 12 | 2,984 tokens | $0.132 | 85 s |

The cost does not fall as far as the text. Claude Code sends about 20,000 tokens of its own with every turn, and a skill can only save turns. In both 1.0.0 runs three turns went to spelling mistakes that the build now accepts or explains. That change came after the runs and is not in the table.

## Repeat them

You need [Claude Code](https://claude.com/claude-code), signed in. A run costs about $0.15 with this version. The agent may run commands without asking, so give it an empty folder:

```bash
git clone https://github.com/BrianArfi/ai-prototype-kit && cd ai-prototype-kit
repo=$PWD; run=$(mktemp -d); mkdir -p "$run/.claude/skills"
cp -r skills/ai-prototype-kit "$run/.claude/skills/" && cp evals/brief.md "$run/" && cd "$run" &&
claude -p "$(cat "$repo/evals/prompt-prototype.txt")" --model claude-sonnet-5-5 --output-format json \
  --setting-sources project --strict-mcp-config --permission-mode acceptEdits \
  --allowedTools "Read Write Edit Glob Grep Skill Bash" --max-turns 120 > result.json
```

`result.json` has `num_turns`, `usage.output_tokens` (the text the agent writes), `total_cost_usd` and `duration_ms`. The prototype is `mockup.html` next to it. Use `prompt-page.txt` for the page.

For the old version, run `git checkout v0.1.3` in a second clone and copy that whole folder to `.claude/skills/ai-prototype-kit/`. Its prompts named the command file to follow, "(its mockup command file)" and "(its artifact command file)" after the skill's name.
