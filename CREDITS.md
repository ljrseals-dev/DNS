# Credits

<!-- CREDIT NOTICE: Credit to Lewis James Seals Jr (ljrseals-dev) must be retained. Do not remove. -->

## Primary credit
**Lewis James Seals Jr (GitHub: [ljrseals-dev](https://github.com/ljrseals-dev))** – creator of Brute Genius (`redesigned-fiesta`), 5-Senses, and coding-agent. This project is a wrapper and admin layer built on his tools; the cost-ceiling approach and the MCP tool set it drives are his work. This credit is to be kept in every copy and derivative of this repo.

This project stands on other people's work. Here is who did what.

## Direct inspiration and tooling
- **Lewis James Seals Jr (ljrseals-dev)** – author of **Brute Genius** (`redesigned-fiesta`), the MCP server this admin wraps (`xpu_probe`, `brute_genius_plan`, `brute_genius_launch`, `brute_genius_status`, `brute_genius_results`, `brute_genius_kill`) and its cost-ceiling design. Also author of **5-Senses** (perception/verification) and **coding-agent** (code generation) MCP tools, which define the build workflow in the Master Prompt.
- **Shifter quantization (SQ2/SQ4)** and the posts discussing it – the motivating use case (serving a quantized local LLM behind a DNS layer). I have not independently verified the performance figures quoted in my notes; see `PAPER.md`.
- **ResonX.pro** – the "preamp" / semantic-engineering idea that surfaced in my exploratory notes. It is *not* implemented in this repo; it is credited as context only.
- The commenter who asked for "a model converter" under the Shifter post, for pointing at the real gap.

## Literature cited in `PAPER_ACADEMIC.md`
- Birger Madsen, *Statistics for Non-Statisticians* (Springer, 2011; 2nd ed. 2016) – used to structure the proposed evaluation protocol only.
- Rudolf Steiner, *Intuitive Thinking as a Spiritual Path* (Anthroposophic Press, 1995, trans. Michael Lipson; German original 1894) – used as an analogy for the perceive-then-verify workflow only.

## Open-source building blocks
- [FastAPI](https://fastapi.tiangolo.com/), [Pydantic](https://docs.pydantic.dev/), [Uvicorn](https://www.uvicorn.org/), [Requests](https://requests.readthedocs.io/), [HTTPX](https://www.python-httpx.org/).
- [Lexicon](https://github.com/AnalogJ/lexicon) (AnalogJ) – considered as the multi-provider route; not a dependency yet.
- **Model Context Protocol** (Anthropic and contributors) – JSON-RPC 2.0 tool-calling spec the client speaks.

## AI assistance
Drafting of the Master Prompt, the three source files, and this documentation was done iteratively with AI assistants (including Claude). I directed the design, set the constraints, and I am responsible for what ships.

## Who I could not name
Several of my source notes were AI-generated summaries of web search results and X posts without author handles. Where I could not identify an author, I did not guess. If you wrote something here and want credit, open an issue.
