# Day 1 inputs

## Fill before final acceptance

| Field | Value | Status |
|---|---|---|
| Team name | Solo default | Assumption |
| Team roles | Owner/developer/researcher/reviewer collapsed into one person | Assumption |
| Persona 1 | Student developer with free-tier deadline | Default from PRD |
| Persona 2 | Indie developer with multiple keys | Default from PRD |
| Persona 3 | Privacy-minded developer | Default from PRD |
| Persona 4 | Researcher | Default from PRD |
| Persona 5 | Small team lead | Default from PRD |
| Competitor 1 | OpenCode | Verified |
| Competitor 2 | OpenRouter | Verified |
| Competitor 3 | Portkey | Adjacent, light verification |
| Competitor 4 | LiteLLM | Adjacent, light verification |
| Competitor 5 | Martian | Adjacent, UNKNOWN |
| Provider availability | UNKNOWN | Needs user |
| Local Ollama model | UNKNOWN; Ollama 0.32.5 installed | Needs user |
| Zen account ready | UNKNOWN | Needs user |
| Final deadline for v0.1 | UNKNOWN | Needs user |
| Hardware/OS target | Linux-first; local host is Linux | Partial |
| Licence | MIT | Assumption, override allowed |

## Key policy

Never paste API keys into this file or any repo file. Put keys in OS keyring or an untracked encrypted file. `.env.example` contains placeholders only.

## User checklist

- [ ] Confirm or override licence.
- [ ] Confirm team roles.
- [ ] Confirm five personas.
- [ ] Confirm five competitors.
- [ ] List available provider accounts: OpenCode Zen, OpenRouter, Groq, Gemini, NVIDIA, Hugging Face, local Ollama.
- [ ] Give local Ollama model name.
- [ ] Give final deadline.
- [ ] Confirm hardware/OS constraints.
