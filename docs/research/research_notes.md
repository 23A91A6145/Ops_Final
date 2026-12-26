# Research notes

Date: 2026-11-30.

## Method

1. Read the 12-day plan files and extract Day-1 tasks.
2. Search official docs for OpenCode, OpenRouter, Groq, Gemini, NVIDIA, Hugging Face, Cerebras, and routing papers.
3. Prefer official docs and primary sources over blog posts.
4. Mark unverified or JS-only information as UNKNOWN.
5. Convert findings into product decisions and config data rules.

## Source classes

- Primary official docs: OpenCode, OpenRouter, Groq, Gemini, NVIDIA, Hugging Face, Cerebras.
- Primary papers: arXiv and ACL Anthology.
- Adjacent tool docs: Portkey, LiteLLM, RouteLLM, Continue; used only for positioning.

## Decisions from research

- Use a version gate for OpenCode config.
- Keep Zen raw relay disabled until verified.
- Store provider limits as data with `source_url` and `verified_on`.
- Treat feedback/training model use as a hard privacy constraint.
- Define Ops evaluation around completed tasks under fixed quota, not answer quality alone.

## Unresolved

- Hugging Face free-credit amount needs reconfirmation from a live account page.
- Cerebras public limits are UNKNOWN.
- Exact OpenCode 1.18.3 config compatibility with an Ops local provider needs a live test.
- User's available provider accounts and local Ollama model are unknown.
- Outside-user validation has not happened.

## Timebox

Research was timeboxed to two hours in the Day-1 plan. No further deep research was performed in this generation pass.
