# Overview 

We want to evaluate the effectiveness of system one models (like Jev) in assisting agents with tool search. 

Tools are becoming increasingly important with agent use. Users are connecting to more and more MCP servers / integrations to power their agents. More tools are getting exposed to agents than ever. 

# Tool search tool 

Today, agent SDKs have tool search tools. The tool search tool was designed to help with the tool context window bloating problem. That is, too many tools exposed to the agent (like 4000+ tools) consumes large context windows. Tool search tool only exposes a subset of tools per conversation so that not all messages are exposed. 

Today, Anthropic's tool search tool use two methods, via Regex and BM25. Both are outdated systems. A look at the experiment done by Arcade shows that the accuracy of tool search tool is at around 50% when the 4000 tools are being loaded. If true, this is extremely bad for using MCP at scale today. 

# Our exploration 

We want to explore the possibility of using System One models to assist with doing tool search. System One models are really good at making quick turn decisions. Since deciding whether or not a tool should be included for a task is a quick turn decision, System One models can be used to determine whether or not a tool should belong in the context window for a given task. 

# References 

- https://www.anthropic.com/research/advanced-tool-use
- https://platform.claude.com/docs/en/agents-and-tools/tool-use/tool-search-tool
- https://www.arcade.dev/blog/anthropic-tool-search-4000-tools-test/
- https://gist.github.com/evantahler/5c4cda9d412192de35f9702892fdd657
- https://arxiv.org/pdf/2609.30906 (ToolSearcher: Optimizing Tool Selection at Scale via
Reinforcement Learning)
- https://arxiv.org/pdf/2509.20386
- https://www.anthropic.com/research/demystifying-evals-for-ai-agents
