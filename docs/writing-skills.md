# Writing a skill

A skill gives Palverse agents a new ability: a set of instructions plus scripts the agent may run. Skills are the easiest way to
extend Palverse, and a good first contribution. Reference: [skills/README.md](../skills/README.md) and [agent-skills.md](agent-skills.md).

## 1. The folder
```
skills/weather/
  SKILL.md        what the agent reads: when to use the skill and how
  palverse.json   the policy: how Palverse shows it and exactly what it may run
  weather.py      the script (standard library only if you can)
```

## 2. `SKILL.md`
Front matter with the name (the folder name) and a description that says *when* to use it, then short instructions:
```markdown
---
name: weather
description: Current weather and a 3-day forecast for a city - use when someone asks about the weather or plans outdoors.
---
# Weather
Run `python3 {dir}/weather.py <city>`. It prints today and the next 3 days. Say which city you used.
```
`{dir}` is replaced with the skill's folder on the agent host.

## 3. `palverse.json`
```json
{
  "label": "Weather",
  "category": "Productivity",
  "summary": "current weather and a 3-day forecast",
  "risk": "low",
  "help": "Uses a free public weather API. No account needed.",
  "tools": ["Bash"],
  "allow": ["Bash(python3 {dir}/weather.py:*)"]
}
```
- `allow` lists the **exact** commands the agent may run. Keep it to your script.
- Need the Palverse API (mail, video, drive, ...)? Add `"grants": ["<scope>"]`: Palverse mints a short-lived token for each turn
  and passes it in the environment (`PALVERSE_API`, `PALVERSE_TOKEN_<SCOPE>`). Copy the pattern from `skills/speech/speak.py`.
- Never put keys in the skill. A skill that needs an account uses the workspace's own connection (the ☰ menu → Connectors).

## 4. Check it
```bash
python3 sitebuilder/service/skills.py skills      # validates every skill; yours must not be listed as invalid
```
Then run the agent host locally (`dev/remote_agents_dev.py` or `dev/skills_sandbox.py`) and try it with an agent.

## 5. Send it
Open a pull request with the folder and a short description of what it does and what it calls. Say in `help` if it costs money
or sends data to an outside service.
