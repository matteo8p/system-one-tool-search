# Overview

Now that we have the baseline scaffold complete, I want to design logic in the evals scaffold that will allow us to introduce a custom 'tool-search-tool' implementation. This custom tool search tool implementation will pretty much replace the existing tool search tool from Anthropic and be its own tool search tool. 

This tool search tool will just take in the universe of available tools we need to return a subset of to, and some custom parameters that we get to define in the custom tool search tool that the agent can pass in. For example, in Regex tool search tool, the agent can pass in some custom regex to search on. These parameters can be defined fluidly. 

I want you to spec this out and build out this custom tool search tool primitive logic. 