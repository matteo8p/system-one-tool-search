# Overview 

I want to scaffold the evals system and prepare testing with the baseline. I want you to build an evals system where we can adjust parameters such as which tool search method is being used, model, which tools are being exposed, and the ability to define test sets. 

I also want this harness to be able to export all of the metrics that we care about in @BASELINE.md. This agent scaffold should be flexible and allow us to achieve the next step, which is Hill Climb on the eval set. I want this agent to also be able to export the entire chat message

Build this in Python, using the Claude client API. Look at the [Arcade evals GitHub](- https://gist.github.com/evantahler/5c4cda9d412192de35f9702892fdd657) for inspiration as well. 

# Steps 
1. I want you to spec out evals agent scaffold. Make it easy so that we can configure all of the parameters, such as the tool set, which tests to run, how many iterations, etc. These configurations should be in a JSON format. 

Look at the arcade evals structure. I quite like how they defined the test cases, such as 

```python
    TestCase(
        name="Reddit - Get posts from subreddit",
        messages=[
            {
                "role": "user",
                "content": "I want to read some posts on a specific subreddit.",
            },
            {
                "role": "assistant",
                "content": "I'd be happy to help you with your task. Which subreddit are you interested in?",
            },
            {"role": "user", "content": "mcp"},
        ],
        expected_tools=["Reddit_GetPostsInSubreddit"],
    ),
```

Being able to define the previous messages, the expected tools case, etc. We might need some modifications for our evaluation logic. 

2. Think about how we'll handle loading the tools. I like the idea of using Arcade, but I don't like how we don't have transparency to view all of the tools. I'd like to be able to have control over that rather than ask Arcade for help. Would there be a way to download the entire tool specs from Arcade into our Golden Set? 

I like the pattern of dividing the tools into sets by application, such as "Asana" tools, "GitHub", etc. Where they're separated. I'd like to be able to define the agent tool configuration by its array of applications in the agent configuration file. 

I'd prefer to have all universe of tools defined in separate files. Perhaps there's a way to download the tool schemas from Arcade, maybe they provide them somewhere. This would be nice to have because we want access to professional MCP's and tool schemas. 

2. Write a technical spec as a markdown file in this Development folder for review, before implementing it.  